"""Plot readouts: sampled points and intersections with the displayed polyline."""

import numpy as np
from quantity_format import format_quantity


def curve_lookup(plot, target, input_axis="x", extrapolate=False):
    """Return (output, kind) matches in displayed axis coordinates.

    Extrapolation extends only a connected endpoint segment, only outside the
    full input range. Gaps and turning points are never bridged.
    """
    output_axis = "y" if input_axis == "x" else "x"
    oriented = dict(plot, x_data=plot[f"{output_axis}_data"],
                    y_data=plot[f"{input_axis}_data"],
                    x_scale=plot[f"{output_axis}_scale"],
                    y_scale=plot[f"{input_axis}_scale"])
    matches = ruler_crossings(oriented, target)
    valid = visible_samples(oriented)
    inputs, outputs = oriented["y_data"], oriented["x_data"]
    result = [(value, "sample" if np.any(valid & (inputs == target) & (outputs == value))
               else "interpolated") for value in matches]
    if result or not extrapolate or not np.isfinite(target) or not valid.any():
        return result
    if oriented["y_scale"] == "log" and target <= 0:
        return []
    if inputs[valid].min() <= target <= inputs[valid].max():
        return []
    if len(inputs) < 2:
        return []
    estimates = []
    for endpoint, neighbor in ((0, 1), (len(inputs) - 1, len(inputs) - 2)):
        if not (valid[endpoint] and valid[neighbor]):
            continue
        a, b = inputs[endpoint], inputs[neighbor]
        if a == b or (target - a) * (a - b) <= 0:
            continue
        t = target
        c, d = outputs[endpoint], outputs[neighbor]
        if oriented["y_scale"] == "log":
            a, b, t = np.log([a, b, t])
        if oriented["x_scale"] == "log":
            c, d = np.log([c, d])
        with np.errstate(over="ignore", invalid="ignore"):
            value = c + (t - a) / (b - a) * (d - c)
            if oriented["x_scale"] == "log":
                value = np.exp(value)
        if np.isfinite(value) and (oriented["x_scale"] != "log" or value > 0):
            estimates.append(float(value))
    return [(value, "extrapolated") for value in sorted(set(estimates))]


def visible_samples(plot):
    x, y = plot["x_data"], plot["y_data"]
    valid = np.isfinite(x) & np.isfinite(y)
    if plot["x_scale"] == "log":
        valid &= x > 0
    if plot["y_scale"] == "log":
        valid &= y > 0
    return valid


def nearest_sample(plot, axis, pixel_x, pixel_y, radius=15):
    """Snap in screen space so log axes and unlike physical units work alike."""
    indices = np.flatnonzero(visible_samples(plot))
    if not indices.size:
        return None
    xy = np.column_stack((plot["x_data"][indices], plot["y_data"][indices]))
    pixels = axis.transData.transform(xy)
    distances = np.hypot(pixels[:, 0] - pixel_x, pixels[:, 1] - pixel_y)
    nearest = int(np.argmin(distances))
    return int(indices[nearest]) if distances[nearest] <= radius else None


def ruler_crossings(plot, level):
    """Intersect connected samples in axis coordinates; never bridge missing data.

    These are visual estimates, not additional characterized operating points.
    A flat segment on the ruler contributes its endpoints.
    """
    if not np.isfinite(level) or (plot["y_scale"] == "log" and level <= 0):
        return []
    valid = visible_samples(plot)
    x, y = plot["x_data"], plot["y_data"]
    crossings = list(x[valid & (y == level)])
    for i in range(len(x) - 1):
        if not (valid[i] and valid[i + 1]):
            continue
        if not (min(y[i], y[i + 1]) < level < max(y[i], y[i + 1])):
            continue
        ya, yb, target = y[i], y[i + 1], level
        xa, xb = x[i], x[i + 1]
        if plot["y_scale"] == "log":
            ya, yb, target = np.log([ya, yb, target])
        if plot["x_scale"] == "log":
            xa, xb = np.log([xa, xb])
        value = xa + (target - ya) / (yb - ya) * (xb - xa)
        crossings.append(float(np.exp(value) if plot["x_scale"] == "log" else value))
    return sorted(set(float(value) for value in crossings))


def draw_measurements(axis, plot, dark):
    """Return removable artists without changing the user's view limits."""
    artists = []
    color = "#FFD166" if dark else "#8A5300"
    point_color = "#FF91AA" if dark else "#B51C49"
    limits = axis.get_xlim(), axis.get_ylim()
    autoscale = axis.get_autoscalex_on(), axis.get_autoscaley_on()
    valid = visible_samples(plot)
    fx = lambda value: format_quantity(value, plot.get("x_spec", ("", 1)))
    fy = lambda value: format_quantity(value, plot.get("y_spec", ("", 1)))
    for number, index in enumerate(plot["points"], 1):
        if not valid[index]:
            continue
        x, y = plot["x_data"][index], plot["y_data"][index]
        artists.extend(axis.plot([x], [y], "o", color=point_color, zorder=5))
        artists.append(axis.annotate(
            f"P{number}: ({fx(x)}, {fy(y)})", (x, y), xytext=(8, 10),
            textcoords="offset points", color=point_color, fontsize=8,
            annotation_clip=True,
        ))
    level = plot["ruler"]
    if level is not None and (plot["y_scale"] != "log" or level > 0):
        artists.append(axis.axhline(level, color=color, linestyle="--", linewidth=1.3))
        artists.append(axis.annotate(
            f"{plot['y_name']} = {fy(level)}", (0.02, level), xycoords=("axes fraction", "data"),
            xytext=(0, 5), textcoords="offset points", color=color, fontsize=9,
        ))
        crossings = ruler_crossings(plot, level)
        artists.extend(axis.plot(crossings, [level] * len(crossings), "x", color=color))
        for value in crossings[:6]:
            artists.append(axis.annotate(
                f"{plot['x_name']} ≈ {fx(value)}", (value, level), xytext=(5, -15),
                textcoords="offset points", color=color, fontsize=8,
            ))
    for estimate in plot.get("estimates", []):
        x, y, kind = estimate
        artists.extend(axis.plot([x], [y], "D", color=point_color, zorder=5))
        artists.append(axis.annotate(
            f"{kind}: ({fx(x)}, {fy(y)})", (x, y), xytext=(8, 10),
            textcoords="offset points", color=point_color, fontsize=8,
        ))
    axis.set_xlim(limits[0])
    axis.set_ylim(limits[1])
    axis.set_autoscalex_on(autoscale[0])
    axis.set_autoscaley_on(autoscale[1])
    return artists

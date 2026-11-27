"""SI readouts while retaining the LUT's internal coordinate units."""

from decimal import Decimal
import re

import numpy as np
from matplotlib.ticker import FuncFormatter, NullFormatter


PREFIXES = {-24: "y", -21: "z", -18: "a", -15: "f", -12: "p", -9: "n",
            -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G",
            12: "T", 15: "P", 18: "E", 21: "Z", 24: "Y"}


def quantity_spec(name, source=None):
    key = name.split()[0].lower()
    if key == "l" or (key == "w" and source == "mat"):
        return "m", 1e-6
    if key == "w":
        return "m", 1.0
    if key.startswith("v"):
        return "V", 1.0
    if key in ("gm", "gmb", "gds"):
        return "S", 1.0
    if key.startswith("c"):
        return "F", 1.0
    return {"id": ("A", 1.0), "jd": ("A/m", 1.0), "gmid": ("1/V", 1.0),
            "intrinsic": ("V/V", 1.0), "ft": ("Hz", 1.0),
            "ron": ("Ω", 1.0), "rds": ("Ω", 1.0),
            "beff": ("A/V²", 1.0), "fom_noise": ("Hz/V", 1.0),
            "fom_bw": ("Hz", 1.0)}.get(key, ("", 1.0))


def format_quantity(value, spec=("", 1.0)):
    unit, scale = spec
    value = float(value) * scale
    if not np.isfinite(value):
        return "undefined"
    exponent = int(np.clip(np.floor(np.log10(abs(value)) / 3) * 3, -24, 24)) if value and unit else 0
    # Prefixing inverse volts would change its meaning. Keep ratios unprefixed.
    if unit in ("1/V", "V/V"):
        exponent = 0
    scaled = value / 10.0 ** exponent
    if abs(scaled) >= 999.9999995 and exponent < 24 and unit not in ("", "1/V", "V/V"):
        exponent += 3
        scaled = value / 10.0 ** exponent
    number = format(Decimal(f"{scaled:.9g}"), "f")
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    if number == "-0":
        number = "0"
    return f"{number} {PREFIXES[exponent]}{unit}".strip()


def parse_quantity(text, spec=("", 1.0)):
    """Bare numbers use internal units; explicit SI units convert to those units."""
    match = re.fullmatch(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(.*?)\s*", text)
    if not match:
        raise ValueError("Enter a finite number with an optional SI unit")
    value, suffix = float(match[1]), match[2].replace("μ", "µ")
    unit, scale = spec
    if suffix:
        factors = {prefix: 10.0 ** exponent for exponent, prefix in PREFIXES.items()}
        factors["u"] = 1e-6
        if not unit:
            raise ValueError("This quantity has no known unit")
        if suffix == unit:
            value /= scale
        elif suffix.endswith(unit) and suffix[:-len(unit)] in factors and unit not in ("1/V", "V/V"):
            value *= factors[suffix[:-len(unit)]] / scale
        else:
            raise ValueError(f"Use units of {unit}")
    if not np.isfinite(value):
        raise ValueError("Enter a finite number")
    return value


def format_plot_axes(axis, x_spec, y_spec):
    for dimension, spec in ((axis.xaxis, x_spec), (axis.yaxis, y_spec)):
        dimension.set_major_formatter(FuncFormatter(lambda value, pos, spec=spec: format_quantity(value, spec)))
        dimension.set_minor_formatter(NullFormatter())
    axis.format_coord = lambda x, y: f"X: {format_quantity(x, x_spec)}; Y: {format_quantity(y, y_spec)}"

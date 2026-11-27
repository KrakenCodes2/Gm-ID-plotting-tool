import numpy as np


CSV_COLUMN_NAMES = [
    'col1', 'L', 'W', 'vgs', 'vds', 'vsb', 'gm', 'gmb', 'gds', 'ron',
    'vdsat', 'vth', 'vearly', 'id', 'cgg', 'cgs', 'cgb', 'cgd', 'cds', 'beff'
]


def parse_csv_file(file_path):
    table = None
    for delimiter in (None, ','):
        try:
            candidate = np.genfromtxt(file_path, delimiter=delimiter)
        except ValueError:
            continue
        if candidate.size > 0 and not np.isnan(candidate).all():
            table = candidate
            break

    if table is None:
        raise ValueError("Could not read numeric CSV data")

    if table.ndim == 1:
        table = table.reshape(1, -1)

    if table.shape[1] != len(CSV_COLUMN_NAMES):
        raise ValueError(f"Expected {len(CSV_COLUMN_NAMES)} columns, found {table.shape[1]}")

    csv_data = {}
    for index, name in enumerate(CSV_COLUMN_NAMES):
        if name != 'col1':
            csv_data[name] = table[:, index]

    # The GM/ID CSV stores L in meters. Convert tiny meter values to micrometers
    # so they match the GUI's L spinner label and defaults.
    if np.nanmax(csv_data['L']) < 0.001:
        csv_data['L'] = csv_data['L'] * 1e6

    # Accept the same meter/micrometer geometry convention for width, but keep
    # W in meters so current density is consistently A/m.
    if np.nanmax(np.abs(csv_data['W'])) >= 0.001:
        csv_data['W'] = csv_data['W'] * 1e-6

    with np.errstate(divide='ignore', invalid='ignore'):
        csv_data['gmid'] = csv_data['gm'] / csv_data['id']
        csv_data['jd'] = csv_data['id'] / csv_data['W']
        csv_data['ft'] = csv_data['gm'] / (2 * np.pi * csv_data['cgg'])
        csv_data['intrinsic'] = csv_data['gm'] / csv_data['gds']
        csv_data['fom_noise'] = csv_data['ft'] * csv_data['gmid']
        csv_data['fom_bw'] = csv_data['ft'] * csv_data['intrinsic']
        csv_data['rds'] = 1 / csv_data['gds']

    return csv_data


def extract_csv_sweep(csv_data, x_var_name, y_var_name, sweep_var, fixed_values):
    sweep_lookup = {
        "L": "L",
        "VGS": "vgs",
        "VDS": "vds",
        "VSB": "vsb",
    }
    target_lookup = {
        "L": fixed_values["L"],
        "vgs": fixed_values["vgs"],
        "vds": fixed_values["vds"],
        "vsb": fixed_values["vsb"],
    }
    if "W" in fixed_values:
        target_lookup["W"] = fixed_values["W"]
    sweep_key = sweep_lookup.get(sweep_var)
    mask = np.ones(len(next(iter(csv_data.values()))), dtype=bool)

    for key, target in target_lookup.items():
        if key == sweep_key or key not in csv_data:
            continue

        values = np.asarray(csv_data[key]).flatten()
        finite_values = values[np.isfinite(values)]
        if finite_values.size == 0:
            continue

        closest = finite_values[np.abs(finite_values - target).argmin()]
        mask &= np.isclose(values, closest, rtol=1e-9, atol=1e-12)

    x_data = np.asarray(csv_data[x_var_name]).flatten()[mask]
    y_data = np.asarray(csv_data[y_var_name]).flatten()[mask]
    valid = np.isfinite(x_data) & np.isfinite(y_data)
    x_data = x_data[valid]
    y_data = y_data[valid]

    if x_data.size == 0 or y_data.size == 0:
        raise ValueError("No CSV rows matched the selected fixed parameters")

    sort_index = np.argsort(x_data)
    return x_data[sort_index], y_data[sort_index]

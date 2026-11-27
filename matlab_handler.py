import numpy as np
import scipy.io as sio


def load_matlab_file(file_path):
    loaded_data = sio.loadmat(file_path)
    mat_variables = [key for key in loaded_data.keys() if not key.startswith('__')]

    if len(mat_variables) == 1:
        root_var = mat_variables[0]
        root_data = loaded_data[root_var]

        if hasattr(root_data, 'dtype') and root_data.dtype.names is not None:
            mat_variables = list(root_data.dtype.names)
            plot_data_source = root_data[0, 0]
        else:
            plot_data_source = loaded_data
    else:
        plot_data_source = loaded_data

    # Expose the same core gm/ID design charts for MATLAB as for CSV.
    if _has_dtype_names(plot_data_source):
        plot_data_source = {key: plot_data_source[key] for key in plot_data_source.dtype.names}
    fields = {key.upper(): value for key, value in plot_data_source.items()
              if not key.startswith('__')}
    with np.errstate(divide='ignore', invalid='ignore'):
        for name, numerator, denominator, factor in (
            ('gmid', 'GM', 'ID', 1),
            ('intrinsic', 'GM', 'GDS', 1),
            ('ft', 'GM', 'CGG', 2 * np.pi),
        ):
            if name not in plot_data_source and numerator in fields and denominator in fields:
                denominator_data = fields[denominator]
                if denominator == 'ID':
                    denominator_data = np.abs(denominator_data)
                plot_data_source[name] = np.abs(fields[numerator]) / (factor * denominator_data)
                mat_variables.append(name)

    # File metadata is not a sweep quantity. In particular, strings such as
    # INFO/CORNER cannot be plotted, and TEMP is not a supported sweep axis.
    metadata = {'INFO', 'CORNER', 'PROCESS_CORNER', 'TEMP', 'TEMPERATURE'}
    mat_variables = [name for name in mat_variables
                     if name.upper() not in metadata
                     and np.asarray(plot_data_source[name]).size
                     and np.asarray(plot_data_source[name]).dtype.kind in 'iuf']
    return loaded_data, plot_data_source, mat_variables


def extract_matlab_sweep(data_source, x_var_name, y_var_name, sweep_var, fixed_values):
    target_L = fixed_values["L"]
    target_vgs = fixed_values["vgs"]
    target_vds = fixed_values["vds"]
    target_vsb = fixed_values["vsb"]

    keys_list = data_source.dtype.names if _has_dtype_names(data_source) else data_source.keys()

    L_vec = _get_vector(data_source, keys_list, "L", target_L)
    VGS_vec = _get_vector(data_source, keys_list, "VGS", target_vgs)
    VDS_vec = _get_vector(data_source, keys_list, "VDS", target_vds)
    VSB_vec = _get_vector(data_source, keys_list, "VSB", target_vsb)

    indexes = {
        "L": (np.abs(L_vec - target_L)).argmin(),
        "VGS": (np.abs(VGS_vec - target_vgs)).argmin(),
        "VDS": (np.abs(VDS_vec - target_vds)).argmin(),
        "VSB": (np.abs(VSB_vec - target_vsb)).argmin(),
    }

    x_data = _extract_1d_sweep(data_source, x_var_name, sweep_var, indexes)
    y_data = _extract_1d_sweep(data_source, y_var_name, sweep_var, indexes)
    # Fixed bias vectors represent one constant value across the chosen sweep.
    sweep_size = {'L': L_vec, 'VGS': VGS_vec, 'VDS': VDS_vec, 'VSB': VSB_vec}[sweep_var].size
    if x_data.size == 1:
        x_data = np.full(sweep_size, x_data.item())
    if y_data.size == 1:
        y_data = np.full(sweep_size, y_data.item())
    return x_data, y_data


def _has_dtype_names(data_source):
    return hasattr(data_source, 'dtype') and data_source.dtype.names is not None


def _get_vector(data_source, keys_list, key, fallback_value):
    if key in keys_list:
        return np.asarray(data_source[key]).flatten()
    return np.array([fallback_value])


def _extract_1d_sweep(data_source, var_name, sweep_var, indexes):
    data_matrix = data_source[var_name]
    shape = data_matrix.shape

    if data_matrix.size == max(shape):
        if var_name in indexes and var_name != sweep_var:
            return np.array([data_matrix.flatten()[indexes[var_name]]])
        return data_matrix.flatten()

    idx_L = indexes["L"]
    idx_VGS = indexes["VGS"]
    idx_VDS = indexes["VDS"]
    idx_VSB = indexes["VSB"]

    if len(shape) == 4:
        if sweep_var == "L":
            return data_matrix[:, idx_VGS, idx_VDS, idx_VSB].flatten()
        if sweep_var == "VGS":
            return data_matrix[idx_L, :, idx_VDS, idx_VSB].flatten()
        if sweep_var == "VDS":
            return data_matrix[idx_L, idx_VGS, :, idx_VSB].flatten()
        if sweep_var == "VSB":
            return data_matrix[idx_L, idx_VGS, idx_VDS, :].flatten()

    if len(shape) == 3:
        if sweep_var == "L":
            return data_matrix[:, idx_VGS, idx_VDS].flatten()
        if sweep_var == "VGS":
            return data_matrix[idx_L, :, idx_VDS].flatten()
        if sweep_var == "VDS":
            return data_matrix[idx_L, idx_VGS, :].flatten()

    return data_matrix.flatten()

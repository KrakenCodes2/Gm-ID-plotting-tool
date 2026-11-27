# Prototype

A small PyQt5 desktop app for exploring and plotting transistor **gm/ID** data from CSV and MATLAB (`.mat`) files. It supports configurable sweep variables, fixed device parameters, linear/log scales, and light/dark themes.

## Run

```bash
pip install -r requirements.txt
python final.py
```

Load a supported data file from the toolbar, then choose the sweep, axes, scales, and fixed parameters to generate a plot.

## Points and horizontal ruler

- **X and Y boxes below the plots** replace the lookup buttons and dialogs. Type into either box and the corresponding value appears automatically in the other. Labels follow the selected plot's axes; for X = VGS and Y = gmid, enter `15` in the Y box to find VGS. Multiple matches are separated by semicolons, and the graph marks the results. The boxes also appear in full screen and retain separate readouts for each plot.
- Both boxes accept SI input such as `500 mV`, `40 µA`, or `2 um`; the tooltip shows the unit for bare numbers. Results identify samples, interpolation along the plotted segments (respecting log scales), or extrapolation. **Allow Extrapolation** extends endpoint slopes beyond the sampled range and recalculates the result; it is off by default and may be inaccurate. Lookup uses the plotted curve and fixed biases, without interpolating across geometry or bias settings.
- **Zoom In (+)** / **Zoom Out (−)** and the mouse wheel zoom linear or log plots; the wheel zooms around the pointer. **Reset View** restores the full curve. Controls work in the main window and full screen.
- **Show Points** toggles stored sample dots. **Add Point** then click near a dot to label its exact X/Y values.
- **Horizontal Ruler** then click in a plot to place/move a target line, or use **Set Ruler Y…** for an exact value (SI prefixes or scientific notation accepted). Crossings are visual estimates along drawn segments, including on log axes; they do not interpolate the LUT.
- **Select** exits placement; **Clear Measurements** clears the selected plot. Measurements are independent per plot, appear in full screen and saved figures, and clear when that curve changes or a new dataset loads.
- Double-click a plot / **F11** opens full screen; disable Pan/Zoom before placing measurements. **Esc** closes it.

For the bundled MATLAB file, try Sweep = VGS, X = VGS, Y = **gmid**, L = 0.18 µm, VDS = 0.9 V, VSB = 0 V, then set a ruler at Y = 15. MATLAB now also exposes **intrinsic** (V/V) and **ft** (Hz) when the required fields exist. These allow gm/ID versus speed/gain charts without preparing another file.

This is an independent prototype, **not full Master Micro ADT functionality**. Official ADT includes simulator-based LUT generation and circuit design exploration/optimization/verification; this app loads existing data for device exploration. See the [official ADT overview](https://adt.master-micro.com/).

## Right sidebar: Device Exploration

The sidebar puts quick design charts directly below the plot tabs, followed by Import, LUT information, axes, geometry and bias, Scale Adjustment, and Plot/Clear actions. Plot All and Clear All stay at the bottom. Each question-mark button explains its control. Drag the divider to resize the sidebar; shorter windows can scroll the controls.

- **Quick Design Charts** immediately plots gm/ID vs VGS, fT vs gm/ID, intrinsic gain (gm/gds) vs gm/ID, ID vs VDS, ID vs VGS, or Cgg vs VGS in the selected tab. Each shortcut sets the axes, sweep and scales while keeping your geometry and fixed biases. fT uses Hz and a logarithmic Y axis. Shortcuts are disabled when the LUT lacks required fields.
- **Plot Design Overview (4 plots)** replaces all four plots with gm/ID, speed, gain and output-current charts using the currently selected geometry and bias settings. Individual chart settings can still be edited afterward.

- **Plot 1–4** restores each plot's axes, sweep, bias, scales, and CSV width selection. **Import → OK** copies another plot's saved settings into the selected plot.
- **LUT → …** and **Open Lookup Table** open CSV or MATLAB files. Temperature and process corner are determined by the loaded dataset. The app cannot change or simulate them, so their display-only sidebar rows have been removed; load a different dataset to change conditions.
- **X-axis / Y-axis** select numeric dataset quantities, including derived **gmid**, **intrinsic**, and **ft** where supported. MATLAB metadata such as INFO, CORNER, and TEMP is excluded from the axis choices. **Sweep** selects the varied input; its fixed-value control is disabled.
- **L / VGS / VDS / VSB** choose the fixed device geometry and voltages. The plot uses nearest stored samples. **W** selects a reference width for CSV displayed with SI prefixes, preventing different widths from mixing in one curve. MATLAB width is displayed as reference information.
- **Scale Adjustment** sets each axis to Linear or Log. **Plot / Clear** affects the selected plot; **Plot All / Clear All** affects all four. Empty plots use the current settings when plotting all.
- Double-click a plot or use **F11** / **View → View Selected Plot Full Screen** to inspect it. Loading a new LUT clears all previous curves and measurements.

This is a layout adaptation for the supported plotting features. Arbitrary axis expressions, appended curve families, and selecting multiple corners/temperatures within a LUT are not implemented. The device sizing engine, its controls, results, export, and shortcut have been removed.

CSV uses the 20-column numeric format defined by `CSV_COLUMN_NAMES` in `csv_handler.py`. Electrical quantities use A, S, F and V. L is in µm after loading; small meter-valued CSV lengths are converted. CSV W is normalized to meters; as with L, geometry values below 0.001 are interpreted as meters and larger values as micrometers. MATLAB L and W are interpreted as micrometers. Current density is A/m. Ticks, width selections, lookup results, and measurement labels use ordinary decimal numbers with SI prefixes (for example `2 µm`, `40 µA`, `10 fF`), without exponential notation. MATLAB arrays use `(L, VGS, VDS, VSB)` order, or three dimensions with a singleton VSB. Load the intended NMOS or PMOS dataset directly.

## Verification

Run from the project directory using a Python environment with the application dependencies:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

Tests cover measurements and ruler calculations, MATLAB slicing, CSV width selection, LUT loading and cancellation, plot setting import/restoration, clearing, full screen, and themes. Real-data tests use `180nch.mat` when present and otherwise report a skip.

## Credits

- [KrakenCodes2](https://github.com/KrakenCodes2)
- [Itismeusee1235](https://github.com/Itismeusee1235)
- gm/ID methodology reference: [Positive Feedback](https://positivefb.com/gm-id-methodology/)

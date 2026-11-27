# --- IMPORTS ---
# PyQt5: The library used to build the physical buttons, windows, and layouts of the app.
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, 
                             QVBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton, 
                             QToolBar, QAction, QFileDialog, QFrame,
                             QComboBox, QDoubleSpinBox,
                             QShortcut, QSizePolicy, QActionGroup, QInputDialog,
                             QScrollArea, QTabBar, QSplitter, QMessageBox)
from PyQt5.QtCore import Qt, QSize 
from PyQt5.QtGui import QKeySequence, QTextDocument
import sys
import warnings
import os

# qdarktheme: A library that automatically paints PyQt5 widgets in modern dark/light colors.
import qdarktheme 

# matplotlib: The library used to draw the actual graphs and axes.
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

import numpy as np

from csv_handler import extract_csv_sweep, parse_csv_file
from matlab_handler import extract_matlab_sweep, load_matlab_file
from plot_measurements import draw_measurements, nearest_sample, ruler_crossings, curve_lookup
from quantity_format import format_quantity, parse_quantity, quantity_spec, format_plot_axes

# Hide annoying background warnings in the terminal
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="matplotlib")


class CurveLookupPanel(QFrame):
    """Two editable readouts for the selected curve, shared with full screen."""

    def __init__(self, owner, plot_index):
        super().__init__()
        self.owner = owner
        self.plot_index = plot_index
        layout = QGridLayout(self)
        self.labels = {}
        self.inputs = {}
        for column, axis in enumerate(("x", "y")):
            self.labels[axis] = QLabel(axis.upper())
            field = QLineEdit()
            field.setMinimumWidth(0)
            field.setPlaceholderText("Enter a value")
            field.textEdited.connect(lambda text, axis=axis: owner.update_inline_lookup(
                self.plot_index(), axis, text))
            self.inputs[axis] = field
            layout.addWidget(self.labels[axis], 0, column)
            layout.addWidget(field, 1, column)
            layout.setColumnStretch(column, 1)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint, 2, 0, 1, 2)
        self.refresh()

    def refresh(self):
        index = self.plot_index()
        plot = self.owner.plot_states[index] if index is not None else None
        lookup = plot.get("lookup", {}) if plot is not None else {}
        for axis, field in self.inputs.items():
            name = plot[f"{axis}_name"] if plot is not None else axis.upper()
            self.labels[axis].setText(f"{axis.upper()} · {name}")
            field.setAccessibleName(f"{axis.upper()} value: {name}")
            field.setEnabled(plot is not None)
            value = lookup.get(axis, "")
            if field.text() != value:
                field.setText(value)
            field.setToolTip(value or (f"Bare numbers use {format_quantity(1, plot[f'{axis}_spec'])}. "
                                     "SI units are also accepted." if plot is not None else ""))
        self.hint.setText(lookup.get("message", f"Plot {index + 1}: type in either box to find the other value.")
                          if plot is not None else "Select a plotted curve to look up values.")


class FullScreenPlotWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Full Screen Plot")

        central_widget = QWidget()
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(8, 8, 8, 8)

        self.figure = Figure(dpi=100)
        self.axis = self.figure.add_subplot(111)
        self.canvas = FigureCanvas(self.figure)
        self.navigation_toolbar = NavigationToolbar(self.canvas, self)
        self.measurement_toolbar = QToolBar("Measurements", self)
        for action in parent.zoom_actions + parent.measurement_actions:
            self.measurement_toolbar.addAction(action)
        self.measurement_artists = []
        self.canvas.mpl_connect('button_press_event', self.handle_measurement_click)
        self.canvas.mpl_connect('scroll_event', lambda event: parent.scroll_zoom(event, self.axis))

        layout.addWidget(self.navigation_toolbar)
        layout.addWidget(self.measurement_toolbar)
        layout.addWidget(self.canvas)
        self.lookup_panel = CurveLookupPanel(parent, lambda: parent.full_screen_plot_index)
        layout.addWidget(self.lookup_panel)
        self.setCentralWidget(central_widget)

        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_full_screen)

    def handle_measurement_click(self, event):
        if not self.navigation_toolbar.mode:
            self.parent().handle_measurement_click(
                event, self.parent().full_screen_plot_index, self.axis,
            )

    def toggle_full_screen(self):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def set_plot(self, x_data, y_data, x_name, y_name, x_scale, y_scale, dark):
        self.axis.clear()
        self.measurement_artists = []

        bg_color = '#202124' if dark else '#FFFFFF'
        text_color = '#E8EAED' if dark else '#202124'
        grid_color = '#3C4043' if dark else '#E0E0E0'
        line_color = '#8AB4F8' if dark else '#0B57D0'

        self.figure.patch.set_facecolor(bg_color)
        self.axis.set_facecolor(bg_color)
        self.axis.tick_params(colors=text_color)
        for spine in self.axis.spines.values():
            spine.set_edgecolor(text_color)

        self.axis.set_xscale(x_scale)
        self.axis.set_yscale(y_scale)
        self.axis.grid(True, color=grid_color, linestyle='--')
        self.curve, = self.axis.plot(x_data, y_data, color=line_color, linewidth=2.5,
                                   marker='.' if self.parent().samples_action.isChecked() else None)
        self.axis.set_title(f"{y_name} vs {x_name}", color=text_color, fontweight='bold')
        self.axis.set_xlabel(x_name, color=text_color)
        self.axis.set_ylabel(y_name, color=text_color)
        plot = self.parent().plot_states[self.parent().full_screen_plot_index]
        format_plot_axes(self.axis, plot["x_spec"], plot["y_spec"])
        self.home_limits = self.axis.get_xlim(), self.axis.get_ylim()
        self.navigation_toolbar.update()
        self.figure.tight_layout()
        self.canvas.draw()


class AnalogToolboxWindow(QMainWindow):
    # label, horizontal quantity, vertical quantity, swept input, vertical scale
    DESIGN_CHARTS = (
        ("gm/ID vs VGS", "vgs", "gmid", "VGS", "Linear"),
        ("fT vs gm/ID", "gmid", "ft", "VGS", "Log"),
        ("Gain vs gm/ID", "gmid", "intrinsic", "VGS", "Linear"),
        ("ID vs VDS", "vds", "id", "VDS", "Linear"),
        ("ID vs VGS", "vgs", "id", "VGS", "Linear"),
        ("Cgg vs VGS", "vgs", "cgg", "VGS", "Linear"),
    )

    def __init__(self): 
        super(AnalogToolboxWindow, self).__init__()
        # Set up the main window size and title
        self.setWindowTitle("Prototype")
        self.setGeometry(200, 200, 1280, 800) 
        self.is_dark_mode = True 
        
        # Lists to keep track of our 4 graph areas so we can update them later
        self.figures = []
        self.axes = []
        self.canvases = []
        
        # Variables to store the actual data from the file once it's loaded
        self.loaded_data = None 
        self.plot_data_source = None 
        self.data_source_type = None
        self.loaded_file_path = None
        self.active_plot_index = 0
        self.plot_states = [None] * 4
        self.measurement_artists = [[] for _ in range(4)]
        self.curves = [None] * 4
        self.full_screen_plot_window = None
        self.full_screen_plot_index = None

        # Build the physical UI pieces
        self.create_menu_bar()
        self.create_toolbar() 
        self.create_measurement_toolbar()
        self.setup_central_widget()
        self.apply_interface_style(dark=True)

    def create_menu_bar(self):
        menubar = self.menuBar()

        self.load_csv_action = QAction("Open CSV...", self)
        self.load_csv_action.setShortcut("Ctrl+O")
        self.load_csv_action.triggered.connect(self.load_csv_clicked)

        self.load_matlab_action = QAction("Open MATLAB File...", self)
        self.load_matlab_action.setShortcut("Ctrl+M")
        self.load_matlab_action.triggered.connect(self.load_matlab_clicked)

        self.load_lookup_action = QAction("Open Lookup Table...", self)
        self.load_lookup_action.triggered.connect(self.load_lookup_clicked)

        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)

        self.theme_action = QAction("Switch to Light Mode", self)
        self.theme_action.setShortcut("Ctrl+T")
        self.theme_action.triggered.connect(self.toggle_theme)

        self.full_screen_action = QAction("View Selected Plot Full Screen", self)
        self.full_screen_action.setShortcut("F11")
        self.full_screen_action.setEnabled(False)
        self.full_screen_action.triggered.connect(lambda: self.open_full_screen_plot())

        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self.load_csv_action)
        file_menu.addAction(self.load_matlab_action)
        file_menu.addAction(self.load_lookup_action)
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        view_menu = menubar.addMenu("&View")
        view_menu.addAction(self.full_screen_action)
        view_menu.addAction(self.theme_action)

    def create_measurement_toolbar(self):
        toolbar = QToolBar("Plot Measurements", self)
        toolbar.setMovable(False)
        self.addToolBarBreak()
        self.addToolBar(toolbar)
        self.samples_action = QAction("Show Points", self, checkable=True)
        self.samples_action.setChecked(True)
        self.samples_action.setToolTip("Show each stored sample on every curve")
        self.samples_action.toggled.connect(self.toggle_sample_points)
        modes = QActionGroup(self)
        self.select_action = QAction("Select", self, checkable=True)
        self.select_action.setChecked(True)
        self.point_action = QAction("Add Point", self, checkable=True)
        self.point_action.setToolTip("Click near a stored sample to label its X and Y values")
        self.ruler_action = QAction("Horizontal Ruler", self, checkable=True)
        self.ruler_action.setToolTip("Click in a plot to place or move a horizontal target line")
        for action in (self.select_action, self.point_action, self.ruler_action):
            modes.addAction(action)
        self.ruler_value_action = QAction("Set Ruler Y…", self)
        self.ruler_value_action.triggered.connect(self.set_ruler_value)
        self.find_x_action = QAction("Find X at Y…", self)
        self.find_x_action.setToolTip(
            "Enter a Y target (for example gm/ID = 15) to find the corresponding X values (VGS).")
        self.find_x_action.triggered.connect(self.find_x_at_y)
        self.find_y_action = QAction("Find Y at X…", self)
        self.find_y_action.triggered.connect(lambda: self.prompt_curve_target(show_result=True, input_axis="x"))
        self.extrapolate_action = QAction("Allow Extrapolation", self, checkable=True)
        self.extrapolate_action.setToolTip("Extend the endpoint segments for targets outside the sampled range; results are estimates.")
        self.clear_measurements_action = QAction("Clear Measurements", self)
        self.clear_measurements_action.triggered.connect(self.clear_measurements)
        self.measurement_actions = [self.samples_action, self.select_action, self.point_action,
                                    self.ruler_action, self.ruler_value_action, self.extrapolate_action,
                                    self.clear_measurements_action]
        self.extrapolate_action.toggled.connect(self.recalculate_inline_lookups)
        for action in self.measurement_actions:
            toolbar.addAction(action)
        zoom_toolbar = QToolBar("Plot Zoom", self)
        self.addToolBarBreak()
        self.addToolBar(zoom_toolbar)
        self.zoom_in_action = QAction("Zoom In (+)", self)
        self.zoom_out_action = QAction("Zoom Out (−)", self)
        self.reset_zoom_action = QAction("Reset View", self)
        self.zoom_in_action.triggered.connect(lambda: self.zoom_selected(0.8))
        self.zoom_out_action.triggered.connect(lambda: self.zoom_selected(1.25))
        self.reset_zoom_action.triggered.connect(self.reset_zoom)
        self.zoom_actions = [self.zoom_in_action, self.zoom_out_action, self.reset_zoom_action]
        for action in self.zoom_actions:
            zoom_toolbar.addAction(action)

    def selected_plot_view(self):
        window = self.full_screen_plot_window
        if window is not None and window.isVisible():
            return self.full_screen_plot_index, window.axis, window.canvas
        index = self.active_plot_index
        return index, self.axes[index], self.canvases[index]

    def zoom_axis(self, axis, factor, center=None):
        limits = []
        for dimension, bounds, scale in ((0, axis.get_xlim(), axis.get_xscale()),
                                         (1, axis.get_ylim(), axis.get_yscale())):
            values = np.asarray(bounds)
            if scale == "log":
                values = np.log(values)
            anchor = values.mean()
            if center is not None and center[dimension] is not None:
                anchor = np.log(center[dimension]) if scale == "log" else center[dimension]
            updated = anchor + (values - anchor) * factor
            with np.errstate(over="ignore", under="ignore"):
                if scale == "log":
                    updated = np.exp(updated)
            if not np.all(np.isfinite(updated)) or updated[0] == updated[1] or (scale == "log" and np.any(updated <= 0)):
                return
            limits.append(updated)
        axis.set_xlim(limits[0])
        axis.set_ylim(limits[1])
        axis.figure.canvas.draw_idle()

    def zoom_selected(self, factor):
        index, axis, canvas = self.selected_plot_view()
        if index is not None and self.plot_states[index] is not None:
            self.zoom_axis(axis, factor)

    def scroll_zoom(self, event, axis):
        if event.inaxes is axis and event.step:
            if axis in self.axes:
                index = self.axes.index(axis)
                if self.plot_states[index] is None:
                    return
                self.plot_tabs.setCurrentIndex(index)
            self.zoom_axis(axis, 0.8 ** np.clip(event.step, -10, 10), (event.xdata, event.ydata))

    def reset_zoom(self):
        index, axis, canvas = self.selected_plot_view()
        if index is None or self.plot_states[index] is None:
            return
        window = self.full_screen_plot_window
        limits = window.home_limits if window is not None and axis is window.axis else self.plot_states[index]["home_limits"]
        axis.set_xlim(limits[0])
        axis.set_ylim(limits[1])
        canvas.draw_idle()

    def toggle_sample_points(self):
        marker = '.' if self.samples_action.isChecked() else ''
        for curve, canvas in zip(self.curves, self.canvases):
            if curve is not None:
                curve.set_marker(marker)
                canvas.draw_idle()
        window = self.full_screen_plot_window
        if window is not None and hasattr(window, "curve"):
            window.curve.set_marker(marker)
            window.canvas.draw_idle()

    def measurement_status(self, message):
        self.statusBar().showMessage(message)
        if self.full_screen_plot_window is not None:
            self.full_screen_plot_window.statusBar().showMessage(message)

    def refresh_measurements(self, plot_index):
        plot = self.plot_states[plot_index]
        if plot is None:
            return
        targets = [(self.axes[plot_index], self.canvases[plot_index],
                    self.measurement_artists[plot_index])]
        window = self.full_screen_plot_window
        if window is not None and self.full_screen_plot_index == plot_index:
            targets.append((window.axis, window.canvas, window.measurement_artists))
        for axis, canvas, artists in targets:
            for artist in artists:
                artist.remove()
            artists[:] = draw_measurements(axis, plot, self.is_dark_mode)
            canvas.draw_idle()

    def handle_measurement_click(self, event, plot_index, axis):
        if plot_index is None or event.inaxes is not axis or event.button != 1 or event.dblclick:
            return
        plot = self.plot_states[plot_index]
        if plot is None:
            return
        self.plot_tabs.setCurrentIndex(plot_index)
        if self.point_action.isChecked():
            index = nearest_sample(plot, axis, event.x, event.y)
            if index is None:
                self.measurement_status("Click closer to a sample dot to add a point.")
                return
            if index not in plot["points"]:
                plot["points"].append(index)
            self.measurement_status(
                f"Stored sample: {plot['x_name']} = {format_quantity(plot['x_data'][index], plot['x_spec'])}; "
                f"{plot['y_name']} = {format_quantity(plot['y_data'][index], plot['y_spec'])}"
            )
        elif self.ruler_action.isChecked() and event.ydata is not None:
            self.place_ruler(plot_index, event.ydata)
            return
        self.refresh_measurements(plot_index)

    def place_ruler(self, plot_index, value):
        plot = self.plot_states[plot_index]
        if plot is None:
            return
        if not np.isfinite(value) or (plot["y_scale"] == "log" and value <= 0):
            self.measurement_status("Ruler Y must be finite and positive on a log Y axis.")
            return
        plot["ruler"] = float(value)
        crossings = ruler_crossings(plot, value)
        summary = ", ".join(format_quantity(x, plot["x_spec"]) for x in crossings[:8]) or "none"
        if len(crossings) > 8:
            summary += f" … ({len(crossings)} total)"
        self.measurement_status(
            f"Ruler Y={format_quantity(value, plot['y_spec'])}; estimated curve crossing X: {summary}. "
            "Crossings follow drawn segments; flat overlaps show endpoints."
        )
        self.refresh_measurements(plot_index)

    def set_ruler_value(self):
        self.prompt_curve_target(show_result=False)

    def find_x_at_y(self):
        self.prompt_curve_target(show_result=True)

    def refresh_lookup_panels(self):
        self.lookup_panel.refresh()
        if self.full_screen_plot_window is not None:
            self.full_screen_plot_window.lookup_panel.refresh()

    def update_inline_lookup(self, index, input_axis, text):
        if index is None or self.plot_states[index] is None:
            return
        plot = self.plot_states[index]
        output_axis = "y" if input_axis == "x" else "x"
        lookup = {input_axis: text, output_axis: "", "input_axis": input_axis}
        plot["lookup"] = lookup
        plot["estimates"] = []
        plot["ruler"] = None
        if text.strip():
            try:
                value = parse_quantity(text, plot[f"{input_axis}_spec"])
                if plot[f"{input_axis}_scale"] == "log" and value <= 0:
                    raise ValueError("Enter a positive value for a logarithmic axis.")
                matches = curve_lookup(plot, value, input_axis, self.extrapolate_action.isChecked())
                lookup[output_axis] = "; ".join(format_quantity(output, plot[f"{output_axis}_spec"])
                                               for output, _ in matches)
                plot["estimates"] = [(value, output, kind) if input_axis == "x" else (output, value, kind)
                                     for output, kind in matches]
                if input_axis == "y":
                    plot["ruler"] = value
                if matches:
                    kinds = ", ".join(dict.fromkeys(kind for _, kind in matches))
                    lookup["message"] = f"Plot {index + 1}: {kinds}."
                    if len(matches) > 1:
                        lookup["message"] += " Multiple matches are separated by semicolons; flat segments show endpoints."
                    if any(kind == "extrapolated" for _, kind in matches):
                        lookup["message"] += " Outside the sampled range; this estimate may be inaccurate."
                else:
                    lookup["message"] = "No matching value on this curve. " + (
                        "No valid endpoint segment can estimate this target." if self.extrapolate_action.isChecked()
                        else "Allow Extrapolation to estimate beyond the sampled range.")
            except ValueError as error:
                lookup["message"] = str(error)
        self.refresh_lookup_panels()
        self.refresh_measurements(index)

    def recalculate_inline_lookups(self):
        for index, plot in enumerate(self.plot_states):
            lookup = plot.get("lookup") if plot is not None else None
            if lookup:
                axis = lookup["input_axis"]
                self.update_inline_lookup(index, axis, lookup[axis])

    def prompt_curve_target(self, *, show_result, input_axis="y"):
        index, axis, canvas = self.selected_plot_view()
        plot = self.plot_states[index]
        if plot is None:
            self.measurement_status("Generate a plot before looking up a value or adding a ruler.")
            return
        parent = self.full_screen_plot_window if self.full_screen_plot_window is not None \
            and self.full_screen_plot_window.isVisible() else self
        output_axis = "x" if input_axis == "y" else "y"
        name, spec = plot[f"{input_axis}_name"], plot[f"{input_axis}_spec"]
        output_name, output_spec = plot[f"{output_axis}_name"], plot[f"{output_axis}_spec"]
        default = format_quantity(plot["ruler"], spec) if input_axis == "y" and plot["ruler"] is not None else ""
        text, accepted = QInputDialog.getText(
            parent, f"Find {output_name} at {name}" if show_result else "Horizontal ruler",
            f"Target {name} ({input_axis.upper()}). Bare numbers use {format_quantity(1, spec)} per unit.\n"
            "SI units accepted, for example 40 µA or 500 mV:", text=default,
        )
        if not accepted:
            return
        try:
            value = parse_quantity(text, spec)
            if plot[f"{input_axis}_scale"] == "log" and value <= 0:
                raise ValueError("Target must be positive on a log axis")
        except ValueError as error:
            self.measurement_status(str(error))
            return
        if input_axis == "y":
            self.place_ruler(index, value)
        if not show_result:
            return
        matches = curve_lookup(plot, value, input_axis, self.extrapolate_action.isChecked())
        plot["estimates"] = [(value, output, kind) if input_axis == "x" else (output, value, kind)
                             for output, kind in matches]
        self.refresh_measurements(index)
        heading = f"Plot {index + 1}: {name} = {format_quantity(value, spec)}"
        if matches:
            result = "\n".join(f"{output_name} ≈ {format_quantity(output, output_spec)} ({kind})"
                               for output, kind in matches)
            message = (f"{heading}\n\n{result}\n\n"
                       "Interpolation follows the plotted segments and current axis scales. "
                       "Flat overlaps match every value between the listed endpoints.")
            if any(kind == "extrapolated" for _, kind in matches):
                message += "\nExtrapolated values extend endpoint slopes beyond the CSV/LUT range and may be inaccurate. Zoom out to see outside points."
        else:
            message = f"{heading}\n\nNo matching {output_name} on the plotted curve. "
            message += "No valid endpoint segment can estimate this target." if self.extrapolate_action.isChecked() else "Enable Allow Extrapolation for targets outside the sampled range."
        QMessageBox.information(parent, "Curve lookup", message)

    def clear_measurements(self):
        index = self.full_screen_plot_index if (
            self.full_screen_plot_window is not None and self.full_screen_plot_window.isVisible()
        ) else self.active_plot_index
        plot = self.plot_states[index]
        if plot is not None:
            plot.pop("lookup", None)
            plot["estimates"] = []
            plot["points"].clear()
            plot["ruler"] = None
            self.refresh_measurements(index)
            self.refresh_lookup_panels()
            self.measurement_status(f"Cleared measurements in Plot {index + 1}.")

    def create_toolbar(self):
        self.main_toolbar = QToolBar("Data Toolbar")
        self.main_toolbar.setMovable(False)
        self.main_toolbar.setFloatable(False)
        self.main_toolbar.setIconSize(QSize(20, 20))
        self.main_toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(self.main_toolbar)

        data_label = QLabel("  DATA")
        data_label.setObjectName("ToolbarSectionLabel")
        self.main_toolbar.addWidget(data_label)
        self.main_toolbar.addAction(self.load_csv_action)
        self.main_toolbar.addAction(self.load_matlab_action)
        self.main_toolbar.addAction(self.load_lookup_action)
        self.main_toolbar.addSeparator()

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.main_toolbar.addWidget(spacer)

        work_dir_label = QLabel("Folder")
        work_dir_label.setObjectName("ToolbarSectionLabel")
        self.main_toolbar.addWidget(work_dir_label)

        self.path_input = QLineEdit()
        current_app_folder = os.path.dirname(os.path.abspath(__file__))
        self.path_input.setText(current_app_folder)
        self.path_input.setMinimumWidth(260)
        self.path_input.setMaximumWidth(420)
        self.main_toolbar.addWidget(self.path_input)

        self.browse_btn = QPushButton("Browse")
        self.browse_btn.setObjectName("ToolbarButton")
        self.browse_btn.clicked.connect(self.browse_directory)
        self.main_toolbar.addWidget(self.browse_btn)

        self.theme_btn = QPushButton("Light Mode")
        self.theme_btn.setObjectName("ThemeButton")
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.main_toolbar.addWidget(self.theme_btn)

    def setup_central_widget(self):
        central_widget = QWidget()
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)
        
        # A horizontal layout splits the screen into Left (Graphs) and Right (Parameters)
        main_h_layout = QHBoxLayout(central_widget)
        main_h_layout.setContentsMargins(12, 12, 12, 12)
        main_h_layout.setSpacing(12)

        # ==========================================
        # 1. Left Side: Graphing Area
        # ==========================================
        graph_panel = QWidget()
        graph_panel.setObjectName("GraphPanel")
        graph_layout = QGridLayout(graph_panel) # Grid for 2x2 layout
        graph_layout.setContentsMargins(0, 0, 0, 0)
        graph_layout.setHorizontalSpacing(10)
        graph_layout.setVerticalSpacing(10)

        for i in range(4):
            fig = Figure(dpi=100)
            ax = fig.add_subplot(111)
            ax.set_title(f"Plot Area {i+1}")
            canvas = FigureCanvas(fig)
            self.figures.append(fig)
            self.axes.append(ax)
            self.canvases.append(canvas)
            # Add to grid: row (i//2) and col (i%2)
            graph_layout.addWidget(canvas, i // 2, i % 2)
            canvas.mpl_connect(
                'button_press_event',
                lambda event, plot_index=i: self.handle_plot_click(event, plot_index),
            )

            canvas.mpl_connect('scroll_event', lambda event, axis=ax: self.scroll_zoom(event, axis))

        self.apply_graph_theme(dark=True) # Paint graphs dark initially
        self.lookup_panel = CurveLookupPanel(self, lambda: self.active_plot_index)
        graph_layout.addWidget(self.lookup_panel, 2, 0, 1, 2)
        graph_layout.setRowStretch(0, 1)
        graph_layout.setRowStretch(1, 1)

        # ==========================================
        # 2. Right Side: Parameter Panel
        # ==========================================
        self.parameter_panel = QFrame()
        self.parameter_panel.setObjectName("ParameterPanel")
        self.parameter_panel.setMinimumWidth(340)
        param_layout = QVBoxLayout(self.parameter_panel)
        param_layout.setContentsMargins(10, 10, 10, 10)
        param_layout.setSpacing(6)

        self.plot_tabs = QTabBar()
        for name in ("Plot 1", "Plot 2", "Plot 3", "Plot 4"):
            self.plot_tabs.addTab(name)
        self.plot_tabs.setExpanding(True)
        self.plot_tabs.setDrawBase(False)
        param_layout.addWidget(self.plot_tabs)

        chart_title = QLabel("Quick Design Charts")
        chart_title.setObjectName("ChartTitle")
        param_layout.addWidget(chart_title)
        chart_hint = QLabel("Click a chart to plot in the selected tab.")
        param_layout.addWidget(chart_hint)
        chart_grid = QGridLayout()
        chart_grid.setSpacing(5)
        self.design_chart_buttons = []
        for index, (label, *_) in enumerate(self.DESIGN_CHARTS):
            button = QPushButton(label)
            button.setObjectName("DesignChartButton")
            button.clicked.connect(lambda checked=False, chart=index: self.plot_design_chart(chart))
            chart_grid.addWidget(button, index // 2, index % 2)
            self.design_chart_buttons.append(button)
        param_layout.addLayout(chart_grid)
        self.design_overview_button = QPushButton("Plot Design Overview (4 plots)")
        self.design_overview_button.setObjectName("PrimaryButton")
        self.design_overview_button.clicked.connect(self.plot_design_overview)
        param_layout.addWidget(self.design_overview_button)
        self.update_design_charts()

        self.statusBar().showMessage("No file loaded")

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(5)
        form.setColumnMinimumWidth(0, 72)
        form.setColumnStretch(1, 1)
        param_layout.addLayout(form)

        def add_row(label, widget, help_text):
            row = form.rowCount()
            caption = QLabel(label)
            caption.setBuddy(widget)
            form.addWidget(caption, row, 0)
            form.addWidget(widget, row, 1)
            help_button = QPushButton("?")
            help_button.setObjectName("FieldHelp")
            help_button.setFixedSize(20, 20)
            help_button.setToolTip(help_text)
            help_button.setAccessibleName(f"Help for {label.rstrip(':')}")
            help_button.clicked.connect(
                lambda checked=False, title=label, text=help_text:
                QMessageBox.information(self, title.rstrip(":"), text))
            form.addWidget(help_button, row, 2)

        def separator():
            line = QFrame()
            line.setObjectName("PanelSeparator")
            line.setFrameShape(QFrame.HLine)
            line.setFixedHeight(1)
            form.addWidget(line, form.rowCount(), 0, 1, 3)

        import_row = QWidget()
        import_layout = QHBoxLayout(import_row)
        import_layout.setContentsMargins(0, 0, 0, 0)
        import_layout.setSpacing(6)
        self.import_plot_combo = QComboBox()
        self.import_plot_combo.addItems(["Plot 1", "Plot 2", "Plot 3", "Plot 4"])
        self.import_plot_button = QPushButton("OK")
        self.import_plot_button.clicked.connect(self.import_plot_settings)
        import_layout.addWidget(self.import_plot_combo, 1)
        import_layout.addWidget(self.import_plot_button)
        add_row("Import:", import_row, "Copy a saved plot's axes, scales, sweep and bias into this plot.")
        separator()

        source_row = QWidget()
        source_layout = QHBoxLayout(source_row)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.setSpacing(6)
        self.source_display = QLineEdit("No LUT loaded")
        self.source_display.setReadOnly(True)
        self.open_lut_button = QPushButton("…")
        self.open_lut_button.setObjectName("OpenLutButton")
        self.open_lut_button.setFixedWidth(28)
        self.open_lut_button.setToolTip("Open a CSV or MATLAB lookup table")
        self.open_lut_button.clicked.connect(self.load_lookup_clicked)
        source_layout.addWidget(self.source_display, 1)
        source_layout.addWidget(self.open_lut_button)
        add_row("LUT:", source_row, "Open a CSV or MATLAB device lookup table. Loading a file clears all four plots.")

        self.xaxis_combo = QComboBox()
        self.xaxis_combo.addItem("---")
        self.yaxis_combo = QComboBox()
        self.yaxis_combo.addItem("---")
        add_row("X-axis:", self.xaxis_combo, "Quantity displayed on the horizontal axis. gmid is gm/ID, intrinsic is gm/gds, and ft is transition frequency.")
        add_row("Y-axis:", self.yaxis_combo, "Quantity displayed on the vertical axis. Choose a dataset field or an available derived quantity.")
        self.sweep_combo = QComboBox()
        self.sweep_combo.addItems(["VGS", "VDS", "L", "VSB"])
        add_row("Sweep:", self.sweep_combo, "The input varied along the curve. Other inputs use their nearest stored LUT samples.")

        self.length_spin = QDoubleSpinBox()
        self.length_spin.setRange(0.18, 10.0)
        self.length_spin.setSingleStep(0.01)
        self.length_spin.setValue(0.18)
        self.vgs_spin = QDoubleSpinBox()
        self.vgs_spin.setRange(0.0, 5.0)
        self.vgs_spin.setSingleStep(0.05)
        self.vgs_spin.setValue(0.9)
        self.vds_spin = QDoubleSpinBox()
        self.vds_spin.setRange(0.0, 5.0)
        self.vds_spin.setSingleStep(0.1)
        self.vds_spin.setValue(1.8)
        self.vsb_spin = QDoubleSpinBox()
        self.vsb_spin.setRange(-5.0, 5.0)
        self.vsb_spin.setSingleStep(0.1)
        self.vsb_spin.setValue(0.0)
        add_row("L (µm):", self.length_spin, "Channel length in micrometers. Disabled when sweeping L.")
        self.width_combo = QComboBox()
        self.width_combo.addItem("Not specified", None)
        self.width_combo.setEnabled(False)
        add_row("W:", self.width_combo, "Reference width displayed with SI prefixes. For CSV, select one width to avoid mixing devices in a curve. No width scaling is applied.")
        add_row("VGS (V):", self.vgs_spin, "Gate-source voltage in volts. Disabled when sweeping VGS.")
        add_row("VDS (V):", self.vds_spin, "Drain-source voltage in volts. Disabled when sweeping VDS.")
        add_row("VSB (V):", self.vsb_spin, "Source-bulk voltage in volts. Disabled when sweeping VSB.")
        separator()
        scale_title = QLabel("Scale Adjustment")
        form.addWidget(scale_title, form.rowCount(), 0, 1, 3)
        self.xscale_combo = QComboBox()
        self.xscale_combo.addItems(["Linear", "Log"])
        self.yscale_combo = QComboBox()
        self.yscale_combo.addItems(["Linear", "Log"])
        scale_row = QWidget()
        scale_layout = QHBoxLayout(scale_row)
        scale_layout.setContentsMargins(0, 0, 0, 0)
        scale_layout.setSpacing(6)
        scale_layout.addWidget(QLabel("X"))
        scale_layout.addWidget(self.xscale_combo, 1)
        scale_layout.addWidget(QLabel("Y"))
        scale_layout.addWidget(self.yscale_combo, 1)
        add_row("Axes:", scale_row, "Set each axis to linear or logarithmic. Logarithmic axes display positive values only.")

        self.sweep_combo.currentTextChanged.connect(self.update_spinners)
        for widget in (self.xaxis_combo, self.yaxis_combo, self.xscale_combo,
                       self.yscale_combo, self.width_combo):
            widget.currentTextChanged.connect(self.generate_plot)
        for widget in (self.length_spin, self.vgs_spin, self.vds_spin, self.vsb_spin):
            widget.valueChanged.connect(self.generate_plot)
        self.plot_tabs.currentChanged.connect(self.select_plot_area)

        self.plot_btn = QPushButton("Plot")
        self.plot_btn.setObjectName("PrimaryButton")
        self.plot_btn.clicked.connect(self.generate_plot)
        self.clear_plot_btn = QPushButton("Clear")
        self.clear_plot_btn.setObjectName("ClearButton")
        self.clear_plot_btn.clicked.connect(self.clear_selected_plot)
        plot_buttons = QHBoxLayout()
        plot_buttons.addStretch()
        plot_buttons.addWidget(self.plot_btn, 1)
        plot_buttons.addWidget(self.clear_plot_btn, 1)
        param_layout.addLayout(plot_buttons)
        param_layout.addStretch()

        self.parameter_scroll = QScrollArea()
        self.parameter_scroll.setWidgetResizable(True)
        self.parameter_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.parameter_scroll.setWidget(self.parameter_panel)
        self.parameter_scroll.setMinimumWidth(360)
        self.parameter_scroll.setFrameShape(QFrame.NoFrame)
        sidebar = QWidget()
        sidebar.setObjectName("PlotSidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(6)
        param_title = QLabel("Device Exploration")
        param_title.setObjectName("PanelTitle")
        sidebar_layout.addWidget(param_title)
        sidebar_layout.addWidget(self.parameter_scroll)
        footer = QHBoxLayout()
        self.plot_all_button = QPushButton("Plot All")
        self.plot_all_button.clicked.connect(self.plot_all)
        self.clear_all_button = QPushButton("Clear All")
        self.clear_all_button.clicked.connect(self.reset_plots)
        footer.addWidget(self.plot_all_button)
        footer.addWidget(self.clear_all_button)
        sidebar_layout.addLayout(footer)
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(graph_panel)
        splitter.addWidget(sidebar)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([870, 380])
        splitter.setChildrenCollapsible(False)
        main_h_layout.addWidget(splitter)
        self.select_plot_area(0)
        self.update_spinners()

    def design_chart_fields(self, chart_index):
        """Resolve CSV/MAT field casing without assuming a quantity exists."""
        fields = {name.lower(): name for name in (self.plot_data_source or {})}
        _, x, y, sweep, _ = self.DESIGN_CHARTS[chart_index]
        if all(name in fields for name in (x, y, sweep.lower())):
            return fields[x], fields[y]
        return None

    def update_design_charts(self):
        for index, button in enumerate(self.design_chart_buttons):
            available = self.design_chart_fields(index) is not None
            button.setEnabled(available)
            _, x, y, sweep, scale = self.DESIGN_CHARTS[index]
            button.setToolTip(
                f"Plot {y} versus {x}; sweep {sweep}, {scale.lower()} Y axis. "
                "Uses the current length, width and fixed biases. Gain = gm/gds; fT is in Hz."
                if available else "Load a LUT containing " + ", ".join(dict.fromkeys((x, y, sweep.lower())))
            )
        self.design_overview_button.setEnabled(
            all(self.design_chart_fields(index) is not None for index in range(4)))
        self.design_overview_button.setToolTip(
            "Replace all four plots with gm/ID, fT, gain and output-current charts using the current bias settings.")

    def plot_design_chart(self, chart_index):
        fields = self.design_chart_fields(chart_index)
        if fields is None:
            self.measurement_status("Load a LUT with the required quantities for this chart.")
            return
        _, _, _, sweep, y_scale = self.DESIGN_CHARTS[chart_index]
        controls = self.capture_plot_controls()
        controls.update(xaxis_combo=fields[0], yaxis_combo=fields[1],
                        sweep_combo=sweep, xscale_combo="Linear", yscale_combo=y_scale)
        self.restore_plot_controls(controls)
        self.generate_plot()

    def plot_design_overview(self):
        if not all(self.design_chart_fields(index) is not None for index in range(4)):
            self.measurement_status("Load a LUT with gm/ID, fT, intrinsic gain and drain current.")
            return
        original = self.active_plot_index
        controls = self.capture_plot_controls()
        for index in range(4):
            self.plot_tabs.setCurrentIndex(index)
            self.restore_plot_controls(controls)
            self.plot_design_chart(index)
        self.plot_tabs.setCurrentIndex(original)
        self.measurement_status("Design overview plotted using the selected device geometry and biases.")

    def select_plot_area(self, plot_index):
        self.active_plot_index = plot_index
        plot = self.plot_states[plot_index]
        if plot is not None and "controls" in plot:
            self.restore_plot_controls(plot["controls"])

        for index, canvas in enumerate(self.canvases):
            if index == plot_index:
                canvas.setStyleSheet("border: 2px solid #8AB4F8;")
            else:
                canvas.setStyleSheet("border: 2px solid transparent;")

        self.full_screen_action.setEnabled(self.plot_states[plot_index] is not None)
        self.refresh_lookup_panels()

    def plot_controls(self):
        return {name: getattr(self, name) for name in (
            "width_combo", "sweep_combo", "xaxis_combo", "yaxis_combo",
            "xscale_combo", "yscale_combo", "length_spin", "vgs_spin", "vds_spin", "vsb_spin")}

    def capture_plot_controls(self):
        return {name: widget.currentData() if name == "width_combo" else
                widget.currentText() if isinstance(widget, QComboBox) else widget.value()
                for name, widget in self.plot_controls().items()}

    def restore_plot_controls(self, values):
        for name, widget in self.plot_controls().items():
            widget.blockSignals(True)
            if name == "width_combo":
                widget.setCurrentIndex(widget.findData(values[name]))
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(values[name])
            else:
                widget.setValue(values[name])
            widget.blockSignals(False)
        self.update_spinners(redraw=False)

    def import_plot_settings(self):
        source = self.plot_states[self.import_plot_combo.currentIndex()]
        if source is None:
            self.measurement_status("Generate the source plot before importing its settings.")
            return
        self.restore_plot_controls(source["controls"])
        self.generate_plot()

    def clear_selected_plot(self):
        index = self.active_plot_index
        self.axes[index].clear()
        self.plot_states[index] = None
        self.curves[index] = None
        self.measurement_artists[index] = []
        if self.full_screen_plot_index == index and self.full_screen_plot_window is not None:
            self.full_screen_plot_window.close()
            self.full_screen_plot_index = None
        self.apply_graph_theme(self.is_dark_mode)
        self.select_plot_area(index)

    def plot_all(self):
        if self.plot_data_source is None:
            self.measurement_status("Load a CSV or MATLAB LUT before plotting.")
            return
        original = self.active_plot_index
        defaults = self.capture_plot_controls()
        for index in range(4):
            self.plot_tabs.setCurrentIndex(index)
            if self.plot_states[index] is None:
                self.restore_plot_controls(defaults)
            self.generate_plot()
        self.plot_tabs.setCurrentIndex(original)

    # Function to gray out (disable) the spinner for the variable we are actively sweeping
    def update_spinners(self, *args, redraw=True):
        sweep = self.sweep_combo.currentText()
        self.vgs_spin.setEnabled(sweep != "VGS")
        self.vds_spin.setEnabled(sweep != "VDS")
        self.length_spin.setEnabled(sweep != "L")
        self.vsb_spin.setEnabled(sweep != "VSB")
        if redraw:
            self.generate_plot()

    # Function to sync matplotlib colors to the PyQt5 app theme
    def apply_graph_theme(self, dark=True):
        bg_color = '#202124' if dark else '#FFFFFF'
        text_color = '#E8EAED' if dark else '#202124'
        grid_color = '#3C4043' if dark else '#E0E0E0'

        for i in range(4):
            fig = self.figures[i]
            ax = self.axes[i]
            fig.patch.set_facecolor(bg_color)
            ax.set_facecolor(bg_color)
            ax.title.set_color(text_color)
            ax.xaxis.label.set_color(text_color)
            ax.yaxis.label.set_color(text_color)
            ax.tick_params(colors=text_color)
            for spine in ax.spines.values():
                spine.set_edgecolor(text_color)
            ax.grid(True, color=grid_color, linestyle='--')
            self.canvases[i].draw()

    def apply_interface_style(self, dark=True):
        if dark:
            window_bg = "#17181B"
            panel_bg = "#23252A"
            control_bg = "#2C2F35"
            hover_bg = "#373B42"
            border = "#444850"
            text = "#E8EAED"
            muted = "#AEB4BD"
            menu_bg = "#202124"
            primary = "#4C8BF5"
            primary_hover = "#6A9CF7"
        else:
            window_bg = "#F3F5F8"
            panel_bg = "#FFFFFF"
            control_bg = "#F6F8FA"
            hover_bg = "#E8EDF4"
            border = "#D4D9E1"
            text = "#202124"
            muted = "#5F6368"
            menu_bg = "#FFFFFF"
            primary = "#1769E0"
            primary_hover = "#0B57D0"

        self.menuBar().setStyleSheet(f"""
            QMenuBar {{
                background: {menu_bg};
                color: {text};
                border: none;
                border-bottom: 1px solid {border};
                padding: 4px 8px;
            }}
            QMenuBar::item {{
                background: transparent;
                border-radius: 5px;
                padding: 6px 12px;
            }}
            QMenuBar::item:selected {{ background: {hover_bg}; }}
            QMenu {{
                background: {menu_bg};
                color: {text};
                border: 1px solid {border};
                padding: 6px;
            }}
            QMenu::item {{
                border-radius: 5px;
                padding: 7px 28px 7px 12px;
            }}
            QMenu::item:selected {{ background: {hover_bg}; }}
            QMenu::item:disabled {{ color: {muted}; }}
            QMenu::separator {{
                height: 1px;
                background: {border};
                margin: 5px 8px;
            }}
        """)

        self.main_toolbar.setStyleSheet(f"""
            QToolBar {{
                background: {panel_bg};
                border: none;
                border-bottom: 1px solid {border};
                spacing: 5px;
                padding: 7px 10px;
            }}
            QToolButton, QPushButton#ToolbarButton, QPushButton#ThemeButton {{
                background: {control_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 7px 12px;
                margin: 1px;
            }}
            QToolButton:hover, QPushButton#ToolbarButton:hover,
            QPushButton#ThemeButton:hover {{ background: {hover_bg}; }}
            QToolButton:pressed, QPushButton#ToolbarButton:pressed,
            QPushButton#ThemeButton:pressed {{ background: {primary}; }}
            QLabel#ToolbarSectionLabel {{
                color: {muted};
                font-size: 10px;
                font-weight: 700;
                padding: 0 7px;
            }}
            QLineEdit {{
                background: {control_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 7px 10px;
                margin: 1px 5px;
            }}
            QLineEdit:focus {{ border: 1px solid {primary}; }}
        """)

        self.centralWidget().setStyleSheet(f"""
            QWidget#CentralWidget {{ background: {window_bg}; }}
            QWidget#PlotSidebar QWidget {{ font-size: 12px; }}
            QFrame#ParameterPanel {{
                background: {panel_bg};
                border: 1px solid {border};
                border-radius: 2px;
            }}
            QFrame#ParameterPanel {{ font-size: 12px; }}
            QFrame#ParameterPanel QComboBox, QFrame#ParameterPanel QDoubleSpinBox,
            QFrame#ParameterPanel QLineEdit {{
                min-height: 22px; padding: 1px 4px; border-radius: 2px;
            }}
            QTabBar::tab {{ padding: 7px 10px; background: {control_bg}; border: 1px solid {border}; }}
            QTabBar::tab:selected {{ background: {panel_bg}; border-bottom: 2px solid {primary}; }}
            QFrame#ParameterPanel QLabel {{
                color: {text};
                border: none;
                background: transparent;
            }}
            QLabel#PanelTitle {{
                color: {text};
                font-size: 12px;
                font-weight: 500;
                padding: 0 0 0 2px;
            }}
            QLabel#ChartTitle {{ font-weight: 700; padding-top: 4px; }}
            QPushButton#DesignChartButton {{ text-align: left; }}
            QWidget#PlotSidebar QPushButton {{
                min-height: 24px;
                border-radius: 2px;
                padding: 2px 10px;
            }}
            QFrame#ParameterPanel QPushButton#OpenLutButton {{ padding: 0; }}
            QFrame#ParameterPanel QPushButton#FieldHelp {{
                min-height: 0;
                padding: 0;
                border: none;
                border-radius: 10px;
                background: {muted};
                color: {panel_bg};
                font-weight: 700;
            }}
            QFrame#ParameterPanel QFrame#PanelSeparator {{ background: {border}; border: none; }}
            QFrame#ParameterPanel QPushButton#PrimaryButton {{
                background: #488C9A;
                border: 1px solid #397684;
                color: white;
                border-radius: 2px;
            }}
            QFrame#ParameterPanel QPushButton#PrimaryButton:hover {{ background: #397684; }}
            QFrame#ParameterPanel QPushButton#ClearButton {{
                background: {"#743F46" if dark else "#F2B0B4"};
                border: 1px solid {"#99545D" if dark else "#CE858C"};
                color: {text};
            }}
            QComboBox, QDoubleSpinBox {{
                background: {control_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 6px;
                min-height: 28px;
                padding: 2px 7px;
            }}
            QComboBox:hover, QDoubleSpinBox:hover {{ border-color: {primary}; }}
            QPushButton#PrimaryButton {{
                background: {primary};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 9px;
                font-weight: 700;
            }}
            QPushButton#PrimaryButton:hover {{ background: {primary_hover}; }}
        """)

    def set_status(self, text):
        document = QTextDocument()
        document.setHtml(text)
        self.statusBar().showMessage(document.toPlainText())

    def browse_directory(self):
        current_dir = self.path_input.text() 
        folder_path = QFileDialog.getExistingDirectory(self, "Select Working Directory", current_dir)
        if folder_path:
            self.path_input.setText(folder_path)

    def load_csv_clicked(self, file_path=None):
        current_dir = self.path_input.text()
        if not file_path:
            file_path, _ = QFileDialog.getOpenFileName(self, "Open CSV File", current_dir, "CSV Files (*.csv);;All Files (*)")
        if file_path:
            try:
                self.plot_data_source = parse_csv_file(file_path)
                self.loaded_data = self.plot_data_source
                self.data_source_type = "csv"
                self.loaded_file_path = file_path
                self.reset_plots()
                csv_variables = list(self.plot_data_source.keys())

                self.xaxis_combo.blockSignals(True)
                self.yaxis_combo.blockSignals(True)
                self.xaxis_combo.clear()
                self.yaxis_combo.clear()
                self.xaxis_combo.addItems(csv_variables)
                self.yaxis_combo.addItems(csv_variables)

                if "vgs" in csv_variables:
                    self.xaxis_combo.setCurrentText("vgs")
                if "id" in csv_variables:
                    self.yaxis_combo.setCurrentText("id")

                self.xaxis_combo.blockSignals(False)
                self.yaxis_combo.blockSignals(False)
                self.update_spinner_ranges()
                self.update_source_panel()

                filename = os.path.basename(file_path)
                self.set_status(f"<b>Loaded CSV:</b> {filename}")
                self.generate_plot()
            except Exception as e:
                self.set_status("<b>Error loading CSV</b>")
                print(f"Failed to load CSV file: {e}")

    def update_spinner_ranges(self):
        if self.plot_data_source is None:
            return

        for spinner, names in [
            (self.length_spin, ("L", "l")),
            (self.vgs_spin, ("VGS", "vgs")),
            (self.vds_spin, ("VDS", "vds")),
            (self.vsb_spin, ("VSB", "vsb")),
        ]:
            values = self.get_data_column(names)
            if values is None or values.size == 0:
                continue

            finite_values = values[np.isfinite(values)]
            if finite_values.size == 0:
                continue

            minimum = float(np.nanmin(finite_values))
            maximum = float(np.nanmax(finite_values))
            spinner.blockSignals(True)
            spinner.setDecimals(6 if maximum < 0.01 else 4)
            spinner.setRange(minimum, maximum)
            spinner.setValue(float(finite_values[np.abs(finite_values - spinner.value()).argmin()]))
            spinner.blockSignals(False)

    def get_data_column(self, names):
        ds = self.plot_data_source
        if ds is None:
            return None

        if isinstance(names, str):
            names = (names,)

        has_names = hasattr(ds, 'dtype') and ds.dtype.names is not None
        keys_list = ds.dtype.names if has_names else ds.keys()
        for name in names:
            if name in keys_list:
                return np.asarray(ds[name]).flatten()
        return None

    # ==========================================
    # DATA LOADING: MATLAB STRUCT UNPACKER
    # ==========================================
    def load_matlab_clicked(self, file_path=None):
        current_dir = self.path_input.text()
        if not file_path:
            file_path, _ = QFileDialog.getOpenFileName(self, "Open MATLAB File", current_dir, "MATLAB Files (*.mat);;All Files (*)")
        
        if file_path:
            try:
                self.loaded_data, self.plot_data_source, mat_variables = load_matlab_file(file_path)
                self.data_source_type = "mat"
                self.loaded_file_path = file_path
                self.reset_plots()

                # Stop live updates temporarily while we populate the dropdowns
                self.xaxis_combo.blockSignals(True)
                self.yaxis_combo.blockSignals(True)
                
                # Fill dropdown menus with variables found in the file (VGS, ID, GM, etc.)
                self.xaxis_combo.clear()
                self.yaxis_combo.clear()
                self.xaxis_combo.addItems(mat_variables)
                self.yaxis_combo.addItems(mat_variables)
                if "VGS" in mat_variables:
                    self.xaxis_combo.setCurrentText("VGS")
                if "ID" in mat_variables:
                    self.yaxis_combo.setCurrentText("ID")
                
                # Re-enable live updates
                self.xaxis_combo.blockSignals(False)
                self.yaxis_combo.blockSignals(False)

                filename = os.path.basename(file_path)
                self.set_status(f"<b>Loaded MAT:</b> {filename}")
                self.update_spinner_ranges()
                self.update_source_panel()
                
                # Trigger a plot automatically
                self.generate_plot()
                
            except Exception as e:
                self.set_status("<b>Error loading file</b>")
                print(f"Failed to load MAT file: {e}")

    def load_lookup_clicked(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Lookup Table", self.path_input.text(),
            "Device Lookup Tables (*.csv *.mat);;CSV Files (*.csv);;MATLAB Files (*.mat)")
        if path.lower().endswith(".mat"):
            self.load_matlab_clicked(path)
        elif path.lower().endswith(".csv"):
            self.load_csv_clicked(path)
        elif path:
            self.set_status("Select a CSV or MATLAB lookup table.")

    def update_source_panel(self):
        self.source_display.setText(os.path.basename(self.loaded_file_path))
        self.source_display.setToolTip(self.loaded_file_path)
        self.width_combo.blockSignals(True)
        self.width_combo.clear()
        widths = self.get_data_column(("W", "w"))
        if widths is not None and np.issubdtype(widths.dtype, np.number):
            for width in np.unique(widths[np.isfinite(widths)]):
                self.width_combo.addItem(format_quantity(width, quantity_spec("W", self.data_source_type)), float(width))
        if not self.width_combo.count():
            self.width_combo.addItem("Not specified", None)
        elif self.data_source_type == "mat" and self.width_combo.count() > 1:
            self.width_combo.clear()
            self.width_combo.addItem("Varies with LUT", None)
        self.width_combo.setEnabled(self.data_source_type == "csv" and self.width_combo.count() > 1)
        self.width_combo.blockSignals(False)
        self.update_design_charts()

    def reset_plots(self):
        """Prevent old-file curves and measurements from appearing under a new source."""
        if self.full_screen_plot_window is not None:
            self.full_screen_plot_window.close()
            self.full_screen_plot_index = None
        for index, axis in enumerate(self.axes):
            axis.clear()
            self.plot_states[index] = None
            self.measurement_artists[index] = []
            self.curves[index] = None
        self.apply_graph_theme(self.is_dark_mode)
        self.select_plot_area(self.active_plot_index)

    # ==========================================
    # CORE PLOTTING ENGINE (DATA SLICER)
    # ==========================================
    def generate_plot(self):
        # Abort if no data is loaded or no axis selected
        if self.plot_data_source is None: return
        x_var_name = self.xaxis_combo.currentText()
        y_var_name = self.yaxis_combo.currentText()
        sweep_var = self.sweep_combo.currentText()
        if not x_var_name or not y_var_name or x_var_name == "---": return

        try:
            fixed_values = self.get_fixed_values()

            if self.data_source_type == "csv":
                x_data, y_data = extract_csv_sweep(
                    self.plot_data_source, x_var_name, y_var_name, sweep_var, fixed_values
                )
                y_label = y_var_name
                if self.width_combo.currentData() is not None:
                    y_label += f" (W={self.width_combo.currentText()})"
                self.draw_plot(x_data, y_data, x_var_name, y_label)
                self.set_status(
                    f"<b>CSV Plot {self.active_plot_index + 1} Generated!</b>",
                )
                return

            x_data, y_data = extract_matlab_sweep(
                self.plot_data_source, x_var_name, y_var_name, sweep_var, fixed_values
            )
            self.draw_plot(x_data, y_data, x_var_name, y_var_name)
            self.set_status(
                f"<b>Plot {self.active_plot_index + 1} Generated!</b>",
            )
            
        except Exception as e:
            print(f"Plotting crash: {e}")
            self.set_status("<b>Slicing error! Check terminal.</b>")

    def get_fixed_values(self):
        fixed_values = {
            "L": self.length_spin.value(),
            "vgs": self.vgs_spin.value(),
            "vds": self.vds_spin.value(),
            "vsb": self.vsb_spin.value(),
        }
        if self.data_source_type == "csv" and self.width_combo.currentData() is not None:
            fixed_values["W"] = self.width_combo.currentData()
        return fixed_values

    def draw_plot(self, x_data, y_data, x_var_name, y_var_name):
        plot_index = self.active_plot_index
        previous = self.plot_states[plot_index]
        same_data = previous is not None and (
            previous["x_name"] == x_var_name and previous["y_name"] == y_var_name
            and np.array_equal(previous["x_data"], x_data, equal_nan=True)
            and np.array_equal(previous["y_data"], y_data, equal_nan=True)
        )
        ax = self.axes[plot_index]
        ax.clear()
        self.measurement_artists[plot_index] = []

        dark = self.is_dark_mode
        text_color = '#E8EAED' if dark else '#202124'
        grid_color = '#3C4043' if dark else '#E0E0E0'
        line_color = '#8AB4F8' if dark else '#0B57D0'

        ax.tick_params(colors=text_color)
        for spine in ax.spines.values():
            spine.set_edgecolor(text_color)
        ax.grid(True, color=grid_color, linestyle='--')

        if self.xscale_combo.currentText() == "Log":
            ax.set_xscale('log')
        else:
            ax.set_xscale('linear')

        if self.yscale_combo.currentText() == "Log":
            ax.set_yscale('log')
        else:
            ax.set_yscale('linear')

        self.curves[plot_index], = ax.plot(
            x_data, y_data, color=line_color, linewidth=2.5,
            marker='.' if self.samples_action.isChecked() else None,
        )
        ax.set_title(
            f"Plot {plot_index + 1}: {y_var_name} vs {x_var_name}",
            color=text_color,
            fontweight='bold',
        )
        ax.set_xlabel(x_var_name, color=text_color)
        ax.set_ylabel(y_var_name, color=text_color)
        x_spec = quantity_spec(x_var_name, self.data_source_type)
        y_spec = quantity_spec(y_var_name, self.data_source_type)
        format_plot_axes(ax, x_spec, y_spec)
        self.figures[plot_index].tight_layout()
        self.canvases[plot_index].draw()

        self.plot_states[plot_index] = {
            "x_spec": x_spec, "y_spec": y_spec,
            "home_limits": (ax.get_xlim(), ax.get_ylim()),
            "estimates": [],
            "x_data": np.asarray(x_data).copy(),
            "y_data": np.asarray(y_data).copy(),
            "x_name": x_var_name,
            "y_name": y_var_name,
            "x_scale": ax.get_xscale(),
            "y_scale": ax.get_yscale(),
            "points": previous["points"].copy() if same_data else [],
            "ruler": previous["ruler"] if same_data else None,
            "controls": self.capture_plot_controls(),
        }
        if ax.get_yscale() == "log" and self.plot_states[plot_index]["ruler"] is not None:
            if self.plot_states[plot_index]["ruler"] <= 0:
                self.plot_states[plot_index]["ruler"] = None
        self.full_screen_action.setEnabled(True)

        if (
            self.full_screen_plot_window is not None
            and self.full_screen_plot_window.isVisible()
            and self.full_screen_plot_index == plot_index
        ):
            self.update_full_screen_plot(plot_index)
        self.refresh_measurements(plot_index)
        self.refresh_lookup_panels()

    def handle_plot_click(self, event, plot_index):
        self.plot_tabs.setCurrentIndex(plot_index)
        if event.dblclick and self.plot_states[plot_index] is not None:
            self.open_full_screen_plot(plot_index)
        else:
            self.handle_measurement_click(event, plot_index, self.axes[plot_index])

    def update_full_screen_plot(self, plot_index=None):
        if self.full_screen_plot_window is None:
            return

        if plot_index is None:
            plot_index = self.full_screen_plot_index
        if plot_index is None or self.plot_states[plot_index] is None:
            return

        plot = self.plot_states[plot_index]
        self.full_screen_plot_window.setWindowTitle(f"Full Screen - Plot {plot_index + 1}")
        self.full_screen_plot_window.set_plot(
            plot["x_data"],
            plot["y_data"],
            plot["x_name"],
            plot["y_name"],
            plot["x_scale"],
            plot["y_scale"],
            self.is_dark_mode,
        )
        self.full_screen_plot_window.lookup_panel.refresh()
        self.refresh_measurements(plot_index)

    def open_full_screen_plot(self, plot_index=None):
        if plot_index is None:
            plot_index = self.active_plot_index
        if self.plot_states[plot_index] is None:
            return
        self.plot_tabs.setCurrentIndex(plot_index)

        if self.full_screen_plot_window is None:
            self.full_screen_plot_window = FullScreenPlotWindow(self)

        self.full_screen_plot_index = plot_index
        self.update_full_screen_plot(plot_index)
        self.full_screen_plot_window.showFullScreen()
        self.full_screen_plot_window.raise_()
        self.full_screen_plot_window.activateWindow()

    # Toggle main UI palette between light and dark
    def toggle_theme(self):
        if self.is_dark_mode:
            qdarktheme.setup_theme("light")
            self.is_dark_mode = False
            self.apply_graph_theme(dark=False)
            self.apply_interface_style(dark=False)
            self.theme_btn.setText("Dark Mode")
            self.theme_action.setText("Switch to Dark Mode")
        else:
            qdarktheme.setup_theme("dark")
            self.is_dark_mode = True
            self.apply_graph_theme(dark=True)
            self.apply_interface_style(dark=True)
            self.theme_btn.setText("Light Mode")
            self.theme_action.setText("Switch to Light Mode")

        if self.full_screen_plot_window is not None and self.full_screen_plot_window.isVisible():
            self.update_full_screen_plot()
        for index in range(4):
            self.refresh_measurements(index)

# Standard Python command to launch the app
def main():
    app = QApplication(sys.argv)
    qdarktheme.setup_theme("dark")
    win = AnalogToolboxWindow()
    win.showMaximized()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()

# --- IMPORTS ---
# PyQt5: The library used to build the physical buttons, windows, and layouts of the app.
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, 
                             QVBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton, 
                             QToolBar, QAction, QFileDialog, QFrame,
                             QComboBox, QGroupBox, QFormLayout, QDoubleSpinBox,
                             QShortcut, QSizePolicy)
from PyQt5.QtCore import Qt, QSize 
from PyQt5.QtGui import QKeySequence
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

# Hide annoying background warnings in the terminal
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="matplotlib")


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

        layout.addWidget(self.navigation_toolbar)
        layout.addWidget(self.canvas)
        self.setCentralWidget(central_widget)

        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_full_screen)

    def toggle_full_screen(self):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def set_plot(self, x_data, y_data, x_name, y_name, x_scale, y_scale, dark):
        self.axis.clear()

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
        self.axis.plot(x_data, y_data, color=line_color, linewidth=2.5)
        self.axis.set_title(f"{y_name} vs {x_name}", color=text_color, fontweight='bold')
        self.axis.set_xlabel(x_name, color=text_color)
        self.axis.set_ylabel(y_name, color=text_color)
        self.figure.tight_layout()
        self.canvas.draw()


class AnalogToolboxWindow(QMainWindow):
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
        self.active_plot_index = 0
        self.plot_states = [None] * 4
        self.full_screen_plot_window = None
        self.full_screen_plot_index = None

        # Build the physical UI pieces
        self.create_menu_bar()
        self.create_toolbar() 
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

        help_menu = menubar.addMenu("&Help")
        about_action = QAction("About Prototype", self)
        about_action.setEnabled(False)
        help_menu.addAction(about_action)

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

        self.apply_graph_theme(dark=True) # Paint graphs dark initially

        # ==========================================
        # 2. Right Side: Parameter Panel
        # ==========================================
        self.parameter_panel = QFrame()
        self.parameter_panel.setObjectName("ParameterPanel")
        self.parameter_panel.setFixedWidth(320)
        
        param_layout = QVBoxLayout(self.parameter_panel)
        param_layout.setContentsMargins(16, 16, 16, 16)
        param_layout.setSpacing(12)
        
        param_title = QLabel("Plot Controls")
        param_title.setObjectName("PanelTitle")
        param_title.setAlignment(Qt.AlignCenter)
        param_layout.addWidget(param_title)

        # A label that updates to tell the user if the file loaded correctly
        self.status_label = QLabel("<i>Status: No file loaded</i>")
        self.status_label.setObjectName("StatusCard")
        self.status_label.setProperty("status", "neutral")
        self.status_label.setWordWrap(True) 
        self.status_label.setAlignment(Qt.AlignCenter)
        param_layout.addWidget(self.status_label)

        # --- Dropdown Menus (QComboBox) ---
        plot_setup_group = QGroupBox("Plotting Setup")
        plot_setup_layout = QFormLayout() # FormLayout creates neat "Text: Box" rows

        self.device_combo = QComboBox()
        self.device_combo.addItems(["NMOS", "PMOS"])

        self.plot_area_combo = QComboBox()
        self.plot_area_combo.addItems(["Plot 1", "Plot 2", "Plot 3", "Plot 4"])
        
        self.sweep_combo = QComboBox()
        self.sweep_combo.addItems(["VGS", "VDS", "L", "VSB"])

        self.xaxis_combo = QComboBox()
        self.xaxis_combo.addItems(["---"]) 

        self.yaxis_combo = QComboBox()
        self.yaxis_combo.addItems(["---"]) 

        self.xscale_combo = QComboBox()
        self.xscale_combo.addItems(["Linear", "Log"])
        
        self.yscale_combo = QComboBox()
        self.yscale_combo.addItems(["Linear", "Log"])

        plot_setup_layout.addRow("Target Plot:", self.plot_area_combo)
        plot_setup_layout.addRow("Device Type:", self.device_combo)
        plot_setup_layout.addRow("Sweep Var:", self.sweep_combo) 
        plot_setup_layout.addRow("X-Axis:", self.xaxis_combo)
        plot_setup_layout.addRow("X-Scale:", self.xscale_combo)
        plot_setup_layout.addRow("Y-Axis:", self.yaxis_combo)
        plot_setup_layout.addRow("Y-Scale:", self.yscale_combo)
        plot_setup_group.setLayout(plot_setup_layout)
        param_layout.addWidget(plot_setup_group)

        # --- Number Spinners (QDoubleSpinBox) ---
        fixed_param_group = QGroupBox("Fixed Parameters")
        fixed_param_layout = QFormLayout()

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

        fixed_param_layout.addRow("L (µm):", self.length_spin)
        fixed_param_layout.addRow("Vgs (V):", self.vgs_spin) 
        fixed_param_layout.addRow("Vds (V):", self.vds_spin)
        fixed_param_layout.addRow("Vsb (V):", self.vsb_spin)
        fixed_param_group.setLayout(fixed_param_layout)
        param_layout.addWidget(fixed_param_group)

        # --- Wiring up live signals! ---
        # When any of these change, the app automatically runs generate_plot()
        self.sweep_combo.currentTextChanged.connect(self.update_spinners) 
        self.xaxis_combo.currentTextChanged.connect(self.generate_plot)
        self.yaxis_combo.currentTextChanged.connect(self.generate_plot)
        self.xscale_combo.currentTextChanged.connect(self.generate_plot)
        self.yscale_combo.currentTextChanged.connect(self.generate_plot)
        self.length_spin.valueChanged.connect(self.generate_plot)
        self.vgs_spin.valueChanged.connect(self.generate_plot)
        self.vds_spin.valueChanged.connect(self.generate_plot)
        self.vsb_spin.valueChanged.connect(self.generate_plot)
        self.plot_area_combo.currentIndexChanged.connect(self.select_plot_area)

        self.plot_btn = QPushButton("Generate / Refresh Plot")
        self.plot_btn.setObjectName("PrimaryButton")
        self.plot_btn.setMinimumHeight(40) 
        self.plot_btn.clicked.connect(self.generate_plot)
        param_layout.addWidget(self.plot_btn)

        self.full_screen_btn = QPushButton("View Plot Full Screen")
        self.full_screen_btn.setObjectName("SecondaryButton")
        self.full_screen_btn.setMinimumHeight(40)
        self.full_screen_btn.setEnabled(False)
        self.full_screen_btn.clicked.connect(lambda: self.open_full_screen_plot())
        param_layout.addWidget(self.full_screen_btn)

        full_screen_hint = QLabel("Tip: Double-click the graph to open it full screen. Press Esc to close.")
        full_screen_hint.setWordWrap(True)
        full_screen_hint.setAlignment(Qt.AlignCenter)
        param_layout.addWidget(full_screen_hint)

        param_layout.addStretch() # Pushes all UI elements to the top neatly

        main_h_layout.addWidget(graph_panel)
        main_h_layout.addWidget(self.parameter_panel)
        self.select_plot_area(0)
        self.update_spinners() # Initialize correct spinner states

    def select_plot_area(self, plot_index):
        self.active_plot_index = plot_index

        for index, canvas in enumerate(self.canvases):
            if index == plot_index:
                canvas.setStyleSheet("border: 2px solid #8AB4F8;")
            else:
                canvas.setStyleSheet("border: 2px solid transparent;")

        self.full_screen_btn.setEnabled(self.plot_states[plot_index] is not None)
        self.full_screen_action.setEnabled(self.plot_states[plot_index] is not None)

    # Function to gray out (disable) the spinner for the variable we are actively sweeping
    def update_spinners(self):
        sweep = self.sweep_combo.currentText()
        self.vgs_spin.setEnabled(sweep != "VGS")
        self.vds_spin.setEnabled(sweep != "VDS")
        self.length_spin.setEnabled(sweep != "L")
        self.vsb_spin.setEnabled(sweep != "VSB")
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
            status_bg = "#2A2D32"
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
            status_bg = "#F2F5F9"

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
            QFrame#ParameterPanel {{
                background: {panel_bg};
                border: 1px solid {border};
                border-radius: 12px;
            }}
            QFrame#ParameterPanel QLabel {{
                color: {text};
                border: none;
                background: transparent;
            }}
            QLabel#PanelTitle {{
                font-size: 18px;
                font-weight: 700;
                padding: 2px 0 6px 0;
            }}
            QLabel#StatusCard {{
                background: {status_bg};
                color: {muted};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 10px;
            }}
            QLabel#StatusCard[status="success"] {{ color: #81C995; }}
            QLabel#StatusCard[status="error"] {{ color: #F28B82; }}
            QGroupBox {{
                color: {text};
                border: 1px solid {border};
                border-radius: 9px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: 600;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                background: {panel_bg};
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
            QPushButton#SecondaryButton {{
                background: {control_bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                padding: 9px;
                font-weight: 600;
            }}
            QPushButton#SecondaryButton:hover {{ background: {hover_bg}; }}
            QPushButton#SecondaryButton:disabled {{ color: {muted}; }}
        """)

    def set_status(self, text, status="neutral"):
        self.status_label.setText(text)
        self.status_label.setProperty("status", status)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def browse_directory(self):
        current_dir = self.path_input.text() 
        folder_path = QFileDialog.getExistingDirectory(self, "Select Working Directory", current_dir)
        if folder_path:
            self.path_input.setText(folder_path)

    def load_csv_clicked(self):
        current_dir = self.path_input.text()
        file_path, _ = QFileDialog.getOpenFileName(self, "Open CSV File", current_dir, "CSV Files (*.csv);;All Files (*)")
        if file_path:
            try:
                self.plot_data_source = parse_csv_file(file_path)
                self.loaded_data = self.plot_data_source
                self.data_source_type = "csv"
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

                filename = os.path.basename(file_path)
                self.set_status(f"<b>Loaded CSV:</b> {filename}", "success")
                self.generate_plot()
            except Exception as e:
                self.set_status("<b>Error loading CSV</b>", "error")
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
    def load_matlab_clicked(self):
        current_dir = self.path_input.text()
        file_path, _ = QFileDialog.getOpenFileName(self, "Open MATLAB File", current_dir, "MATLAB Files (*.mat);;All Files (*)")
        
        if file_path:
            try:
                self.loaded_data, self.plot_data_source, mat_variables = load_matlab_file(file_path)
                self.data_source_type = "mat"

                # Stop live updates temporarily while we populate the dropdowns
                self.xaxis_combo.blockSignals(True)
                self.yaxis_combo.blockSignals(True)
                
                # Fill dropdown menus with variables found in the file (VGS, ID, GM, etc.)
                self.xaxis_combo.clear()
                self.yaxis_combo.clear()
                self.xaxis_combo.addItems(mat_variables)
                self.yaxis_combo.addItems(mat_variables)
                
                # Re-enable live updates
                self.xaxis_combo.blockSignals(False)
                self.yaxis_combo.blockSignals(False)

                filename = os.path.basename(file_path)
                self.set_status(f"<b>Loaded MAT:</b> {filename}", "success")
                self.update_spinner_ranges()
                
                # Trigger a plot automatically
                self.generate_plot()
                
            except Exception as e:
                self.set_status("<b>Error loading file</b>", "error")
                print(f"Failed to load MAT file: {e}")

    def load_lookup_clicked(self):
        current_dir = self.path_input.text()
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Lookup Table", current_dir, "Lookup Tables (*.lut *.txt *.csv);;All Files (*)")
        if file_path:
            filename = os.path.basename(file_path)
            self.set_status(f"<b>Loaded LUT:</b> {filename}", "success")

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
                self.draw_plot(x_data, y_data, x_var_name, y_var_name)
                self.set_status(
                    f"<b>CSV Plot {self.active_plot_index + 1} Generated!</b>",
                    "success",
                )
                return

            x_data, y_data = extract_matlab_sweep(
                self.plot_data_source, x_var_name, y_var_name, sweep_var, fixed_values
            )
            self.draw_plot(x_data, y_data, x_var_name, y_var_name)
            self.set_status(
                f"<b>Plot {self.active_plot_index + 1} Generated!</b>",
                "success",
            )
            
        except Exception as e:
            print(f"Plotting crash: {e}")
            self.set_status("<b>Slicing error! Check terminal.</b>", "error")

    def get_fixed_values(self):
        return {
            "L": self.length_spin.value(),
            "vgs": self.vgs_spin.value(),
            "vds": self.vds_spin.value(),
            "vsb": self.vsb_spin.value(),
        }

    def draw_plot(self, x_data, y_data, x_var_name, y_var_name):
        plot_index = self.active_plot_index
        ax = self.axes[plot_index]
        ax.clear()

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

        ax.plot(x_data, y_data, color=line_color, linewidth=2.5)
        ax.set_title(
            f"Plot {plot_index + 1}: {y_var_name} vs {x_var_name}",
            color=text_color,
            fontweight='bold',
        )
        ax.set_xlabel(x_var_name, color=text_color)
        ax.set_ylabel(y_var_name, color=text_color)
        self.figures[plot_index].tight_layout()
        self.canvases[plot_index].draw()

        self.plot_states[plot_index] = {
            "x_data": np.asarray(x_data).copy(),
            "y_data": np.asarray(y_data).copy(),
            "x_name": x_var_name,
            "y_name": y_var_name,
            "x_scale": ax.get_xscale(),
            "y_scale": ax.get_yscale(),
        }
        self.full_screen_btn.setEnabled(True)
        self.full_screen_action.setEnabled(True)

        if (
            self.full_screen_plot_window is not None
            and self.full_screen_plot_window.isVisible()
            and self.full_screen_plot_index == plot_index
        ):
            self.update_full_screen_plot(plot_index)

    def handle_plot_click(self, event, plot_index):
        self.plot_area_combo.setCurrentIndex(plot_index)
        if event.dblclick and self.plot_states[plot_index] is not None:
            self.open_full_screen_plot(plot_index)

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

    def open_full_screen_plot(self, plot_index=None):
        if plot_index is None:
            plot_index = self.active_plot_index
        if self.plot_states[plot_index] is None:
            return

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

# Standard Python command to launch the app
def main():
    app = QApplication(sys.argv)
    qdarktheme.setup_theme("dark")
    win = AnalogToolboxWindow()
    win.showMaximized()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()

# --- IMPORTS ---
# PyQt5: The library used to build the physical buttons, windows, and layouts of the app.
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, 
                             QVBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton, 
                             QToolBar, QAction, QFileDialog, QFrame,
                             QComboBox, QGroupBox, QFormLayout, QDoubleSpinBox) 
from PyQt5.QtCore import Qt, QSize 
from PyQt5.QtGui import QIcon 
import sys
import warnings
import os

# qdarktheme: A library that automatically paints PyQt5 widgets in modern dark/light colors.
import qdarktheme 

# matplotlib: The library used to draw the actual graphs and axes.
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

import numpy as np

from csv_handler import extract_csv_sweep, parse_csv_file
from matlab_handler import extract_matlab_sweep, load_matlab_file

# Hide annoying background warnings in the terminal
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="matplotlib")


class AnalogToolboxWindow(QMainWindow):
    def __init__(self): 
        super(AnalogToolboxWindow, self).__init__()
        # Set up the main window size and title
        self.setWindowTitle("Analog Designer's Toolbox")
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

        # Build the physical UI pieces
        self.create_menu_bar()
        self.create_toolbar() 
        self.setup_central_widget()

    def create_menu_bar(self):
        menubar = self.menuBar()
        # Transparent background allows the dark/light theme to show through properly
        menubar.setStyleSheet("QMenuBar { border: none; background: transparent; }")
        
        # Add basic top-left text menus
        menubar.addMenu("File")
        menubar.addMenu("View")
        menubar.addMenu("Tabs")
        menubar.addMenu("Tools")
        menubar.addMenu("Help")

        # --- Top Right Corner (Theme Toggle & Directory) ---
        right_side_container = QWidget()
        main_right_layout = QVBoxLayout()
        main_right_layout.setContentsMargins(0, 5, 10, 5) 
        main_right_layout.setSpacing(5)

        # Light/Dark mode button
        self.theme_btn = QPushButton("Switch to Light Mode")
        self.theme_btn.setFixedSize(160, 25)
        self.theme_btn.clicked.connect(self.toggle_theme) # Wire button to function

        dir_layout = QHBoxLayout()
        work_dir_label = QLabel("Work Directory:")
        
        # Automatically find where the python script is saved and put it in the text box
        self.path_input = QLineEdit()
        current_app_folder = os.path.dirname(os.path.abspath(__file__))
        self.path_input.setText(current_app_folder) 
        self.path_input.setFixedWidth(400)
        
        self.browse_btn = QPushButton("...")
        self.browse_btn.setFixedWidth(30)
        self.browse_btn.clicked.connect(self.browse_directory) 

        # Pack everything into the right corner of the menu bar
        dir_layout.addWidget(work_dir_label)
        dir_layout.addWidget(self.path_input)
        dir_layout.addWidget(self.browse_btn)
        main_right_layout.addWidget(self.theme_btn, alignment=Qt.AlignRight)
        main_right_layout.addLayout(dir_layout)
        right_side_container.setLayout(main_right_layout)
        menubar.setCornerWidget(right_side_container, Qt.TopRightCorner)

    def create_toolbar(self):
        toolbar = QToolBar("Main Toolbar")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(64, 64))
        toolbar.setStyleSheet("QToolBar { border: none; background: transparent; }")
        self.addToolBar(toolbar)

        # Add the 3 main file loading buttons
        upload_action = QAction(QIcon("icon.png"), "Load CSV", self)
        upload_action.triggered.connect(self.load_csv_clicked)
        toolbar.addAction(upload_action)

        matlab_action = QAction(QIcon("icon.png"), "Load MATLAB File", self)
        matlab_action.triggered.connect(self.load_matlab_clicked)
        toolbar.addAction(matlab_action)

        lookup_action = QAction(QIcon("icon.png"), "Load Lookup Table", self)
        lookup_action.triggered.connect(self.load_lookup_clicked)
        toolbar.addAction(lookup_action)

    def setup_central_widget(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # A horizontal layout splits the screen into Left (Graphs) and Right (Parameters)
        main_h_layout = QHBoxLayout(central_widget)

        # ==========================================
        # 1. Left Side: Graphing Area
        # ==========================================
        graph_panel = QWidget()
        graph_layout = QGridLayout(graph_panel) # Grid for 2x2 layout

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

        self.apply_graph_theme(dark=True) # Paint graphs dark initially

        # ==========================================
        # 2. Right Side: Parameter Panel
        # ==========================================
        parameter_panel = QFrame()
        parameter_panel.setFixedWidth(300) # Lock width to exactly 300 pixels
        
        param_layout = QVBoxLayout(parameter_panel)
        param_layout.setSpacing(15) 
        
        param_title = QLabel("<b>Parameter Controls</b>")
        param_title.setAlignment(Qt.AlignCenter)
        param_layout.addWidget(param_title)

        # A label that updates to tell the user if the file loaded correctly
        self.status_label = QLabel("<i>Status: No file loaded</i>")
        self.status_label.setWordWrap(True) 
        self.status_label.setAlignment(Qt.AlignCenter)
        param_layout.addWidget(self.status_label)

        # --- Dropdown Menus (QComboBox) ---
        plot_setup_group = QGroupBox("Plotting Setup")
        plot_setup_layout = QFormLayout() # FormLayout creates neat "Text: Box" rows

        self.device_combo = QComboBox()
        self.device_combo.addItems(["NMOS", "PMOS"])
        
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

        self.plot_btn = QPushButton("Force Refresh Plot")
        self.plot_btn.setMinimumHeight(40) 
        self.plot_btn.clicked.connect(self.generate_plot)
        param_layout.addWidget(self.plot_btn)

        param_layout.addStretch() # Pushes all UI elements to the top neatly

        main_h_layout.addWidget(graph_panel)
        main_h_layout.addWidget(parameter_panel)
        self.update_spinners() # Initialize correct spinner states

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
                self.status_label.setText(f"<b>✅ Loaded CSV:</b> {filename}")
                self.status_label.setStyleSheet("color: #81C995;")
                self.generate_plot()
            except Exception as e:
                self.status_label.setText(f"<b>❌ Error loading CSV</b>")
                self.status_label.setStyleSheet("color: #F28B82;")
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
                self.status_label.setText(f"<b>✅ Loaded MAT:</b> {filename}")
                self.status_label.setStyleSheet("color: #81C995;") 
                self.update_spinner_ranges()
                
                # Trigger a plot automatically
                self.generate_plot()
                
            except Exception as e:
                self.status_label.setText(f"<b>❌ Error loading file</b>")
                self.status_label.setStyleSheet("color: #F28B82;") 
                print(f"Failed to load MAT file: {e}")

    def load_lookup_clicked(self):
        current_dir = self.path_input.text()
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Lookup Table", current_dir, "Lookup Tables (*.lut *.txt *.csv);;All Files (*)")
        if file_path:
            filename = os.path.basename(file_path)
            self.status_label.setText(f"<b>✅ Loaded LUT:</b> {filename}")
            self.status_label.setStyleSheet("color: #81C995;")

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
                self.status_label.setText(f"<b>✅ CSV Plot Generated!</b>")
                self.status_label.setStyleSheet("color: #81C995;")
                return

            x_data, y_data = extract_matlab_sweep(
                self.plot_data_source, x_var_name, y_var_name, sweep_var, fixed_values
            )
            self.draw_plot(x_data, y_data, x_var_name, y_var_name)
            self.status_label.setText(f"<b>✅ Clean Plot Generated!</b>")
            self.status_label.setStyleSheet("color: #81C995;")
            
        except Exception as e:
            print(f"Plotting crash: {e}")
            self.status_label.setText("<b>❌ Slicing error! Check terminal.</b>")
            self.status_label.setStyleSheet("color: #F28B82;")

    def get_fixed_values(self):
        return {
            "L": self.length_spin.value(),
            "vgs": self.vgs_spin.value(),
            "vds": self.vds_spin.value(),
            "vsb": self.vsb_spin.value(),
        }

    def draw_plot(self, x_data, y_data, x_var_name, y_var_name):
        ax = self.axes[0]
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
        ax.set_title(f"{y_var_name} vs {x_var_name}", color=text_color, fontweight='bold')
        ax.set_xlabel(x_var_name, color=text_color)
        ax.set_ylabel(y_var_name, color=text_color)
        self.canvases[0].draw()

    # Toggle main UI palette between light and dark
    def toggle_theme(self):
        if self.is_dark_mode:
            qdarktheme.setup_theme("light")
            self.apply_graph_theme(dark=False) 
            self.theme_btn.setText("Switch to Dark Mode")
            self.is_dark_mode = False
        else:
            qdarktheme.setup_theme("dark")
            self.apply_graph_theme(dark=True) 
            self.theme_btn.setText("Switch to Light Mode")
            self.is_dark_mode = True

# Standard Python command to launch the app
def main():
    app = QApplication(sys.argv)
    qdarktheme.setup_theme("dark")
    win = AnalogToolboxWindow()
    win.showMaximized()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()

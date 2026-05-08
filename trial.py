from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, 
                             QVBoxLayout, QLabel, QLineEdit, QPushButton, 
                             QToolBar, QAction, QFileDialog) 
from PyQt5.QtCore import Qt, QSize 
from PyQt5.QtGui import QPalette, QColor, QIcon 
import sys
import warnings
import os

warnings.filterwarnings("ignore", category=DeprecationWarning)

class AnalogToolboxWindow(QMainWindow):
    def __init__(self, app): 
        super(AnalogToolboxWindow, self).__init__()
        self.app = app 
        self.setWindowTitle("Analog Designer's Toolbox")
        self.setGeometry(200, 200, 1080, 1080)
        self.is_dark_mode = True 
        
        self.create_menu_bar()
        self.create_toolbar() 
        self.setCentralWidget(QWidget())

    def create_menu_bar(self):
        menubar = self.menuBar()
        # Safely hide the border while letting the background color show through
        menubar.setStyleSheet("QMenuBar { border: none; background: transparent; }")
        
        menubar.addMenu("File")
        menubar.addMenu("View")
        menubar.addMenu("Tabs")
        menubar.addMenu("Tools")
        menubar.addMenu("Help")

        right_side_container = QWidget()
        main_right_layout = QVBoxLayout()
        main_right_layout.setContentsMargins(0, 5, 10, 5) 
        main_right_layout.setSpacing(5)

        self.theme_btn = QPushButton("Switch to Light Mode")
        self.theme_btn.setFixedSize(160, 25)
        self.theme_btn.clicked.connect(self.toggle_theme) 

        # Cleaned up layout (No duplicates!)
        dir_layout = QHBoxLayout()
        work_dir_label = QLabel("Work Directory:")
        
        self.path_input = QLineEdit()
        current_app_folder = os.path.dirname(os.path.abspath(__file__))
        self.path_input.setText(current_app_folder) 
        self.path_input.setFixedWidth(400)
        
        self.browse_btn = QPushButton("...")
        self.browse_btn.setFixedWidth(30)
        self.browse_btn.clicked.connect(self.browse_directory) 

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
        # Safely hide the border 
        toolbar.setStyleSheet("QToolBar { border: none; background: transparent; }")
        self.addToolBar(toolbar)

        upload_action = QAction(QIcon("icon.png"), "Load CSV", self)
        upload_action.setStatusTip("Import a CSV Data File")
        upload_action.triggered.connect(self.load_csv_clicked)
        toolbar.addAction(upload_action)

    def browse_directory(self):
        current_dir = self.path_input.text() 
        folder_path = QFileDialog.getExistingDirectory(self, "Select Working Directory", current_dir)
        if folder_path:
            self.path_input.setText(folder_path)

    def load_csv_clicked(self):
        current_dir = self.path_input.text()
        file_path, _ = QFileDialog.getOpenFileName(self, "Open CSV File", current_dir, "CSV Files (*.csv);;All Files (*)")
        if file_path:
            print(f"Success! Ready to process CSV from: {file_path}")

    def toggle_theme(self):
        if self.is_dark_mode:
            self.app.setPalette(get_light_palette())
            self.theme_btn.setText("Switch to Dark Mode")
            self.is_dark_mode = False
        else:
            self.app.setPalette(get_dark_palette())
            self.theme_btn.setText("Switch to Light Mode")
            self.is_dark_mode = True

def get_dark_palette():
    dark_palette = QPalette()
    dark_palette.setColor(QPalette.Window, QColor("#131314"))
    dark_palette.setColor(QPalette.WindowText, QColor("#E3E3E3"))
    dark_palette.setColor(QPalette.Base, QColor("#1E1F20"))
    dark_palette.setColor(QPalette.AlternateBase, QColor("#131314"))
    dark_palette.setColor(QPalette.ToolTipBase, QColor("#303134"))
    dark_palette.setColor(QPalette.ToolTipText, QColor("#E3E3E3"))
    dark_palette.setColor(QPalette.Text, QColor("#E3E3E3"))
    dark_palette.setColor(QPalette.Button, QColor("#1E1F20"))
    dark_palette.setColor(QPalette.ButtonText, QColor("#E3E3E3"))
    dark_palette.setColor(QPalette.BrightText, QColor("#F28B82"))
    dark_palette.setColor(QPalette.Link, QColor("#A8C7FA"))
    dark_palette.setColor(QPalette.Highlight, QColor("#8AB4F8"))
    dark_palette.setColor(QPalette.HighlightedText, QColor("#131314"))
    return dark_palette

def get_light_palette():
    light_palette = QPalette()
    light_palette.setColor(QPalette.Window, QColor("#F5F5F5"))
    light_palette.setColor(QPalette.WindowText, QColor("#131314"))
    light_palette.setColor(QPalette.Base, QColor("#FFFFFF"))
    light_palette.setColor(QPalette.AlternateBase, QColor("#F5F5F5"))
    light_palette.setColor(QPalette.ToolTipBase, QColor("#FFFFFF"))
    light_palette.setColor(QPalette.ToolTipText, QColor("#131314"))
    light_palette.setColor(QPalette.Text, QColor("#131314"))
    light_palette.setColor(QPalette.Button, QColor("#E0E0E0"))
    light_palette.setColor(QPalette.ButtonText, QColor("#131314"))
    light_palette.setColor(QPalette.BrightText, Qt.red)
    light_palette.setColor(QPalette.Link, QColor("#0B57D0"))
    light_palette.setColor(QPalette.Highlight, QColor("#D3E3FD"))
    light_palette.setColor(QPalette.HighlightedText, QColor("#131314"))
    return light_palette

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(get_dark_palette())
    win = AnalogToolboxWindow(app)
    win.showMaximized()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
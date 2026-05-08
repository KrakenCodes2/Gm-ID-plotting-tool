from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QApplication, QMainWindow
import sys

# Define our custom window class. 
# It inherits from QMainWindow to get standard window functionality.
class MyWindow(QMainWindow):
    def __init__(self):
        # Call the parent class (QMainWindow) initialization first
        super(MyWindow, self).__init__()
        
        # Set the window's position (x, y) and size (width, height)
        self.setGeometry(200, 200, 1080,1080)
        
        # Set the text that appears in the window's title bar
        self.setWindowTitle("Gm-Id plotter")
        
        # Call our custom method to set up the widgets (buttons, labels)
        self.initUI()

    def initUI(self):
        # Create a text label and attach it to this window (self)
        self.label = QtWidgets.QLabel(self)
        self.label.setText("hehe")
        self.label.move(50, 50) # Position the label at x=50, y=50

        # Create a push button and attach it to this window (self)
        self.b1 = QtWidgets.QPushButton(self)
        self.b1.setText("Click me")
        
        # Connect the button's 'clicked' signal to our custom 'clicked' method below
        self.b1.clicked.connect(self.clicked)

    def clicked(self):
        # This runs when the button is pressed. It updates the label's text.
        self.label.setText("you pressed the button")
        
        # Call our custom update method to ensure the new text fits
        self.update()

    def update(self):
        # Automatically resize the label widget to fit its new, longer text content
        self.label.adjustSize()

def window():
    # Create the main application object (required for any PyQt5 app to run)
    app = QApplication(sys.argv)
    
    # Create a specific instance of our custom window blueprint
    win = MyWindow()
    
    # Tell the application to display our window on the screen
    win.showMaximized()
    
    # Start the application's event loop. This keeps the program running
    # and listening for events (like button clicks) until you close it.
    sys.exit(app.exec_())

# Execute the function to start everything up
window()
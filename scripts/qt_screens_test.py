import sys
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QTimer
app=QApplication([])
w=QWidget(); w.show()
def check(tag):
    print(tag, [(s.name(), s.geometry().getRect(), s is app.primaryScreen()) for s in app.screens()])
check('inited')
QTimer.singleShot(500, lambda: (check('500ms'), app.quit()))
app.exec()
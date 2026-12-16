import sys
from PySide6.QtWidgets import QApplication
app=QApplication([])
for s in app.screens():
    g=s.geometry(); ag=s.availableGeometry()
    print(s.name(), 'geom', g.x(),g.y(),g.width(),g.height(), 'avail', ag.x(),ag.y(),ag.width(),ag.height(), 'dpr', s.devicePixelRatio(), 'logicalDpi', s.logicalDotsPerInch())
"""Comprueba los límites de la ventana con datos temporales, sin modificar tus datos."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
from PyQt6.QtWidgets import QApplication
from tidepool.app import MainWindow
from tidepool.db import Database
from tidepool import theme
app=QApplication([]); app.setStyle("Fusion"); app.setPalette(theme.palette()); app.setStyleSheet(theme.QSS)
db=Database(Path(tmp.name)/"tidepool.db")
project=db.add_project("Proyecto de prueba")
task=db.add_task("Tarea de prueba",project_id=project)
win=MainWindow(db)
pages=list(win.pages)
def navigate(key): win.go(key)
def cleanup():
    win.really_quit=True; win.close(); db.conn.close()

win.show(); app.processEvents()
try:
    for width,height in ((940,480),(900,440),(1440,900),(900,440)):
        win.resize(width,height); app.processEvents()
        for key in pages:
            navigate(key); app.processEvents()
            assert win.width()<=width,(key,win.width(),width)
            assert win.height()<=height,(key,win.height(),height)
        print("OK",width,height,"real",win.width(),win.height(),"mínimo",win.minimumSizeHint().width(),win.minimumSizeHint().height())
    navigate(pages[0]); app.processEvents()
    if os.environ.get("TILING_SCREENSHOT"):
        win.grab().save(os.environ["TILING_SCREENSHOT"])
finally:
    cleanup(); tmp.cleanup()

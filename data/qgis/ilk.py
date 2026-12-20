# QGIS açılırken çalışır: ekranı sadeleştirir, haritayı Sakarya'ya getirir.
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QDockWidget, QToolBar
from qgis.utils import iface


def hazirla():
    ana = iface.mainWindow()
    iface.actionIdentify().trigger()
    for c in ana.findChildren(QToolBar):
        c.setVisible(c.objectName() in ("mMapNavToolBar", "mAttributesToolBar"))
    for d in ana.findChildren(QDockWidget):
        d.setVisible(d.objectName() == "Layers")
    if not iface.actionMapTips().isChecked():
        iface.actionMapTips().trigger()
    katman = [k for k in iface.mapCanvas().layers() if k.name() == "Yolİzi sorunları"]
    if katman:
        iface.setActiveLayer(katman[0])
    iface.messageBar().clearWidgets()
    ana.showMaximized()


QTimer.singleShot(1500, hazirla)

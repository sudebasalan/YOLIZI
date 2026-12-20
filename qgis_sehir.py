"""3D şehrin içindeki Overture / OpenStreetMap verisini QGIS katmanlarına çevirir: data/qgis/sehir.gpkg
python-qgis-ltr.bat qgis_sehir.py"""
import base64
import json
import math
import re
import struct
from pathlib import Path

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorFileWriter, QgsVectorLayer)

KOK = Path(__file__).resolve().parent
app = QgsApplication([], False)
app.initQgis()
s = (KOK / "sehir" / "index.html").read_text(encoding="utf-8")
SK = json.loads(re.search(r'<script id="sakarya-data" type="application/json">(.*?)</script>', s, re.S)[1])
bb, M = SK["bb"], SK["bb"]["mpu"]
HEDEF = str(KOK / "data" / "qgis" / "sehir.gpkg")
Path(HEDEF).unlink(missing_ok=True)


def nokta(x, z):
    return QgsPointXY(bb["lon0"] + x * M / bb["kx"], bb["lat0"] - z * M / bb["ky"])


def cift(p):
    return [nokta(p[k], p[k + 1]) for k in range(0, len(p) - 1, 2)]


def sayilar(b):
    h = base64.b64decode(b)
    return struct.unpack(f"<{len(h) // 2}h", h)


def yaz(ad, tur, alanlar, kayitlar, crs="EPSG:4326"):
    k = QgsVectorLayer(f"{tur}?crs={crs}&{alanlar}", ad, "memory")
    liste = []
    for g, deger in kayitlar:
        f = QgsFeature(k.fields())
        f.setGeometry(g)
        f.setAttributes(deger)
        liste.append(f)
    k.dataProvider().addFeatures(liste)
    o = QgsVectorFileWriter.SaveVectorOptions()
    o.layerName = ad
    o.driverName = "GPKG"
    o.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer if Path(HEDEF).exists() else QgsVectorFileWriter.CreateOrOverwriteFile
    h = QgsVectorFileWriter.writeAsVectorFormatV3(k, HEDEF, QgsProject.instance().transformContext(), o)
    assert h[0] == 0, h
    print(ad, len(liste))


yaz("zemin", "Polygon", "field=id:integer", [(QgsGeometry.fromPolygonXY([[QgsPointXY(x, y) for x, y in ((bb["w"], bb["s"]), (bb["e"], bb["s"]), (bb["e"], bb["n"]), (bb["w"], bb["n"]), (bb["w"], bb["s"]))]]), [1])])
yaz("yesil", "Polygon", "field=tur:string&field=ad:string", [(QgsGeometry.fromPolygonXY([cift(a["p"])]), [a["c"], a["n"]]) for a in SK["lu"]])
yaz("su", "Polygon", "field=ad:string", [(QgsGeometry.fromPolygonXY([cift(a["p"])]), [a["n"]]) for a in SK["wa"]])
yaz("dere", "LineString", "field=tur:string&field=ad:string", [(QgsGeometry.fromPolylineXY(cift(a["p"])), [a["c"], a["n"]]) for a in SK["wl"]])

# ana yollar: aynı ad ve sınıftaki kısa parçalar birleşir ki cadde adı düzgün yazılsın
g, e, grup = SK["gn"], SK["ge"], {}
for k in range(0, len(e), 4):
    grup.setdefault((e[k + 2], SK["names"][e[k + 3]]), []).append([nokta(g[2 * n] / 10, g[2 * n + 1] / 10) for n in e[k:k + 2]])
yol = []
for (sinif, ad), p in grup.items():
    birlesik = QgsGeometry.fromMultiPolylineXY(p).mergeLines()
    yol += [(x, [sinif, ad]) for x in birlesik.asGeometryCollection()]
B, cizgi, sira = sayilar(SK["minor"]), [], 0
k = 0
while k < len(B):
    if B[k] == -32768:
        if len(cizgi) > 1:
            yol.append((QgsGeometry.fromPolylineXY(cizgi), [9, SK["names"][SK["mn"][sira]]]))
        cizgi, sira, k = [], sira + 1, k + 1
        continue
    cizgi.append(nokta(B[k] / 10, B[k + 1] / 10))
    k += 2
yaz("yollar", "LineString", "field=sinif:integer&field=ad:string", yol)

B, bina = sayilar(SK["bld"]), []
for k in range(0, len(B) - 5, 6):
    x, z, w, d, a, c = B[k] / 10, B[k + 1] / 10, B[k + 2] / 10, B[k + 3] / 10, B[k + 4] / 1800 * math.pi, B[k + 5]
    kose = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2), (-w / 2, -d / 2)]
    bina.append((QgsGeometry.fromPolygonXY([[nokta(x + p * math.cos(a) - q * math.sin(a), z + p * math.sin(a) + q * math.cos(a)) for p, q in kose]]), [(c & 0xffff) >> 4, c & 15, (B[k] * 7 + B[k + 1] * 13) % 6]))
metre = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), QgsCoordinateReferenceSystem("EPSG:3857"), QgsProject.instance())
for geo, _ in bina:      # yükselti hesabı metreyle yapılsın
    geo.transform(metre)
yaz("binalar", "Polygon", "field=kat:integer&field=tur:integer&field=renk:integer", bina, "EPSG:3857")

yer = json.loads((KOK / "data" / "places.json").read_text(encoding="utf-8"))
yaz("hassas", "Point", "field=ad:string&field=tur:string", [(QgsGeometry.fromPointXY(QgsPointXY(p["lon"], p["lat"])), [p["ad"], p["tur"]]) for p in yer])
app.exitQgis()

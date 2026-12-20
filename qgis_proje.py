"""data/qgis/yolizi.qgs dosyasını üretir. QGIS'in kendi Python'uyla çalıştırılır:
python-qgis-ltr.bat qgis_proje.py <katman klasörü> <çıktı.qgs>   (klasörde uygulamanın yazdığı geojson dosyaları olmalı)"""
import os
import sys

from qgis.core import (QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, 
                       QgsHeatmapRenderer, QgsMarkerSymbol, QgsLineSymbol, QgsPalLayerSettings, QgsProject, QgsProperty, QgsRasterLayer,
                       QgsReferencedRectangle, QgsRendererCategory, QgsSingleSymbolRenderer, QgsSymbolLayer, QgsTextBufferSettings, QgsTextFormat,
                       QgsVectorLayer, QgsVectorLayerSimpleLabeling, Qgis, QgsFontMarkerSymbolLayer, QgsGeometryGeneratorSymbolLayer, QgsFeatureRequest, QgsFillSymbol, QgsGradientColorRamp, QgsGradientStop, QgsTextBackgroundSettings, QgsMapThemeCollection)
from qgis.PyQt.QtCore import QSizeF
from qgis.PyQt.QtGui import QColor, QFont

KLASOR, CIKTI = sys.argv[1:3]
app = QgsApplication([], False)
app.initQgis()
proje = QgsProject.instance()
proje.setTitle("Yolİzi Sakarya")
proje.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
proje.setFileName(CIKTI)
kok = proje.layerTreeRoot()


def ekle(katman, acik=True):
    assert katman.isValid(), katman.name()
    proje.addMapLayer(katman, False)
    kok.insertLayer(0, katman).setItemVisibilityChecked(acik)
    return katman


def vektor(dosya, ad):
    return QgsVectorLayer(os.path.join(KLASOR, dosya), ad, "ogr")


def etiket(katman, alan, boy, renk, olcek=None, kalin=False, ortada=False):
    a = QgsPalLayerSettings()
    a.fieldName = alan
    a.isExpression = True
    b = QgsTextFormat()
    f = QFont("Segoe UI")
    f.setBold(kalin)
    b.setFont(f)
    b.setSize(boy)
    b.setColor(QColor(renk))
    t = QgsTextBufferSettings()
    t.setEnabled(not ortada)
    t.setSize(0.8)
    t.setColor(QColor("#ffffff"))
    b.setBuffer(t)
    a.setFormat(b)
    if ortada:
        a.placement = Qgis.LabelPlacement.OverPoint
        a.quadOffset = Qgis.LabelQuadrantPosition.Over
        a.displayAll = True
    if olcek:
        a.scaleVisibility, a.minimumScale, a.maximumScale = True, olcek, 1
    katman.setLabeling(QgsVectorLayerSimpleLabeling(a))
    katman.setLabelsEnabled(True)


def yenile(katman):
    katman.setAutoRefreshMode(Qgis.AutoRefreshMode.ReloadData)
    katman.setAutoRefreshInterval(3000)


harita = ekle(QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&zmax=19&zmin=0", "OpenStreetMap (internet ister)", "wms"))
harita.setAttribution("© OpenStreetMap katkıcıları")
harita.hueSaturationFilter().setSaturation(-25)
harita.brightnessFilter().setBrightness(14)


# Şehrin kendisi: internet gerekmez (qgis_sehir.py üretir)
def sehir(tablo, ad):
    k = QgsVectorLayer(os.path.join(KLASOR, "sehir.gpkg") + "|layername=" + tablo, ad, "ogr")
    k.setAttribution("© OpenStreetMap katkıcıları, Overture Maps")
    return ekle(k)


def dolgu(renk, kenar="#00000000", en="0.2"):
    return QgsFillSymbol.createSimple({"color": renk, "outline_color": kenar, "outline_width": en, "joinstyle": "round"})


def cizgi(renk, en):
    return QgsLineSymbol.createSimple({"line_color": renk, "line_width": en, "capstyle": "round", "joinstyle": "round"})


def olcekli(katman, en_uzak):
    katman.setScaleBasedVisibility(True)
    katman.setMinimumScale(en_uzak)
    katman.setMaximumScale(1)


zemin = sehir("zemin", "Zemin")
zemin.setRenderer(QgsSingleSymbolRenderer(dolgu("#f6efe1")))
yesil = sehir("yesil", "Yeşil alanlar")
yesil.setRenderer(QgsCategorizedSymbolRenderer("case when tur in ('forest','wood') then 'orman' when tur in ('park','garden','recreation_ground','pitch','playground') then 'park' else 'cim' end",
    [QgsRendererCategory("orman", dolgu("#9ccb86"), "Orman"), QgsRendererCategory("park", dolgu("#b9e08f"), "Park ve spor"), QgsRendererCategory("cim", dolgu("#d3eab0"), "Çim ve diğer")]))
su = sehir("su", "Göl ve nehir")
su.setRenderer(QgsSingleSymbolRenderer(dolgu("#6cc4ee", "#3aa3d6", "0.3")))
dere = sehir("dere", "Dereler")
dere.setRenderer(QgsSingleSymbolRenderer(cizgi("#6cc4ee", "0.8")))

yol = sehir("yollar", "Yollar")
kat = []
for d, ad, ic, dis, en in (("ana", "Ana yol", "#ffc861", "#d78b1d", 3.2), ("cadde", "Cadde", "#fff0b8", "#d9b765", 2.2), ("sokak", "Sokak", "#ffffff", "#d8cdb8", 1.2)):
    m = cizgi(dis, str(en + .7))
    m.appendSymbolLayer(cizgi(ic, str(en)).takeSymbolLayer(0))
    for i, fark in ((0, .7), (1, 0)):     # uzaklaştıkça yollar da incelir
        m.symbolLayer(i).setDataDefinedProperty(QgsSymbolLayer.PropertyStrokeWidth, QgsProperty.fromExpression(f"{en} * scale_linear(@map_scale, 5000, 60000, 1, 0.22) + {fark} * scale_linear(@map_scale, 5000, 60000, 1, 0.3)"))
        m.symbolLayer(i).setRenderingPass(i + {"sokak": 0, "cadde": 2, "ana": 4}[d])
    kat.append(QgsRendererCategory(d, m, ad))
yolr = QgsCategorizedSymbolRenderer("case when sinif<=1 then 'ana' when sinif<=4 then 'cadde' else 'sokak' end", kat)
yolr.setUsingSymbolLevels(True)
yol.setRenderer(yolr)
etiket(yol, '"ad"', 7.5, "#6b4a12", 14000)
a = yol.labeling().settings()
a.placement = Qgis.LabelPlacement.Curved
yol.setLabeling(QgsVectorLayerSimpleLabeling(a))

duz = sehir("binalar", "Binalar")
renkler = ("#f4a582", "#f6c67a", "#e9d68b", "#a9cfc4", "#9cbfe0", "#c9b0dc")
duz.setRenderer(QgsCategorizedSymbolRenderer("renk", [QgsRendererCategory(i, dolgu(r, "#a58f78", "0.12"), "") for i, r in enumerate(renkler)]))
duz.setScaleBasedVisibility(True)
duz.setMinimumScale(45000)
duz.setMaximumScale(7000)
kabarik = sehir("binalar", "Binalar (yükseltili)")
RENK = "array_get(array(" + ",".join(f"'{r}'" for r in renkler) + '), "renk")'
BOY = '(max("kat",1)*3.4)'
kat3 = []
for ifade, renk, kenar in ((f"translate($geometry, {BOY}*0.45, -{BOY}*0.2)", "'#5a46322e'", None),
                           (f"order_parts(extrude(segments_to_lines($geometry), 0, {BOY}), 'y(centroid($geometry))', false)", f"darker({RENK}, 128)", f"darker({RENK}, 160)"),
                           (f"translate($geometry, 0, {BOY})", RENK, f"darker({RENK}, 140)")):
    g = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": ifade, "SymbolType": "Fill"})
    ic = dolgu("#cccccc", "#00000000", "0.12")
    ic.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertyFillColor, QgsProperty.fromExpression(renk))
    if kenar:
        ic.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertyStrokeColor, QgsProperty.fromExpression(kenar))
    g.setSubSymbol(ic)
    kat3.append(g)
m = QgsFillSymbol(kat3)
r3 = QgsSingleSymbolRenderer(m)
r3.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause("y_min($geometry)", False)]))
r3.setOrderByEnabled(True)
kabarik.setRenderer(r3)
olcekli(kabarik, 7000)

HATLAR = (("M1", "#e0218a"), ("4", "#0aa06e"), ("3", "#f07f13"), ("29", "#2a6ff0"), ("6", "#8b3fe0"), ("15", "#00a7c7"), ("17", "#d43a2f"), ("1", "#7a9a01"))
hat = ekle(vektor("hatlar.geojson", "Otobüs hatları (SAKUS)"))
kat = []
for i, (no, renk) in enumerate(HATLAR):
    # ortak caddede hatlar yan yana dursun; kalınlık günlük sefer sayısından
    m = cizgi("#ffffff", "2")
    m.appendSymbolLayer(cizgi(renk, "1.2").takeSymbolLayer(0))
    for k, fark in ((0, .7), (1, 0)):
        m.symbolLayer(k).setDataDefinedProperty(QgsSymbolLayer.PropertyStrokeWidth, QgsProperty.fromExpression(f"scale_linear(\"sefer\",8,102,0.8,2.0)+{fark}"))
        m.symbolLayer(k).setOffset((i - 3.5) * .75)
    m.setOpacity(.92)
    kat.append(QgsRendererCategory(no, m, no))
hat.setRenderer(QgsCategorizedSymbolRenderer("hat", kat))
hat.setSubsetString("\"yon\"='gidiş'")
etiket(hat, '"hat"', 8.5, "#ffffff", 90000, True)
a = hat.labeling().settings()
f = a.format()
f.buffer().setEnabled(False)
t = f.buffer()
t.setEnabled(False)
f.setBuffer(t)
z = QgsTextBackgroundSettings()
z.setEnabled(True)
z.setType(QgsTextBackgroundSettings.ShapeRectangle)
z.setSizeType(QgsTextBackgroundSettings.SizeBuffer)
z.setSize(QSizeF(1.1, .5))
z.setRadii(QSizeF(1, 1))
z.setStrokeColor(QColor("#ffffff"))
z.setStrokeWidth(.4)
f.setBackground(z)
a.setFormat(f)
a.placement = Qgis.LabelPlacement.Horizontal
p = a.dataDefinedProperties()
p.setProperty(QgsPalLayerSettings.ShapeFillColor, QgsProperty.fromExpression("case " + " ".join(f"when \"hat\"='{n}' then '{r}'" for n, r in HATLAR) + " end"))
a.setDataDefinedProperties(p)
hat.setLabeling(QgsVectorLayerSimpleLabeling(a))
hat.setMapTipTemplate("<b>[% \"hat\" %]</b> [% \"ad\" %]<br>Hafta içi [% \"sefer\" %] sefer")

yer = sehir("hassas", "Okul ve hastaneler")
kat = []
for tur, ad, renk, harf in (("okul", "Okul", "#1b77c9", "O"), ("hastane", "Hastane", "#d11f4b", "H")):
    m = QgsMarkerSymbol.createSimple({"name": "square", "size": "4", "color": renk, "outline_color": "#ffffff", "outline_width": "0.5"})
    m.appendSymbolLayer(QgsFontMarkerSymbolLayer("Segoe UI", harf, 2.8, QColor("#ffffff")))
    kat.append(QgsRendererCategory(tur, m, ad))
yer.setRenderer(QgsCategorizedSymbolRenderer("tur", kat))
olcekli(yer, 40000)
etiket(yer, '"ad"', 7.5, "#35424a", 9000)
yer.setMapTipTemplate('[% "ad" %]')

durak = ekle(vektor("duraklar.geojson", "Duraklar"))
durak.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "circle", "size": "1.6", "color": "#ffffff", "outline_color": "#24343c", "outline_width": "0.35"})))
durak.setScaleBasedVisibility(True)
durak.setMinimumScale(15000)
durak.setMaximumScale(1)
etiket(durak, '"ad"', 7.5, "#24343c", 9000)
durak.setMapTipTemplate('[% "ad" %]')

acik = "\"durum\" in ('aday','dogrulandi','onarim_bildirildi')"
yogun = ekle(vektor("sorunlar.geojson", "Yoğunluk haritası"), False)
yogun.setSubsetString(acik)
r = QgsHeatmapRenderer()
r.setRadius(20)
r.setWeightExpression('"puan"')
rampa = QgsGradientColorRamp(QColor(47, 111, 240, 0), QColor("#c4102f"), False, [QgsGradientStop(.15, QColor(64, 160, 240, 130)), QgsGradientStop(.35, QColor(40, 200, 140, 180)), QgsGradientStop(.6, QColor(255, 214, 60, 215)), QgsGradientStop(.82, QColor(255, 130, 30, 235))])
r.setColorRamp(rampa)
yogun.setRenderer(r)
yogun.setOpacity(.8)
yenile(yogun)

sorun = ekle(vektor("sorunlar.geojson", "Yolİzi sorunları"))
TUR = (("cukur", "Çukur", "#c8321b", "diamond"), ("cop", "Taşmış çöp", "#b07a00", "square"), ("cizgi", "Silinmiş çizgi", "#1f5fd8", "pentagon"), ("lamba", "Bozuk lamba", "#8a2fc4", "circle"))
KAPALI = "\"durum\" in ('cozuldu','yanlis_alarm')"
kategori = []
for tur, ad, renk, sekil in TUR:
    m = QgsMarkerSymbol.createSimple({"name": sekil, "color": renk, "outline_color": "#ffffff", "outline_width": "0.6", "size": "5"})
    m.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertySize, QgsProperty.fromExpression('scale_linear("puan",0,90,4.5,9)'))
    m.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertyFillColor, QgsProperty.fromExpression(f"case when {KAPALI} then '#b9c1c4' else '{renk}' end"))
    # açık kayıtta puanla büyüyen yumuşak halka
    hale = QgsMarkerSymbol.createSimple({"name": "circle", "color": renk, "outline_color": renk, "outline_width": "0.3"})
    hale.symbolLayer(0).setColor(QColor(int(renk[1:3], 16), int(renk[3:5], 16), int(renk[5:], 16), 60))
    hale.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertySize, QgsProperty.fromExpression(f'case when {KAPALI} then 0 else scale_linear("puan",0,90,7,19) end'))
    m.insertSymbolLayer(0, hale.takeSymbolLayer(0))
    kategori.append(QgsRendererCategory(tur, m, ad))
sorun.setRenderer(QgsCategorizedSymbolRenderer("tur", kategori))
etiket(sorun, f'case when not ({KAPALI}) then "puan" end', 8, "#ffffff", 60000, True, True)
sorun.setDisplayExpression('"tur_ad" || \' · \' || "puan"')
sorun.setMapTipTemplate("""<div style="width:270px;font:13px 'Segoe UI';padding:4px">
<b style="font-size:16px">[% "tur_ad" %]</b><br>Öncelik <b>[% "puan" %]</b> / 100, [% "durum_ad" %]
[% case when "foto" is not null then '<img src="' || "foto" || '" width="262" style="margin:6px 0 2px">' else '' end %]
<div style="color:#667">[% coalesce("foto_not",'') %]</div>
<p style="margin:6px 0">[% "yer" %]<br>Sorumlu birim: [% "birim" %]<br>Geçen hatlar: [% "hatlar" %]<br>Şiddet [% "siddet" %], güven %[% "guven" %], [% "gecis" %] geçişte görüldü</p>
<div>[% "gerekce" %]</div></div>""")
for alan, ad in (("tur_ad", "Sorun"), ("birim", "Sorumlu birim"), ("durum_ad", "Durum"), ("puan", "Öncelik puanı"), ("siddet", "Şiddet"), ("guven", "Güven (%)"), ("gun", "Kaç gündür"),
                 ("gecis", "Görüldüğü geçiş"), ("egilim", "Eğilim"), ("yer", "Yeri"), ("hatlar", "Geçen hatlar"), ("gerekce", "Gerekçe"), ("foto_not", "Fotoğraf notu")):
    sorun.setFieldAlias(sorun.fields().indexOf(alan), ad)
yenile(sorun)
# üstteki göz simgesinden seçilen hazır görünümler
for ad, gizli in (("Öncelik haritası", {yogun}), ("Yoğunluk haritası", {sorun, durak, yer}), ("Yalnız hatlar ve duraklar", {yogun, sorun})):
    kayit = QgsMapThemeCollection.MapThemeRecord()
    for k in proje.mapLayers().values():
        if k not in gizli:
            kayit.addLayerRecord(QgsMapThemeCollection.MapThemeLayerRecord(k))
    proje.mapThemeCollection().insert(ad, kayit)
for d in kok.findLayers():
    d.setExpanded(d.layer() in (sorun, hat))
proje.setBackgroundColor(QColor("#f6efe1"))
kutu = hat.extent()
t = QgsCoordinateTransform(hat.crs(), proje.crs(), proje)
kutu = t.transformBoundingBox(kutu)
kutu.scale(1.08)
proje.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(kutu, proje.crs()))
proje.writeEntryBool("Paths", "/Absolute", False)
assert proje.write(CIKTI)
print("yazildi", CIKTI, [k.name() for k in proje.mapLayers().values()])
app.exitQgis()

"""Kayıtları QGIS'te açar: katmanlar (GeoJSON) ve hazır proje bir klasöre yazılır, QGIS o klasörü okur.

Bağlantı tek yönlüdür; QGIS'te yapılan değişiklik Yolİzi'ye dönmez. Klasör, düğmeye bir kez basıldıktan
sonra kayıtlar değiştikçe yenilenir. Telefonla bulunan sorunların görüntüsü yüz ve plakaları bulanık hâlde
yazılır, Yolİzi kapanınca silinir."""
import json
import os
import shutil
import string
import subprocess
import threading
from pathlib import Path

import cv2
import numpy as np

from . import config as C
from . import fotolar, simulator, tracking
from .db import connect

FOLDER = Path(os.getenv("YOLIZI_QGIS_KLASOR", str(Path(C.DB_PATH).parent / "qgis")))
TEMPLATE = C.ROOT / "data" / "qgis"          # yolizi.qgs, ilk.py, profil (qgis_proje.py üretir)
STATUS = {"aday": "İkinci geçiş bekleniyor", "dogrulandi": "Doğrulandı", "onarim_bildirildi": "Onarım bildirildi",
          "cozuldu": "Onarıldı", "yanlis_alarm": "Yanlış alarm"}
COLORS = {"cukur": (27, 50, 200), "cop": (10, 96, 128), "cizgi": (184, 95, 31), "lamba": (158, 56, 116)}   # BGR, style.css ile aynı
EVERY = 2.0
OWN = "kare-"          # telefonla çekilen görüntülerin dosya adı böyle başlar


class NotInstalled(RuntimeError):
    pass


def find():
    """Kurulu QGIS'in başlatıcısı; yoksa None."""
    if os.getenv("YOLIZI_QGIS"):
        return Path(os.environ["YOLIZI_QGIS"])
    roots = [Path(os.getenv("ProgramFiles", r"C:\Program Files"))]
    folders = [p for r in roots if r.is_dir() for p in sorted(r.glob("QGIS*"), reverse=True)]
    for letter in string.ascii_uppercase[2:]:
        drive = Path(f"{letter}:/")
        folders += [drive / "OSGeo4W", drive / "yolizi-egitim" / "qgis" / "program"]
    for folder in folders:
        for name in ("qgis-ltr.bat", "qgis.bat"):
            if (folder / "bin" / name).is_file():
                return folder / "bin" / name
    return None


def feature(geometry, kind, **properties):
    return {"type": "Feature", "geometry": {"type": kind, "coordinates": geometry}, "properties": properties}


def photo(issue, folder):
    """Fotoğrafın, bulunan yer çizilmiş kopyası. Telefon görüntüsü bulanıktır ve kapanışta silinir (clean)."""
    f = issue["foto"]
    if not f:
        return None
    name = Path(f["url"]).name
    target = folder / "foto" / (name if f["temsili"] else f"{OWN}{name}.jpg")
    if not target.exists():
        data = np.fromfile(C.ROOT / "static" / "sorun" / name, np.uint8) if f["temsili"] else fotolar.jpeg(name)
        if data is None:
            return None
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        sx, sy = img.shape[1] / f["boyut"][0], img.shape[0] / f["boyut"][1]
        for b in f["kutular"]:
            x0, y0, x1, y1 = b["kutu"]
            cv2.rectangle(img, (round(x0 * sx), round(y0 * sy)), (round(x1 * sx), round(y1 * sy)), COLORS[b["tur"]], max(3, img.shape[1] // 200))
        target.parent.mkdir(parents=True, exist_ok=True)
        cv2.imencode(".jpg", img)[1].tofile(target)
    return target.as_uri()


def clean(folder):
    """Telefon görüntülerini klasörden siler."""
    for p in (Path(folder) / "foto").glob(f"{OWN}*.jpg"):
        p.unlink(missing_ok=True)


def issues(items, folder):
    out = []
    for i in items:
        stop = i["yer"]
        picture = photo(i, folder)
        out.append(feature([i["lon"], i["lat"]], "Point", id=i["id"], tur=i["tur"], tur_ad=i["tur_ad"], birim=i["birim"], durum=i["durum"],
                           durum_ad=STATUS[i["durum"]], puan=round(i["puan"]), siddet=i["siddet"], guven=i["guven"], gun=i["gun"], gecis=i["gecis"],
                           egilim=i["egilim_ad"], yer=f"{stop['durak']} durağına {stop['mesafe']} m" if stop else "", hatlar=", ".join(i["hatlar"]),
                           gerekce=" · ".join(i["gerekce"]), foto=picture,
                           foto_not=f"Örnek fotoğraf, bu noktada çekilmedi. {i['foto']['kaynak']}" if picture and i["foto"]["temsili"] else
                           "Tespit anındaki görüntü. Bulunan yüz ve plakalar bulanıklaştırıldı." if picture else ""))
    return out


def routes():
    out = []
    for h in simulator.LINES:
        for way in ("guzergah", "donus"):
            if h.get(way):
                out.append(feature([[p[1], p[0]] for p in h[way]], "LineString", hat=h["id"], ad=h["ad"], yon="dönüş" if way == "donus" else "gidiş", sefer=h["sefer"], kaynak=simulator.SOURCE))
    return out


def stops():
    return [feature([s[2], s[1]], "Point", ad=s[0]) for s in simulator.STOPS]


def write(path, features):
    """Aynı dosyanın içine yazar: QGIS dosyayı açık tuttuğu için Windows yeni dosyayla değiştirmeye izin vermiyor."""
    data = json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False).encode("utf-8")
    if path.exists():
        if path.read_bytes() == data:
            return False
        with open(path, "r+b", buffering=0) as f:
            f.write(data)
            f.truncate()
    else:
        path.write_bytes(data)
    return True


def export(folder=None):
    folder = Path(folder or FOLDER)
    folder.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        items = tracking.list_issues(con)
    changed = write(folder / "sorunlar.geojson", issues(items, folder))
    return changed


class Bridge:
    """Düğmeye basıldıktan sonra katmanları güncel tutar."""

    def __init__(self):
        self._stop, self._thread = threading.Event(), None

    def open(self):
        if self._thread is None:
            clean(FOLDER)        # önceki açılış yarıda kesildiyse kalanlar
        export()
        write(FOLDER / "hatlar.geojson", routes())
        write(FOLDER / "duraklar.geojson", stops())
        for name in ("yolizi.qgs", "ilk.py"):
            shutil.copyfile(TEMPLATE / name, FOLDER / name)
        city = FOLDER / "sehir.gpkg"          # binalar, yollar, yeşil alanlar; QGIS açıkken kilitli olabilir
        if not city.exists() or city.stat().st_size != (TEMPLATE / "sehir.gpkg").stat().st_size:
            shutil.copyfile(TEMPLATE / "sehir.gpkg", city)
        ini = FOLDER / "profil" / "profiles" / "yolizi" / "QGIS" / "QGIS3.ini"
        if not ini.exists():     # kullanıcının kendi QGIS ayarlarına dokunmamak için ayrı profil
            ini.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(TEMPLATE / "QGIS3.ini", ini)
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._follow, daemon=True)
            self._thread.start()
        program = find()
        if program is None:
            raise NotInstalled(f"QGIS bu bilgisayarda bulunamadı. Harita dosyaları hazır: {FOLDER}")
        # PyInstaller'ın ve Python'un ortam değişkenleri QGIS'in kendi Python'unu bozar
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "_PYI", "_MEI"))}
        subprocess.Popen(["cmd", "/c", str(program), "--profiles-path", str(FOLDER / "profil"), "--profile", "yolizi", "--nologo", "--noversioncheck",
                          "--code", str(FOLDER / "ilk.py"), "--project", str(FOLDER / "yolizi.qgs")],
                         cwd=program.parent, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def _follow(self):
        while not self._stop.wait(EVERY):
            try:
                export()
            except Exception:    # veritabanı o an meşgulse sonraki turda yeniden denenir
                continue

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
            clean(FOLDER)


bridge = Bridge()

"""Sorun kayıtlarının fotoğrafları.

ornek:<ad>  simülasyon için temsilî fotoğraf (static/sorun, sorunlar.json); o noktada çekilmedi
kare:<no>   telefonla veya "Fotoğraf analiz et" ile bulunan sorunun kendi görüntüsü

Kendi görüntüler yüz ve plaka bulanıklaştırılmış hâlde bellekte durur; uygulama kapanınca silinir.
QGIS açıksa aynı bulanık görüntü onun klasörüne de yazılır ve kapanışta oradan da silinir (qgis.py)."""
import json
import secrets
import threading
from collections import OrderedDict

import cv2

from . import config as C

SAMPLES = json.loads((C.ROOT / "static" / "sorun" / "sorunlar.json").read_text(encoding="utf-8"))
LIMIT = 80
_frames, _lock = OrderedDict(), threading.Lock()


def keep(img, boxes):
    """Bulanıklaştırılmış kareyi saklar, kayda yazılacak adı döndürür. boxes: [{tur, kutu, guven}]"""
    h, w = img.shape[:2]
    scale = min(1, 1280 / max(h, w))
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else img
    name = secrets.token_hex(8)
    with _lock:
        _frames[name] = (cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(), [w, h],
                         [{"tur": b["tur"], "kutu": b["kutu"], "guven": round(float(b["guven"]), 3)} for b in boxes])
        while len(_frames) > LIMIT:
            _frames.popitem(last=False)
    return f"kare:{name}"


def jpeg(name):
    with _lock:
        return _frames[name][0] if name in _frames else None


def describe(ref, kind):
    """Arayüzün göstereceği bilgi; görüntü artık yoksa None."""
    source, _, name = (ref or "").partition(":")
    if source == "ornek" and name in SAMPLES:
        s = SAMPLES[name]
        return {"url": f"/static/sorun/{name}.jpg", "boyut": s["boyut"], "kutular": s["kutular"], "temsili": True, "kaynak": s["kaynak"], "adres": s["adres"]}
    with _lock:
        found = _frames.get(name) if source == "kare" else None
    if not found:
        return None
    return {"url": f"/api/foto/{name}", "boyut": found[1], "kutular": [b for b in found[2] if b["tur"] == kind], "temsili": False}

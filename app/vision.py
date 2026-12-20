"""Fotoğraf analizi: önce yüz/plaka bulanıklaştırma, sonra ONNX (YOLOv8) tespiti.
Model dosyası yoksa sonuç UYDURULMAZ; durum açıkça 'model yok' döner."""
import base64
import io
import threading

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from . import config as C
from . import fotolar, genel

Image.MAX_IMAGE_PIXELS = 40_000_000
# siniflar: modelin çıktısında bu soruna karşılık gelen sınıf numaraları.
# pothole.onnx: model sayfası 3=çukur, 4=diğer diyor ama denememizde tersi çıktı
# (3 rögar kapağında, 4 çukurda yanıyor). Ayrıntı README'de.
# yolizi.onnx: kendi eğittiğimiz model (YOLOv8s); 0=çukur, 1=taşmış çöp, 2=silinmiş çizgi. Ayrıntı README'de.
MODELS = {"cukur": {"dosya": "pothole.onnx", "siniflar": [4]}, "yol": {"dosya": "yolizi.onnx", "siniflar": [0]}}
ROAD_CLASSES = {"cukur": 0, "cop": 1, "cizgi": 2}
SIZE = 640
MIN_CONF, IOU = 0.35, 0.45
# Model çukuru yol üstünde küçük görmeye alışık; yakın çekimde kareyi dolduran çukuru kaçırıyor.
# Bu yüzden kare bir kez de üç küçük boyda (kenar, x, y) tek tuvale dizilip verilir.
SMALL = ((400, 0, 0), (240, 400, 0), (160, 400, 240))
SMALL_CONF = 0.25
# Yeni model: tek başına yeterli sayılan güven (tam kare, küçük boy). Altında kalan çukur ancak eski model de aynı yeri gösterirse geçer.
ROAD_MIN = {"cukur": (0.40, 0.50), "cop": (0.35, 0.35), "cizgi": (0.35, None)}
AGREE_OLD, AGREE_NEW = 0.20, 0.25
_nets, _lock, _last = {}, threading.Lock(), {}
_FACE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
_PLATE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_russian_plate_number.xml")


class BadImage(ValueError):
    pass


def has(name):
    return (C.MODEL_DIR / MODELS[name]["dosya"]).is_file()


def available():
    road = has("yol")
    return {"cukur": has("cukur") or road, "cop": road or genel.available(), "cizgi": road or genel.available(), "lamba": genel.available()}


def read_image(data):
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        img.thumbnail((1600, 1600))
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise BadImage("Dosya okunamadı. Geçerli bir JPG, PNG veya WEBP fotoğraf yükleyin.") from e
    if min(img.size) < 64:
        raise BadImage("Fotoğraf çok küçük; en az 64x64 piksel olmalı.")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def anonymize(img):
    """Bulunan yüz ve plakaları yerinde bulanıklaştırır. Klasik yöntemdir, hepsini yakalamayabilir."""
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    out, count = img.copy(), 0
    for cascade, size in ((_FACE, (24, 24)), (_PLATE, (40, 12))):
        for x, y, w, h in cascade.detectMultiScale(gray, 1.1, 5, minSize=size):
            px, py = int(w * .15), int(h * .15)
            y0, y1, x0, x1 = max(0, y - py), y + h + py, max(0, x - px), x + w + px
            k = max(w, h) // 2 * 2 + 1
            out[y0:y1, x0:x1] = cv2.GaussianBlur(out[y0:y1, x0:x1], (k, k), 0)
            count += 1
    return out, count


def _run(kind, blob):
    """OpenCV ağı aynı anda tek istek işleyebilir; kilit bunun için. Dosya, uzun veya
    Türkçe karakterli klasör yollarında sorun çıkmasın diye bellekten yüklenir."""
    with _lock:
        if kind not in _nets:
            _nets[kind] = cv2.dnn.readNetFromONNX(np.fromfile(C.MODEL_DIR / MODELS[kind]["dosya"], np.uint8))
        _nets[kind].setInput(blob)
        return _nets[kind].forward()


def decode(output, classes, scale, pad, shape, limit=MIN_CONF):
    """YOLOv8 çıktısını [1, 4+sınıf, N] -> kutulara çevirir."""
    rows = output[0].T
    conf = rows[:, [4 + c for c in classes]].max(axis=1)
    keep = conf >= limit
    rows, conf = rows[keep], conf[keep]
    if not len(rows):
        return []
    boxes = np.stack([(rows[:, 0] - rows[:, 2] / 2 - pad[0]) / scale, (rows[:, 1] - rows[:, 3] / 2 - pad[1]) / scale,
                      rows[:, 2] / scale, rows[:, 3] / scale], axis=1)
    h, w = shape
    found = []
    for i in np.array(cv2.dnn.NMSBoxes(boxes.tolist(), conf.tolist(), limit, IOU)).flatten():
        x, y, bw, bh = boxes[i]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + bw), min(h, y + bh)
        if x1 > x0 and y1 > y0:
            found.append({"kutu": [round(float(v)) for v in (x0, y0, x1, y1)], "guven": round(float(conf[i]), 3)})
    return found


def _blob(canvas):
    return canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255


def _full(img, kind, limit=None, classes=None):
    """Kare tam boyda: uzaktaki küçük sorunlar. classes verilirse {ad: kutular} döner."""
    h, w = img.shape[:2]
    scale = min(SIZE / w, SIZE / h)
    nw, nh = round(w * scale), round(h * scale)
    pad = ((SIZE - nw) // 2, (SIZE - nh) // 2)
    canvas = np.full((SIZE, SIZE, 3), 114, np.uint8)
    canvas[pad[1]:pad[1] + nh, pad[0]:pad[0] + nw] = cv2.resize(img, (nw, nh))
    out, limit = _run(kind, _blob(canvas)), MIN_CONF if limit is None else limit
    if classes:
        return {k: decode(out, [c], scale, pad, (h, w), limit) for k, c in classes.items()}
    return decode(out, MODELS[kind]["siniflar"], scale, pad, (h, w), limit)


def _small(img, kind, limit=SMALL_CONF, classes=None):
    """Kare üç küçük boyda: yakından çekilmiş büyük sorunlar."""
    h, w = img.shape[:2]
    canvas, parts = np.full((SIZE, SIZE, 3), 114, np.uint8), []
    for side, x, y in SMALL:
        scale = side / max(h, w)
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
        canvas[y:y + nh, x:x + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
        parts.append((x, y, nw, nh, scale))
    out = _run(kind, _blob(canvas))

    def place(hits):
        found = []
        for hit in hits:
            x0, y0, x1, y1 = hit["kutu"]
            for x, y, nw, nh, scale in parts:
                if x <= (x0 + x1) / 2 < x + nw and y <= (y0 + y1) / 2 < y + nh:
                    box = [max(0, (x0 - x) / scale), max(0, (y0 - y) / scale), min(w, (x1 - x) / scale), min(h, (y1 - y) / scale)]
                    found.append({"kutu": [round(v) for v in box], "guven": hit["guven"]})
        return found

    if classes:
        return {k: place(decode(out, [c], 1, (0, 0), (SIZE, SIZE), limit)) for k, c in classes.items()}
    return place(decode(out, MODELS[kind]["siniflar"], 1, (0, 0), (SIZE, SIZE), limit))


def same_place(a, b):
    """İki kutu aynı yeri mi gösteriyor (küçüğünün %40'ından çoğu ortaksa)?"""
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return inter > 0.4 * min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def merge(hits):
    """Aynı sorunun iç içe kutularından en güvenlisi kalır."""
    chosen = []
    for hit in sorted(hits, key=lambda f: -f["guven"]):
        x0, y0, x1, y1 = hit["kutu"]
        if x1 > x0 and y1 > y0 and not any(same_place(hit["kutu"], f["kutu"]) for f in chosen):
            chosen.append(hit)
    return chosen


def road(img):
    """Yeni modelin iki bakışı: {tür: (tam kare, küçük boy)}. Aynı kare ikinci kez sorulursa yeniden hesaplanmaz."""
    kept = _last.get("kare")
    if kept is None or kept[0] is not img:
        full, small = _full(img, "yol", AGREE_NEW, ROAD_CLASSES), _small(img, "yol", AGREE_NEW, ROAD_CLASSES)
        kept = _last["kare"] = (img, {k: (full[k], small[k]) for k in ROAD_CLASSES})
    return kept[1]


def detect(img, kind):
    """cukur: eski ve yeni model birlikte. cop, cizgi: yalnız yeni model."""
    sure, weak = [], []
    if has("yol"):
        for hits, limit in zip(road(img)[kind], ROAD_MIN[kind]):
            if limit is not None:
                sure += [h for h in hits if h["guven"] >= limit]
                weak += [h for h in hits if h["guven"] < limit]
    if kind == "cukur" and has("cukur"):
        for hits, limit in ((_full(img, kind, AGREE_OLD), MIN_CONF), (_small(img, kind, AGREE_OLD), SMALL_CONF)):
            sure += [h for h in hits if h["guven"] >= limit]
            sure += [h for h in weak if any(same_place(h["kutu"], o["kutu"]) for o in hits)]
    return merge(sure)


WORDS = {"cop": "Kutunun dışında çöp var.", "cizgi": "Boya yıpranmış görünüyor, ekip bakmalı."}


def quick(img):
    """Çöp ve çizgiye kendi modelimizle bakar. Araç kamerasında iyi, hızlı; gece çalıştırılmaz."""
    if not has("yol") or img.mean() < genel.DAY_MIN:
        return []
    return [{"tur": k, **h, "siddet": severity(h["kutu"], img.shape[:2]), "aciklama": WORDS[k]} for k in WORDS for h in detect(img, k)]


def others(img):
    """Çukur dışındaki türler, (tespitler, notlar). İki model birbirini tamamlar: genel model, bizimkinin bulamadığı türü ekler."""
    found = quick(img)
    rest, notes = genel.detect(img, severity) if genel.available() else ([], {})
    kinds = {f["tur"] for f in found}
    return found + [f for f in rest if f["tur"] not in kinds], {k: v for k, v in notes.items() if k not in kinds}


def severity(box, shape):
    """Kutu alanından kaba şiddet (0-100). Santimetre ölçüsü değildir; aynı kamerada geçişleri kıyaslamak içindir."""
    x0, y0, x1, y1 = box
    ratio = (x1 - x0) * (y1 - y0) / (shape[0] * shape[1])
    return round(min(100.0, 20 + 80 * (ratio / 0.25) ** 0.5), 1)


def analyze(data, kinds=tuple(C.TYPES)):
    """Seçilen türler aranır. Kutuları arayüz çizer."""
    original = read_image(data)
    safe, blurred = anonymize(original)
    ready, found, notes = available(), [], {}
    if "cukur" in kinds and ready["cukur"]:
        found += [{"tur": "cukur", **f, "siddet": severity(f["kutu"], original.shape[:2])} for f in detect(original, "cukur")]
    if ready["cop"] and set(kinds) - {"cukur"}:
        rest, notes = others(original)
        found += [f for f in rest if f["tur"] in kinds]
    ok, jpg = cv2.imencode(".jpg", safe, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return {"tespitler": found, "foto": fotolar.keep(safe, found) if found else None, "bulanik": blurred, "boyut": [original.shape[1], original.shape[0]],
            "turler": {k: {"hazir": ready[k], "not": notes.get(k) if ready[k] else "Modeli kurulu değil, bakılmadı."} for k in kinds},
            "gorsel": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}

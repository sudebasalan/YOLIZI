"""Çöp, çizgi ve lamba: OWLv2 (yazıyla tarif edilen nesneyi bulan genel model) + basit ölçümler.

Model "garbage bag" gibi ifadelerin yerini bulur; kararı aşağıdaki kurallar verir. Eşikler 82 Wikimedia
fotoğrafına bakılarak seçildi; sonuçlar README'de. Hiçbiri otobüs kamerası doğruluğu değildir."""
import threading

import cv2
import numpy as np

from . import config as C

FILE, SIZE = "owlv2.onnx", 960
# (ifade, CLIP sözcük numaraları): ifadeler sabit olduğu için sözcük ayırıcı paketine gerek yok
PROMPTS = [
    ('garbage bag', [49406, 13760, 3365, 49407]),
    ('pile of garbage', [49406, 13930, 539, 13760, 49407]),
    ('trash can', [49406, 9798, 753, 49407]),
    ('zebra crossing', [49406, 22548, 8673, 49407]),
    ('white line on the road', [49406, 1579, 1148, 525, 518, 1759, 49407]),
    ('road marking', [49406, 1759, 14705, 49407]),
    ('cracked paint on the road', [49406, 19826, 5185, 525, 518, 1759, 49407]),
    ('street light', [49406, 2012, 1395, 49407]),
    ('street lamp', [49406, 2012, 10725, 49407]),
]
BAG, PILE, BIN, ZEBRA, LINE, MARKING, WORN, LIGHT, LAMP = range(len(PROMPTS))
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)

TRASH_MIN = 0.35        # çöp yığını/poşeti puanı
TRASH_MARGIN = 0.1      # aynı kutuda "temiz çöp kutusu" puanını bu kadar geçmeli
MARKING_MIN, WORN_MIN = 0.33, 0.42
LAMP_MIN = 0.36
DAY_MIN = 85            # ortalama parlaklık (0-255); altı gece sayılır
LIT_MIN = 200           # lamba başı bundan parlaksa yanıyor
LAMP_NEAR = 0.2         # kutu fotoğrafın en az bu kadarı boyunda olmalı; uzak lambada yandaki ışık karışıyor

_session, _lock = None, threading.Lock()


def available():
    return (C.MODEL_DIR / FILE).is_file()


def load():
    """onnxruntime yalnız gerektiğinde açılır; program açılışını yavaşlatmaz."""
    global _session
    with _lock:
        if _session is None:
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4      # fazlası hızlandırmıyor, çukur modeline yer bırakır
            options.enable_cpu_mem_arena = False  # açıkken 5 GB bellek tutuyor, kapalıyken 0,7 GB
            _session = ort.InferenceSession(np.fromfile(C.MODEL_DIR / FILE, np.uint8).tobytes(), options, providers=["CPUExecutionProvider"])
    return _session


def scores(img):
    """Her aday kutu için ifade puanları ve köşeler (piksel)."""
    h, w = img.shape[:2]
    side = max(h, w)
    square = np.full((side, side, 3), 128, np.uint8)
    square[:h, :w] = img
    x = cv2.resize(square, (SIZE, SIZE), interpolation=cv2.INTER_AREA)[:, :, ::-1] / 255.0
    ids = np.zeros((len(PROMPTS), 16), np.int64)
    for n, (_, tokens) in enumerate(PROMPTS):
        ids[n, :len(tokens)] = tokens
    logits, boxes = load().run(["logits", "pred_boxes"], {
        "input_ids": ids, "attention_mask": (ids > 0).astype(np.int64),
        "pixel_values": ((x - MEAN) / STD).astype(np.float32).transpose(2, 0, 1)[None]})
    cx, cy, bw, bh = (boxes[0] * side).T
    corners = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)
    return 1 / (1 + np.exp(-logits[0])), np.clip(corners, 0, [w, h, w, h])


def pick(conf, boxes, limit, overlap=0.3):
    """En güvenli kutular; iç içe olanlar tek sayılır."""
    chosen = []
    for i in np.argsort(-conf):
        if conf[i] <= 0 or len(chosen) == limit:
            break
        x0, y0, x1, y1 = boxes[i]
        area = (x1 - x0) * (y1 - y0)
        if x1 - x0 < 12 or y1 - y0 < 12:
            continue
        for _, (a, b, c, d) in chosen:
            inter = max(0, min(x1, c) - max(x0, a)) * max(0, min(y1, d) - max(y0, b))
            if inter > overlap * min(area, (c - a) * (d - b)):
                break
        else:
            chosen.append((float(conf[i]), tuple(float(v) for v in boxes[i])))
    return chosen


def lit(img, box):
    """Lamba başı, kutunun üst yarısında ya da hemen kenarındadır."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    part = img[max(0, int(y0 - .1 * h)):int(y0 + .5 * h), max(0, int(x0 - .15 * w)):int(x1 + .15 * w)]
    return cv2.blur(part.max(axis=2), (3, 3)).max() >= LIT_MIN


def found(kind, conf, box, severity, text):
    return {"tur": kind, "kutu": [round(v) for v in box], "guven": round(conf, 3), "siddet": round(float(severity), 1), "aciklama": text}


def detect(img, area_severity):
    """(tespitler, notlar): notlar, bir tür için neden sonuç olmadığını söyler."""
    p, boxes = scores(img)
    day, out, notes = img.mean() >= DAY_MIN, [], {}

    trash = np.maximum(p[:, BAG], p[:, PILE])
    trash = np.where((trash >= TRASH_MIN) & (trash - p[:, BIN] > TRASH_MARGIN), trash, 0)
    for conf, box in pick(trash, boxes, 4):
        out.append(found("cop", conf, box, area_severity(box, img.shape[:2]), "Kutunun dışında çöp var."))

    if day:
        marking = p[:, [ZEBRA, LINE, MARKING]].max(axis=1)
        marking = np.where((marking >= MARKING_MIN) & ((boxes[:, 1] + boxes[:, 3]) / 2 > .35 * img.shape[0]), marking, 0)
        lines, worn = pick(marking, boxes, 2), float(p[:, WORN].max())
        if lines and worn >= WORN_MIN:
            out += [found("cizgi", worn, box, min(100, 40 + 250 * (worn - WORN_MIN)), "Boya yıpranmış görünüyor, ekip bakmalı.") for _, box in lines]
        else:
            notes["cizgi"] = "Çizgiler görülüyor, belirgin silinme yok." if lines else "Yol çizgisi görünmüyor."
        notes["lamba"] = "Gündüz anlaşılmaz, gece fotoğrafı gerekir."
    else:
        notes["cizgi"] = "Gece ölçülmez, gündüz fotoğrafı gerekir."
        lamps = pick(np.where(p[:, [LIGHT, LAMP]].max(axis=1) >= LAMP_MIN, p[:, [LIGHT, LAMP]].max(axis=1), 0), boxes, 12)
        lamps = [(conf, box) for conf, box in lamps if box[3] - box[1] >= LAMP_NEAR * img.shape[0]]
        dark = [(conf, box) for conf, box in lamps if not lit(img, box)]
        out += [found("lamba", conf, box, 70, "Işık görünmüyor, ekip kontrol etmeli.") for conf, box in dark]
        notes["lamba"] = f"Yakında {len(lamps)} lamba var, hepsi yanıyor." if lamps else "Yakında sokak lambası görünmüyor."
    return out, notes

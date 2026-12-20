"""Otobüs simülatörü. Gizli bir 'gerçek dünya' tutar, ondan gürültülü tespitler üretir.
Sonuçları (eşleşme, puan, durum) bilmez; onları tracking ve scoring hesaplar."""
import json
import random
from datetime import datetime, timedelta

from . import config as C
from .geo import bearing, distance, offset, track_passes
from .schemas import BusPass, Observation

_DATA = json.loads((C.ROOT / "data" / "hatlar.json").read_text(encoding="utf-8"))


def _length(points):
    return sum(distance(*a, *b) for a, b in zip(points, points[1:]))


# Hatlar, güzergâhlar, duraklar ve hafta içi sefer sayıları SAKUS'tan; araç numaraları bizim.
# Her hatta iki otobüs: biri gidiş, biri dönüş yönünde
LINES = [{"id": h["id"], "ad": h["ad"], "tur": h["tur"], "sefer": h["sefer"], "durak": h["durak"], "guzergah": h["gidis"], "donus": h["donus"],
          "uzunluk_km": round(_length(h["gidis"]) / 1000, 1), "otobusler": [f"{h['id']}-01", f"{h['id']}-02"]} for h in _DATA["hatlar"]]
STOPS, SOURCE = _DATA["duraklar"], _DATA["kaynak"]
_BY_ID = {h["id"]: h for h in LINES}
ROUTE, LINE = LINES[0]["guzergah"], LINES[0]["ad"]
SEED = 100_001
START, STEP_DAYS, GPS_NOISE_M, DETECT_RATE = datetime(2026, 11, 16, 8, 30), 4, 3.0, 0.94

# konum: hattın başından oran; buyume: haftalık şiddet artışı; ilk: ortaya çıktığı adım
# yon: "donus" ise dönüş güzergâhı; foto: temsilî fotoğraf (fotolar.py)
# sahte_onarim: ekip ilk seferinde "onarıldı" dese de sorun yerinde kalır
WORLD = [
    {"hat": "4", "konum": 0.68, "tur": "cukur", "siddet": 34, "buyume": 14, "foto": "cukur-1"},
    {"hat": "4", "yon": "donus", "konum": 0.88, "tur": "cukur", "siddet": 64, "buyume": 0, "foto": "cukur-2"},
    {"hat": "29", "konum": 0.52, "tur": "cukur", "siddet": 28, "buyume": 5, "ilk": 2, "foto": "cukur-3"},
    {"hat": "3", "konum": 0.60, "tur": "cukur", "siddet": 38, "buyume": 4, "foto": "cukur-4"},
    {"hat": "M1", "konum": 0.12, "tur": "cukur", "siddet": 42, "buyume": 2, "ilk": 1, "foto": "cukur-5"},
    {"hat": "15", "yon": "donus", "konum": 0.76, "tur": "cukur", "siddet": 46, "buyume": 1, "foto": "cukur-6"},
    {"hat": "6", "konum": 0.68, "tur": "cukur", "siddet": 33, "buyume": 3, "foto": "cukur-7"},
    {"hat": "1", "konum": 0.76, "tur": "cukur", "siddet": 36, "buyume": 2, "foto": "cukur-8"},
    {"hat": "17", "konum": 0.28, "tur": "cukur", "siddet": 31, "buyume": 1, "ilk": 2, "foto": "cukur-9"},
    {"hat": "4", "konum": 0.76, "tur": "cop", "siddet": 58, "buyume": 6, "sahte_onarim": True, "foto": "cop-1"},
    {"hat": "17", "konum": 0.56, "tur": "cop", "siddet": 40, "buyume": 0, "ilk": 1, "foto": "cop-2"},
    {"hat": "29", "konum": 0.76, "tur": "cop", "siddet": 36, "buyume": 3, "foto": "cop-3"},
    {"hat": "3", "yon": "donus", "konum": 0.80, "tur": "cop", "siddet": 34, "buyume": 2, "ilk": 1, "foto": "cop-4"},
    {"hat": "6", "yon": "donus", "konum": 0.16, "tur": "cop", "siddet": 30, "buyume": 1, "foto": "cop-5"},
    {"hat": "1", "konum": 0.28, "tur": "cop", "siddet": 35, "buyume": 2, "foto": "cop-6"},
    {"hat": "15", "konum": 0.32, "tur": "cizgi", "siddet": 52, "buyume": 3, "foto": "cizgi-1"},
    {"hat": "4", "konum": 0.28, "tur": "cizgi", "siddet": 35, "buyume": 1, "foto": "cizgi-2"},
    {"hat": "1", "yon": "donus", "konum": 0.48, "tur": "cizgi", "siddet": 44, "buyume": 2, "foto": "cizgi-3"},
    {"hat": "M1", "konum": 0.20, "tur": "cizgi", "siddet": 30, "buyume": 2, "foto": "cizgi-2"},
    {"hat": "6", "yon": "donus", "konum": 0.44, "tur": "cizgi", "siddet": 40, "buyume": 1, "foto": "cizgi-1"},
    {"hat": "4", "konum": 0.12, "tur": "lamba", "siddet": 70, "buyume": 0, "foto": "lamba-1"},
    {"hat": "6", "konum": 0.20, "tur": "lamba", "siddet": 70, "buyume": 0, "ilk": 2, "foto": "lamba-2"},
    {"hat": "17", "yon": "donus", "konum": 0.72, "tur": "lamba", "siddet": 70, "buyume": 0, "ilk": 1, "foto": "lamba-1"},
    {"hat": "M1", "yon": "donus", "konum": 0.68, "tur": "lamba", "siddet": 70, "buyume": 0, "foto": "lamba-2"},
    {"hat": "15", "konum": 0.04, "tur": "lamba", "siddet": 70, "buyume": 0, "ilk": 1, "foto": "lamba-1"},
    {"hat": "3", "konum": 0.72, "tur": "cukur", "siddet": 30, "buyume": 0, "ilk": 2, "son": 2, "yanlis": True, "foto": "cukur-0"},  # gölge, çukur değil
]


def _locate(route, fraction):
    target = fraction * _length(route)
    for a, b in zip(route, route[1:]):
        length = distance(*a, *b)
        if target <= length and length > 0:
            t = target / length
            return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), bearing(*a, *b)
        target -= length
    return (*route[-1], bearing(*route[-2], *route[-1]))


def _point(w):
    h = _BY_ID[w["hat"]]
    return (*_locate(h["donus" if w.get("yon") == "donus" else "guzergah"], w["konum"]), w)


POINTS = [_point(w) for w in WORLD]
# Bir otobüs, hangi hatta olursa olsun yanından aynı yönde geçtiği her sorunu görür
_TRACKS = {(h["id"], way): h["guzergah" if way == "gidis" else "donus"] for h in LINES for way in ("gidis", "donus")}
_VISIBLE = {k: [n for n, (lat, lon, head, _) in enumerate(POINTS) if track_passes(t, lat, lon, head, C.PASS_CORRIDOR_M + 10, C.MAX_HEADING_DIFF)] for k, t in _TRACKS.items()}


def _physically_fixed(con, lat, lon, item):
    rows = con.execute("SELECT * FROM issues WHERE type=? AND reported_at IS NOT NULL AND status IN ('onarim_bildirildi','cozuldu')", (item["tur"],))
    for r in rows:
        if distance(lat, lon, r["lat"], r["lon"]) <= C.TYPES[item["tur"]]["yaricap"]:
            reports = con.execute("SELECT COUNT(*) n FROM events WHERE issue_id=? AND text LIKE 'Ekip onar%'", (r["id"],)).fetchone()["n"]
            return reports >= (2 if item.get("sahte_onarim") else 1)
    return False


def make_passes(con, step):
    """Bir tur = her otobüsün bir gündüz ve bir gece seferi (lambalar yalnızca gece görülür)."""
    passes = []
    for night in (False, True):
        for n, line in enumerate(LINES):
            for m, way in enumerate(("gidis", "donus")):
                rng = random.Random(1000 * step + night + SEED * (2 * n + m))
                ts = START + timedelta(days=STEP_DAYS * step, hours=13 if night else 0, minutes=2 * n + m)
                bus, track = line["otobusler"][m], _TRACKS[line["id"], way]
                passes.append(BusPass(pass_id=f"sim-{step}-{bus}-{'gece' if night else 'gunduz'}", bus_id=bus, line=line["ad"], daily_trips=line["sefer"],
                                      timestamp=ts, night=night, track=track,
                                      observations=_observe(con, step, night, rng, _VISIBLE[line["id"], way])))
    return passes


def _observe(con, step, night, rng, visible):
    found = []
    for n, (lat, lon, heading, w) in enumerate(POINTS):
        chance = rng.random()
        if n not in visible or C.TYPES[w["tur"]]["gece"] != night or not w.get("ilk", 0) <= step <= w.get("son", 10**9):
            continue
        if chance > DETECT_RATE or _physically_fixed(con, lat, lon, w):
            continue
        weeks = (step - w.get("ilk", 0)) * STEP_DAYS / 7
        severity = min(100, max(0, w["siddet"] + w["buyume"] * weeks + rng.gauss(0, 2)))
        vibration = None
        if w["tur"] == "cukur":
            hit = not w.get("yanlis") and rng.random() < 0.75
            vibration = round(0.4 + severity / 120 if hit else rng.uniform(0.05, 0.2), 2)
        a, b = offset(lat, lon, rng.gauss(0, GPS_NOISE_M), rng.gauss(0, GPS_NOISE_M))
        found.append(Observation(type=w["tur"], lat=a, lon=b, heading=heading, severity=severity, photo=f"ornek:{w['foto']}" if w.get("foto") else None,
                                 confidence=rng.uniform(0.35, 0.5) if w.get("yanlis") else rng.uniform(0.6, 0.92), vibration=vibration))
    return found

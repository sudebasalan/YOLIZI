"""Telefonu canlı otobüse çevirir: kamera, GPS ve titreşim tarayıcıdan gelir, kareler bu bilgisayarda incelenir.

Tarayıcı kamerayı yalnız şifreli sayfada açar. Bu yüzden ana uygulamadan ayrı, küçük bir HTTPS sunucusu var:
yalnız istenince açılır, yalnız telefon sayfasını sunar ve QR'daki gizli adres olmadan yanıt vermez.
Kareler bellekte kalır; QGIS açıksa sorun bulunan kare bulanık hâlde yazılır (qgis.py)."""
import base64
import hmac
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Annotated, Optional

import cv2
import uvicorn
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from . import config as C
from . import fotolar, genel, titresim, vision
from .canli import live
from .geo import distance
from .schemas import Lat, Lon
from .simulator import LINES

PORT = int(os.getenv("YOLIZI_TELEFON_PORT", "8443"))
MAX_FRAME = 3 * 1024 * 1024
MAX_PHONES = 10
GPS_MAX_M = 60          # GPS bundan kabaysa tespit haritaya yazılmaz
GENERAL_EVERY = 12       # sn; gündüz ağır modelin iki bakışı arası
SURE = 0.6              # bu güvenin altındaki çukur art arda iki karede görülmeli
SHAKE_WAIT = 3.2        # kamera çukuru tekerlekten önce görür; sarsıntı için bu kadar beklenir
WAVE_S = 6              # bilgisayar ekranında akan titreşimin süresi
VIEW_S = 6              # bu süredir kare yollamayan telefonun görüntüsü kalkar
SHOW_POTHOLE, SHOW_GENERAL = 3, 9     # bulunan sorun ekranda kaç saniye yazılı kalır
_route = LINES[0]["guzergah"]
STAGE = _route[len(_route) // 4]     # salonda GPS olmadığında kullanılan sabit nokta

# Windows'un kendi kitaplığıyla, yalnız bu bilgisayara özel sertifika
_CERT_SCRIPT = r"""
$r=[Security.Cryptography.RSA]::Create(2048)
$q=New-Object Security.Cryptography.X509Certificates.CertificateRequest('CN=Yolizi',$r,[Security.Cryptography.HashAlgorithmName]::SHA256,[Security.Cryptography.RSASignaturePadding]::Pkcs1)
$s=New-Object Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder
$s.AddDnsName('yolizi'); foreach($i in 'IPLER'.Split(',')){$s.AddIpAddress([Net.IPAddress]::Parse($i))}
$q.CertificateExtensions.Add($s.Build())
$o=New-Object Security.Cryptography.OidCollection; [void]$o.Add((New-Object Security.Cryptography.Oid '1.3.6.1.5.5.7.3.1'))
$q.CertificateExtensions.Add((New-Object Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension $o,$false))
$c=$q.CreateSelfSigned([DateTimeOffset]::Now.AddDays(-1),[DateTimeOffset]::Now.AddDays(365))
[Convert]::ToBase64String($c.RawData)
$p=$r.ExportParameters($true); foreach($k in 'Modulus','Exponent','D','P','Q','DP','DQ','InverseQ'){[Convert]::ToBase64String($p.$k)}
"""


def _der(tag, body):
    n = len(body)
    size = bytes([n]) if n < 128 else bytes([0x80 | (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag]) + size + body


def _pem(name, der):
    text = base64.b64encode(der).decode()
    return f"-----BEGIN {name}-----\n" + "\n".join(text[i:i + 64] for i in range(0, len(text), 64)) + f"\n-----END {name}-----\n"


def certificate(ips, folder):
    """Sertifika her açılışta yenilenir; böylece bilgisayarın o anki ağ adresini taşır."""
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _CERT_SCRIPT.replace("IPLER", ",".join(ips))],
                         capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines = out.stdout.split()
    if len(lines) != 9:
        raise RuntimeError("Güvenli bağlantı için sertifika üretilemedi.")
    cert, *numbers = (base64.b64decode(x) for x in lines)
    key = _der(0x30, b"".join(_der(2, int.from_bytes(b"\0" + n, "big").to_bytes(int.from_bytes(n, "big").bit_length() // 8 + 1, "big")) for n in [b"\0", *numbers]))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "telefon.crt").write_text(_pem("CERTIFICATE", cert))
    (folder / "telefon.key").write_text(_pem("RSA PRIVATE KEY", key))
    return folder / "telefon.crt", folder / "telefon.key"


def addresses():
    """Bu bilgisayarın yerel ağ adresleri; internete çıkan ağ başta."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # paket göndermez, yalnız hangi ağın kullanılacağını sorar
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith(("127.", "169.254.", "0."))]


def qr(text):
    code = cv2.copyMakeBorder(cv2.QRCodeEncoder.create().encode(text), 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=255)
    _, png = cv2.imencode(".png", cv2.resize(code, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST))
    return "data:image/png;base64," + base64.b64encode(png).decode()


class Reading(BaseModel):
    """Telefonun her mesajda yolladığı durum."""
    id: str = Field(min_length=8, max_length=40)
    sahne: bool = False
    genel: bool = True
    lat: Optional[Lat] = None
    lon: Optional[Lon] = None
    dogruluk: Optional[float] = Field(None, ge=0)
    yon: Optional[float] = Field(None, ge=0, le=360)
    sarsinti: float = Field(0, ge=0, le=20)
    dalga: list[Annotated[float, Field(ge=-20, le=20)]] = Field(default_factory=list, max_length=200)      # 50 ms aralıklı, sonuncusu en yeni

    def place(self):
        if self.sahne:
            return (*STAGE, None)
        if self.lat is None or self.lon is None or self.dogruluk is None or self.dogruluk > GPS_MAX_M:
            return None
        return self.lat, self.lon, self.yon


class Phone:
    def __init__(self, name):
        self.name, self.shakes, self.wave = name, deque(maxlen=60), deque(maxlen=400)
        self.located = False
        self.view, self.views = None, 0      # yalnız son kare, bellekte
        self.new_trip()

    def new_trip(self):
        """Her "Başlat" yeni bir geçiştir. Aynı geçişte aynı yer bir kez bildirilir; yoksa duran telefon kendi kendini doğrulardı."""
        self.trip, self.count, self.streak, self.reported, self.sent = f"tel-{self.name}-{time.time_ns()}", 0, 0, [], []
        self.general_at, self.general_end, self.general, self.scanning = 0.0, 0.0, None, False
        self.fast, self.fast_kinds = None, set()      # kendi modelimizin son gördükleri
        self.last_hit = None      # (zaman, güven)

    def result(self):
        """Şu an görülenler; haritaya yazılmasa da telefonda ve bilgisayarda büyük yazılır."""
        now, seen = time.monotonic(), []
        if self.last_hit and now - self.last_hit[0] <= SHOW_POTHOLE:
            seen.append({"tur": "cukur", "guven": round(100 * self.last_hit[1])})
        if self.fast and now - self.fast[0] <= SHOW_POTHOLE:
            seen += [{"tur": k, "guven": round(100 * g)} for k, g in self.fast[1].items()]
        if self.general and now - self.general_end <= SHOW_GENERAL:
            seen += [g for g in self.general["bulunan"] if g["tur"] not in {f["tur"] for f in seen}]
        return {"gorulen": seen, "konum": self.located, "taraniyor": self.scanning, "genel": self.general}


class Phones:
    def __init__(self):
        self.lock = threading.RLock()
        self.worker = ThreadPoolExecutor(1)
        self.busy = False
        self.server = self.thread = None
        self.token, self.port, self.items = "", 0, {}

    # --- sunucu ---
    def start(self):
        with self.lock:
            ips = addresses()
            if not ips:
                raise RuntimeError("Bu bilgisayar bir ağa bağlı değil. Telefonla aynı Wi-Fi'a bağlanın.")
            if not (self.thread and self.thread.is_alive()):
                crt, key = certificate(ips, Path(C.DB_PATH).resolve().parent / "telefon")
                s = socket.socket()
                try:
                    s.bind(("0.0.0.0", PORT))
                except OSError:
                    s = socket.socket()
                    s.bind(("0.0.0.0", 0))
                self.token, self.port, self.items = secrets.token_urlsafe(12), s.getsockname()[1], {}
                self.server = uvicorn.Server(uvicorn.Config(app, log_config=None, ssl_certfile=str(crt), ssl_keyfile=str(key)))
                self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [s]}, daemon=True)
                self.thread.start()
                until = time.time() + 10
                while not self.server.started and self.thread.is_alive() and time.time() < until:
                    time.sleep(.05)
                if not self.server.started:
                    raise RuntimeError("Telefon bağlantısı açılamadı.")
                if genel.available():
                    self.worker.submit(genel.load)
            urls = [f"https://{ip}:{self.port}/{self.token}/" for ip in ips]
            return [{"adres": u, "qr": qr(u)} for u in urls]

    def stop(self):
        with self.lock:
            if self.server:
                self.server.should_exit = True
            self.token, self.items = "", {}

    def status(self):
        with self.lock:
            limit = time.monotonic() - VIEW_S
            for p in self.items.values():
                if p.view and p.view[1] < limit:
                    p.view = None
            return {"acik": bool(self.token), "telefonlar": [p.name for p in self.items.values()],
                    "yayin": [p.name for p in self.items.values() if p.view]}

    def look(self, name, after):
        """Bilgisayar ekranı için son kare; gösterilmeden önce yüz ve plaka bulanıklaştırılır. Yeni kare yoksa None."""
        with self.lock:
            p = next((p for p in self.items.values() if p.name == name), None)
            if not p or not p.view or p.view[0] == after:
                return None
            number, _, img, boxes = p.view
            result = p.result()
            since = time.monotonic() - WAVE_S
            wave = [g for t, g in p.wave if t >= since]
        safe, _ = vision.anonymize(img)
        _, jpg = cv2.imencode(".jpg", safe, [cv2.IMWRITE_JPEG_QUALITY, 78])
        return {"n": number, "boyut": [img.shape[1], img.shape[0]], "kutular": boxes, **result, "dalga": wave, "esik": C.VIBRATION_G,
                "gorsel": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}

    # --- telefondan gelenler ---
    def phone(self, reading):
        with self.lock:
            if reading.id not in self.items:
                if len(self.items) >= MAX_PHONES:
                    raise HTTPException(429, "En çok 10 telefon bağlanabilir.")
                self.items[reading.id] = Phone(f"54-TEL{len(self.items) + 1}")
            p = self.items[reading.id]
            now = time.monotonic()
            p.shakes.append((now, reading.sarsinti))
            p.wave.extend((now - (len(reading.dalga) - n) * titresim.STEP, g) for n, g in enumerate(reading.dalga))
        if place := reading.place():
            live.position(p.name, place[0], place[1])
        return p

    def frame(self, p, img, reading):
        hits = vision.detect(img, "cukur") if vision.available()["cukur"] else []
        place, night, now = reading.place(), img.mean() < genel.DAY_MIN, time.monotonic()
        fast = {}
        for f in sorted(vision.quick(img) if reading.genel else [], key=lambda f: f["guven"]):
            fast.setdefault(f["tur"], []).append(f)
        boxes = [{"tur": "cukur", **h} for h in hits] + [{"tur": f["tur"], "kutu": f["kutu"], "guven": f["guven"]} for k in fast.values() for f in k]
        best = max(hits, key=lambda h: h["guven"], default=None)
        with self.lock:
            p.views += 1
            p.view = (p.views, time.monotonic(), img, boxes)
            p.streak, p.located = p.streak + 1 if best else 0, place is not None
            if best:
                p.last_hit = (now, best["guven"])
            report = best and place and (best["guven"] >= SURE or p.streak >= 2) and self._new(p, "cukur", place)
            # Tek karelik yanılmayı elemek için çöp ve çizgi art arda iki karede istenir
            steady = [k[-1] for kind, k in fast.items() if kind in p.fast_kinds or k[-1]["guven"] >= SURE]
            p.fast_kinds = set(fast)
            if fast:
                p.fast = (now, {kind: k[-1]["guven"] for kind, k in fast.items()})
            fresh = [f for f in steady if place and self._new(p, f["tur"], place)]
            # Genel model ağırdır; gündüz kendi modelimiz çalışırken yalnız arada bir kontrol eder
            due = night or not vision.has("yol") or not p.general_at or now - p.general_end >= GENERAL_EVERY
            general = reading.genel and genel.available() and due and not self.busy and self._turn(p)
            if general:
                self.busy, p.general_at, p.scanning = True, now, True
        if report:
            photo = fotolar.keep(vision.anonymize(img)[0], [{"tur": "cukur", **h} for h in hits])
            args = (p, p.trip, "cukur", place, best["guven"], vision.severity(best["kutu"], img.shape[:2]), night, now, photo)
            threading.Timer(SHAKE_WAIT, self._send, args).start()
        if fresh:
            photo = fotolar.keep(vision.anonymize(img)[0], boxes)
            for f in fresh:
                self._send(p, p.trip, f["tur"], place, f["guven"], f["siddet"], night, None, photo)
        if general:
            self.worker.submit(self._general, p, p.trip, img, place, night)
        with self.lock:
            return {"boyut": [img.shape[1], img.shape[0]], "kutular": boxes,
                    **p.result(), "bildirilen": p.sent[-6:], "sayi": len(p.sent)}

    def _turn(self, p):
        """Ağır model tektir; birden çok telefon varsa en uzun bekleyene bakar."""
        limit = time.monotonic() - VIEW_S
        return p.general_at <= min(q.general_at for q in self.items.values() if q is p or (q.view and q.view[1] >= limit))

    def _new(self, p, kind, place):
        radius = C.TYPES[kind]["yaricap"] * 1.5
        if any(k == kind and distance(*place[:2], *at) <= radius for k, at in p.reported):
            return False
        p.reported.append((kind, place[:2]))
        return True

    def _general(self, p, trip, img, place, night):
        try:
            found, _ = genel.detect(img, vision.severity)
            best = {}
            for f in sorted(found, key=lambda f: f["guven"]):
                best[f["tur"]] = f
            with self.lock:
                if p.trip != trip:
                    return
                p.general_end = time.monotonic()
                p.general = {"bulunan": [{"tur": k, "guven": round(100 * f["guven"])} for k, f in best.items()], "saat": datetime.now().strftime("%H:%M:%S")}
                fresh = [f for k, f in best.items() if place and self._new(p, k, place)]
            photo = fotolar.keep(vision.anonymize(img)[0], found) if fresh else None
            for f in fresh:
                self._send(p, trip, f["tur"], place, f["guven"], f["siddet"], night, None, photo)
        finally:
            self.busy = p.scanning = False

    def _send(self, p, trip, kind, place, conf, severity, night, seen_at, photo):
        with self.lock:
            p.count += 1
            number = p.count
            trace = titresim.window(p.wave, seen_at) if seen_at else None
            peak = titresim.peak(trace) if trace else max((g for t, g in p.shakes if seen_at and t >= seen_at), default=0)
        # Sarsıntı yoksa "çukur değil" denemez, tekerlek üstünden geçmemiş olabilir; bu yüzden boş bırakılır.
        vibration = round(min(peak, 20), 2) if kind == "cukur" and peak >= C.VIBRATION_G else None
        body = {"pass_id": f"{trip}-{number}", "bus_id": p.name, "line": "Telefon", "timestamp": datetime.now().isoformat(), "night": bool(night),
                "observations": [{"type": kind, "lat": place[0], "lon": place[1], "heading": place[2],
                                  "confidence": float(conf), "severity": float(severity), "vibration": vibration, "trace": trace, "photo": photo}]}
        result = live.handle(p.name, "gecis", json.dumps(body), source="telefon")
        if result["durum"] == "islendi":
            with self.lock:
                if p.trip == trip:
                    p.sent.append({"tur": kind, "guven": round(conf * 100), "sarsinti": vibration, "yeni": bool(result["yeni"])})


phones = Phones()
app = FastAPI(title="Yolİzi telefon", docs_url=None, redoc_url=None, openapi_url=None)


def allowed(token: str):
    if not phones.token or not hmac.compare_digest(token.encode(), phones.token.encode()):
        raise HTTPException(404, "Bağlantının süresi dolmuş. Bilgisayardaki QR kodu yeniden okutun.")


@app.get("/{token}/", dependencies=[Depends(allowed)])
def page():
    return FileResponse(C.ROOT / "static" / "telefon.html", headers={"Cache-Control": "no-store"})


@app.post("/{token}/basla", dependencies=[Depends(allowed)])
def begin(reading: Reading):
    p = phones.phone(reading)
    with phones.lock:
        p.new_trip()
    ready = vision.available()
    return {"otobus": p.name, "cukur": ready["cukur"], "genel": ready["cop"]}


@app.post("/{token}/konum", dependencies=[Depends(allowed)], status_code=204)
def position(reading: Reading):
    phones.phone(reading)


@app.post("/{token}/kare", dependencies=[Depends(allowed)])
def frame(kare: UploadFile = File(...), veri: str = Form(..., max_length=1000)):
    try:
        reading = Reading.model_validate_json(veri)
    except ValidationError:
        raise HTTPException(422, "Eksik veya hatalı alan.")
    data = kare.file.read(MAX_FRAME + 1)
    if len(data) > MAX_FRAME:
        raise HTTPException(413, "Kare çok büyük.")
    try:
        img = vision.read_image(data)
    except vision.BadImage as e:
        raise HTTPException(400, str(e))
    return phones.frame(phones.phone(reading), img, reading)


app.mount("/vendor", StaticFiles(directory=C.ROOT / "static" / "vendor"), name="vendor")

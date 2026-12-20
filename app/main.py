import os
import subprocess
import sys
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config as C
from . import fotolar, genel, qgis, simulator, tracking, vision
from .canli import live
from .db import connect, get_meta, reset, set_meta
from .schemas import BusPass
from .telefon import phones


class Device:
    """Örnek otobüs cihazını ayrı bir program olarak çalıştırır; merkeze yalnız MQTT üzerinden ulaşır."""
    process = None

    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self, camera):
        args = [sys.executable, "--cihaz"] if getattr(sys, "frozen", False) else [sys.executable, str(C.ROOT / "cihaz.py")]
        self.process = subprocess.Popen(args + (["--kamera", "0"] if camera else []), cwd=C.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env={**os.environ, "PYTHONUTF8": "1"})

    def stop(self):
        if self.running():
            self.process.terminate()


device = Device()


@asynccontextmanager
async def lifespan(_):
    with connect():
        pass
    live.start()
    yield
    qgis.bridge.stop()
    device.stop()
    phones.stop()
    live.stop()


app = FastAPI(title="Yolİzi", version="0.1", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, exc: RequestValidationError):
    fields = sorted({".".join(str(p) for p in e["loc"][1:]) or "gövde" for e in exc.errors()})
    return JSONResponse(status_code=422, content={"detail": "Eksik veya hatalı alan: " + ", ".join(fields)})


def snapshot(con):
    return {"adim": int(get_meta(con, "step", "0")), "simdi": tracking.now(con), "sorunlar": tracking.list_issues(con)}


@app.get("/api/state")
def state():
    with connect() as con:
        return {**snapshot(con), "hatlar": simulator.LINES, "duraklar": simulator.STOPS, "hat_kaynagi": simulator.SOURCE,
                 "modeller": vision.available(), "agirliklar": C.WEIGHTS}


@app.post("/api/passes", status_code=201)
def add_pass(body: BusPass):
    """Otobüs cihazının giriş noktası."""
    try:
        with connect() as con:
            return tracking.ingest(con, body)
    except tracking.DuplicatePass:
        raise HTTPException(409, "Bu geçiş daha önce işlendi.")


@app.post("/api/sim/next")
def sim_next():
    with connect() as con:
        step = int(get_meta(con, "step", "0"))
        passes = simulator.make_passes(con, step)
        results = [tracking.ingest(con, p) for p in passes]
        set_meta(con, "step", step + 1)
        return {**snapshot(con), "gecis_basi": passes[0].timestamp.isoformat(), "ozet": {k: sum(r[k] for r in results) for k in results[0]}}


@app.post("/api/sim/reset")
def sim_reset():
    with connect() as con:
        reset(con)
        return snapshot(con)


@app.get("/api/canli")
def canli(sonra: int = 0):
    """Arayüz her saniye sorar: bağlı cihazlar ve son mesajdan beri olanlar."""
    return {**live.snapshot(sonra), "ornek_cihaz": device.running(), "telefon": phones.status()}


@app.post("/api/telefon")
def telefon(kapat: bool = False):
    """Telefon bağlantısını açar; telefonun okutacağı QR kodlarını döndürür."""
    if kapat:
        phones.stop()
        return {"adresler": []}
    try:
        return {"adresler": phones.start()}
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        raise HTTPException(503, str(e) if isinstance(e, RuntimeError) else "Telefon bağlantısı açılamadı.")


@app.get("/api/telefon/goruntu")
def telefon_goruntu(ad: str, sonra: int = 0):
    """Telefonun son karesi; yeni kare yoksa 204."""
    return phones.look(ad, sonra) or Response(status_code=204)


@app.get("/api/foto/{ad}")
def foto(ad: str):
    """Telefonla veya fotoğraf analiziyle bulunan sorunun bulanıklaştırılmış görüntüsü (yalnız bellekte)."""
    data = fotolar.jpeg(ad)
    if data is None:
        raise HTTPException(404, "Görüntü artık bellekte değil.")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/cihaz")
def cihaz(kamera: bool = False):
    if live.status != "bağlı":
        raise HTTPException(503, f"MQTT bağlantısı hazır değil ({live.status}).")
    if device.running():
        device.stop()
    else:
        if not vision.available()["cukur"]:
            raise HTTPException(409, "Çukur modeli kurulu değil; cihaz tespit yapamaz.")
        device.start(kamera)
    return {"ornek_cihaz": device.running()}


@app.post("/api/issues/{issue_id}/repair")
def repair(issue_id: int):
    with connect() as con:
        done = tracking.report_repair(con, issue_id, tracking.now(con))
        if done is None:
            raise HTTPException(404, "Kayıt bulunamadı.")
        if not done:
            raise HTTPException(409, "Yalnızca doğrulanmış sorunlar için onarım bildirilebilir.")
        return snapshot(con)


@app.get("/api/export")
def export():
    """Belediye sistemleri için GeoJSON çıktısı."""
    with connect() as con:
        items = tracking.list_issues(con)
    return JSONResponse({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [i["lon"], i["lat"]]},
         "properties": {k: i[k] for k in ("id", "tur", "birim", "durum", "puan", "siddet", "egilim", "guven", "gerekce", "kaynaklar")}}
        for i in items]}, headers={"Content-Disposition": 'attachment; filename="yolizi.geojson"'})


@app.post("/api/qgis")
def qgis_ac():
    """Katmanları yazar ve QGIS'i hazır projeyle açar."""
    try:
        qgis.bridge.open()
    except qgis.NotInstalled as e:
        raise HTTPException(404, str(e))
    except OSError:
        raise HTTPException(503, "QGIS açılamadı.")
    return {"klasor": str(qgis.FOLDER)}


@app.post("/api/analyze/hazirla", status_code=204)
def warm_up():
    """İnceleme penceresi açılınca model önceden yüklenir; ilk fotoğraf beklemez."""
    if genel.available():
        genel.load()


@app.post("/api/analyze")
def analyze(file: UploadFile = File(...), type: Literal["hepsi", "cukur", "cop", "cizgi", "lamba"] = Form("hepsi")):
    """Fotoğraf yalnızca bellekte işlenir, diske yazılmaz."""
    data = file.file.read(C.MAX_UPLOAD + 1)
    if not data:
        raise HTTPException(400, "Dosya boş.")
    if len(data) > C.MAX_UPLOAD:
        raise HTTPException(413, "Dosya 10 MB sınırını aşıyor.")
    try:
        return vision.analyze(data, tuple(C.TYPES) if type == "hepsi" else (type,))
    except vision.BadImage as e:
        raise HTTPException(400, str(e))


@app.get("/")
def index():
    return RedirectResponse("/tanitim/")


app.mount("/static", StaticFiles(directory=C.ROOT / "static"), name="static")
app.mount("/sehir", StaticFiles(directory=C.ROOT / "sehir", html=True), name="sehir")
app.mount("/tanitim", StaticFiles(directory=C.ROOT / "tanitim", html=True), name="tanitim")

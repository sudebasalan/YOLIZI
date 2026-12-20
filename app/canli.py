"""Canlı otobüs cihazları için MQTT bağlantısı.

yolizi/<otobus>/konum   cihaz -> merkez   {"lat":..,"lon":..}
yolizi/<otobus>/gecis   cihaz -> merkez   BusPass JSON (schemas.py)
yolizi/<otobus>/sonuc   merkez -> cihaz   işlenen geçişin özeti

Ayrı bir MQTT sunucusu verilmezse küçük bir sunucu uygulamanın içinde açılır. Varsayılan olarak
yalnız bu bilgisayardan erişilir; ağa açmak için parola zorunludur."""
import asyncio
import hmac
import json
import threading
import time
from collections import deque
from datetime import datetime, timedelta

import paho.mqtt.client as mqtt
from amqtt.broker import Broker
from amqtt.plugins.base import BaseAuthPlugin
from pydantic import BaseModel, ValidationError

from . import config as C
from . import simulator, tracking
from .db import connect
from .schemas import BusPass, Lat, Lon

MAX_PAYLOAD = 256 * 1024
TIMEOUT_S = 6            # bu süre konum göndermeyen cihaz haritadan kalkar


class Position(BaseModel):
    lat: Lat
    lon: Lon


class PasswordPlugin(BaseAuthPlugin):
    async def authenticate(self, *, session):
        return not C.MQTT_PASSWORD or hmac.compare_digest((session.password or "").encode(), C.MQTT_PASSWORD.encode())


class Live:
    def __init__(self):
        self.lock = threading.Lock()
        self.client = self.loop = self.broker = None
        self.clear()

    def clear(self):
        self.status, self.devices, self.events, self.counter = "kapalı", {}, deque(maxlen=200), 0

    def start(self):
        self.clear()
        if not C.MQTT_PORT:
            return
        try:
            if not C.MQTT_HOST:
                self._start_broker()
            c = self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"yolizi-merkez-{time.time_ns()}")
            c.username_pw_set("merkez", C.MQTT_PASSWORD or None)
            c.on_connect, c.on_disconnect, c.on_message = self._connected, self._disconnected, self._message
            c.connect_async(C.MQTT_HOST or "127.0.0.1", C.MQTT_PORT, keepalive=20)
            c.loop_start()
            self.status = "bağlanıyor"
        except Exception as e:  # MQTT açılmasa da harita ve simülasyon çalışmaya devam eder
            self.status = f"hata: {e}"
            self.stop()

    def _start_broker(self):
        bind = "0.0.0.0" if C.MQTT_LAN and C.MQTT_PASSWORD else "127.0.0.1"
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

        async def run():
            self.broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"{bind}:{C.MQTT_PORT}", "max_connections": 50}},
                                  "plugins": {"app.canli.PasswordPlugin": {}}})
            await self.broker.start()
        asyncio.run_coroutine_threadsafe(run(), self.loop).result(10)

    def stop(self):
        if self.client:
            self.client.disconnect()
            self.client.loop_stop()
        if self.loop:
            try:
                asyncio.run_coroutine_threadsafe(self.broker.shutdown(), self.loop).result(5)
            except Exception:
                pass
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.client = self.loop = self.broker = None

    def _connected(self, client, _u, _f, reason, _p):
        self.status = "bağlı" if not reason.is_failure else f"hata: {reason}"
        client.subscribe([("yolizi/+/konum", 0), ("yolizi/+/gecis", 1)])

    def _disconnected(self, *_):
        self.status = "bağlantı koptu"

    def _message(self, client, _u, msg):
        _, bus, kind = msg.topic.split("/")
        result = self.handle(bus, kind, msg.payload)
        if result is not None:
            client.publish(f"yolizi/{bus}/sonuc", json.dumps(result, ensure_ascii=False), qos=1)

    def _event(self, kind, bus, **extra):
        with self.lock:
            self.counter += 1
            self.events.append({"n": self.counter, "tur": kind, "otobus": bus, **extra})

    def position(self, bus, lat, lon):
        with self.lock:
            self.devices[bus] = {"lat": lat, "lon": lon, "zaman": time.monotonic()}

    def handle(self, bus, kind, payload, source="cihaz"):
        """Bozuk mesaj sistemi durdurmaz; cihaza nedeni söylenir ve olay olarak kaydedilir."""
        try:
            if len(payload) > MAX_PAYLOAD:
                raise ValueError("Mesaj çok büyük.")
            if kind == "konum":
                p = Position.model_validate_json(payload)
                self.position(bus, p.lat, p.lon)
                return None
            body = BusPass.model_validate_json(payload)
            if body.bus_id != bus:
                raise ValueError("Konudaki otobüs ile mesajdaki otobüs farklı.")
            body.source = source
            with connect() as con:
                if C.DEMO_CLOCK:
                    body.timestamp = demo_time(con)
                result = tracking.ingest(con, body)
        except tracking.DuplicatePass:
            return {"durum": "tekrar"}
        except (ValidationError, ValueError) as e:
            text = "Eksik veya hatalı alan." if isinstance(e, ValidationError) else str(e)
            self._event("hata", bus, aciklama=text)
            return {"durum": "hata", "aciklama": text}
        self._event("tespit", bus, ozet=result, turler=[o.type for o in body.observations],
                    guven=round(100 * max((o.confidence for o in body.observations), default=0)))
        return {"durum": "islendi", **result}

    def snapshot(self, after):
        now = time.monotonic()
        with self.lock:
            return {"durum": self.status, "son": self.counter, "olaylar": [e for e in self.events if e["n"] > after],
                    "cihazlar": [{"otobus": b, "lat": d["lat"], "lon": d["lon"]} for b, d in self.devices.items() if now - d["zaman"] < TIMEOUT_S]}


def demo_time(con):
    """Simülasyonun takvimi geçmişte başlar; canlı tespit onun saatine yerleştirilir ki sıra bozulmasın."""
    last = con.execute("SELECT MAX(ts) t FROM passes").fetchone()["t"]
    return datetime.fromisoformat(last) + timedelta(minutes=1) if last else simulator.START - timedelta(hours=1)


live = Live()

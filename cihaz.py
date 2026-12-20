"""Otobüsteki cihaz. Görüntüyü KENDİ içinde inceler; merkeze fotoğraf değil, yalnız tespit sonucunu yollar.

Örnek fotoğrafla:   python cihaz.py
Gerçek kamerayla:   python cihaz.py --kamera 0
Başka bilgisayardan: python cihaz.py --sunucu 192.168.1.20 --parola ...

Konum, seçilen hattın üzerinde ilerletilir; gerçek kurulumda bunun yerine GPS okunur."""
import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt

from app import config as C
from app import vision
from app.geo import bearing, distance
from app.simulator import LINES

SAMPLE, SAMPLE_AT = C.ROOT / "data" / "ornek" / "cukur.jpg", 0.42


def place(route, fraction):
    parts = [distance(*a, *b) for a, b in zip(route, route[1:])]
    target = fraction * sum(parts)
    for a, b, d in zip(route, route[1:], parts):
        if d and target <= d:
            t = target / d
            return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), bearing(*a, *b)
        target -= d
    return (*route[-1], bearing(*route[-2], *route[-1]))


def best(found, shape):
    """Karedeki en güvenli tespit; şiddet kutunun büyüklüğünden."""
    if not found:
        return None
    f = max(found, key=lambda x: x["guven"])
    return f["guven"], vision.severity(f["kutu"], shape)


class Camera:
    """Aynı çukur art arda iki karede görülmeden bildirilmez; sonra 8 saniye beklenir."""

    def __init__(self, index):
        import cv2
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise SystemExit(f"Kamera {index} açılamadı.")
        self.streak, self.wait = 0, 0.0

    def check(self, _fraction):
        ok, frame = self.cap.read()
        if not ok or time.time() < self.wait:
            return None
        hit = best(vision.detect(frame, "cukur"), frame.shape[:2])
        self.streak = self.streak + 1 if hit else 0
        if self.streak < 2:
            return None
        self.streak, self.wait = 0, time.time() + 8
        return hit


class Photo:
    def __init__(self, path, at):
        self.image, self.at, self.done = vision.read_image(Path(path).read_bytes()), at, False

    def check(self, fraction):
        if self.done or fraction < self.at:
            return None
        self.done = True
        return best(vision.detect(self.image, "cukur"), self.image.shape[:2])


def main(argv=None):
    p = argparse.ArgumentParser(description="Yolİzi otobüs cihazı")
    p.add_argument("--sunucu", default=C.MQTT_HOST or "127.0.0.1")
    p.add_argument("--port", type=int, default=C.MQTT_PORT or 1883)
    p.add_argument("--parola", default=C.MQTT_PASSWORD, help="YOLIZI_MQTT_PAROLA ortam değişkeni de olur")
    p.add_argument("--otobus", default="54-CANLI")
    p.add_argument("--hat", default="3", choices=[h["id"] for h in LINES])
    p.add_argument("--kamera", type=int, help="Kamera numarası; verilmezse örnek fotoğraf kullanılır")
    p.add_argument("--foto", default=str(SAMPLE))
    p.add_argument("--sure", type=float, default=30, help="Hattın kaç saniyede gezileceği")
    a = p.parse_args(argv)
    if not vision.available()["cukur"]:
        raise SystemExit("Çukur modeli kurulu değil (models/pothole.onnx). Tespit uydurulmaz.")

    line = next(h for h in LINES if h["id"] == a.hat)
    source = Camera(a.kamera) if a.kamera is not None else Photo(a.foto, SAMPLE_AT)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{a.otobus}-{os.getpid()}")
    client.username_pw_set(a.otobus, a.parola or None)
    client.on_connect = lambda c, *_: c.subscribe(f"yolizi/{a.otobus}/sonuc", 1)
    client.on_message = lambda _c, _u, m: print("merkez:", m.payload.decode(), flush=True)
    client.connect(a.sunucu, a.port, keepalive=20)
    client.loop_start()

    start, n = time.time(), 0
    trip = f"canli-{a.otobus}-{time.time_ns()}"
    while (fraction := (time.time() - start) / a.sure) <= 1:
        lat, lon, heading = place(line["guzergah"], fraction)
        client.publish(f"yolizi/{a.otobus}/konum", json.dumps({"lat": lat, "lon": lon}))
        if hit := source.check(fraction):
            n += 1
            # "track" bilerek boş: bu cihaz yalnız çukura bakıyor, diğer kayıtlar için "temiz geçti" diyemez.
            body = {"pass_id": f"{trip}-{n}", "bus_id": a.otobus, "line": line["ad"], "daily_trips": line["sefer"], "source": "cihaz",
                    "timestamp": datetime.now().isoformat(),
                    "observations": [{"type": "cukur", "lat": lat, "lon": lon, "heading": heading, "confidence": hit[0], "severity": hit[1]}]}
            client.publish(f"yolizi/{a.otobus}/gecis", json.dumps(body), qos=1).wait_for_publish(5)
            print(f"tespit gönderildi: çukur, güven %{hit[0] * 100:.0f}", flush=True)
        time.sleep(0.2)
    time.sleep(0.5)
    client.disconnect()
    client.loop_stop()


if __name__ == "__main__":
    main()

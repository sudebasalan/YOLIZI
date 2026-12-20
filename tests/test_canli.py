import json
import socket
import time

import paho.mqtt.client as mqtt
import pytest

from app import config, simulator
from app.canli import live

LAT, LON, HEADING, _ = simulator.POINTS[0]


def body(n=1, bus="54-T", **kw):
    return {"pass_id": f"c{n}", "bus_id": bus, "line": "h", "timestamp": "2026-12-19T10:00:00",
            "observations": [{"type": "cukur", "lat": LAT, "lon": LON, "heading": HEADING, "severity": 50, "confidence": .8}], **kw}


def raw(n=1, **kw):
    return json.dumps(body(n, **kw)).encode()


def test_bad_messages_do_not_break(client):
    assert live.handle("54-T", "gecis", b"{bozuk")["durum"] == "hata"
    assert live.handle("54-T", "gecis", b"x" * 300_000)["durum"] == "hata"
    assert live.handle("baska", "gecis", raw())["durum"] == "hata"
    assert live.handle("54-T", "konum", b'{"lat":999,"lon":30}')["durum"] == "hata"
    assert len(client.get("/api/canli").json()["olaylar"]) == 4
    assert client.get("/api/state").json()["sorunlar"] == []


def test_message_becomes_issue_once(client):
    assert live.handle("54-T", "gecis", raw())["yeni"] == 1
    assert live.handle("54-T", "gecis", raw())["durum"] == "tekrar"
    i = client.get("/api/state").json()["sorunlar"]
    assert len(i) == 1 and i[0]["kaynaklar"] == ["cihaz"]


def test_live_message_fits_simulation_calendar(client):
    client.post("/api/sim/next")
    live.handle("54-T", "gecis", raw())
    assert client.get("/api/state").json()["simdi"].startswith("2026-11-16")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(.05)
    return False


@pytest.fixture
def broker(client, monkeypatch):
    monkeypatch.setattr(config, "MQTT_PORT", free_port())
    monkeypatch.setattr(config, "MQTT_PASSWORD", "dogru")
    live.start()
    assert wait(lambda: live.status == "bağlı"), live.status
    yield client
    live.stop()


def connect(password):
    c, seen = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2), []
    c.username_pw_set("54-T", password)
    c.on_connect = lambda _c, _u, _f, rc, _p: (seen.append(rc.is_failure), _c.subscribe("yolizi/54-T/sonuc", 1))
    c.on_message = lambda _c, _u, m: seen.append(json.loads(m.payload))
    c.connect("127.0.0.1", config.MQTT_PORT)
    c.loop_start()
    return c, seen


def test_over_real_mqtt(broker):
    c, seen = connect("dogru")
    assert wait(lambda: seen) and seen[0] is False
    time.sleep(.3)
    c.publish("yolizi/54-T/konum", json.dumps({"lat": LAT, "lon": LON}))
    c.publish("yolizi/54-T/gecis", raw(), qos=1)
    assert wait(lambda: len(seen) > 1) and seen[1]["durum"] == "islendi"
    s = broker.get("/api/canli").json()
    assert s["cihazlar"][0]["otobus"] == "54-T" and s["olaylar"][0]["tur"] == "tespit"
    c.loop_stop()


def test_wrong_password_refused(broker):
    c, seen = connect("yanlis")
    assert wait(lambda: seen) and seen[0] is True
    c.loop_stop()

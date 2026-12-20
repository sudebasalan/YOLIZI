import io
import json
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import genel, telefon, vision
from app.geo import offset

HERE = {"id": "telefon-bir", "lat": 40.75, "lon": 30.37, "dogruluk": 8, "genel": False}


@pytest.fixture
def phone(client, monkeypatch):
    """Model yerine sabit tespit; gizli adres elle verilir."""
    hits = [{"kutu": [100, 100, 300, 300], "guven": .8}]
    monkeypatch.setattr(vision, "available", lambda: {"cukur": True, "cop": False, "cizgi": False, "lamba": False})
    monkeypatch.setattr(vision, "detect", lambda img, kind: list(hits))
    monkeypatch.setattr(vision, "has", lambda name: name == "cukur")
    monkeypatch.setattr(genel, "available", lambda: False)
    monkeypatch.setattr(telefon, "SHAKE_WAIT", .05)
    monkeypatch.setattr(telefon.phones, "token", "gizli")
    monkeypatch.setattr(telefon.phones, "items", {})
    monkeypatch.setattr(telefon.phones, "worker", ThreadPoolExecutor(1))
    c = TestClient(telefon.app)
    buf = io.BytesIO()
    Image.fromarray(np.full((480, 640, 3), 140, np.uint8)).save(buf, "JPEG")

    class Phone:
        found = hits

        def start(self, **kw):
            return c.post("/gizli/basla", json={**HERE, **kw})

        def shoot(self, **kw):
            r = c.post("/gizli/kare", files={"kare": ("k.jpg", buf.getvalue())}, data={"veri": json.dumps({**HERE, **kw})})
            assert r.status_code == 200, r.text
            time.sleep(.25)
            return r.json()

        http = c

        def issues(self):
            return client.get("/api/state").json()["sorunlar"]
    return Phone()


def test_wrong_address_is_closed(phone, monkeypatch):
    assert phone.http.get("/gizli/").status_code == 200
    assert phone.http.get("/baska/").status_code == 404
    monkeypatch.setattr(telefon.phones, "token", "")
    assert phone.http.post("/gizli/basla", json=HERE).status_code == 404


def test_same_trip_counts_once_second_trip_confirms(phone):
    assert phone.start().json()["otobus"] == "54-TEL1"
    for _ in range(3):
        phone.shoot()
    items = phone.issues()
    assert len(items) == 1 and items[0]["durum"] == "aday" and items[0]["kaynaklar"] == ["telefon"]
    phone.start()
    phone.shoot()
    assert phone.issues()[0]["durum"] == "dogrulandi"


def test_moving_phone_reports_each_place(phone):
    phone.start()
    for metres in (0, 5, 80):
        lat, lon = offset(HERE["lat"], HERE["lon"], metres, 0)
        phone.shoot(lat=lat, lon=lon)
    assert len(phone.issues()) == 2


def test_poor_gps_is_not_mapped_but_stage_mode_is(phone):
    phone.start()
    assert phone.shoot(dogruluk=400)["konum"] is False
    assert phone.issues() == []
    assert phone.shoot(lat=None, lon=None, sahne=True)["konum"] is True
    assert len(phone.issues()) == 1


def test_weak_hit_needs_two_frames(phone):
    phone.found[0]["guven"] = .45
    phone.start()
    phone.shoot()
    assert phone.issues() == []
    phone.shoot()
    assert len(phone.issues()) == 1


def test_shake_is_attached(phone, monkeypatch):
    monkeypatch.setattr(telefon, "SHAKE_WAIT", .2)
    phone.start()
    phone.http.post("/gizli/kare", files={"kare": ("k.jpg", _jpg())}, data={"veri": json.dumps(HERE)})
    phone.http.post("/gizli/konum", json={**HERE, "sarsinti": .9})
    time.sleep(.5)
    assert phone.issues()[0]["gecmis"][0]["titresim"] == .9


def test_bad_frames_are_refused(phone):
    send = lambda f, v: phone.http.post("/gizli/kare", files={"kare": ("k", f)}, data={"veri": v}).status_code
    assert send(b"bozuk", json.dumps(HERE)) == 400
    assert send(_jpg(), "{}") == 422
    assert send(b"0" * (telefon.MAX_FRAME + 1), json.dumps(HERE)) == 413


def _jpg():
    b = io.BytesIO()
    Image.new("RGB", (640, 480), (140, 140, 140)).save(b, "JPEG")
    return b.getvalue()


def test_certificate_works():
    """Gerçek şifreli sunucu açılır, yanlış adres reddedilir."""
    import ssl
    import urllib.error
    import urllib.request
    if not telefon.addresses():
        pytest.skip("ağ yok")
    try:
        telefon.phones.start()
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        base = f"https://127.0.0.1:{telefon.phones.port}/"
        assert urllib.request.urlopen(base + telefon.phones.token + "/", context=ctx).status == 200
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "yanlis/", context=ctx)
    finally:
        telefon.phones.stop()


def test_computer_sees_only_blurred_last_frame(phone, client, monkeypatch):
    calls = []
    monkeypatch.setattr(vision, "anonymize", lambda img: (calls.append(1) or img, 0))
    phone.start()
    phone.shoot()
    assert client.get("/api/canli").json()["telefon"]["yayin"] == ["54-TEL1"]
    view = client.get("/api/telefon/goruntu?ad=54-TEL1").json()
    assert calls and view["kutular"][0]["tur"] == "cukur" and view["gorsel"].startswith("data:image/jpeg")
    assert client.get(f"/api/telefon/goruntu?ad=54-TEL1&sonra={view['n']}").status_code == 204
    assert client.get("/api/telefon/goruntu?ad=yok").status_code == 204
    monkeypatch.setattr(telefon, "VIEW_S", 0)
    assert client.get("/api/canli").json()["telefon"]["yayin"] == []
    assert client.get("/api/telefon/goruntu?ad=54-TEL1").status_code == 204


def test_general_result_is_shown_without_location(phone, monkeypatch):
    """İçeride GPS zayıfken bulunan çöp kaybolmasın: ekranda yazar, haritaya yazılmaz; konum gelince yazılır."""
    phone.found.clear()
    monkeypatch.setattr(genel, "available", lambda: True)
    monkeypatch.setattr(genel, "detect", lambda img, sev: ([{"tur": "cop", "kutu": [1, 1, 9, 9], "guven": .5, "siddet": 40}], {}))
    phone.start()
    phone.shoot(genel=True, dogruluk=900)
    r = phone.shoot(genel=True, dogruluk=900)
    assert r["gorulen"] == [{"tur": "cop", "guven": 50}] and r["konum"] is False
    assert phone.issues() == []
    phone.shoot(genel=True, sahne=True)
    assert [i["tur"] for i in phone.issues()] == ["cop"]


def test_wave_is_stored_and_shown(phone, monkeypatch):
    """Telefonun dalgası kayda girer; çukurdan önceki sarsıntı çukura yazılmaz."""
    monkeypatch.setattr(telefon, "SHAKE_WAIT", .3)
    phone.start()
    phone.http.post("/gizli/konum", json={**HERE, "dalga": [0.0] * 10 + [2.0] + [0.0] * 5})
    phone.http.post("/gizli/kare", files={"kare": ("k.jpg", _jpg())}, data={"veri": json.dumps(HERE)})
    time.sleep(.15)
    phone.http.post("/gizli/konum", json={**HERE, "dalga": [.02, -.8, .4]})
    time.sleep(.5)
    t = phone.issues()[0]["titresim"]
    assert t["tepe"] == .8 and t["temsili"] is False and t["sarsilan"] == 1 and len(t["dalga"]) == 70
    view = telefon.phones.look("54-TEL1", 0)
    assert 2.0 in view["dalga"] and -.8 in view["dalga"]


def test_quiet_wave_does_not_confirm(phone):
    phone.start()
    phone.http.post("/gizli/konum", json={**HERE, "dalga": [.05] * 20})
    phone.shoot()
    i = phone.issues()[0]
    assert i["gecmis"][0]["titresim"] is None
    assert phone.http.post("/gizli/konum", json={**HERE, "dalga": [99]}).status_code == 422


def test_own_model_needs_two_frames(phone, monkeypatch):
    """Gündüz çöpü kendi modelimiz her karede arar; tek karelik görüntü haritaya yazılmaz, kutusu hemen görünür."""
    trash = [{"kutu": [10, 10, 90, 90], "guven": .45}]
    monkeypatch.setattr(vision, "has", lambda name: True)
    monkeypatch.setattr(vision, "detect", lambda img, kind: list(trash) if kind == "cop" else [])
    phone.start()
    r = phone.shoot(genel=True, sahne=True)
    assert [k["tur"] for k in r["kutular"]] == ["cop"]
    assert phone.issues() == []
    phone.shoot(genel=True, sahne=True)
    assert [i["tur"] for i in phone.issues()] == ["cop"]

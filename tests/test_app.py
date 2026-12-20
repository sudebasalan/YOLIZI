import json
import io

import numpy as np
from PIL import Image

from app import scoring, vision
from app.geo import offset
from app.simulator import POINTS, ROUTE


def make_pass(i, obs=(), night=False, track=None):
    return {"pass_id": f"p{i}", "bus_id": "b", "line": "h", "timestamp": f"2026-12-{i:02d}T08:00:00", "night": night,
            "track": ROUTE if track is None else track, "observations": list(obs)}


def hole(dx=0, **kw):
    lat, lon, heading, _ = POINTS[0]
    lat, lon = offset(lat, lon, dx, 0)
    return {"type": "cukur", "lat": lat, "lon": lon, "heading": heading, "severity": 50, "confidence": .8, **kw}


def send(c, *a, **k):
    r = c.post("/api/passes", json=make_pass(*a, **k))
    assert r.status_code == 201, r.text
    return c.get("/api/state").json()["sorunlar"]


def test_near_merge_far_and_opposite_lane_separate(client):
    send(client, 1, [hole()])
    items = send(client, 2, [hole(6)])
    assert len(items) == 1 and items[0]["durum"] == "dogrulandi"
    assert len(send(client, 3, [hole(60)])) == 2
    opposite = hole()
    opposite["heading"] = (opposite["heading"] + 180) % 360
    assert len(send(client, 4, [opposite])) == 3


def test_duplicate_pass_rejected(client):
    send(client, 1, [hole()])
    assert client.post("/api/passes", json=make_pass(1, [hole()])).status_code == 409


def test_false_alarm_dropped(client):
    send(client, 1, [hole()])
    send(client, 2)
    assert send(client, 3)[0]["durum"] == "yanlis_alarm"


def test_repair_verified_and_night_pass_not_counted(client):
    send(client, 1, [hole()])
    i = send(client, 2, [hole()])[0]["id"]
    assert client.post(f"/api/issues/{i}/repair").status_code == 200
    assert client.post(f"/api/issues/{i}/repair").status_code == 409
    assert send(client, 3, night=True)[0]["temiz"] == 0
    assert send(client, 4)[0]["durum"] == "onarim_bildirildi"
    assert send(client, 5)[0]["durum"] == "cozuldu"
    assert send(client, 6, [hole()])[0]["durum"] == "dogrulandi"


def test_failed_repair_reopens(client):
    send(client, 1, [hole()])
    i = send(client, 2, [hole()])[0]["id"]
    client.post(f"/api/issues/{i}/repair")
    assert send(client, 3, [hole()])[0]["durum"] == "dogrulandi"


def test_bus_elsewhere_is_not_clean_pass(client):
    send(client, 1, [hole()])
    assert send(client, 2, track=ROUTE[:10])[0]["temiz"] == 0


def test_trend_and_priority():
    up = [("2026-12-01T00:00:00", 30), ("2026-12-08T00:00:00", 40), ("2026-12-15T00:00:00", 50)]
    assert abs(scoring.weekly_trend(up) - 10) < .01
    assert scoring.weekly_trend(up[:2]) is None
    grow, flat = (scoring.priority(50, s, 10, 40, [], .9)["puan"] for s in (10, 0))
    assert grow > flat
    top = scoring.priority(100, 50, 99, 999, [{"ad": "x", "mesafe": 1}], 1)
    assert top["puan"] == 100


def test_vibration_supports_pothole():
    o = {"confidence": .5, "vibration": None}
    c = [scoring.confidence([{**o, "vibration": v}], "cukur") for v in (.1, None, .8)]
    assert c[0] < c[1] < c[2]


def test_simulation_story(client):
    for _ in range(5):
        s = client.post("/api/sim/next").json()
    by = {(i["tur"], i["durum"]) for i in s["sorunlar"]}
    assert {t for t, _ in by} == {"cukur", "cop", "cizgi", "lamba"}
    assert ("cukur", "yanlis_alarm") in by
    top = s["sorunlar"][0]
    assert top["tur"] == "cukur" and top["egilim_ad"] == "Büyüyor"
    client.post(f"/api/issues/{top['id']}/repair")
    for _ in range(2):
        s = client.post("/api/sim/next").json()
    assert next(i for i in s["sorunlar"] if i["id"] == top["id"])["durum"] == "cozuldu"


def test_bad_inputs(client):
    assert client.post("/api/passes", json={}).status_code == 422
    assert client.post("/api/passes", json=make_pass(1, [hole(severity=500)])).status_code == 422
    assert client.post("/api/issues/999/repair").status_code == 404
    for body in (b"", b"resim degil"):
        assert client.post("/api/analyze", files={"file": ("a.jpg", body)}).status_code == 400


def test_analyze_without_model_is_honest(client, monkeypatch, tmp_path):
    monkeypatch.setattr(vision.C, "MODEL_DIR", tmp_path)
    b = io.BytesIO()
    Image.new("RGB", (200, 200), "gray").save(b, "JPEG")
    r = client.post("/api/analyze", files={"file": ("a.jpg", b.getvalue())}).json()
    assert r["tespitler"] == [] and not any(t["hazir"] for t in r["turler"].values())


def test_yolo_decode():
    out = np.zeros((1, 5, 3), np.float32)
    out[0, :, 0] = [320, 320, 100, 50, .9]
    out[0, :, 1] = [322, 320, 100, 50, .8]  # aynı nesne, elenmeli
    out[0, :, 2] = [100, 100, 20, 20, .1]
    f = vision.decode(out, [0], .5, (0, 80), (960, 1280))
    assert f == [{"kutu": [540, 430, 740, 530], "guven": .9}]


def test_general_rules(monkeypatch):
    """Çöp, çizgi ve lamba kuralları; model yerine hazır puanlar verilir."""
    from app import genel
    box = np.array([[100, 100, 200, 300]], float)

    def run(light, **conf):
        p = np.zeros((1, len(genel.PROMPTS)))
        for name, value in conf.items():
            p[0, getattr(genel, name)] = value
        monkeypatch.setattr(genel, "scores", lambda img: (p, box))
        found, notes = genel.detect(np.full((400, 400, 3), light, np.uint8), lambda b, s: 50)
        return [f["tur"] for f in found], notes

    assert run(150, PILE=0.5, BIN=0.2)[0] == ["cop"]
    assert run(150, PILE=0.5, BIN=0.6)[0] == []
    assert run(150, MARKING=0.5, WORN=0.5)[0] == ["cizgi"]
    assert run(150, MARKING=0.5, WORN=0.2)[0] == []
    assert run(30, LIGHT=0.5)[0] == ["lamba"]
    found, notes = run(150, LIGHT=0.5)
    assert found == [] and "Gündüz" in notes["lamba"]


def test_close_up_pothole_boxes_map_back_to_photo(monkeypatch):
    """Küçültülmüş üç kopyada bulunan aynı çukur, fotoğrafta tek kutu olur ve yeri kaymaz."""
    def fake(kind, blob):
        out = np.zeros((1, 9, 3), np.float32)
        for n, (side, x, y) in enumerate(vision.SMALL):
            out[0, :4, n] = x + side * .5, y + side * .25, side * .2, side * .1      # merkez ve boyut
            out[0, 8, n] = .3                                                        # tam boy eşiğinin altında
        return out
    monkeypatch.setattr(vision, "_run", fake)
    hits = vision.detect(np.zeros((400, 800, 3), np.uint8), "cukur")
    assert len(hits) == 1 and hits[0]["guven"] == .3
    assert all(abs(a - b) <= 3 for a, b in zip(hits[0]["kutu"], (320, 160, 480, 240)))


def test_issue_has_photo_place_and_simulated_wave(client):
    for _ in range(3):
        items = client.post("/api/sim/next").json()["sorunlar"]
    assert all(i["foto"] and i["foto"]["temsili"] and i["foto"]["kutular"] and i["yer"] for i in items)
    assert all(client.get(u).status_code == 200 for u in {i["foto"]["url"] for i in items})
    holes = [i for i in items if i["tur"] == "cukur"]
    assert all(i["titresim"]["temsili"] for i in holes) and not any(i["titresim"] for i in items if i["tur"] != "cukur")
    assert any(i["titresim"]["sarsilan"] for i in holes)
    false_alarm = [i for i in holes if i["guven"] < 45]
    assert all(i["titresim"]["tepe"] < i["titresim"]["esik"] for i in false_alarm)


def test_qgis_katmanlari(client, tmp_path, monkeypatch):
    """Katmanlar yazılır, QGIS yoksa bu söylenir ve dosyalar yine hazır olur."""
    from app import qgis
    monkeypatch.setattr(qgis, "FOLDER", tmp_path / "qgis")
    monkeypatch.setattr(qgis, "find", lambda: None)
    for _ in range(2):
        client.post("/api/sim/next")
    r = client.post("/api/qgis")
    qgis.bridge.stop()
    assert r.status_code == 404 and "bulunamadı" in r.json()["detail"]
    data = json.loads((tmp_path / "qgis" / "sorunlar.geojson").read_text(encoding="utf-8"))
    items = client.get("/api/state").json()["sorunlar"]
    assert len(data["features"]) == len(items) > 0
    first = data["features"][0]
    assert first["geometry"]["coordinates"] == [items[0]["lon"], items[0]["lat"]]
    assert first["properties"]["birim"] == items[0]["birim"]
    assert len(json.loads((tmp_path / "qgis" / "hatlar.geojson").read_text(encoding="utf-8"))["features"]) == 16
    assert qgis.export(tmp_path / "qgis") is False          # değişiklik yoksa dosyaya dokunulmaz
    client.post("/api/sim/next")
    assert qgis.export(tmp_path / "qgis") is True


def test_qgis_telefon_goruntusu_kapanista_silinir(tmp_path, monkeypatch):
    from app import fotolar, qgis
    name = fotolar.keep(np.full((60, 80, 3), 120, np.uint8), [{"tur": "cukur", "kutu": [5, 5, 40, 40], "guven": .8}])
    foto = fotolar.describe(name, "cukur")
    uri = qgis.photo({"foto": foto}, tmp_path)
    files = list((tmp_path / "foto").iterdir())
    assert uri.startswith("file:") and len(files) == 1 and files[0].name.startswith(qgis.OWN)
    qgis.clean(tmp_path)
    assert not list((tmp_path / "foto").iterdir())


def test_weak_pothole_needs_both_models(monkeypatch):
    """Yeni modelin kararsız kaldığı çukur, ancak eski model de aynı yeri gösterirse geçer."""
    old = []
    monkeypatch.setattr(vision, "has", lambda name: True)
    monkeypatch.setattr(vision, "road", lambda img: {"cukur": ([{"kutu": [10, 10, 60, 60], "guven": .3}], []), "cop": ([], []), "cizgi": ([], [])})
    monkeypatch.setattr(vision, "_full", lambda img, kind, limit: list(old))
    monkeypatch.setattr(vision, "_small", lambda img, kind, limit: [])
    img = np.zeros((100, 100, 3), np.uint8)
    assert vision.detect(img, "cukur") == []
    old.append({"kutu": [12, 12, 58, 62], "guven": .22})
    assert [h["guven"] for h in vision.detect(img, "cukur")] == [.3]
    old[0]["kutu"] = [70, 70, 95, 95]
    assert vision.detect(img, "cukur") == []


def test_3d_sehir_yerel_acilir(client):
    """3D şehir uygulamadan açılır; kütüphaneler internetten değil uygulamadan gelir."""
    page = client.get("/sehir/").text
    assert "kYenile()" in page and "three@" not in page and "leaflet@" not in page
    for path in ("three.module.js", "three.core.min.js", "jsm/postprocessing/UnrealBloomPass.js", "jsm/renderers/CSS2DRenderer.js"):
        assert client.get(f"/sehir/vendor/{path}").status_code == 200


def test_ayni_gundeki_olcumler_buyume_sayilmaz():
    assert scoring.weekly_trend([("2026-11-16T08:31:00", 50), ("2026-11-16T08:34:00", 60), ("2026-11-16T08:36:00", 70)]) is None
    assert scoring.weekly_trend([("2026-11-02T08:00:00", 50), ("2026-11-09T08:00:00", 55), ("2026-11-16T08:00:00", 60)]) == 5

"""Projenin çekirdeği: farklı geçişlerdeki tespitleri tek soruna bağlar ve yaşam döngüsünü yürütür.

aday -> dogrulandi -> onarim_bildirildi -> cozuldu
                  ^------ tekrar görülürse ------'
Aday, art arda temiz geçişlerde görülmezse yanlış alarm sayılır.
"""
import json
from datetime import datetime

from . import config as C
from . import fotolar, scoring, titresim
from .geo import angle_diff, distance, track_passes

OPEN = ("aday", "dogrulandi", "onarim_bildirildi")
PLACES = json.loads((C.ROOT / "data" / "places.json").read_text(encoding="utf-8"))
STOPS = json.loads((C.ROOT / "data" / "hatlar.json").read_text(encoding="utf-8"))["duraklar"]
STOP_MAX_M = 600


class DuplicatePass(Exception):
    pass


def _event(con, issue_id, ts, text):
    con.execute("INSERT INTO events(issue_id,ts,text) VALUES(?,?,?)", (issue_id, ts, text))


def _find_match(con, obs, used):
    """Aynı tür, yakın konum ve benzer yön. Çözülmüşler de aranır: sorun geri dönmüş olabilir."""
    best, best_d = None, C.TYPES[obs.type]["yaricap"]
    for row in con.execute("SELECT * FROM issues WHERE type=? AND status!='yanlis_alarm'", (obs.type,)):
        if row["id"] in used:
            continue
        if None not in (obs.heading, row["heading"]) and angle_diff(obs.heading, row["heading"]) > C.MAX_HEADING_DIFF:
            continue
        d = distance(obs.lat, obs.lon, row["lat"], row["lon"])
        if d <= best_d:
            best, best_d = row, d
    return best


def ingest(con, bus_pass):
    """Bir otobüs geçişini işler. Aynı geçiş iki kez gelirse ikinci kez sayılmaz."""
    ts = bus_pass.timestamp.isoformat()
    if con.execute("SELECT 1 FROM passes WHERE id=?", (bus_pass.pass_id,)).fetchone():
        raise DuplicatePass(bus_pass.pass_id)
    con.execute("INSERT INTO passes VALUES(?,?,?,?,?,?,?)",
                (bus_pass.pass_id, bus_pass.bus_id, bus_pass.line, bus_pass.daily_trips, ts, int(bus_pass.night), bus_pass.source))
    seen, created = set(), 0
    for obs in bus_pass.observations:
        match = _find_match(con, obs, seen)
        if match is None:
            issue_id = con.execute(
                "INSERT INTO issues(type,lat,lon,heading,status,first_seen,last_seen,trips) VALUES(?,?,?,?,'aday',?,?,?)",
                (obs.type, obs.lat, obs.lon, obs.heading, ts, ts, bus_pass.daily_trips)).lastrowid
            _event(con, issue_id, ts, "İlk kez görüldü")
            created += 1
        else:
            issue_id = match["id"]
        seen.add(issue_id)
        con.execute("INSERT INTO observations(issue_id,pass_id,ts,lat,lon,severity,confidence,vibration,source,photo,trace) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (issue_id, bus_pass.pass_id, ts, obs.lat, obs.lon, obs.severity, obs.confidence, obs.vibration, bus_pass.source, obs.photo,
                     json.dumps(obs.trace) if obs.trace else None))
        _after_seen(con, issue_id, ts)
    _after_missed(con, bus_pass, seen, ts)
    return {"tespit": len(bus_pass.observations), "yeni": created, "eslesen": len(seen) - created}


def _after_seen(con, issue_id, ts):
    issue = con.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone()
    rows = con.execute("SELECT lat,lon,confidence,pass_id FROM observations WHERE issue_id=?", (issue_id,)).fetchall()
    total = sum(r["confidence"] for r in rows) or None
    lat = sum(r["lat"] * r["confidence"] for r in rows) / total if total else issue["lat"]
    lon = sum(r["lon"] * r["confidence"] for r in rows) / total if total else issue["lon"]
    status = issue["status"]
    if status in ("onarim_bildirildi", "cozuldu"):
        _event(con, issue_id, ts, "Onarım bildirilmişti ama sorun tekrar görüldü"
               if status == "onarim_bildirildi" else "Çözülmüştü, yeniden ortaya çıktı")
        status = "dogrulandi"
    elif status == "aday" and len({r["pass_id"] for r in rows}) >= C.CONFIRM_PASSES:
        status = "dogrulandi"
        _event(con, issue_id, ts, f"{C.CONFIRM_PASSES} ayrı geçişte görüldü, doğrulandı")
    con.execute("UPDATE issues SET lat=?,lon=?,status=?,clean=0,last_seen=MAX(last_seen,?) WHERE id=?", (lat, lon, status, ts, issue_id))


def _after_missed(con, bus_pass, seen, ts):
    """Otobüs yanından geçti ama görmediyse temiz geçiş say. Lambaya yalnızca gece bakılır."""
    if len(bus_pass.track) < 2:
        return
    for row in con.execute(f"SELECT * FROM issues WHERE status IN ({','.join('?' * len(OPEN))})", OPEN).fetchall():
        if row["id"] in seen or C.TYPES[row["type"]]["gece"] != bus_pass.night:
            continue
        if not track_passes(bus_pass.track, row["lat"], row["lon"], row["heading"], C.PASS_CORRIDOR_M, C.MAX_HEADING_DIFF):
            continue
        clean, status = row["clean"] + 1, row["status"]
        if status == "onarim_bildirildi":
            _event(con, row["id"], ts, f"Temiz geçiş {clean}/{C.CLEAN_PASSES}")
        if clean >= C.CLEAN_PASSES:
            if status == "aday":
                status = "yanlis_alarm"
                _event(con, row["id"], ts, "Tekrar görülmedi, yanlış alarm olarak elendi")
            else:
                _event(con, row["id"], ts, "Onarım doğrulandı" if status == "onarim_bildirildi" else "Artık görülmüyor, kapatıldı")
                status = "cozuldu"
        con.execute("UPDATE issues SET clean=?,status=? WHERE id=?", (clean, status, row["id"]))


def report_repair(con, issue_id, ts):
    row = con.execute("SELECT status FROM issues WHERE id=?", (issue_id,)).fetchone()
    if row is None:
        return None
    if row["status"] != "dogrulandi":
        return False
    con.execute("UPDATE issues SET status='onarim_bildirildi',clean=0,reported_at=? WHERE id=?", (ts, issue_id))
    _event(con, issue_id, ts, "Ekip onarıldığını bildirdi, otobüs doğrulaması bekleniyor")
    return True


def now(con):
    """Saat, son geçişin zamanıdır; böylece simülasyonda da bekleme süresi doğru çıkar."""
    return con.execute("SELECT MAX(ts) t FROM passes").fetchone()["t"] or datetime.now().isoformat(timespec="seconds")


def nearest_stop(lat, lon):
    name, d = min(((s[0], distance(lat, lon, s[1], s[2])) for s in STOPS), key=lambda x: x[1])
    return {"durak": name, "mesafe": int(round(d, -1))} if d <= STOP_MAX_M else None


def describe(con, row, current):
    obs = [dict(o) for o in con.execute("SELECT * FROM observations WHERE issue_id=? ORDER BY ts,id", (row["id"],))]
    severity = scoring.current_severity([o["severity"] for o in obs])
    slope = scoring.weekly_trend([(o["ts"], o["severity"]) for o in obs])
    conf = scoring.confidence(obs, row["type"])
    days = max(0.0, (datetime.fromisoformat(current) - datetime.fromisoformat(row["first_seen"])).total_seconds() / 86400)
    seen_by = con.execute("SELECT p.line, MAX(p.trips) trips, MAX(p.source IN ('simulasyon','cihaz')) hat FROM observations o JOIN passes p ON p.id=o.pass_id"
                          " WHERE o.issue_id=? GROUP BY p.line ORDER BY p.line", (row["id"],)).fetchall()
    lines = [r["line"] for r in seen_by]
    trips = sum(r["trips"] for r in seen_by if r["hat"]) or row["trips"]      # yanından geçen bütün hatların seferleri
    photo = next((p for o in reversed(obs) if (p := fotolar.describe(o["photo"], row["type"]))), None)
    near = sorted(({**p, "mesafe": round(distance(row["lat"], row["lon"], p["lat"], p["lon"]))} for p in PLACES), key=lambda p: p["mesafe"])
    near = [p for p in near if p["mesafe"] <= C.SENSITIVE_RADIUS_M][:2]
    t = C.TYPES[row["type"]]
    return {
        "id": row["id"], "tur": row["type"], "tur_ad": t["ad"], "birim": t["birim"], "lat": row["lat"], "lon": row["lon"], "yon": row["heading"],
        "durum": row["status"], "temiz": row["clean"], "temiz_hedef": C.CLEAN_PASSES, "siddet": round(severity),
        "egilim": None if slope is None else round(slope, 1), "egilim_ad": scoring.trend_label(slope),
        "guven": round(conf * 100), "gun": round(days), "gecis": len(obs),
        "hatlar": lines, "sefer": trips, "yer": nearest_stop(row["lat"], row["lon"]), "foto": photo, "titresim": titresim.describe(obs) if row["type"] == "cukur" else None, "kaynaklar": sorted({o["source"] for o in obs}),
        **scoring.priority(severity, slope, days, trips, near, conf),
        "gecmis": [{"ts": o["ts"], "siddet": round(o["severity"]), "titresim": o["vibration"]} for o in obs],
        "olaylar": [dict(e) for e in con.execute("SELECT ts,text FROM events WHERE issue_id=? ORDER BY id DESC", (row["id"],))],
    }


def list_issues(con):
    current = now(con)
    items = [describe(con, r, current) for r in con.execute("SELECT * FROM issues")]
    order = {"dogrulandi": 0, "onarim_bildirildi": 1, "aday": 2, "cozuldu": 3, "yanlis_alarm": 4}
    return sorted(items, key=lambda i: (order[i["durum"]], -i["puan"]))

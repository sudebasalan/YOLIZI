"""Şiddet, eğilim ve gerekçeli öncelik puanı. Veritabanını bilmez; saf fonksiyonlardır."""
from datetime import datetime
from statistics import median

from . import config as C


def current_severity(values):
    """Tek kötü ölçüm sonucu bozmasın diye son üç ölçümün ortancası."""
    return float(median(values[-3:]))


def weekly_trend(points):
    """Theil-Sen eğimi (haftalık şiddet değişimi). points: [(iso zaman, şiddet)].
    En az 3 ölçüm ve 1 gün ara yoksa None: dakikalar içindeki ölçüm farkı büyüme değil, gürültüdür."""
    if len(points) < 3:
        return None
    data = [(datetime.fromisoformat(t).timestamp() / 604_800, s) for t, s in points]
    slopes = [(s2 - s1) / (t2 - t1)
              for i, (t1, s1) in enumerate(data) for t2, s2 in data[i + 1:] if t2 - t1 >= 1 / 7]
    return float(median(slopes)) if slopes else None


def trend_label(slope):
    if slope is None:
        return "Veri yetersiz"
    return "Büyüyor" if slope >= 2 else "Azalıyor" if slope <= -2 else "Sabit"


def confidence(observations, kind):
    """Bağımsız geçişler güveni artırır. Titreşim çukuru destekler; yokluğu
    yalnızca hafif düşürür, çünkü tekerlek çukura girmemiş olabilir."""
    miss = 1.0
    for o in observations:
        p = o["confidence"]
        if kind == "cukur" and o["vibration"] is not None:
            p = 1 - (1 - p) * 0.5 if o["vibration"] >= C.VIBRATION_G else p * 0.85
        miss *= 1 - min(p, 0.95) * 0.7
    return min(0.99, 1 - miss)


def priority(severity, slope, days_open, trips, places, conf):
    """Puanı ve her bileşenin katkısını döndürür ki karar açıklanabilsin."""
    ratio = {
        "siddet": severity / 100,
        "egilim": max(0.0, slope or 0.0) / C.TREND_FULL,
        "bekleme": days_open / C.WAIT_FULL_DAYS,
        "hat": trips / C.TRIPS_FULL,
        "hassas": 1.0 if places else 0.0,
    }
    raw = {k: min(1.0, max(0.0, v)) * C.WEIGHTS[k] for k, v in ratio.items()}
    factor = 0.6 + 0.4 * conf
    parts = {k: round(v * factor, 1) for k, v in raw.items()}
    reasons = []
    if severity >= 60:
        reasons.append("şiddeti yüksek")
    if slope is not None and slope >= 2:
        reasons.append(f"haftada yaklaşık {slope:.0f} puan büyüyor")
    if places:
        p = places[0]
        reasons.append(f"{p['ad']} yakınında ({p['mesafe']} m)")
    if days_open >= 7:
        reasons.append(f"{days_open:.0f} gündür açık")
    if trips >= 50:
        reasons.append(f"yanından günde {trips} sefer geçiyor")
    return {"puan": round(sum(parts.values())), "katkilar": parts, "gerekce": reasons or ["yeni kayıt, izleniyor"]}

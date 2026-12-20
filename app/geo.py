"""Kısa mesafeler için yeterli, düzlemsel coğrafi hesaplar."""
import math

M_LAT = 111_320.0


def to_xy(lat, lon, lat0, lon0):
    return (lon - lon0) * M_LAT * math.cos(math.radians(lat0)), (lat - lat0) * M_LAT


def distance(lat1, lon1, lat2, lon2):
    return math.hypot(*to_xy(lat2, lon2, lat1, lon1))


def offset(lat, lon, dx, dy):
    return lat + dy / M_LAT, lon + dx / (M_LAT * math.cos(math.radians(lat)))


def bearing(lat1, lon1, lat2, lon2):
    x, y = to_xy(lat2, lon2, lat1, lon1)
    return math.degrees(math.atan2(x, y)) % 360


def angle_diff(a, b):
    return abs((a - b + 180) % 360 - 180)


def track_passes(track, lat, lon, heading, corridor, max_angle):
    """Otobüs bu noktanın yakınından, aynı yönde geçti mi?"""
    for (a, b), (c, d) in zip(track, track[1:]):
        x1, y1 = to_xy(a, b, lat, lon)
        x2, y2 = to_xy(c, d, lat, lon)
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        if length == 0:
            continue
        t = max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length))
        if math.hypot(x1 + t * dx, y1 + t * dy) <= corridor:
            if heading is None or angle_diff(bearing(a, b, c, d), heading) <= max_angle:
                return True
    return False

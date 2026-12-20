"""Tüm eşikler tek yerde. Gizli anahtar gerekmez."""
import os
import sys
from pathlib import Path

# Exe olarak paketlenince dosyalar geçici klasöre açılır
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DB_PATH = os.getenv("YOLIZI_DB", str(ROOT / "yolizi-2.db"))
MODEL_DIR = Path(os.getenv("YOLIZI_MODEL_DIR", str(ROOT / "models")))

# Canlı cihazlar (canli.py). Port 0 ise kapalı. Sunucu boşsa uygulama kendi sunucusunu açar.
MQTT_PORT = int(os.getenv("YOLIZI_MQTT_PORT", "1883"))
MQTT_HOST = os.getenv("YOLIZI_MQTT_SUNUCU", "")
MQTT_PASSWORD = os.getenv("YOLIZI_MQTT_PAROLA", "")
MQTT_LAN = os.getenv("YOLIZI_MQTT_AG", "") == "1"         # ağdaki cihazlara aç; parola yoksa açılmaz
DEMO_CLOCK = os.getenv("YOLIZI_DEMO_SAAT", "1") == "1"    # canlı tespiti simülasyon takvimine yerleştir

# yarıçap: GPS hatasına karşı iki tespitin aynı sorun sayılacağı en büyük mesafe (m)
TYPES = {
    "cukur": {"ad": "Çukur", "birim": "Yol Bakım", "yaricap": 14, "gece": False},
    "cop": {"ad": "Taşmış çöp", "birim": "Temizlik İşleri", "yaricap": 16, "gece": False},
    "cizgi": {"ad": "Silinmiş çizgi", "birim": "Trafik İşaretleme", "yaricap": 25, "gece": False},
    "lamba": {"ad": "Bozuk lamba", "birim": "Aydınlatma", "yaricap": 16, "gece": True},
}

MAX_HEADING_DIFF = 60      # derece; karşı şeritteki sorunla karışmasın
PASS_CORRIDOR_M = 15       # otobüs bu kadar yakından geçtiyse noktayı görmüş sayılır
CONFIRM_PASSES = 2         # kaç farklı geçişte görülünce doğrulanır
CLEAN_PASSES = 2           # onarım / kapanış için art arda kaç temiz geçiş gerekir
VIBRATION_G = 0.35         # bunun üstü çukur sarsıntısı sayılır

# Öncelik puanının ağırlıkları (toplam 100)
WEIGHTS = {"siddet": 35, "egilim": 25, "bekleme": 15, "hat": 15, "hassas": 10}
TREND_FULL = 12.0          # haftada bu kadar şiddet artışı tam puan alır
WAIT_FULL_DAYS = 21
SENSITIVE_RADIUS_M = 250
TRIPS_FULL = 100           # sorunun yanından günde bu kadar sefer geçiyorsa tam puan
MAX_UPLOAD = 10 * 1024 * 1024

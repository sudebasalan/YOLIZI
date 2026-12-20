"""Yolİzi'yi kendi penceresinde açar. Exe bu dosyadan üretilir (paketle.ps1)."""
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

klasor = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Yolizi"
klasor.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLIZI_DB", str(klasor / "yolizi-2.db"))

import uvicorn  # noqa: E402

from app.main import app  # noqa: E402


def main() -> None:
    s = socket.socket()
    s.bind(("127.0.0.1", int(os.getenv("YOLIZI_PORT", "0"))))
    adres = f"http://127.0.0.1:{s.getsockname()[1]}/sehir/"  # belediyeye sunulan ekran; "/" tanıtım sitesini açar
    # Penceresiz exe'de konsol olmadığı için uvicorn'un kendi günlük ayarı kapalı
    sunucu = uvicorn.Server(uvicorn.Config(app, log_config=None))
    is_ = threading.Thread(target=sunucu.run, kwargs={"sockets": [s]}, daemon=True)
    is_.start()
    while not sunucu.started and is_.is_alive():
        time.sleep(0.05)
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window("Yolİzi", adres, width=1440, height=860, min_size=(900, 600), maximized=True)
        webview.start(gui="edgechromium")
    except Exception:  # WebView2 yoksa varsayılan tarayıcıda aç
        webbrowser.open(adres)
        is_.join()
    sunucu.should_exit = True
    is_.join(timeout=5)


if __name__ == "__main__":
    if "--cihaz" in sys.argv:  # "Canlı otobüs" düğmesi exe'yi cihaz olarak ikinci kez açar
        import cihaz

        cihaz.main(sys.argv[sys.argv.index("--cihaz") + 1:])
    else:
        main()

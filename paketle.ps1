# Tek dosyalık Yolizi.exe üretir: dist\Yolizi.exe
# Not: klasör yolu çok uzunsa Windows derlemeyi bozar; projeyi C:\yolizi gibi kısa bir yere koyun.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m venv .venv-exe
& .\.venv-exe\Scripts\python -m pip install -q -r requirements.txt pywebview==6.2.1 pyinstaller==6.22.3
& .\.venv-exe\Scripts\pyinstaller --noconfirm --onefile --windowed --name Yolizi --icon simge.ico `
  --add-data "static;static" --add-data "data;data" --add-data "models;models" `
  --add-data "tanitim;tanitim" --add-data "sehir;sehir" --collect-data cv2 --collect-all amqtt --collect-all onnxruntime --exclude-module pytest masaustu.py

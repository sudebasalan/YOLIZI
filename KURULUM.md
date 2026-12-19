# YOLİZİ: telefonu canlı cihaz olarak çalıştırma

## Dosyalar

- `index.html` 3D simülasyon ve web paneli.
- `cihaz/index.html` Telefon sayfası. Bu sayfa telefonu YOLİZİ cihazına çevirir.
- `cihaz/model/cukur.onnx` Kendi eğittiğimiz çukur tanıma modeli (YOLOv8n, 320 piksel, yaklaşık 12 MB).

## 1. Yayına alma (bir kez, yaklaşık 5 dakika)

Telefonda kamera ve sensörler yalnızca **https** adresinde açılır. En kolay yol GitHub Pages.

1. GitHub'da yeni bir **public** depo aç, adı `yolizi` olsun.
2. `index.html`, `cihaz/` klasörü ve bu dosyayı depoya yükle (Add file > Upload files, klasörü sürükle bırak).
3. Settings > Pages > Branch: `main` / `(root)` > Save.
4. 1 ila 2 dakika sonra adresler açılır:
   - Simülasyon: `https://KULLANICI.github.io/yolizi/`
   - Telefon: `https://KULLANICI.github.io/yolizi/cihaz/`

## 2. Demo sırası

1. Laptopta simülasyonu aç. Sol panelde **Canlı cihaz** bölümünde **Telefonu bağla**'ya bas. Oda kodu ve karekod çıkar.
2. Telefonla karekodu okut. Sayfa oda koduyla açılır. **Cihazı başlat**'a bas ve izinleri ver.
3. Kamerayı ekranda ya da kâğıtta duran bir çukur fotoğrafına tut. Telefonu kısa ve sert sars.
4. Laptopta şehirde yeşil bir telefon simgesi belirir. Çukur gerçek koordinatıyla haritaya düşer. Akışta "CANLI · imza doğru" satırı görünür.

## Notlar

- **Konum:** GPS, 3D şehrin alanındaysa (Adapazarı, Serdivan, Erenler, Esentepe) gerçek konum kullanılır. Değilse ya da izin verilmezse SAÜ Esentepe yakınında bir nokta kullanılır ve mesajda `konum_kaynak: varsayilan` yazar.
- **MQTT sunucusu:** Varsayılan olarak herkese açık `broker.hivemq.com` kullanılır. Oda kodu, başka kullanıcıların mesajlarıyla karışmayı önler. Salonun ağı bu sunucuyu engellerse iki sayfanın Ayarlar bölümüne `wss://broker.emqx.io:8084/mqtt` yaz.
- **İmza:** Her mesaj HMAC-SHA256 ile imzalanır ve bir sayaç taşır. İmzası tutmayan ya da sayacı eski olan mesaj reddedilir. Demoda anahtar oda kodundan türetilir. Gerçek üründe her cihaza ayrı, güvenli donanımda saklanan bir anahtar verilir.
- **Gizlilik:** Görüntü telefondan çıkmaz. Yüzler önizlemede MediaPipe yüz algılayıcıyla bulanıklaştırılır. Plaka bulanıklaştırma bu prototipte yok, sonraki sürümde eklenecek.
- **Claude önizlemesi:** Önizleme dış sunuculara bağlanamaz. Canlı cihaz yalnızca GitHub Pages adresinde ya da dosya bilgisayarda açıldığında çalışır.

## Rapor için kaynak ve lisans beyanı

- Çukur veri seti: jaygala24/pothole-detection, 1.243 görüntü, MIT lisansı.
- Taşan çöp veri seti: Garbage Bin Status (GBS), Liwen Yang, Zenodo, DOI 10.5281/zenodo.14711706, CC BY 4.0. "overflow" etiketli 1.300 ve yalnız normal konteyner içeren 400 görüntü kullanıldı (atıf zorunlu).
- Model iki sınıflıdır: çukur ve taşan çöp. Silik yol çizgisi yapay zekâ modeli değildir: telefonda kural tabanlı görüntü işleme ile çizgi kontrastı ölçülür (şerit parlaklığı / asfalt parlaklığı). Açık bir silik çizgi veri setine (RDD2020) bu ortamdan erişilemedi; raporda bu sınır açıkça yazılmalı.
- Otobüs hatları: Sakarya Büyükşehir Belediyesi ulaşım verisi (ulasim.sakarya.bel.tr sayfasının kullandığı herkese açık uç noktalar), 19 Aralık 2026'da çekildi. Simülasyonda 18 merkez hattı, haritadaki kısımlarıyla kullanılır. Ham veri depoda `hat-verisi` dalında.
- Model mimarisi ve eğitim aracı: Ultralytics YOLOv8n, AGPL-3.0 lisansı. Eğitilen model de bu lisansla açık kaynak paylaşılmalıdır.
- Tarayıcıda çalıştırma: ONNX Runtime Web (MIT). Yüz algılama: MediaPipe (Apache-2.0). MQTT istemcisi: mqtt.js (MIT).
- Harita verisi: Overture Maps / OpenStreetMap katkıcıları (ODbL).
- Kodun bir kısmı yapay zekâ (Claude) desteğiyle yazıldı.

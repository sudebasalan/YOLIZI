# Yolİzi

Belediye otobüslerine ve çöp kamyonlarına takılan cihazdan gelen tespitlerle çukur, taşmış çöp, silinmiş çizgi ve bozuk lambaları haritada izler; büyüyeni öne alır, onarımı sonraki geçişlerde doğrular.

NEXT WAVE ’27, Tema 02: Akıllı Şehirler ve Afet Teknolojileri. Partner şirket: IoT Dünyası.

**Nasıl çalışır?** Kamera, titreşim ve GPS → araçtaki analiz → MQTT ya da REST → eşleştirme ve öncelik puanı → 3D Sakarya, harita ve QGIS → onarım → sonraki geçişte doğrulama.

Takım: **3 FAZ**: Arif Çağatay Coşkun (kaptan, Backend / AI), Sude Başalan (Frontend / UI), Ermiya Ceyhan (Veri / Test).

## Canlı demo (kurulum gerekmez)

**Buradan başlayın:** https://sudebasalan.github.io/YOLIZI/tanitim/

| Sıra | Ne | Adres |
|---|---|---|
| 1 | **Tanıtım sitesi ve video** (canlı demo girişi; “Simülasyonu aç” düğmesi 2. adrese götürür) | https://sudebasalan.github.io/YOLIZI/tanitim/ |
| 2 | **3D Sakarya simülasyonu** ve web paneli | https://sudebasalan.github.io/YOLIZI/ |
| 3 | Telefon cihaz sayfası (kamera + model + titreşim + GPS; simülasyondaki karekodla açılır) | https://sudebasalan.github.io/YOLIZI/cihaz/ |

- Simülasyon tek dosyadır (`index.html`) ve internetsiz de açılır. Sol paneldeki **Canlı cihaz › Telefonu bağla** bir karekod gösterir; telefon okutunca `cihaz/` sayfası açılır ve bulduğu sorun HMAC-SHA256 imzalı MQTT mesajıyla simülasyona düşer. Ayrıntılar: [KURULUM.md](KURULUM.md).
- Telefon sayfasındaki model, takımın eğittiği YOLOv8s'nin 416 piksellik kopyasıdır (`cihaz/model/yolizi.onnx`; çukur, taşmış çöp, silinmiş çizgi) ve tarayıcıda ONNX Runtime Web ile çalışır. Görüntü telefondan çıkmaz.
- Simülasyonda dolaşan araçlar ve sorunların yerleri **simülasyondur** ve ekranda böyle etiketlenir. 18 otobüs hattının güzergâhı Sakarya Büyükşehir Belediyesinin herkese açık ulaşım verisinden alındı (ham veri `hat-verisi` dalında).
- GitHub Pages yalnız durağan sayfaları çalıştırır. Kayıt veritabanı, REST API, QGIS çıktısı ve 38 otomatik test aşağıdaki Python uygulamasındadır; bilgisayarda çalıştırılır.

## Depo yapısı

| Klasör / dosya | İçerik |
|---|---|
| `index.html` | 3D Sakarya simülasyonu ve web paneli (Three.js, Leaflet) |
| `cihaz/` | Telefon cihaz sayfası ve modeli |
| `tanitim/` | Tanıtım sitesi ve videosu |
| `app/`, `tests/`, `cihaz.py` | Python uygulaması (FastAPI, MQTT, SQLite) ve testleri |
| `sehir/` | Simülasyonun uygulamaya bağlanmış kopyası (`http://localhost:8000/sehir/`) |
| `models/` | Uygulamanın modelleri; `yolizi.pt` eğitilmiş asıl model (AGPL-3.0) |
| `egitim/` | Model eğitim betikleri |
| `.env.example` | Ortam değişkenleri; kodda gizli anahtar yoktur |

## Kurulum (Windows, Python 3.12)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

http://localhost:8000 tanıtım sitesini açar; asıl ekran http://localhost:8000/sehir/ (3D Sakarya). Lamba modeli boyutu nedeniyle depoda yoktur; [Modeller](#modeller) bölümündeki adresten `models/` klasörüne koyun, yoksa yalnız lamba tespiti kapalı kalır. Testler: `.venv\Scripts\python -m pytest`

**Kurulumsuz:** yukarıdaki [Canlı demo](#canlı-demo-kurulum-gerekmez) adresleri. Ortam değişkenleri için `.env.example` dosyasına bakın; hiçbiri zorunlu değildir.

## Neresi gerçek, neresi simülasyon?

- **Gerçek hesap:** eşleştirme, eğilim, öncelik puanı, yanlış alarm eleme, onarım doğrulama, yüz/plaka bulanıklaştırma.
- **Gerçek hat bilgisi:** 8 hattın adı, güzergâhı, 723 durak ve hafta içi sefer sayıları SAKUS'un herkese açık sayfalarından 19.12.2026'da alındı ve `data/hatlar.json` içine kondu. Canlı bağlantı değildir.
- **Simülasyon:** araç numaraları, 16 otobüsün geçişleri, sorunlar ve yerleri (`app/simulator.py`). Sorun fotoğrafları temsilîdir, o noktada çekilmedi; üstlerindeki kutular modelin gerçek sonucudur. Simülasyondaki titreşim dalgası da üretilmiştir (`app/titresim.py`).
- **Telefonla bulunan sorun:** fotoğraf ve titreşim dalgası telefonun kendisinden gelir. Fotoğraf yalnız bellekte durur, uygulama kapanınca silinir.
- **Fotoğraf tespiti:** çukur için `models/pothole.onnx` ve `models/yolizi.onnx`, çöp ve çizgi için `models/yolizi.onnx`, lamba için `models/owlv2.onnx` gerekir (aşağıda). Model yoksa uygulama bunu açıkça söyler, sonuç uydurmaz.

## Canlı otobüs (MQTT)

Uygulama açılırken kendi MQTT sunucusunu da başlatır (`127.0.0.1:1883`). Otobüsteki cihazı `cihaz.py` temsil eder: görüntüyü kendi içinde çukur modeliyle inceler, merkeze **fotoğraf değil** yalnız sonuç ve konum yollar. Cihazın konumu bir hat üzerinde yürütülür; gerçek kurulumda GPS'ten okunur.

Çalıştırmak için:

```powershell
.venv\Scripts\python cihaz.py
.venv\Scripts\python cihaz.py --kamera 0
```

İlk turda çukur "aday" olur, ikinci turda doğrulanır. Konular:

| Konu | Yön | İçerik |
|---|---|---|
| `yolizi/<otobüs>/konum` | cihazdan merkeze | `{"lat": .., "lon": ..}` |
| `yolizi/<otobüs>/gecis` | cihazdan merkeze | Tespitler; `POST /api/passes` ile aynı JSON |
| `yolizi/<otobüs>/sonuc` | merkezden cihaza | Kaydın nasıl işlendiği |

Başka bir bilgisayardaki cihazı bağlamak için merkezde `YOLIZI_MQTT_AG=1` ve `YOLIZI_MQTT_PAROLA` verin, cihazda `--sunucu <merkezin adresi> --parola ...` kullanın. Parola yoksa ağa açılmaz. `YOLIZI_MQTT_PORT` kapıyı değiştirir, `0` MQTT'yi kapatır; `YOLIZI_MQTT_SUNUCU` dışarıdaki bir MQTT sunucusuna bağlanır.

## Telefonu otobüs yapmak

3D Sakarya ekranındaki **Telefonu bağla** düğmesi bir QR kod gösterir. Telefon aynı Wi-Fi'dayken okutulur; uygulama yüklenmez. Kamera, GPS ve titreşim telefonun tarayıcısından gelir.

- Çukura her karede, çöp ve çizgiye gündüz her karede bakılır. Lambaya ve daha zor çöp/çizgi örneklerine OWLv2 yaklaşık 12 saniyede bir bakar.
- Görülen sorun telefonda ve bilgisayarda büyük yazılır; konum zayıfsa haritaya yazılmaz ve bu da ekranda söylenir.
- Her "Başlat" yeni bir geçiştir. Aynı geçişte aynı yer bir kez bildirilir; doğrulama için ikinci geçiş gerekir.
- GPS hatası 60 metreyi aşarsa tespit haritaya yazılmaz. Salonda "Sabit nokta" seçilebilir; bu gerçek konum değildir.
- Çukur görülünce 1 saniye öncesi ile 2,5 saniye sonrasının titreşim dalgası kayda eklenir. Sarsıntı (`VIBRATION_G`, 0,35 g) tespit güvenini artırır; tek başına çukur sayılmaz, kasis de sarsar. Aracın kendi sallantısı sürekli ve küçüktür, eşiğin altında kalır.
- Eşik gerçek araçta henüz ayarlanmadı; otobüs ve çöp kamyonu için ayrı ölçülmelidir.
- Kareler telefondan bu bilgisayara şifreli gider ve bellekte kalır; yalnız “QGIS'te aç” kullanılırsa sorun bulunan kare bulanık hâlde QGIS klasörüne yazılır, Yolİzi kapanınca silinir. Buradaki yöntem `cihaz.py`'den farklıdır; orada görüntü cihazdan hiç çıkmaz.
- Telefonun gördüğü, 3D ekrandaki pencerede saniyede yaklaşık bir kare gösterilir. Yalnız son kare bellekte tutulur; gösterilmeden önce yüz ve plaka bulanıklaştırılır (hepsini yakalamayabilir).
- Bağlantı yalnız düğmeye basınca açılır, gizli adresi bilmeyen giremez. Sertifikayı bilgisayar kendi ürettiği için telefon bir kez uyarır. `YOLIZI_TELEFON_PORT` kapıyı değiştirir (varsayılan 8443).

## 3D şehir

`/sehir/` adresinde Sakarya'nın üç boyutlu modeli açılır. Takım arkadaşımızın ayrı yaptığı simülasyondur; `sehir_birlestir.py` onu uygulamaya bağlar (`sehir/kopru.js`).

- Uygulamadaki açık kayıtlar koordinatına en yakın yola yerleşir; fotoğraf, titreşim, puan ve onarım bilgisi aynıdır. "Onarıldı bildir" iki ekranda da işler.
- Telefonla bulunan sorun birkaç saniyede burada da görünür. 3D alan Adapazarı, Serdivan, Erenler ve Esentepe'yi kapsar; dışındaki kayıtlar sayılır ama çizilmez.
- Şehirde dolaşan araçlar simülasyondur. Web panelindeki konteyner, analitik ve cihaz sekmeleri de simülasyon verisi gösterir.
- `?kip=serbest`, arkadaşımızın özgün simülasyonunu açar: sorun ekleme, yol kapatma, sahte cihaz saldırısı.
- Yeni sürüm gelirse: `python sehir_birlestir.py <index.html> <node_modules/three>`

## Modeller

| Dosya | Ne arar | Kaynak |
|---|---|---|
| `models/yolizi.onnx` | Çukur, taşmış çöp, silinmiş çizgi | Takımın eğittiği YOLOv8s |
| `models/pothole.onnx` | Çukur | [Hazır YOLOv8s](https://huggingface.co/vinothvikas1987/pothole-detection-yolov8), `best.onnx` |
| `cihaz/model/yolizi.onnx` (aynısı `sehir/cihaz/model/`) | Telefon sayfası: çukur, taşmış çöp, silinmiş çizgi | Aynı modelin 416 piksellik kopyası |
| `models/owlv2.onnx` | Lamba; yedek olarak çöp ve çizgi | [OWLv2](https://huggingface.co/Xenova/owlv2-base-patch16-ensemble), `onnx/model_quantized.onnx` |

**Kendi modelimiz:** 9.756 eğitim, 1.754 ayar, 1.669 sınav fotoğrafı; 32 tur, 640 piksel, ayar setinde mAP50 0,54. Veri: [RDD2022](https://huggingface.co/datasets/ashmeera/rdd2022-yolo) Japonya ve Hindistan yolları, [potholes_garbage](https://huggingface.co/datasets/tuklu/potholes_garbage), Garbage Bin Status (Liwen Yang, [Zenodo](https://doi.org/10.5281/zenodo.14711706), CC BY 4.0).

**Çukur kararı:** İki model birlikte bakar. Kare bir tam boyda, bir de üç küçük boyda aranır; zayıf tespiti ancak iki model de görürse kabul edilir. Dizüstü işlemcisinde çukur, çöp ve çizgi için kare başına yaklaşık 0,6 saniye sürer.

### Ölçüm

| Sınav | Bulduğu | Yanlış alarm |
|---|---|---|
| Çukur, araçtan çekilmiş 700 fotoğraf | 173'te 145 (%84) | 527'de 13 (%2,5) |
| Çukur, yakından | 36'da 35 | 50 yol ve rögar kapağı fotoğrafında 11 |
| Çukur, ekrandan çekilmiş | 36'da 33 | 50'de 5 |
| Taşmış çöp (yalnız kendi modelimiz) | 21'de 19 | |
| Silinmiş çizgi (yalnız kendi modelimiz) | %81, Japonya ve Hindistan yolları | %16 |
| Sönük lamba (OWLv2) | 4'te 2, deneme sürümü | |

Eşikler aynı fotoğraflara bakılarak seçildi ve hazır çukur modeli bu fotoğrafların bir kısmını eğitimde görmüş olabilir; sahada sonuç daha düşük çıkabilir. Sönük lamba fotoğrafı bulunamadığı için yanan lambalar bilgisayarda söndürüldü. Çizgi yalnız gündüz, lamba yalnız gece değerlendirilir.

Lisanslar: Ultralytics YOLOv8 AGPL-3.0; hazır çukur modelinin sayfasında Apache 2.0, dosyasında AGPL-3.0 yazar.

## Araçtaki cihaz

Tasarım aşamasındadır, henüz kurulmadı; bugünkü demoda yerini telefon tutar. Kamera Stereolabs ZED X One GS, bilgisayar NVIDIA Jetson Orin Nano Super. Titreşimi kameranın dahili sensörü ölçer, Jetson değerlendirir. Güç aracın 24 V hattından gelir, kontak açılınca cihaz çalışır. Konum ve internet aracın mevcut sistemindendir. Araç başına ön maliyet 69.000 TL. Devre şeması tanıtım sitesindedir.

## Yapı

| Dosya | Görev |
|---|---|
| `app/tracking.py` | Tespitleri tek soruna bağlama, durum geçişleri |
| `app/scoring.py` | Şiddet, eğilim, güven, öncelik puanı |
| `app/simulator.py` | Gürültülü otobüs geçişleri üretme |
| `app/canli.py` | MQTT sunucusu ve canlı cihaz mesajları |
| `app/telefon.py`, `static/telefon.html` | Telefon kamerası bağlantısı |
| `app/titresim.py` | Çukurun titreşim dalgası |
| `app/fotolar.py`, `static/sorun/` | Sorun fotoğrafları ve künyeleri |
| `cihaz.py` | Otobüsteki cihaz programı |
| `app/vision.py` | Bulanıklaştırma ve çukur tespiti |
| `app/genel.py` | Çöp, çizgi ve lamba tespiti |
| `app/main.py` | API; otobüs girişi `POST /api/passes`, çıktı `GET /api/export` (GeoJSON) |
| `app/qgis.py` | Kayıtları QGIS'te açar: katmanları `%LOCALAPPDATA%\Yolizi\qgis` klasörüne yazar, kayıtlar değiştikçe yeniler. Tek yönlüdür; telefon görüntüleri bulanık yazılır, kapanışta silinir |
| `sehir/cihaz/` | Tarayıcıda çalışan telefon cihazı (MQTT, imzalı mesaj) |
| `egitim/` | Modelin eğitim betikleri |
| `sehir/`, `sehir_birlestir.py` | 3D şehir, kayıt köprüsü ve birleştirici |
| `qgis_proje.py`, `qgis_sehir.py` | Hazır QGIS projesini ve şehir katmanlarını (bina, yol, yeşil alan, su) `data/qgis/` içine üretir; QGIS 3.44 ile denendi |
| `app/config.py` | Bütün eşikler ve ağırlıklar |

## Bilinen sınırlar

- Şiddet, kutu alanından gelen kaba bir göstergedir; santimetre ölçmez.
- Bulanıklaştırma klasik yöntemle yapılır, her yüzü veya plakayı yakalamayabilir.
- Yakından çekilen rögar kapağı çukur sanılabiliyor.
- Sakarya sokaklarında doğruluk ölçülmedi.
- 3D ekranın panelindeki harita altlığı internet ister; 3D şehir ve QGIS'teki şehir katmanları istemez.

Arayüz tasarımı hazırlanırken [awesome-design-md](https://github.com/VoltAgent/awesome-design-md) deposundaki Uber, IBM ve Palantir incelemelerinden yararlanıldı.

Harita, yol ve okul/hastane verisi: © OpenStreetMap katkıcıları (ODbL). Hat ve durak bilgisi: SAKUS, Sakarya Büyükşehir Belediyesi.

Sorun fotoğrafları (Wikimedia Commons; küçültüldü, yüz ve plakalar bulanıklaştırıldı): [cukur-0](https://commons.wikimedia.org/wiki/File:%C3%87amda%C4%9F%C4%B1-2.jpg) Acar54, CC BY-SA 4.0; [cukur-1](https://commons.wikimedia.org/wiki/File:Baches_sam.png) Samuel perez galvan 324290051, CC BY 4.0; [cukur-2](https://commons.wikimedia.org/wiki/File:Pot_holes.webp) Wikideas1, CC0; [cukur-3](https://commons.wikimedia.org/wiki/File:Bache_de_calle_de_Milpa_Alta.jpg) Aletsssss, CC BY 4.0; [cukur-4](https://commons.wikimedia.org/wiki/File:Bache_ENP1.jpg) Anonim, CC0; [cukur-5](https://commons.wikimedia.org/wiki/File:Lcb-1.jpg) Wrleo, CC BY-SA 4.0; [cukur-6](https://commons.wikimedia.org/wiki/File:Aicp_-_1.jpg) Flp cp, CC BY-SA 4.0; [cukur-7](https://commons.wikimedia.org/wiki/File:Bache_peque%C3%B1o_1.jpg) Nalilanii, CC BY 4.0; [cukur-8](https://commons.wikimedia.org/wiki/File:Bache_ENP_1.jpg) Señor Cobaya, CC BY 4.0; [cukur-9](https://commons.wikimedia.org/wiki/File:Bache_en_Coyoacan.jpg) Msofiaa, CC BY 4.0; [cop-1](https://commons.wikimedia.org/wiki/File:Overflowing_litter_bin_at_Holdingham,_Sleaford,_Lincolnshire.jpg) Ian Paterson, CC BY-SA 2.0; [cop-2](https://commons.wikimedia.org/wiki/File:Litter_bin_rubbish_Tottenham,_London,_England_1.jpg) Acabashi, CC BY-SA 4.0; [cop-3](https://commons.wikimedia.org/wiki/File:Piled_up_rubbish,_Hutcheson_Street_-_geograph.org.uk_-_7967846.jpg) Richard Webb, CC BY-SA 2.0; [cop-4](https://commons.wikimedia.org/wiki/File:Overflowing_Bin_Talpiot_01.jpg) SuperJew, CC BY-SA 3.0; [cop-5](https://commons.wikimedia.org/wiki/File:Litter_bin_rubbish_Lordship_Lane_Tottenham,_London,_England_1.jpg) Acabashi, CC BY-SA 4.0; [cop-6](https://commons.wikimedia.org/wiki/File:20130613_Budapest_05.jpg) Mark Ahsmann, CC BY-SA 3.0; [cizgi-1](https://commons.wikimedia.org/wiki/File:Fading_road_crossing_in_Park_View_Road_N17.jpg) Alan Stanton, CC BY-SA 2.0; [cizgi-2](https://commons.wikimedia.org/wiki/File:Worn-out_allow.jpg) 運動会プロテインパワー, CC BY-SA 4.0; [cizgi-3](https://commons.wikimedia.org/wiki/File:Pgfy-1.jpg) Mangoasado4355, CC BY-SA 4.0; [lamba-1](https://commons.wikimedia.org/wiki/File:Esztergom_by_night_01_-_Simor_J%C3%A1nos_utca.jpg) Pudelek, CC BY-SA 4.0 (ışığı bilgisayarda söndürüldü); [lamba-2](https://commons.wikimedia.org/wiki/File:Night-time_excavation_and_road_preparation_works_at_Chatham_Waterfront_Bus_Station_showing_JCB_wheeled_loader,_workers_and_road_closure_on_Globe_Lane,_Chatham,_Kent,_England.jpg) OathOn, CC BY-SA 4.0 (ışığı bilgisayarda söndürüldü).

## Tanıtım sitesi, video ve Windows uygulaması

| Parça | Nerede | Nasıl açılır |
|---|---|---|
| Tanıtım sitesi | `tanitim/` | `http://localhost:8000/tanitim/` |
| 3D şehir | `sehir/` | `http://localhost:8000/sehir/` |
| Tanıtım videosu | `tanitim/yolizi-tanitim.mp4` | Tanıtım sitesinin Video bölümü |
| Windows uygulaması | `paketle.ps1` üretir | `dist/Yolizi.exe` çift tık |

- Exe, aynı uygulamayı Edge WebView2 penceresinde açar. Python kurulu olması gerekmez. Harita karoları internetten gelir; kayıtlar `%LOCALAPPDATA%\Yolizi` içinde `yolizi-2.db` dosyasında durur.
- Tanıtım sitesini yeniden derlemek için `tanitim/kaynak` içinde `npm install` ve `npm run build`.
- Sitedeki geçişler simülasyon çıktısıdır. 3B sahnede yollar ve 1107 bina OpenStreetMap'ten alınmıştır (ODbL); haritada binası olmayan yerlerdeki evler, ağaçlar ve titreşim sinyali temsilîdir.
- 3D şehrin yolları ve binaları Overture Maps / OpenStreetMap verisidir (ODbL); 18 hattın güzergâhı Sakarya Büyükşehir Belediyesinin herkese açık ulaşım sayfasından alındı.
- Kodun, tasarımın ve metinlerin bir kısmı yapay zekâ (Claude) desteğiyle hazırlandı.
- Üçüncü taraf: Three.js (MIT), Leaflet (BSD-2), Barlow (OFL), pywebview (BSD-3), amqtt (MIT), paho-mqtt (EPL/EDL), PyInstaller.

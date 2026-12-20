"""Takım arkadaşının 3D Sakarya simülasyonunu Yolİzi'ye bağlar: kütüphaneleri yerelden verir, kayıt köprüsünü (sehir/kopru.js) ekler.

Kullanım: python sehir_birlestir.py <arkadaşın index.html dosyası> <node_modules/three klasörü>
"""
import re
import shutil
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent / "sehir"
EKLER = ["controls/OrbitControls.js", "renderers/CSS2DRenderer.js", "math/ColorSpaces.js", "shaders/CopyShader.js", "shaders/LuminosityHighPassShader.js", "shaders/OutputShader.js",
         *(f"postprocessing/{n}.js" for n in ("EffectComposer", "RenderPass", "UnrealBloomPass", "OutputPass", "Pass", "ShaderPass", "MaskPass"))]

KUTU = """<div id="ky"><h3>Yolİzi kayıtları</h3>
  <div class="lvR"><b id="kySay">Kayıtlar alınıyor…</b><span id="kySt" class="lvP">bağlanıyor</span></div>
  <button id="kyGit" class="lvBtn">Otobüsleri gönder</button>
  <button id="kyTel" class="lvBtn">Telefonu bağla</button><div id="kyQr"></div>
  <p class="lvL">Telefon aynı Wi-Fi’da olmalı. Bulduğu sorun haritaya düşer.</p>
  <a class="kyA" href="../tanitim/">Tanıtım sitesi</a><a class="kyA" href="?kip=serbest">Serbest simülasyonu aç</a></div>
  <a class="kyA kyS" href="?">Yolİzi kayıtlarına dön</a>
"""
STIL = """
#ky .lvR b{font-weight:500;flex:1}.kyA{display:block;margin-top:8px;color:var(--cy);font-weight:600}
body:not(.kayit) #ky,body.kayit .kyS,body.kayit .canliCihaz,body.kayit .yalnizSim,body.kayit #tools .grp:nth-child(2),body.kayit [data-tool=erase]{display:none}
body:not(.kayit) .kySon{display:none}body.story #ky{display:none}
.kfoto{position:relative;margin:10px 0 4px;border-radius:10px;overflow:hidden;max-height:230px}.kfoto img,.kfoto svg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.kfoto svg{object-fit:unset}.kfoto rect{fill:none;stroke:#fff;stroke-width:6}
.kdalga{margin:8px 0}.kdalga svg{width:100%;height:44px;display:block}.kdalga span{font-size:13px;color:var(--mut)}
body.kayit #kpi span:nth-child(3),body.kayit .stats .st:nth-child(7),body.kayit .stats .st:nth-child(8),body.kayit .stats .st:nth-child(10),body.kayit .stats .st:nth-child(3),body.kayit .stats .st:nth-child(6){display:none}
#card{max-height:calc(100vh - 290px);overflow:auto}.kfoto{max-height:170px;width:100%}.kfoto img{object-fit:contain!important;background:#1d2330}.kfoto svg{background:none}
</style>"""


def main(kaynak, three):
    s = Path(kaynak).read_text(encoding="utf-8")

    def d(a, b, kac=1):
        nonlocal s
        if s.count(a) != kac:
            sys.exit(f"{s.count(a)} kez bulundu, {kac} bekleniyordu: {a[:80]}")
        s = s.replace(a, b)

    # yerel kütüphaneler: uygulama internetsiz de açılır
    s = re.sub(r'<link rel="preconnect"[^>]*>\s*', "", s)
    s = re.sub(r'<link href="https://fonts[^>]*>', '<link rel="stylesheet" href="../static/vendor/fonts.css">', s)
    s = s.replace("'Hanken Grotesk'", "Barlow")
    d("https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js", "./vendor/three.module.js")
    d("https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/", "./vendor/jsm/")
    d("https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css", "../static/vendor/leaflet.css")
    d("https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js", "../static/vendor/leaflet.js")
    d("--cy:#e8532e;--acr:232,83,46", "--cy:#157a3c;--acr:22,163,74")
    s = s.replace('YOL<b>İZİ</b>', 'Yol<b>İzi</b>')
    s = s.replace("</style>", STIL, 1)
    d("https://panel.yolizi.app/", "Yolİzi / ")

    s = s.replace("YOLİZİ", "Yolİzi")
    for eski, yeni in (("col: 0xff4d6d},\n  garbage", "col: 0xff5a3c},\n  garbage"), ("birim: 'Temizlik İşleri', col: 0x3ddc97", "birim: 'Temizlik İşleri', col: 0xd9a520"),
                       ("birim: 'Aydınlatma', col: 0xffd27a", "birim: 'Aydınlatma', col: 0xb26bff"), ("birim: 'Yol Bakım', col: 0x9aa7b8", "birim: 'Yol Bakım', col: 0x4c8dff")):
        d(eski, yeni)      # sorun türü renkleri ana ekranla aynı ailede
    s = s.replace('style="--c:#ff4d6d"><i></i>Çukur', 'style="--c:#ff5a3c"><i></i>Çukur')
    d("Araçlar ve sorunlar simülasyon.</p>", '<span class="yalnizSim">Araçlar ve sorunlar simülasyon.</span><span class="kySon">Dolaşan araçlar simülasyondur. Sorunlar Yolİzi kayıtlarıdır; simülasyon geçişlerinden ya da telefondan gelir.</span></p>')

    # kayıt köprüsü
    d("const $ = id => document.getElementById(id);", "const $ = id => document.getElementById(id);\nconst KAYIT = new URLSearchParams(location.search).get('kip') !== 'serbest' && !location.hostname.endsWith('github.io');   // Yolİzi'nin kendi kayıtları gösterilir")
    d("/* ---------- döngü ---------- */", (KOK / "kopru.js").read_text(encoding="utf-8") + "\n/* ---------- döngü ---------- */")
    d("function observe(v, is, force){", "function observe(v, is, force){\n  if (is.kayit) return;   // Yolİzi kaydı: kararı uygulama verir")
    d("  card.innerHTML = h;", "  if (card.html !== h) card.innerHTML = card.html = h;")
    d("  const p = sigm(i.L), dc = daysToCritical(i), hl = i.hl || [], g = geo(i.p);", "  if (i.kayit){ const h = '<button class=\"dx\" data-dx aria-label=\"Kapat\">×</button><div class=\"kdet\">' + kKart(i).replace(/<div class=\"act\">.*$/s, '') + `</div><div class=\"acts\"><button data-go=\"${i.id}\">3D haritada göster</button>${i.kayit.durum === 'dogrulandi' && !i.crew ? `<button class=\"pri\" data-crew=\"${i.id}\">Ekip ata</button>` : ''}</div>`; if (d.html !== h || !d.querySelector('.kdet')) d.innerHTML = d.html = h; return; }\n  const p = sigm(i.L), dc = daysToCritical(i), hl = i.hl || [], g = geo(i.p);")
    d("function evaluate(is){", "function evaluate(is){\n  if (is.kayit) return;")
    d("    is.prio = priority(is);", "    if (!is.kayit) is.prio = priority(is);")
    d("    if (is.status !== 'fix') is.status =", "    if (!is.kayit && is.status !== 'fix') is.status =")
    d("    c.fill += c.rate * dMin", "    if (KAYIT) c.rate = 0;\n    c.fill += c.rate * dMin")
    d("        if (is.exists){ is.exists = false;", "        if (is.kayit){ kOnarim(is); }\n        else if (is.exists){ is.exists = false;")
    d("  if (kind === 'issue'){\n    const is = ref,", "  if (kind === 'issue' && ref.kayit) h += kKart(ref);\n  else if (kind === 'issue'){\n    const is = ref,")
    d("  for (let k = 0; k < 9; k++) addIssue('pothole', randRoad());", "  if (KAYIT) for (const c of S.containers) c.fill = Math.min(c.fill, .7);\n  else {\n  for (let k = 0; k < 9; k++) addIssue('pothole', randRoad());")
    d("addIssue('lamp', {e: l.e, t: l.t}, {lamp: l}); }\n  if (LINES.length){", "addIssue('lamp', {e: l.e, t: l.t}, {lamp: l}); }\n  }\n  if (LINES.length){")
    d("if (!reduced) startStory(); }", "if (!reduced && !KAYIT) startStory(); }")
    d("function focusOn(p){", "function focusOn(p){ if (introOn){ introOn = false; controls.enabled = true; }")
    d("let introOn = false, introT = 0;", "let introOn = false, introT = KAYIT ? .7 : 0;")
    d("const dt = Math.min(clock.getDelta(), .05);", "const dt = Math.min(clock.getDelta(), introOn || fly ? .15 : .05);")
    d("i.conf && !i.crew && i.status !== 'fix' && i.type !== 'garbage').sort((a, b) => b.prio - a.prio);\n    for (const c of crews){", "i.conf && !i.kayit && !i.crew && i.status !== 'fix' && i.type !== 'garbage').sort((a, b) => b.prio - a.prio);   // Yolİzi kaydına ekibi yalnız kullanıcı gönderir\n    for (const c of crews){")
    d("· imzalı cihaz</span>", "· ${KAYIT ? 'simülasyon aracı' : 'imzalı cihaz'}</span>")
    d("(simülasyon olayı)", "${i.kayit ? '' : '(simülasyon olayı)'}")
    s, n = re.subn(r"(function endStory\(quiet\)\{\n  story\.on = false;)", r"\1 if (KAYIT && story.is && S.issues.includes(story.is)) removeIssue(story.is);", s)
    if n != 1:
        sys.exit("endStory bulunamadı")
    d('  <h3>Canlı cihaz (gerçek telefon)</h3>\n  <div id="live">', KUTU + '  <h3 class="canliCihaz">Canlı cihaz (gerçek telefon)</h3>\n  <div id="live" class="canliCihaz">')
    d("  <h3>Algoritma</h3>", '  <div class="yalnizSim"><h3>Algoritma</h3>')
    d("  <h3>Katmanlar</h3>", "  </div><h3>Katmanlar</h3>")
    d('<button id="attack">', '<button id="attack" class="yalnizSim">')
    (KOK / "index.html").write_text(s, encoding="utf-8", newline="\n")

    three, v = Path(three), KOK / "vendor"
    (v / "jsm").mkdir(parents=True, exist_ok=True)
    for a, b in (("three.module.min.js", "three.module.js"), ("three.core.min.js", "three.core.min.js")):
        shutil.copy(three / "build" / a, v / b)
    shutil.copy(three / "LICENSE", v / "LICENSE-three")
    for e in EKLER:
        hedef = v / "jsm" / e
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(three / "examples/jsm" / e, hedef)


if __name__ == "__main__":
    main(*sys.argv[1:3])

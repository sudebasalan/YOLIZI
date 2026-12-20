/* ---------- YOLİZİ KÖPRÜSÜ: uygulamanın kayıtları 3D şehirde ---------- */
// sehir_birlestir.py bu dosyayı 3D simülasyonun içine ekler. ?kip=serbest ile açılırsa köprü kapalıdır.
const KY = {m: new Map(), son: null, canliN: null, disarida: 0, ilk: true, kamN: 0};
const KTUR = {cukur: 'pothole', cop: 'garbage', cizgi: 'line', lamba: 'lamp'};
const KKAYNAK = {kamera: 'fotoğraf', cihaz: 'canlı cihaz', telefon: 'telefon', simulasyon: 'simülasyon'};
const kayitVar = k => k.durum !== 'cozuldu' && k.durum !== 'yanlis_alarm';
const kDurum = k => k.durum === 'onarim_bildirildi' ? 'fix' : k.durum === 'aday' ? 'sus' : k.puan >= 70 ? 'crit' : 'conf';
const kSevk = k => k.kaynaklar.filter(x => x !== 'simulasyon').map(x => KKAYNAK[x] || x);

async function kApi(yol, post){
  const r = await fetch(yol, post ? {method: 'POST'} : {});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Yolİzi yanıt vermedi');
  return r.status === 204 ? null : r.json();
}
function kEkle(k){
  const p = toXZ(k.lat, k.lon);
  if (Math.abs(p.x) > HX || Math.abs(p.z) > HZ) return null;
  const hit = nearestRoad(p), type = KTUR[k.tur];
  let is;
  if (type === 'garbage'){ const c = addContainer(hit.e, hit.t, 1, false); c.fill = 1.05; c.pile.visible = true; c.kayit = true; is = addIssue(type, hit, {container: c}); }
  else if (type === 'lamp'){
    let b = null; for (const l of lamps){ if (l.broken) continue; const d = l.p.distanceTo(hit.p); if (!b || d < b.d) b = {l, d}; }
    if (!b) return null; is = addIssue(type, {e: b.l.e, t: b.l.t}, {lamp: b.l});
  } else is = addIssue(type, hit, {sev: k.siddet / 100});
  is.known = true; is.grow = 0; is.beacon.visible = true; is.firstSeen = S.t;
  const ll = {lat: k.lat, lon: k.lon}; is.gps = ll;
  return is;
}
function kGuncelle(is, k){
  is.kayit = k; is.sev = k.siddet / 100; is.prio = k.puan; is.status = kDurum(k); is.conf = k.durum !== 'aday';
  is.L = Math.log(clamp(k.guven / 100, .02, .985) / (1 - clamp(k.guven / 100, .02, .985)));
  is.passes = is.seen = k.gecis; is.vib = k.titresim ? k.titresim.tepe : 0;
  is.live = kSevk(k).length ? kSevk(k).join(', ') : null;
  if (is.status === 'fix' && is.g) is.g.visible = false;
  is.hl = k.gecmis.map((g, n) => [S.t - (k.gecmis.length - n), 1, Math.min(.97, .5 + n * .2)]);
}
function kSil(is){ const c = is.container; removeIssue(is); if (c && c.kayit){ const n = S.containers.indexOf(c); if (n >= 0) S.containers.splice(n, 1); for (const o of [c.g, c.mesh]) if (o){ dyn.remove(o); unmark(o); } } }
function kUygula(d){
  const gorulen = new Set(); KY.disarida = 0; let yeni = [];
  for (const k of d.sorunlar.filter(kayitVar)){
    gorulen.add(k.id);
    let is = KY.m.get(k.id);
    if (is && !S.issues.includes(is)) is = null;
    if (!is){ is = kEkle(k); if (!is){ KY.disarida++; continue; } KY.m.set(k.id, is); yeni.push(is); }
    kGuncelle(is, k);
  }
  for (const [id, is] of [...KY.m]) if (!gorulen.has(id)){ if (S.issues.includes(is)){ burst(is.p, 0x3ddc97, .7, 1.4); kSil(is); } KY.m.delete(id); }
  if (!KY.ilk) for (const is of yeni.slice(0, 4)){
    burst(is.p, 0xff8a5c); const k = is.kayit;
    notify({title: `${k.tur_ad} · ${k.yer ? k.yer.durak : 'yeni kayıt'}`, body: `${is.live ? 'Gerçek kamera (' + is.live + ')' : 'Simülasyon geçişi'}, güven %${k.guven}. Sorumlu: ${k.birim}`, col: is.live ? '#3ddc97' : '#ffb347', is, live: !!is.live}, !!is.live);
    if (is.live && !story.on){ S.follow = null; focusOn(is.p); select('issue', is); }
  }
  KY.ilk = false;
  const acik = d.sorunlar.filter(k => k.durum === 'dogrulandi').length;
  $('kySay').textContent = KY.m.size ? `${KY.m.size} açık kayıt şehirde, ${acik} tanesi doğrulandı${KY.disarida ? `. ${KY.disarida} kayıt bu 3D alanın dışında` : ''}` : d.sorunlar.length ? 'Açık kayıt kalmadı' : 'Henüz kayıt yok. Otobüsleri gönderin.';
}
async function kYenile(){ try { const d = await kApi('/api/state'); kUygula(d); $('kySt').textContent = 'bağlı'; $('kySt').className = 'lvP ok'; } catch (e) { $('kySt').textContent = 'bağlantı yok'; $('kySt').className = 'lvP bad'; } }
async function kCanli(){
  try {
    const d = await kApi(`/api/canli?sonra=${KY.canliN ?? 0}`);
    if (KY.canliN === null || d.son !== KY.canliN){ KY.canliN = d.son; await kYenile(); for (const e of d.olaylar.slice(-5)) if (e.tur === 'tespit') feed(`yolizi/${e.otobus}/gecis  ${(e.turler || []).join(', ')} · güven %${e.guven ?? '-'}`, 'ok'); }
    for (const c of d.cihazlar) if (c.lat != null){ const p = toXZ(c.lat, c.lon); if (Math.abs(p.x) <= HX && Math.abs(p.z) <= HZ) liveDev(c.otobus, [c.lat, c.lon]); }
    const ad = d.telefon && d.telefon.yayin[0];
    if (ad){
      const r = await fetch(`/api/telefon/goruntu?ad=${encodeURIComponent(ad)}&sonra=${KY.kamN}`);
      if (r.status === 200){ const v = await r.json(); KY.kamN = v.n; const jpg = v.gorsel.split(',')[1]; liveCam(ad, {jpg}, jpg.length); if (v.gorulen.length) liveCamHit(v.gorulen.map(g => `${({cukur: 'Çukur', cop: 'Taşmış çöp', cizgi: 'Silinmiş çizgi', lamba: 'Bozuk lamba'})[g.tur]} %${g.guven}`).join(', ')); }
    }
  } catch (e) { /* sonraki turda yeniden denenir */ }
}
async function kOnarim(is){
  try { kUygula(await kApi(`/api/issues/${is.kayit.id}/repair`, true)); burst(is.p, 0x3ddc97, .7, 1.5); toast('Onarım bildirildi. Sonraki otobüs geçişleri gerçekten yapılıp yapılmadığına bakacak.'); feed(`yolizi/is-emri  #${is.kayit.id} onarıldı, geçişlerle doğrulanacak`, 'ok'); }
  catch (e) { toast(e.message); }
}
function kKart(is){
  const k = is.kayit, e = esc, f = k.foto;
  const W = 260, t = k.titresim, dal = t && t.dalga.length ? t.dalga.map((g, n) => `${n ? 'L' : 'M'}${(n / (t.dalga.length - 1) * W).toFixed(1)} ${(24 - clamp(g / 1.5, -1, 1) * 22).toFixed(1)}`).join('') : '';
  return `<h4>${e(k.tur_ad)} <small style="color:var(--mut);font-weight:500">#${k.id}</small></h4>
    <span class="chip" style="background:rgba(var(--acr),.14);color:var(--cy);border:1px solid rgba(var(--acr),.4)">${({aday: 'Henüz doğrulanmadı', dogrulandi: 'Doğrulandı', onarim_bildirildi: `Onarım doğrulanıyor ${k.temiz}/${k.temiz_hedef}`})[k.durum]}</span>
    ${f ? `<div class="kfoto" style="aspect-ratio:${f.boyut[0]}/${f.boyut[1]}"><img src="${e(f.url)}" alt="Sorunun fotoğrafı"><svg viewBox="0 0 ${f.boyut[0]} ${f.boyut[1]}">${f.kutular.map(b => `<rect x="${b.kutu[0]}" y="${b.kutu[1]}" width="${b.kutu[2] - b.kutu[0]}" height="${b.kutu[3] - b.kutu[1]}"/>`).join('')}</svg></div><small style="color:var(--mut)">${f.temsili ? 'Temsilî fotoğraf, kutular modelin gerçek sonucu' : 'Tespit anındaki kare, yüz ve plakalar bulanık'}</small>` : ''}
    <dl>${k.yer ? `<dt>Yer</dt><dd>${e(k.yer.durak)}, ${k.yer.mesafe} m</dd>` : ''}<dt>Öncelik puanı</dt><dd>${k.puan}</dd><dt>Güven</dt><dd>%${k.guven}</dd><dt>Şiddet</dt><dd>${k.siddet}</dd><dt>Gidişat</dt><dd>${e(k.egilim_ad)}</dd><dt>Geçiş</dt><dd>${k.gecis}</dd><dt>Sorumlu</dt><dd>${e(k.birim)}</dd><dt>Kaynak</dt><dd>${e(k.kaynaklar.map(x => KKAYNAK[x] || x).join(', '))}</dd></dl>
    ${dal ? `<div class="kdalga"><svg viewBox="0 0 ${W} 48" preserveAspectRatio="none"><path d="${dal}" fill="none" stroke="var(--cy)" stroke-width="1.6"/></svg><span>Titreşim ${String(t.tepe).replace('.', ',')} g${t.temsili ? ', temsilî' : ''}</span></div>` : ''}
    ${k.gerekce.length ? `<div class="truth">${k.durum === 'dogrulandi' ? 'Neden öne alındı' : 'Not'}: ${e(k.gerekce.join(', '))}.</div>` : ''}
    <div class="act">${k.durum === 'dogrulandi' ? `<button data-a="onar">Onarıldı bildir</button>${is.crew ? '' : '<button data-a="crew">Ekip gönder</button>'}` : ''}<button data-a="focus">Odakla</button></div>`;
}
if (KAYIT){
  $('reset').addEventListener('click', () => setTimeout(kYenile, 50));
  document.body.classList.add('kayit'); P.wear = 0; P.lora = false;
  card.addEventListener('click', e => { if (e.target.dataset.a === 'onar' && S.sel && S.sel.ref.kayit) kOnarim(S.sel.ref); });
  $('kyGit').onclick = async () => {
    $('kyGit').disabled = true;
    try { const once = KY.m.size, d = await kApi('/api/sim/next', true); kUygula(d); toast(`Otobüsler turunu bitirdi: ${d.ozet.yeni} yeni kayıt, ${d.ozet.eslesen} bilinen sorun yeniden görüldü.`); } catch (e) { toast(e.message); }
    $('kyGit').disabled = false;
  };
  $('kyTel').onclick = async () => {
    const q = $('kyQr');
    try {
      if (q.innerHTML){ await kApi('/api/telefon?kapat=true', true); q.innerHTML = ''; $('kyTel').textContent = 'Telefonu bağla'; return; }
      const {adresler} = await kApi('/api/telefon', true);
      q.innerHTML = adresler.map(a => `<img src="${a.qr}" alt="Telefonun okutacağı QR kod" style="width:100%;margin-top:8px;background:#fff;border-radius:8px"><p class="lvL">${esc(a.adres)}</p>`).join('');
      $('kyTel').textContent = 'Telefon bağlantısını kapat';
    } catch (e) { toast(e.message); }
  };
  kYenile(); (async function don(){ await kCanli(); setTimeout(don, 1000); })(); setInterval(kYenile, 10000);
}

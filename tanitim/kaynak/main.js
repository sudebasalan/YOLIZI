import {kur, DURAK} from './sahne.js';
import veri from './veri.json';
const $ = (s, k = document) => k.querySelector(s), $$ = (s, k = document) => [...k.querySelectorAll(s)];
const sakin = matchMedia('(prefers-reduced-motion: reduce)').matches;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
if (location.protocol === 'file:') $$('[data-sim]').forEach((a) => (a.href = 'http://localhost:8000/'));

/* 1. 3B yolculuk */
const yol = $('#yolculuk'), bolum = $$('.durak'), iz = $('#iz'), ix = iz.getContext('2d'), saat = $('#saat'), n = DURAK.length - 1;
let sahne = null;
const baslat = () => {
  try { sahne = kur($('#sahne')); } catch (e) { console.warn('3B sahne açılamadı', e); document.documentElement.classList.add('duz'); return; }
  requestAnimationFrame(dongu);
};
const ilerleme = () => { const r = yol.getBoundingClientRect(); return clamp(-r.top / (r.height - innerHeight)); };
const titresim = (m) => {
  const w = (iz.width = iz.clientWidth * devicePixelRatio), h = (iz.height = iz.clientHeight * devicePixelRatio), o = w * 0.5;
  ix.lineWidth = 2.5 * devicePixelRatio; ix.lineJoin = 'round'; ix.strokeStyle = '#fff'; ix.beginPath();
  for (let x = 0; x <= o; x += 2 * devicePixelRatio) { const y = h / 2 - sahne.sarsinti(m + 8 - (o - x) / w * 260) * h * 0.36; x ? ix.lineTo(x, y) : ix.moveTo(x, y); }
  ix.stroke(); ix.fillStyle = '#f2b705'; ix.beginPath(); ix.arc(o, h / 2 - sahne.sarsinti(m + 8) * h * 0.36, 6 * devicePixelRatio, 0, 7); ix.fill();
};
function dongu(z) {
  const gorunur = yol.getBoundingClientRect().bottom > 0;
  if (gorunur && !document.hidden) {
    const p = ilerleme(), q = p * n, d = sahne.kare(p, sakin, sakin ? 0 : z);
    bolum.forEach((b, i) => { const u = clamp(1 - (Math.abs(q - i) - 0.2) / 0.16), yon = i % 2 ? 1 : -1; b.style.opacity = u; b.style.visibility = u > 0.01 ? 'visible' : 'hidden'; b.style.transform = sakin ? '' : `translateX(${(1 - u) * yon * 70}px)`; });
    titresim(d.m); saat.textContent = d.evre < 0.6 ? 'Gündüz' : d.evre < 1.35 ? 'Akşam' : 'Gece';
  }
  requestAnimationFrame(dongu);
}
document.fonts.load('700 100px "Barlow Semi Condensed"', '0123456789').finally(baslat);

/* Canlı cihaz şeridi yalnız görünürken oynar */
new IntersectionObserver((es) => es.forEach((e) => e.target.classList.toggle('oyna', e.isIntersecting)), {threshold: 0.35}).observe($('#akis'));

/* 2. Kamera merceği: ziyaretçi çukuru kendisi arar */
const foto = $('#foto'), mercek = $('#mercek'), sonuc = $('#sonuc'), [fw, fh] = veri.foto.boyut;
const kutular = veri.foto.tespit.map((t) => { const [a, b, c, d] = t.kutu, e = document.createElement('div'); e.className = 'kutu'; e.style.cssText = `left:${a / fw * 100}%;top:${b / fh * 100}%;width:${(c - a) / fw * 100}%;height:${(d - b) / fh * 100}%`; e.innerHTML = `<b>Çukur, güven %${Math.round(t.guven * 100)}</b>`; foto.append(e); return {e, x: (a + c) / 2 / fw, y: (b + d) / 2 / fh}; });
const tasi = (x, y) => {
  x = clamp(x, 0.04, 0.96); y = clamp(y, 0.05, 0.95); foto.style.setProperty('--x', x * 100 + '%'); foto.style.setProperty('--y', y * 100 + '%');
  kutular.forEach((k) => { if (Math.hypot((k.x - x) * 1.33, k.y - y) < 0.2) k.e.classList.add('ac'); });
  const s = kutular.filter((k) => k.e.classList.contains('ac')).length; sonuc.textContent = s ? `${s} / ${kutular.length} tespit bulundu` : 'Merceği asfaltın üzerinde gezdirin'; foto.dataset.x = x; foto.dataset.y = y;
};
foto.addEventListener('pointermove', (e) => { const r = foto.getBoundingClientRect(); foto.classList.add('elde'); tasi((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height); });
foto.addEventListener('keydown', (e) => { const d = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key]; if (d) { e.preventDefault(); foto.classList.add('elde'); tasi(+foto.dataset.x + d[0] * 0.06, +foto.dataset.y + d[1] * 0.06); } });
tasi(0.8, 0.78);

/* 3. Yedi geçiş: simülasyonun gerçek çıktısı */
const OLAY = ['Her şey henüz aday. Tek kez görülen, kesin sayılmaz.', 'İkinci kez görülenler doğrulandı. Boş levhalar doldu.', 'Büyüyen çukur dördüncü sıradan birinciliğe çıktı.', 'Bir gölge tekrar görülmedi, listeden düştü.', 'Çukur ve çöp için ekip gönderildi, ikisi de “onarıldı” dendi.', 'Çukur görünmüyor. Çöp hâlâ orada, kayıt yeniden açıldı.', 'Çukur ikinci kez görünmedi. Onarım doğrulandı.'];
const liste = $('#liste'), kart = $('#kart'), say = $('#say'), olay = $('#olay'), hat = $('#hat'), satir = new Map(), pin = new Map();
hat.setAttribute('viewBox', `0 0 ${veri.w} ${veri.h}`); hat.innerHTML = veri.hatlar.map((h) => `<path d="M${h.yol.map((p) => p.join(' ')).join('L')}"/>`).reverse().join('');
for (const y of veri.yerler) { const e = document.createElement('span'); e.className = 'yer' + (y.ad === 'Sakarya Nehri' ? ' nehir' : ''); e.textContent = y.ad; e.style.left = y.xy[0] / veri.w * 100 + '%'; e.style.top = y.xy[1] / veri.h * 100 + '%'; kart.append(e); }
const levha = (i) => `<span class="lv ${i.tur} ${i.durum === 'aday' ? 'aday' : ''} ${i.durum === 'cozuldu' ? 'tamam' : ''}"><i></i><b>${i.durum === 'cozuldu' ? '✓' : i.puan}</b></span>`;
const not = (i) => ({cozuldu: 'Onarım doğrulandı', aday: 'Aday', onarim_bildirildi: 'Onarım bildirildi'})[i.durum] ?? ((i.egilim ?? 0) >= 2 ? 'Büyüyor' : 'İzleniyor');
let su = 0, animasyon = 0;
const goster = (k) => {
  su = k; const d = veri.steps[k].sorunlar.filter((i) => i.durum !== 'yanlis_alarm').sort((a, b) => (a.durum === 'cozuldu') - (b.durum === 'cozuldu') || b.puan - a.puan), var_ = new Set(d.map((i) => i.id));
  const biten = d.findIndex((i) => i.durum === 'cozuldu'); if (biten > 5) d.splice(5, 0, d.splice(biten, 1)[0]);
  say.textContent = k + 1; olay.textContent = OLAY[k];
  for (const m of [satir, pin]) for (const [id, e] of m) if (!var_.has(id)) { e.remove(); m.delete(id); }
  d.forEach((i, s) => {
    let a = satir.get(i.id), b = pin.get(i.id);
    if (!a) { a = document.createElement('li'); a.style.setProperty('--s', 9); liste.append(a); satir.set(i.id, a); b = document.createElement('div'); b.className = 'pin'; b.style.left = i.xy[0] / veri.w * 100 + '%'; b.style.top = i.xy[1] / veri.h * 100 + '%'; kart.append(b); pin.set(i.id, b); a.offsetWidth; }
    a.style.setProperty('--s', s); a.className = s > 5 ? 'gizli' : ''; a.setAttribute('aria-hidden', s > 5); a.innerHTML = `${levha(i)}<span><strong>${i.tur_ad}</strong><small>${not(i)}</small></span>`; b.innerHTML = levha(i);
  });
  $$('#duraklar button').forEach((b, i) => { b.setAttribute('aria-current', i === k ? 'step' : 'false'); b.classList.toggle('gecti', i <= k); });
  $('#gonder').textContent = k === 6 ? 'Baştan başlat' : '10 otobüsü gönder';
};
/* Beş hat, her hatta bir gidiş bir dönüş otobüsü; yol boyunca eşit hızla */
const hatlar = veri.hatlar.map((h) => { const l = [0]; h.yol.forEach((p, i) => { if (i) l.push(l[i - 1] + Math.hypot(p[0] - h.yol[i - 1][0], p[1] - h.yol[i - 1][1])); }); return {r: h.yol, l}; });
const nokta = ({r, l}, t) => { const h = t * l.at(-1); let i = 1; while (i < l.length - 1 && l[i] < h) i++; const q = (h - l[i - 1]) / (l[i] - l[i - 1] || 1); return [r[i - 1][0] + (r[i][0] - r[i - 1][0]) * q, r[i - 1][1] + (r[i][1] - r[i - 1][1]) * q]; };
const filo = hatlar.flatMap((h) => [0, 1].map((ters) => { const e = document.createElement('div'); e.className = 'oto'; e.innerHTML = '<svg viewBox="0 0 24 24"><path d="M5 3h14a2 2 0 0 1 2 2v12a2 2 0 0 1-1 1.7V21h-3v-2H7v2H4v-2.3A2 2 0 0 1 3 17V5a2 2 0 0 1 2-2Zm0 3v6h14V6H5Zm2 8.2a1.4 1.4 0 1 0 0 2.8 1.4 1.4 0 0 0 0-2.8Zm10 0a1.4 1.4 0 1 0 0 2.8 1.4 1.4 0 0 0 0-2.8Z"/></svg>'; $('#filo').append(e); return {h, ters, e}; }));
const otoYer = (t) => filo.forEach(({h, ters, e}) => { const [x, y] = nokta(h, ters ? 1 - t : t); e.style.left = x / veri.w * 100 + '%'; e.style.top = y / veri.h * 100 + '%'; });
const gonder = (k) => {
  cancelAnimationFrame(animasyon); if (sakin) return goster(k);
  const b = performance.now();
  const ad = (z) => { const t = clamp((z - b) / 2200); otoYer(t); if (t < 1) animasyon = requestAnimationFrame(ad); else goster(k); }; animasyon = requestAnimationFrame(ad);
};
$('#duraklar').innerHTML = veri.steps.map((_, i) => `<button type="button" aria-label="${i + 1}. tur"><span>${i + 1}</span></button>`).join('');
$$('#duraklar button').forEach((b, i) => b.addEventListener('click', () => { cancelAnimationFrame(animasyon); otoYer(0.04); goster(i); }));
$('#gonder').addEventListener('click', () => (su === 6 ? goster(0) : gonder(su + 1))); otoYer(0.04); goster(0);

/* 4. Puan çubuğu ve görünürlük */
const go = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('gor'); go.unobserve(e.target); } }), {threshold: 0.25}); $$('[data-gor]').forEach((e) => go.observe(e));

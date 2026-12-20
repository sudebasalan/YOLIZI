// Kaydırmayla ilerleyen 3B yolculuk. Yol ve binaların bir kısmı OpenStreetMap'ten, kalan evler temsilî.
import * as T from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import sehir from './sehir.json';

const V = (x, y, z) => new T.Vector3(x, y, z), C = (h) => new T.Color(h);
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), ss = (a, b, v) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
const cift = (a) => { const o = []; for (let i = 0; i < a.length; i += 2) o.push([a[i], a[i + 1]]); return o; };
const rnd = ((s) => () => ((s = (s * 16807) % 2147483647) / 2147483647))(11);

/* Duraklar: sayfadaki bölümlerle aynı sırada */
export const DURAK = [
  {t: 0.035, uzak: 120, yuksek: 62, yan: 70, ileri: 26},
  {t: 0.3, uzak: 58, yuksek: 34, yan: -34, ileri: 20, tur: 'cukur', puan: 79},
  {t: 0.49, uzak: 50, yuksek: 46, yan: -30, ileri: 18, tur: 'cop', puan: 72},
  {t: 0.553, uzak: 84, yuksek: 74, yan: -20, ileri: 40, tur: 'cizgi', puan: 63},
  {t: 0.927, uzak: 66, yuksek: 50, yan: -26, ileri: 26, tur: 'lamba', puan: 57}];
const RENK = {cukur: '#c8321b', cop: '#80600a', cizgi: '#1f5fb8', lamba: '#74389e'};

export function kur(canvas) {
  const r = new T.WebGLRenderer({canvas, antialias: true, powerPreference: 'high-performance'});
  const kucuk = innerWidth < 800;
  r.setPixelRatio(Math.min(devicePixelRatio, kucuk ? 1.25 : 1.6));
  r.shadowMap.enabled = !kucuk; r.shadowMap.type = T.PCFSoftShadowMap;
  const sc = new T.Scene(), cam = new T.PerspectiveCamera(42, 1, 1, 2600);
  sc.fog = new T.Fog('#cfe2ea', 220, 1150); sc.background = C('#cfe2ea');
  const hemi = new T.HemisphereLight('#ffffff', '#8d9a8c', 1.7), gunes = new T.DirectionalLight('#fff3dc', 2.6);
  gunes.castShadow = true; gunes.shadow.mapSize.set(2048, 2048); gunes.shadow.bias = -0.0006; gunes.shadow.normalBias = 0.6;
  Object.assign(gunes.shadow.camera, {left: -190, right: 190, top: 190, bottom: -190, near: 10, far: 900});
  sc.add(hemi, gunes, gunes.target);

  /* Güzergâh eğrisi */
  const ham = cift(sehir.yol).map(([x, z]) => V(x, 0, z)).filter((p, i, a) => !i || p.distanceTo(a[i - 1]) > 4);
  const egri = new T.CatmullRomCurve3(ham, false, 'centripetal'); egri.arcLengthDivisions = 3000;
  const BOY = egri.getLength(), yer = (m) => egri.getPointAt(clamp(m / BOY)), yon = (m) => yer(m + 9).sub(yer(m - 9)).normalize();
  const mat = (c, o = {}) => new T.MeshLambertMaterial({color: c, ...o});
  const ekle = (g, m, golge = 3) => { const k = new T.Mesh(g, m); k.castShadow = !!(golge & 1); k.receiveShadow = !!(golge & 2); sc.add(k); return k; };
  const serit = (p, w, y) => {
    const v = [], ix = [];
    p.forEach((q, i) => {
      const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, nx = -(b[1] - a[1]) / l * w / 2, nz = (b[0] - a[0]) / l * w / 2;
      v.push(q[0] - nx, y, q[1] - nz, q[0] + nx, y, q[1] + nz);
      if (i) { const k = i * 2; ix.push(k - 2, k, k - 1, k - 1, k, k + 1); }
    });
    const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(v, 3)); g.setIndex(ix); g.computeVertexNormals();
    return g;
  };
  const zemin = ekle(new T.PlaneGeometry(16000, 12000).rotateX(-Math.PI / 2), mat('#c3cdb9'), 2); zemin.position.y = -0.5;
  const alan = (p) => new T.ShapeGeometry(new T.Shape(p.map(([x, z]) => new T.Vector2(x, -z)))).rotateX(-Math.PI / 2);
  ekle(mergeGeometries(sehir.yesil.map((a) => alan(cift(a)))).translate(0, -0.25, 0), mat('#9db684', {side: T.DoubleSide}), 2);
  const kaldirim = sehir.sokak.map((s) => serit(cift(s.slice(1)), s[0] + 5, -0.12)), yollar = sehir.sokak.map((s) => serit(cift(s.slice(1)), s[0], 0.05));
  const ince = Array.from({length: 2600}, (_, i) => { const p = egri.getPointAt(i / 2599); return [p.x, p.z]; });
  ekle(mergeGeometries([...kaldirim, serit(ince, 24, -0.02)]), mat('#dcd9cf', {side: T.DoubleSide}), 2);
  ekle(mergeGeometries(yollar), mat('#6b7376', {side: T.DoubleSide}), 2);
  ekle(serit(ince, 17, 0.16), mat('#434b4f', {side: T.DoubleSide}), 2);

  /* Şerit çizgileri: 3. durakta silik */
  const gecici = new T.Object3D(), N = Math.floor(BOY / 11), cz = new T.InstancedMesh(new T.BoxGeometry(0.75, 0.08, 5), mat('#ffffff'), N), silik = DURAK[3].t * BOY;
  for (let i = 0; i < N; i++) {
    const m = i * 11 + 5, p = yer(m), d = yon(m), u = Math.abs(m - silik - 12), sol = u < 85;
    gecici.position.set(p.x, 0.22, p.z); gecici.rotation.set(0, Math.atan2(d.x, d.z) + (sol ? (rnd() - 0.5) * 0.1 : 0), 0); gecici.scale.set(sol ? 0.7 : 1, 1, sol ? 0.25 + rnd() * 0.5 : 1); gecici.updateMatrix();
    cz.setMatrixAt(i, gecici.matrix); cz.setColorAt(i, C(sol ? '#5f686c' : '#f4f4ee'));
  }
  cz.receiveShadow = true; sc.add(cz);

  /* Pencere dokusu: geceleyin ışıldar */
  const pencere = (isik) => {
    const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
    x.fillStyle = isik ? '#000' : '#fff'; x.fillRect(0, 0, 128, 128);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const on = (i * 7 + j * 5) % 3 === 0; x.fillStyle = isik ? (on ? '#ffce7a' : '#0a0a08') : '#8a979c'; x.fillRect(9 + i * 31, 10 + j * 31, 15, 18); }
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; return t;
  };
  const duvar = mat('#fff', {map: pencere(false), emissiveMap: pencere(true), emissive: '#ffffff', emissiveIntensity: 0});
  const boya = ['#f5ead6', '#f0d9b8', '#e9c7a5', '#f7f3ea', '#d9dfdc', '#e8b79b', '#cfd8c4', '#f2dfa9'], cati = ['#b5543a', '#a64a34', '#c26a4a', '#98503f'];
  const ev = sehir.ev, evM = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1).translate(0, 0.5, 0), duvar, ev.length), catiG = new T.ConeGeometry(0.78, 1, 4).rotateY(Math.PI / 4).translate(0, 0.5, 0), catiM = new T.InstancedMesh(catiG, mat('#fff', {flatShading: true}), ev.length);
  ev.forEach(([x, z, a, w, d, h], i) => {
    gecici.position.set(x, 0, z); gecici.rotation.set(0, a, 0); gecici.scale.set(w, h, d); gecici.updateMatrix(); evM.setMatrixAt(i, gecici.matrix); evM.setColorAt(i, C(boya[(rnd() * boya.length) | 0]));
    gecici.position.y = h; gecici.scale.set(w, 3.6, d); gecici.updateMatrix(); catiM.setMatrixAt(i, gecici.matrix); catiM.setColorAt(i, C(cati[(rnd() * cati.length) | 0]));
  });
  for (const m of [evM, catiM]) { m.castShadow = m.receiveShadow = true; m.frustumCulled = false; sc.add(m); }
  const blok = sehir.bina.map(([h, ...a]) => {
    const g = new T.ExtrudeGeometry(new T.Shape(cift(a).map(([x, z]) => new T.Vector2(x, -z))), {depth: h, bevelEnabled: false}).rotateX(-Math.PI / 2), k = C(boya[(rnd() * boya.length) | 0]), uv = g.attributes.uv, cati = g.groups[0].count;
    for (let i = 0; i < uv.count; i++) i < cati ? uv.setXY(i, 0.01, 0.01) : uv.setXY(i, uv.getX(i) / 13, uv.getY(i) / 13);
    g.setAttribute('color', new T.Float32BufferAttribute(Array.from({length: g.attributes.position.count}, () => [k.r, k.g, k.b]).flat(), 3)); return g;
  });
  const blokM = mat('#fff', {vertexColors: true, map: duvar.map, emissiveMap: duvar.emissiveMap, emissive: '#ffffff', emissiveIntensity: 0}); ekle(mergeGeometries(blok), blokM);
  const ag = sehir.agac, govde = new T.InstancedMesh(new T.IcosahedronGeometry(1, 1), mat('#fff', {flatShading: true}), ag.length);
  ag.forEach(([x, z], i) => { const b = 2.4 + rnd() * 2.6; gecici.position.set(x, b * 1.25, z); gecici.rotation.set(0, rnd() * 6, 0); gecici.scale.set(b, b * 1.35, b); gecici.updateMatrix(); govde.setMatrixAt(i, gecici.matrix); govde.setColorAt(i, C(['#5f8a4c', '#74994f', '#4d7a4a', '#8aa75a'][(rnd() * 4) | 0])); });
  govde.castShadow = true; govde.frustumCulled = false; sc.add(govde);

  /* Otobüs (görünür olsun diye gerçeğinden büyük) */
  let oto = new T.Group(); const kutu = (w, h, d, x, y, z, c, o) => { const m = new T.Mesh(new T.BoxGeometry(w, h, d), mat(c, o)); m.position.set(x, y, z); m.castShadow = true; oto.add(m); return m; };
  const govdeCiz = (kendi) => {
  kutu(5, 4.6, 23, 0, 3.7, 0, kendi ? '#12a150' : '#0f8a45'); kutu(5.1, 1.1, 23.1, 0, 2.1, 0, '#ffffff'); kutu(5.14, 1.75, 20, 0, 4.4, -0.4, '#1d2a30'); kutu(4.6, 2.3, 0.3, 0, 4.2, 11.5, '#1d2a30'); kutu(3.6, 0.7, 12, 0, 6.2, -2, '#dfe5e6');
  if (kendi) kutu(1.1, 0.9, 1, 0, 6.5, 10.6, '#c8321b').castShadow = false;
  { const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.font = '700 120px "Barlow Semi Condensed",sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText('54', 64, 70); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; const y = new T.Mesh(new T.PlaneGeometry(4, 4).rotateX(-Math.PI / 2).rotateY(Math.PI), new T.MeshBasicMaterial({map: t, transparent: true})); y.position.set(0, 6.6, -2); oto.add(y); }
  for (const x of [-2.4, 2.4]) for (const z of [-7, 7]) { const w = new T.Mesh(new T.CylinderGeometry(1.35, 1.35, 0.7, 18).rotateZ(Math.PI / 2), mat('#16191b')); w.position.set(x, 1.35, z); oto.add(w); }
  const farM = new T.MeshBasicMaterial({color: '#fff3c4'}); for (const x of [-1.7, 1.7]) { const f = new T.Mesh(new T.SphereGeometry(0.42, 10, 8), farM); f.position.set(x, 2, 11.6); oto.add(f); }
  };
  /* Diğer otobüsler: biri önde, gerisi karşıdan gelir */
  const digerleri = Array.from({length: 9}, () => { govdeCiz(false); sc.add(oto); const o = oto; oto = new T.Group(); return o; });
  govdeCiz(true);
  const koniG = new T.BufferGeometry(), b = [0, 6.4, 11], k1 = [-7.5, 0.35, 42], k2 = [7.5, 0.35, 42];
  koniG.setAttribute('position', new T.Float32BufferAttribute([...b, ...k1, ...k2, ...b, ...[-5, 0.35, 19], ...k1, ...b, ...k2, ...[5, 0.35, 19]], 3));
  const koni = new T.Mesh(koniG, new T.MeshBasicMaterial({color: '#ffffff', transparent: true, opacity: 0.2, side: T.DoubleSide, depthWrite: false})); oto.add(koni);
  const far = new T.SpotLight('#ffe9b0', 0, 150, 0.5, 0.6, 1.1); far.position.set(0, 5, 11); far.target.position.set(0, 0, 50); oto.add(far, far.target); sc.add(oto);

  /* Durak nesneleri */
  const levha = (tur, puan) => {
    const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d');
    x.translate(128, 128); x.fillStyle = RENK[tur]; x.strokeStyle = '#fff'; x.lineWidth = 13; x.beginPath();
    if (tur === 'cukur') { x.rotate(Math.PI / 4); x.roundRect(-80, -80, 160, 160, 22); } else if (tur === 'cop') x.roundRect(-92, -92, 184, 184, 30); else if (tur === 'cizgi') x.roundRect(-116, -74, 232, 148, 24); else x.arc(0, 0, 100, 0, 7);
    x.fill(); x.stroke(); if (tur === 'cukur') x.rotate(-Math.PI / 4);
    x.fillStyle = '#fff'; x.font = '700 104px "Barlow Semi Condensed",sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(puan, 0, 8);
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace;
    return new T.Sprite(new T.SpriteMaterial({map: t, fog: false}));
  };
  const lambaI = [], parlak = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, 'rgba(255,226,150,1)'); g.addColorStop(0.3, 'rgba(255,210,120,.4)'); g.addColorStop(1, 'rgba(255,200,100,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new T.CanvasTexture(c); })();
  const hedef = DURAK.map((d) => {
    if (!d.tur) return null;
    const m = d.t * BOY + 30, p = yer(m), y = yon(m), sag = V(-y.z, 0, y.x), n = new T.Group(); n.position.copy(p); n.rotation.y = Math.atan2(y.x, y.z);
    if (d.tur === 'cukur') {
      const sekil = (b, s) => new T.ShapeGeometry(new T.Shape(Array.from({length: 18}, (_, i) => { const a = i / 18 * 6.283, q = b * (0.78 + 0.22 * Math.sin(i * 2.3 + s) + 0.1 * Math.sin(i * 5)); return new T.Vector2(Math.cos(a) * q, Math.sin(a) * q * 1.15); }))).rotateX(-Math.PI / 2);
      for (const [b, c, h] of [[4.8, '#6d7579', 0.2], [4, '#23282b', 0.24], [2.9, '#0f1213', 0.27]]) { const q = new T.Mesh(sekil(b, 1), mat(c)); q.position.set(-2.6, h, 0); n.add(q); }
      for (let i = 0; i < 11; i++) { const a = rnd() * 6.28, q = new T.Mesh(new T.DodecahedronGeometry(0.2 + rnd() * 0.4), mat('#59615f')); q.position.set(-2.6 + Math.cos(a) * 5, 0.3, Math.sin(a) * 5.4); n.add(q); }
    } else if (d.tur === 'cop') {
      const k = new T.Mesh(new T.BoxGeometry(7, 4.4, 4), mat('#2f7048')); k.position.set(-13, 2.6, 0); k.castShadow = true; n.add(k);
      const kp = new T.Mesh(new T.BoxGeometry(7.2, 0.4, 4.2), mat('#1f5033')); kp.position.set(-13, 6.6, -2.4); kp.rotation.x = 1.1; n.add(kp);
      ['#20262a', '#3a4348', '#20262a', '#c9d3d6', '#2c3338', '#8c9ba1', '#20262a', '#3a4348', '#d8c48a'].forEach((c, i) => { const q = new T.Mesh(new T.IcosahedronGeometry(1.5 + rnd() * 0.6, 1), mat(c, {flatShading: true})); q.scale.y = 0.85; q.castShadow = true; i < 5 ? q.position.set(-15.4 + i * 1.25, 5.4 + (i % 2) * 0.8, rnd() - 0.5) : q.position.set(-16 + (i - 5) * 2.6, 1.2, 3.4 + rnd()); n.add(q); });
    } else if (d.tur === 'lamba') {
      for (let i = -5; i <= 5; i++) for (const s of [-1, 1]) {
        const q = yer(m + i * 34), w = yon(m + i * 34), e = V(-w.z, 0, w.x).multiplyScalar(s * 10.5), bozuk = i === 0 && s === 1;
        const dr = new T.Mesh(new T.CylinderGeometry(0.2, 0.3, 13, 6), mat('#59646a')); dr.position.copy(q).add(e).setY(6.5); sc.add(dr);
        const kol = new T.Mesh(new T.BoxGeometry(0.3, 0.3, 4), mat('#59646a')); kol.position.copy(q).add(e.clone().multiplyScalar(0.82)).setY(13); kol.lookAt(q.x, 13, q.z); sc.add(kol);
        const bas = q.clone().add(e.clone().multiplyScalar(0.66)).setY(12.8);
        if (!bozuk) { const g = new T.Sprite(new T.SpriteMaterial({map: parlak, transparent: true, opacity: 0, blending: T.AdditiveBlending, depthWrite: false})); g.scale.setScalar(13); g.position.copy(bas); sc.add(g); const h = new T.Mesh(new T.CircleGeometry(9, 24).rotateX(-Math.PI / 2), new T.MeshBasicMaterial({map: parlak, transparent: true, opacity: 0, blending: T.AdditiveBlending, depthWrite: false})); h.position.copy(bas).setY(0.4); sc.add(h); lambaI.push(g, h); }
      }
    }
    sc.add(n);
    const s = levha(d.tur, d.puan); const x = d.tur === 'cop' ? -13 : d.tur === 'lamba' ? -8 : -2.6; s.position.copy(p).addScaledVector(sag, -x * (d.tur === 'cop' ? 1 : 1)); s.position.y = d.tur === 'lamba' ? 21 : 15; sc.add(s);
    /* levhayı nesnenin gerçek dünya konumuna taşı */
    n.updateMatrixWorld(); const w = n.localToWorld(V(x, 0, 0)); s.position.set(w.x, s.position.y, w.z);
    if (d.tur === 'lamba') { const e = V(-y.z, 0, y.x).multiplyScalar(10.5); s.position.set(p.x + e.x, 21, p.z + e.z); }
    return {s, m};
  });

  /* Gün ışığı evreleri: gündüz, akşam, gece */
  const EVRE = [{g: '#cfe2ea', h: 1.7, hg: '#8d9a8c', s: 2.6, sc: '#fff3dc', y: 0.9}, {g: '#f0b183', h: 1.15, hg: '#8a6a62', s: 2.7, sc: '#ff9a55', y: 0.33}, {g: '#0f1b29', h: 0.42, hg: '#16202c', s: 0.35, sc: '#8fb0ff', y: 0.8}].map((e) => ({...e, g: C(e.g), hg: C(e.hg), sc: C(e.sc)}));
  const isik = (v) => {
    const i = Math.min(1, Math.floor(v)), a = EVRE[i], b = EVRE[i + 1], t = v - i, n = clamp(v - 1);
    sc.background.lerpColors(a.g, b.g, t); sc.fog.color.copy(sc.background); hemi.intensity = a.h + (b.h - a.h) * t; hemi.groundColor.lerpColors(a.hg, b.hg, t); gunes.intensity = a.s + (b.s - a.s) * t; gunes.color.lerpColors(a.sc, b.sc, t);
    duvar.emissiveIntensity = blokM.emissiveIntensity = n * 1.15; far.intensity = n * 2600; koni.material.opacity = 0.2 - n * 0.1; lambaI.forEach((g) => (g.material.opacity = n * (g.isSprite ? 1 : 0.6)));
    return a.y + (b.y - a.y) * t;
  };

  /* Yolculuk: p 0..1. Her durakta otobüs yavaşlar */
  const n = DURAK.length - 1, durum = (p) => {
    const q = clamp(p) * n, i = Math.min(n - 1, Math.floor(q)), f = q - i, e = ss(0.2, 0.8, f), a = DURAK[i], b = DURAK[i + 1], L = (k) => a[k] + (b[k] - a[k]) * e;
    const sur = (f < 0.2 ? f : f > 0.8 ? f - 1 : 0) * 60, uc = Math.sin(e * Math.PI);
    return {m: L('t') * BOY + sur, uzak: L('uzak') + uc * 90, yuksek: L('yuksek') + uc * 95, yan: L('yan'), ileri: L('ileri'), evre: p < 0.25 ? p * 0.8 : p < 0.75 ? 0.2 + (p - 0.25) * 1.7 : 1.05 + ss(0.76, 0.94, p) * 0.95};
  };
  const sarsinti = (m) => { let v = Math.sin(m * 0.9) * 0.05 + Math.sin(m * 2.3) * 0.04 + Math.sin(m * 5.1) * 0.03; for (const c of [DURAK[1].t * BOY + 30, 0.4 * BOY, 0.852 * BOY]) { const d = m - c; if (Math.abs(d) < 14) v += Math.exp(-d * d / 22) * Math.cos(d * 1.1); } return v; };

  let simdi = null; const bak = V(0, 0, 0), kp = V(0, 0, 0);
  const boyut = () => { r.setSize(innerWidth, innerHeight, false); cam.aspect = innerWidth / innerHeight; cam.fov = cam.aspect < 0.8 ? 62 : 42; cam.updateProjectionMatrix(); };
  boyut(); addEventListener('resize', boyut);
  const kare = (p, anlik, zaman) => {
    const h = durum(p); simdi ??= {...h};
    const k = anlik ? 1 : 0.11; for (const x in h) simdi[x] += (h[x] - simdi[x]) * k;
    const s = simdi, pt = yer(s.m), d = yon(s.m), sag = V(-d.z, 0, d.x), sr = sarsinti(s.m + 8);
    oto.position.copy(pt).addScaledVector(sag, 3.6).setY(0.15 + Math.max(0, sr) * 0.5); oto.rotation.set(-sr * 0.035, Math.atan2(d.x, d.z), sr * 0.02);
    digerleri.forEach((o, i) => {
      const onde = i === 0, dm = onde ? 105 + Math.sin(zaman / 2600) * 14 : ((((i - 1) * 215 + 130 - s.m * 1.6 - zaman * 0.012) % 1720) + 1720) % 1720 - 260, m = s.m + dm;
      o.visible = m > 12 && m < BOY - 12; if (!o.visible) return;
      const q = yer(m), w = yon(m), e = V(-w.z, 0, w.x); o.position.copy(q).addScaledVector(e, onde ? 3.6 : -3.8).setY(0.15); o.rotation.set(0, Math.atan2(w.x, w.z) + (onde ? 0 : Math.PI), 0);
    });
    const uz = yer(s.m + 60).sub(yer(s.m - 60)).normalize(), yn = V(-uz.z, 0, uz.x);
    kp.copy(pt).addScaledVector(uz, -s.uzak).addScaledVector(yn, s.yan).setY(s.yuksek); bak.copy(pt).addScaledVector(uz, s.ileri).setY(4);
    const gen = cam.aspect > 1 ? clamp(s.uzak * 0.13, 6, 22) : 0, q = p * n, dur = Math.round(q), taraf = dur % 2 ? -1 : 1;
    cam.position.copy(kp); cam.lookAt(bak);
    cam.setViewOffset(innerWidth, innerHeight, cam.aspect > 1 ? -taraf0(q) * innerWidth * 0.17 : 0, cam.aspect > 1 ? 0 : innerHeight * 0.16, innerWidth, innerHeight);
    const y = isik(clamp(s.evre, 0, 2)); gunes.position.copy(pt).add(V(-260, 420 * y, 190)); gunes.target.position.copy(pt);
    hedef.forEach((o) => { if (!o) return; const u = ss(170, 60, Math.abs(o.m - s.m)), b = 9.5 * u * (1 + Math.sin(zaman / 500) * 0.025); o.s.scale.set(b, b, 1); o.s.visible = u > 0.01; });
    r.render(sc, cam); return {m: s.m, evre: s.evre};
  };
  /* Metin bir solda bir sağda durur; görüntü karşı tarafa kayar */
  const taraf0 = (q) => { const i = Math.floor(q), f = ss(0.3, 0.7, q - i), s = (k) => (k % 2 ? -1 : 1); return s(i) + (s(i + 1) - s(i)) * f; };
  return {kare, sarsinti, BOY};
}

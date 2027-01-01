'use strict';
const $ = (s, k = document) => k.querySelector(s), $$ = (s, k = document) => [...k.querySelectorAll(s)];
const kac = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const NF = new Intl.NumberFormat('tr-TR', {minimumFractionDigits: 2, maximumFractionDigits: 2}), NS = new Intl.NumberFormat('tr-TR', {maximumFractionDigits: 4}), NK = new Intl.NumberFormat('tr-TR', {notation: 'compact', maximumFractionDigits: 1});
const para = k => k == null ? '' : NF.format(k / 100), tarih = t => t ? t.slice(0, 10).split('-').reverse().join('.') : '';
const kucuk = s => String(s ?? '').toLocaleLowerCase('tr');
const SAYISAL = new Set(['para', 'fiyat', 'sayi', 'oran']);
/* Simge seti: 24'lük ızgara, tek çizgi kalınlığı; class="d" olan parça metre sarısıyla dolar. */
const SIMGE = {
  fatura: '<path d="M5.5 3h13v18l-2.2-1.5-2.1 1.5-2.2-1.5L9.8 21l-2.1-1.5L5.5 21z"/><path d="M9 7h6M9 10h6"/><path class="d" d="M9 13h6v3.2H9z"/>',
  odeme: '<rect x="2" y="7" width="13.5" height="10" rx="1.5"/><circle class="d" cx="8.75" cy="12" r="2.3"/><path d="M20 18V6M17 9l3-3 3 3"/>',
  tahsilat: '<rect x="2" y="7" width="13.5" height="10" rx="1.5"/><circle class="d" cx="8.75" cy="12" r="2.3"/><path d="M20 6v12M17 15l3 3 3-3"/>',
  cek: '<rect x="2" y="6" width="20" height="12" rx="1.5"/><path class="d" d="M15 8.8h4v3h-4z"/><path d="M5 10h6.5M5 14.8c1.5-1.8 2.3 1.4 3.8 0s2 .8 3.7 0"/>',
  siparis: '<path d="M8 4.5H5v16.5h14V4.5h-3"/><rect class="d" x="8" y="2.7" width="8" height="3.8" rx="1"/><path d="M8.5 11h7M8.5 14.5h7M8.5 18h4"/>',
  teklif: '<path d="M12 3.5V20M7.5 20h9M4.5 6.5h15"/><path class="d" d="M1.8 14l2.9-7 2.9 7a2.9 2.3 0 0 1-5.8 0z"/><path d="M16.4 14l2.9-7 2.9 7a2.9 2.3 0 0 1-5.8 0z"/>',
  satis: '<path d="M18 9V8l-5-5H4.5v18H18v-3"/><path class="d" d="M13 3v5h5z"/><path d="M9.5 13.5H22M19 10.5l3 3-3 3"/>',
  taksit: '<rect x="3" y="5" width="18" height="16" rx="1.5"/><path d="M3 10h18M8 2.8v4M16 2.8v4"/><path class="d" d="M13 13h4.5v4.5H13z"/>',
  ekstre: '<path d="M4.5 3h15v18h-15zM8 7h8"/><path class="d" d="M8 13h3v5H8z"/><path d="M13 10h3v8h-3z"/>',
  kasa: '<ellipse class="d" cx="9" cy="6.5" rx="6.5" ry="3"/><path d="M2.5 6.5v5c0 1.5 2.8 2.9 6.3 3M2.5 11.5v5c0 1.5 2.8 2.9 6.3 3M15.5 6.5v2.8"/><circle cx="16.5" cy="15.3" r="5"/>',
  degis: '<path d="M4 8h16M16.5 4.5L20 8l-3.5 3.5M20 16H4M7.5 12.5L4 16l3.5 3.5"/>',
  cari: '<rect x="2" y="4.5" width="20" height="15" rx="1.5"/><circle class="d" cx="8.3" cy="10" r="2.3"/><path d="M4.8 16.3c.4-2 1.7-2.8 3.5-2.8s3.1.8 3.5 2.8M14.8 10H19M14.8 13.5H19"/>',
  arti: '<rect class="d" x="3" y="3" width="18" height="18" rx="3"/><path class="i" d="M12 7.5v9M7.5 12h9"/>',
  kaydet: '<path d="M4 4h13l3 3v13H4zM8 4v5h7V4"/><path class="d" d="M7.5 13h9v7h-9z"/>',
  excel: '<path d="M3 4h18v16H3z"/><path class="d" d="M3 4h18v5H3z"/><path d="M9 9v11M15 9v11M3 14.5h18"/>',
  yazdir: '<path d="M7 9V3h10v6M7 17H3V9h18v8h-4"/><path class="d" d="M7 14h10v7H7z"/>',
  yukle: '<path d="M4 15v5h16v-5M12 15.5V4M7.5 8.5L12 4l4.5 4.5"/>',
  geri: '<path d="M8.5 4.5L4 9l4.5 4.5M4 9h10.5a5.5 5.5 0 0 1 0 11H10"/>',
  ara: '<circle class="d" cx="10.5" cy="10.5" r="7"/><path d="M15.7 15.7L21 21"/>',
  rapor: '<path d="M4.5 3h15v18h-15z"/><path class="d" d="M8 6.5h8v4H8z"/><path d="M8 14h8M8 17.5h5"/>',
  yenile: '<path d="M20 11A8 8 0 0 0 5.7 7L4 9M4 4v5h5M4 13a8 8 0 0 0 14.3 4l1.7-2M20 20v-5h-5"/>',
  carpi: '<path d="M6 6l12 12M18 6L6 18"/>',
  kalemler: '<path d="M10 6h11M10 12h11M10 18h11"/><path class="d" d="M3 4.3h3.4v3.4H3zM3 10.3h3.4v3.4H3zM3 16.3h3.4v3.4H3z"/>',
  defter: '<path d="M4.5 3h15v18h-15z"/><path class="d" d="M4.5 3h4v18h-4z"/><path d="M12 8h4M12 12h4"/>',
  kilit: '<rect class="d" x="4.5" y="11" width="15" height="10" rx="1.5"/><path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>',
  kilit_ac: '<rect class="d" x="4.5" y="11" width="15" height="10" rx="1.5"/><path d="M8 11V7a4 4 0 0 1 7.7-1.5"/>',
  iptal: '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
  tamam: '<path d="M4.5 12.5l5 5L20 7"/>',
  saat: '<circle class="d" cx="12" cy="12" r="8.7"/><path d="M12 7v5.3l3.5 2"/>',
  sil: '<path d="M4 6.5h16M9 6.5v-3h6v3M6 6.5l1 14h10l1-14M10 10.5v6M14 10.5v6"/>',
  zil: '<path class="d" d="M6 17v-6a6 6 0 0 1 12 0v6l1.5 1.5h-15z"/><path d="M10 21.3h4"/>',
  atac: '<path d="M19.5 11.5l-7.8 7.8a4.7 4.7 0 0 1-6.7-6.7l8.2-8.1a3.2 3.2 0 0 1 4.5 4.5l-8.1 8a1.6 1.6 0 0 1-2.3-2.3l7-7"/>',
  kalem: '<path class="d" d="M4 20l1-4.5L16 4.5 19.5 8 8.5 19z"/>',
  uyari: '<path class="d" d="M12 3.5l9.5 17h-19z"/><path d="M12 10v5M12 17.5v.2"/>',
  huni: '<path class="d" d="M3.5 5h17L14 12.5V19l-4 2v-8.5z"/>',
  asagi: '<path d="M7 10l5 5 5-5"/>', artan: '<path d="M12 19V5M6.5 10.5L12 5l5.5 5.5"/>', azalan: '<path d="M12 5v14M6.5 13.5L12 19l5.5-5.5"/>',
  goz: '<path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12z"/><circle class="d" cx="12" cy="12" r="3.2"/>',
  hesap: '<rect x="4.5" y="3" width="15" height="18" rx="1.5"/><path class="d" d="M8 6h8v4H8z"/><path d="M8.5 14h.1M12 14h.1M15.5 14h.1M8.5 17.5h.1M12 17.5h.1M15.5 17.5h.1"/>',
  insaat: '<path d="M7.5 21V3M4.5 21h6M2.5 7.5h19M7.5 3l10 4.5M17.5 7.5v4.5"/><path class="d" d="M15 12h5v4.5h-5z"/>',
  mudur: '<path d="M3 8h18v12H3zM9 8V4.5h6V8M3 13.5h18"/><path class="d" d="M10.3 12h3.4v3.5h-3.4z"/>',
  kisi: '<circle class="d" cx="12" cy="8" r="4.2"/><path d="M4.3 20.5c.7-4.3 3.7-6 7.7-6s7 1.7 7.7 6"/>',
};
const ik = a => `<svg class="ik" viewBox="0 0 24 24" aria-hidden="true">${SIMGE[a] || ''}</svg>`;
/* Marka: tablo hücrelerinden yükselen yapı. simge.svg ile aynı çizim. */
const MARKA = '<svg viewBox="5 3 22 26" aria-hidden="true"><g fill="#fff"><path d="M6 22.5h6v5H6zM6 16.5h6v5H6zM13 22.5h6v5h-6zM13 16.5h6v5h-6zM13 10.5h6v5h-6zM20 22.5h6v5h-6zM20 16.5h6v5h-6zM20 10.5h6v5h-6z"/></g><path fill="#ffc933" d="M20 4.5h6v5h-6z"/></svg>';
const S = {ben: null, sec: {}, proje: +(localStorage.proje || 0) || null, degisim: 0, kayitli: new Set()};

async function api(yol, secenek = {}) {
  const o = {method: secenek.m || (secenek.g || secenek.f ? 'POST' : 'GET'), headers: {}};
  if (o.method !== 'GET') o.headers['X-SP'] = '1';
  if (secenek.g) { o.headers['Content-Type'] = 'application/json'; o.body = JSON.stringify(secenek.g); }
  if (secenek.f) o.body = secenek.f;
  let r;
  try { r = await fetch('/api/' + yol, o); } catch { throw Object.assign(new Error('Sunucuya ulaşılamıyor. İnternet bağlantınızı kontrol edin.'), {alanlar: {}}); }
  if (secenek.ham && r.ok) return r;
  let j = {}; try { j = await r.json(); } catch {}
  if (!r.ok) {
    if (r.status === 401 && S.ben) { S.ben = null; girisEkrani(); }
    throw Object.assign(new Error(j.hata || 'Beklenmeyen bir hata oluştu, tekrar deneyin.'), {alanlar: j.alanlar || {}});
  }
  return j;
}
const post = (y, g = {}) => api(y, {g});

let _t;
function bildir(m, kotu) { $('.toast')?.remove(); clearTimeout(_t); const e = document.createElement('div'); const t = kotu ? 'kotu' : /…$| yok\b|dakika/.test(m) ? 'bilgi' : 'iyi'; e.className = 'toast ' + t; e.setAttribute('role', kotu ? 'alert' : 'status'); e.innerHTML = ik({kotu: 'uyari', bilgi: 'saat', iyi: 'tamam'}[t]); e.append(m); document.body.append(e); _t = setTimeout(() => e.remove(), kotu ? 7000 : 3500); }
const dene = f => async (...a) => { try { return await f(...a); } catch (e) { bildir(e.message, true); } };

/* "12.500,50", "12500.5", "=1000*1,2" */
function sayiCoz(s) {
  s = String(s).trim(); if (!s) return null;
  const tek = t => { t = t.replace(/[^\d.,]/g, ''); const v = t.lastIndexOf(','), n = t.lastIndexOf('.'); if (v >= 0 && n >= 0) t = v > n ? t.replace(/\./g, '').replace(',', '.') : t.replace(/,/g, ''); else if (v >= 0) t = t.replace(',', '.'); else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, ''); return t === '' ? NaN : Number(t); };
  if (s[0] !== '=') { const m = s.replace(/\s|TL|₺|%/gi, ''); return /^[+-]?[\d.,]+$/.test(m) ? tek(m) * (m[0] === '-' ? -1 : 1) : NaN; }
  const p = s.slice(1).match(/[\d.,]+|[-+*/()]/g) || []; if (p.join('') !== s.slice(1).replace(/\s/g, '')) return NaN;
  let i = 0;
  const c = () => { if (p[i] === '-') { i++; return -c(); } if (p[i] === '(') { i++; const v = t(); i++; return v; } return p[i] ? tek(p[i++]) : NaN; };
  const u = () => { let v = c(); while (p[i] === '*' || p[i] === '/') v = p[i++] === '*' ? v * c() : v / c(); return v; };
  const t = () => { let v = u(); while (p[i] === '+' || p[i] === '-') v = p[i++] === '+' ? v + u() : v - u(); return v; };
  const v = t(); return i === p.length ? v : NaN;
}
function tarihCoz(s) {
  s = s.trim(); if (!s) return null; const b = S.ben.bugun;
  if (/^bug/i.test(s)) return b;
  let m = s.match(/^(\d{4})-(\d\d)-(\d\d)$/); if (m) return s;
  m = s.match(/^(\d{1,2})[.,\/\- ](\d{1,2})(?:[.,\/\- ](\d{2}|\d{4}))?$/) || s.match(/^(\d\d)(\d\d)(\d{4}|\d\d)?$/); if (!m) return NaN;
  let y = m[3] ? (+m[3] < 100 ? 2000 + +m[3] : +m[3]) : +b.slice(0, 4);
  /* Yıl yazılmadıysa bugüne en yakın olan: ocakta yazılan 31.12 geçen yıldır */
  if (!m[3]) { const f = m[2] - +b.slice(5, 7); y += f > 6 ? -1 : f < -6 ? 1 : 0; }
  const t = new Date(Date.UTC(y, m[2] - 1, m[1]));
  return t.getUTCDate() === +m[1] && t.getUTCMonth() === m[2] - 1 ? t.toISOString().slice(0, 10) : NaN;
}
const refAd = (sayfa, id) => id == null ? '' : S.harita?.[sayfa]?.get(id)?.ad ?? `#${id}`;
function goster(a, v) {
  if (v == null || v === '') return '';
  return {para: () => para(v), fiyat: () => NF.format(v) !== NS.format(v) && Math.round(v * 100) / 100 !== v ? NS.format(v) : NF.format(v), sayi: () => NS.format(v), oran: () => '%' + NS.format(v), tarih: () => tarih(v), ref: () => refAd(a.ref, v), dosya: () => 'Aç'}[a.tip]?.() ?? String(v);
}
async function secenekYukle() { S.sec = await api('secenekler'); S.harita = {}; for (const k in S.sec) S.harita[k] = new Map(S.sec[k].map(x => [x.id, x])); }

/* pencere: alanlar [{ad,baslik,tip,secenek,zorunlu,vars,ipucu}] */
function pencere({baslik, metin, html, alanlar = [], tamam = 'Tamam', iptal = 'Vazgeç', tehlike, uygula}) {
  return new Promise(coz => {
    const d = document.createElement('dialog');
    d.innerHTML = `<form method="dialog"><header>${kac(baslik)}</header><div class="ic">${metin ? `<p>${kac(metin)}</p>` : ''}${html || ''}<div class="form">${alanlar.map(formAlani).join('')}</div><p class="hatay" role="alert"></p></div><footer>${iptal ? `<button type="button" class="dg" data-i>${kac(iptal)}</button>` : ''}${tamam ? `<button class="dg ${tehlike ? 'kir' : 'ana'}" value="1">${kac(tamam)}</button>` : ''}</footer></form>`;
    document.body.append(d); let s;
    const kapat = v => { d.close(); d.remove(); coz(v); };
    d.addEventListener('cancel', e => { e.preventDefault(); kapat(null); }); $('[data-i]', d)?.addEventListener('click', () => kapat(null));
    dosyaAlanlari(d);
    $('form', d).addEventListener('submit', async e => {
      e.preventDefault(); const t = $('footer .ana, footer .kir', d); if (!t) return kapat(null); t.disabled = true; $$('.hatali', d).forEach(x => x.classList.remove('hatali'));
      try { s = await formOku(d, alanlar); kapat(uygula ? (await uygula(s)) ?? true : s); }
      catch (x) { $('.hatay', d).textContent = [x.message, ...Object.values(x.alanlar || {})].join(' '); for (const a in x.alanlar || {}) $(`[name="${a}"]`, d)?.classList.add('hatali'); t.disabled = false; }
    });
    d.showModal(); ($('input,select,textarea', d) || $('footer .ana,footer .kir', d))?.focus();
  });
}
function formAlani(a) {
  const v = a.vars ?? '', o = `name="${a.ad}"${a.zorunlu ? ' required' : ''}`;
  let g;
  if (a.tip === 'secim') g = `<select ${o}>${a.zorunlu && !a.vars ? '<option value="">Seçin</option>' : ''}${a.secenek.map(x => { const [d, m] = Array.isArray(x) ? x : [x, x]; return `<option value="${kac(d)}"${String(d) === String(v) ? ' selected' : ''}>${kac(m)}</option>`; }).join('')}</select>`;
  else if (a.tip === 'ref') g = `<select ${o}><option value="">${a.zorunlu ? 'Seçin' : '(yok)'}</option>${(S.sec[a.ref] || []).filter(a.suz || (() => true)).map(x => `<option value="${x.id}"${x.id === v ? ' selected' : ''}>${kac(x.ad)}</option>`).join('')}</select>`;
  else if (a.tip === 'uzun') g = `<textarea ${o} rows="3">${kac(v)}</textarea>`;
  else if (a.tip === 'dosya') g = `<input type="file" ${o}>`;
  else g = `<input type="${{tarih: 'date', sifre: 'password', eposta: 'email'}[a.tip] || 'text'}" ${o} value="${kac(a.tip === 'para' && v !== '' ? para(v) : v)}"${a.tip === 'sifre' ? ' autocomplete="' + (a.yeni ? 'new-password' : 'current-password') + '"' : ''}${a.tip === 'para' ? ' inputmode="decimal"' : ''}>`;
  return `<label class="${a.tip === 'uzun' ? 'genis' : ''}"><span>${kac(a.baslik)}${a.zorunlu ? ' *' : ''}</span>${g}${a.ipucu ? `<small>${kac(a.ipucu)}</small>` : ''}</label>`;
}
function dosyaAlanlari() {}
async function formOku(kap, alanlar) {
  const s = {};
  for (const a of alanlar) {
    const e = $(`[name="${a.ad}"]`, kap); if (!e) continue;
    if (a.tip === 'dosya') { s[a.ad] = e.files[0] ? (a.ham ? e.files[0] : (await belgeYukle(e.files[0], a.sayfa)).id) : null; continue; }
    let v = a.tip === 'sifre' ? e.value : e.value.trim();
    if (a.tip === 'para' && v) { v = sayiCoz(v); if (Number.isNaN(v)) throw Object.assign(new Error('Tutar anlaşılamadı.'), {alanlar: {[a.ad]: ''}}); v = Math.round(v * 100); }
    if (a.tip === 'ref') v = v ? +v : null;
    s[a.ad] = v === '' ? null : v;
  }
  return s;
}
async function belgeYukle(dosya, sayfa) { const f = new FormData(); f.append('sayfa', sayfa); f.append('dosya', dosya); return api('belge', {f}); }
const belgeAc = id => window.open('/api/belge/' + id, '_blank', 'noopener');
function indir(yol) { const a = document.createElement('a'); a.href = '/api/' + yol; a.download = ''; a.click(); }

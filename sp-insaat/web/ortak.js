'use strict';
const $ = (s, k = document) => k.querySelector(s), $$ = (s, k = document) => [...k.querySelectorAll(s)];
const kac = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const NF = new Intl.NumberFormat('tr-TR', {minimumFractionDigits: 2, maximumFractionDigits: 2}), NS = new Intl.NumberFormat('tr-TR', {maximumFractionDigits: 4}), NK = new Intl.NumberFormat('tr-TR', {notation: 'compact', maximumFractionDigits: 1});
const para = k => k == null ? '' : NF.format(k / 100), tarih = t => t ? t.slice(0, 10).split('-').reverse().join('.') : '';
const kucuk = s => String(s ?? '').toLocaleLowerCase('tr');
const SAYISAL = new Set(['para', 'fiyat', 'sayi', 'oran']);
const S = {ben: null, sec: {}, proje: +(localStorage.proje || 0) || null, degisim: 0};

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
function bildir(m, kotu) { $('.toast')?.remove(); clearTimeout(_t); const e = document.createElement('div'); e.className = 'toast' + (kotu ? ' kotu' : ''); e.setAttribute('role', kotu ? 'alert' : 'status'); e.textContent = m; document.body.append(e); _t = setTimeout(() => e.remove(), kotu ? 7000 : 3500); }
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
  return {para: () => para(v), fiyat: () => NF.format(v) !== NS.format(v) && Math.round(v * 100) / 100 !== v ? NS.format(v) : NF.format(v), sayi: () => NS.format(v), oran: () => '%' + NS.format(v), tarih: () => tarih(v), ref: () => refAd(a.ref, v), dosya: () => '📎 Aç'}[a.tip]?.() ?? String(v);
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

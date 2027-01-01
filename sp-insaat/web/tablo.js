'use strict';
/* Excel gibi davranan tablo: hücre gezinme, yazınca düzenleme, seçim toplamı, yapıştırma, süzme, sıralama. */
const harf = i => (i >= 26 ? String.fromCharCode(64 + Math.floor(i / 26)) : '') + String.fromCharCode(65 + i % 26);
class Tablo {
  constructor(kap, o) {
    Object.assign(this, {kap, sut: o.sutunlar, ham: o.satirlar, toplam: o.toplam, ek: o.ekle, o, r: 0, c: 0, r2: 0, c2: 0, suz: {}, sira: null, taslak: o.taslaklar || []});
    kap.innerHTML = `<table class="tablo" role="grid"><colgroup><col style="width:calc(92px*var(--z))">${this.sut.map(s => `<col style="width:calc(${Math.round((s.gen || 130) * 1.05)}px*var(--z))">`).join('')}</colgroup><thead></thead><tbody></tbody><tfoot></tfoot></table>`;
    kap.tabIndex = 0; this.g = $('tbody', kap);
    kap.onscroll = () => this.ciz(); kap.onkeydown = e => this.tus(e); kap.onpaste = e => this.yapistir(e); kap.oncopy = e => this.kopyala(e);
    kap.onmousedown = e => this.bas(e); kap.onmouseover = e => { if (this.suruk) { const h = this.hucre(e.target); if (h) { this.r2 = h[0]; this.c2 = h[1]; this.ciz(); this.secildi(); } } };
    window.onmouseup = () => this.suruk = false;
    kap.ondblclick = e => { if (this.hucre(e.target)) this.duzenle(); };
    kap.ondragover = e => e.preventDefault(); kap.ondrop = e => { e.preventDefault(); const h = this.hucre(e.target), f = e.dataTransfer.files[0]; if (h && f && this.sut[h[1]].tip === 'dosya') { this.sec(...h); this.dosya(f); } };
    this.hazirla(); if (o.sona) { this.r = this.r2 = Math.max(this.L.length - 1, 0); this.c = this.c2 = this.ilkSutun(); } this.ciz();
    if (o.sona) kap.scrollTop = kap.scrollHeight; this.ciz(); this.secildi();
  }
  get yuk() { return 34 * (parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--z')) || 1); }
  ilkSutun() { const i = this.sut.findIndex(s => !s.hesap && !s.sanal); return i < 0 ? 0 : i; }
  deger(s, r) { return r.d ? r.d[s.ad] : r[s.ad]; }
  hazirla() {
    let L = this.ham.slice();
    for (const k in this.suz) { const s = this.sut[k], q = kucuk(this.suz[k]); L = L.filter(r => kucuk(goster(s, r[s.ad])).includes(q)); }
    if (this.sira) { const s = this.sut[this.sira[0]], y = this.sira[1], g = r => SAYISAL.has(s.tip) || s.tip === 'tarih' ? r[s.ad] : goster(s, r[s.ad]); L.sort((a, b) => { a = g(a); b = g(b); return (a == null || a === '') - (b == null || b === '') || (typeof a === 'string' ? a.localeCompare(b, 'tr') : a - b) * y; }); }
    if (this.ek) { if (!this.taslak.length || Object.keys(this.taslak.at(-1).e).length) this.taslak.push(this.bosTaslak()); L = L.concat(this.taslak); }
    this.L = L; this.r = Math.min(this.r, Math.max(L.length - 1, 0)); this.r2 = Math.min(this.r2, Math.max(L.length - 1, 0));
    $('thead', this.kap).innerHTML = `<tr class="harf"><th class="no"></th>${this.sut.map((_, i) => `<th data-h="${i}">${harf(i)}</th>`).join('')}</tr><tr class="bas"><th class="no">No</th>${this.sut.map((s, i) => `<th data-b="${i}" class="${SAYISAL.has(s.tip) ? 's' : ''}${i in this.suz ? ' suzulu' : ''}" title="Tıklayın: süz ve sırala">${kac(s.baslik)}<span class="ok">${ik(i in this.suz ? 'huni' : this.sira?.[0] === i ? (this.sira[1] > 0 ? 'artan' : 'azalan') : 'asagi')}</span></th>`).join('')}</tr>`;
    const suzlu = Object.keys(this.suz).length > 0;
    $('tfoot', this.kap).innerHTML = this.toplam ? `<tr><td class="no"></td>${this.sut.map((s, i) => `<td class="${SAYISAL.has(s.tip) ? 's' : ''}">${kac(typeof this.toplam[i] === 'string' ? this.toplam[i] + (suzlu ? ' (süzülen)' : '') : this.toplam[i] == null ? '' : goster(s, suzlu ? (/bakiye \(/i.test(s.baslik) ? null : this.L.reduce((t, r) => t + (r[s.ad] || 0), 0)) : this.toplam[i]))}</td>`).join('')}</tr>` : '';
  }
  bosTaslak() { const d = {}; for (const s of this.sut) if (s.vars != null && !s.sanal) d[s.ad] = s.vars === 'bugun' ? S.ben.bugun : s.vars; if (S.proje && this.sut.some(s => s.ad === 'proje_id')) d.proje_id = S.proje; return {d, e: {}, h: {}}; }
  ciz() {
    if (this.ed) return;
    const h = this.yuk, bas = this.hepsi ? 0 : Math.max(0, Math.floor(this.kap.scrollTop / h) - 8), son = this.hepsi ? this.L.length : Math.min(this.L.length, bas + Math.ceil(this.kap.clientHeight / h) + 20), [r1, r2] = [Math.min(this.r, this.r2), Math.max(this.r, this.r2)], [c1, c2] = [Math.min(this.c, this.c2), Math.max(this.c, this.c2)];
    const bos = n => n > 0 ? `<tr style="height:${n * h}px"><td colspan="${this.sut.length + 1}" style="border:0"></td></tr>` : '';
    let m = bos(bas);
    for (let i = bas; i < son; i++) {
      const r = this.L[i], t = !!r.d, kirli = t && Object.keys(r.e).length, sin = t ? 'taslak' : (r.onay === 'bekliyor' ? 'bekliyor' : r.onay === 'red' ? 'red' : '') + (r.talep_var ? ' talepli' : '') + (S.kayitli.has(this.o.sayfa + ':' + r.id) ? ' kayitli' : '');
      const [im, ne] = t ? [] : r.onay === 'bekliyor' ? ['saat', 'Yönetici onayı bekliyor'] : r.onay === 'red' ? ['carpi', 'Reddedildi'] : r.talep_var ? ['saat', 'Talep yönetici onayında'] : S.kayitli.has(this.o.sayfa + ':' + r.id) ? ['tamam', 'Az önce kaydettiniz'] : [];
      m += `<tr class="${sin}"><td class="no${i >= r1 && i <= r2 ? ' sec' : ''}"${ne ? ` title="${ne}"` : ''}>${im ? ik(im) : ''}${t ? kirli ? '<button class="kay" data-k title="Satırı kaydet (Ctrl+S)">Kaydet</button>' : ik('kalem') + 'Yeni' : r.id ?? i + 1}</td>`;
      this.sut.forEach((s, j) => {
        const v = this.deger(s, r), sec = i >= r1 && i <= r2 && j >= c1 && j <= c2, ha = t && r.h[s.ad];
        let ic = kac(goster(s, v)), k = SAYISAL.has(s.tip) ? 's' : '';
        if (s.hesap || s.sanal) k += ' hesap'; if (s.tip === 'para' && v < 0) k += ' eksi'; if (sec) k += ' ar'; if (i === this.r && j === this.c) k += ' im'; if (ha) k += ' hata';
        if (s.tip === 'dosya' && v) ic = `<span class="belge" data-d="${v}">${ik('atac')}Aç</span>`; else if (s.tip === 'dosya' && !v && (t || this.o.doldurulur?.(s, r))) ic = `<span class="yukle">${ik('yukle')}Yükle</span>`;
        if (t && s.zorunlu && (v == null || v === '') && s.tip !== 'dosya') k += ' zor'; if (ha) ic = ik('uyari') + ic;
        m += `<td class="${k}" data-r="${i}" data-c="${j}"${ha ? ` title="${kac(ha)}"` : ''}>${ic}</td>`;
      });
      m += '</tr>';
    }
    this.g.innerHTML = m + bos(this.L.length - son) + this.dolgu();
    $$('.harf th[data-h]', this.kap).forEach((e, i) => e.classList.toggle('sec', i >= c1 && i <= c2));
  }
  /* Excel gibi: kayıtların altında boş satırlar */
  dolgu() { let m = '', n = Math.max(0, Math.floor(this.kap.clientHeight / this.yuk) - this.L.length - 2 - (this.toplam ? 1 : 0)); while (n-- > 0) m += `<tr class="dolgu"><td class="no"></td>${'<td></td>'.repeat(this.sut.length)}</tr>`; return m; }
  hucre(e) { const t = e.closest?.('td[data-r]'); return t && [+t.dataset.r, +t.dataset.c]; }
  bas(e) {
    if (e.target.closest('.editor')) return;
    if (this.ed && !this.bitir()) { e.preventDefault(); return; }
    if (e.target.closest('[data-k]')) { const i = [...this.g.children].indexOf(e.target.closest('tr')); e.preventDefault(); const r = this.L[+$('td[data-r]', this.g.children[i]).dataset.r]; return this.o.kaydet(r); }
    const b = e.target.closest('th[data-b]'); if (b) return this.suzgec(+b.dataset.b, b);
    const h = this.hucre(e.target); if (!h) return;
    if (e.button === 2) { if (!(h[0] >= Math.min(this.r, this.r2) && h[0] <= Math.max(this.r, this.r2))) this.sec(...h); return; }
    if (e.target.dataset.d) { this.sec(...h); return belgeAc(e.target.dataset.d); }
    e.preventDefault(); this.kap.focus({preventScroll: true});
    const ayni = h[0] === this.r && h[1] === this.c;
    if (e.shiftKey) { this.r2 = h[0]; this.c2 = h[1]; this.ciz(); this.secildi(); } else { this.sec(...h); this.suruk = true; if ($('.yukle', this.td()) || ayni && this.L[h[0]].d && this.sut[h[1]].tip === 'secim') { this.suruk = false; this.duzenle(); } }
  }
  td(r = this.r, c = this.c) { return $(`td[data-r="${r}"][data-c="${c}"]`, this.g); }
  sec(r, c, kaydir = true) {
    this.r = this.r2 = Math.max(0, Math.min(r, this.L.length - 1)); this.c = this.c2 = Math.max(0, Math.min(c, this.sut.length - 1));
    const h = this.yuk, k = this.kap, ust = this.r * h, b = k.clientHeight - h * 3.2; if (kaydir) { if (ust < k.scrollTop) k.scrollTop = ust; else if (ust > k.scrollTop + b) k.scrollTop = ust - b; }
    this.ciz(); const t = this.td(); if (t && kaydir) { const s = t.offsetLeft, g = h * 2; if (s - g < k.scrollLeft) k.scrollLeft = s - g; else if (s + t.offsetWidth > k.scrollLeft + k.clientWidth) k.scrollLeft = s + t.offsetWidth - k.clientWidth + 10; }
    this.secildi();
  }
  satir() { return this.L[this.r]; }
  secildi() {
    const s = this.sut[this.c], r = this.satir(); if (!s || !r) return this.o.secildi?.(null);
    let t = 0, n = 0, para_ = false;
    for (let i = Math.min(this.r, this.r2); i <= Math.max(this.r, this.r2); i++) for (let j = Math.min(this.c, this.c2); j <= Math.max(this.c, this.c2); j++) { const q = this.sut[j], v = this.deger(q, this.L[i]); if (v != null && v !== '' && SAYISAL.has(q.tip)) { t += q.tip === 'para' ? v / 100 : +v; n++; para_ ||= q.tip === 'para'; } }
    this.o.secildi?.({ad: harf(this.c) + (this.r + 1), sutun: s, satir: r, metin: goster(s, this.deger(s, r)), toplam: t, adet: n});
  }
  tus(e) {
    if (this.ed) return; const k = e.key, c = e.ctrlKey || e.metaKey, ok = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1], PageUp: [-15, 0], PageDown: [15, 0]}[k];
    if (c && kucuk(k) === 's') { e.preventDefault(); const r = this.satir(); return r?.d ? this.o.kaydet(r) : null; }
    if (ok) { e.preventDefault(); if (e.shiftKey) { this.r2 = Math.max(0, Math.min(this.r2 + ok[0], this.L.length - 1)); this.c2 = Math.max(0, Math.min(this.c2 + ok[1], this.sut.length - 1)); this.ciz(); this.secildi(); } else this.sec(this.r + (c ? ok[0] * 1e6 : ok[0]), this.c + (c ? ok[1] * 1e3 : ok[1])); }
    else if (k === 'Tab') { const y = this.c + (e.shiftKey ? -1 : 1); if (y < 0 || y >= this.sut.length) return; e.preventDefault(); this.ileri(e.shiftKey ? -1 : 1); }
    else if (k === 'Enter' || k === 'F2') { e.preventDefault(); this.duzenle(); }
    else if (k === 'Home') { e.preventDefault(); this.sec(c ? 0 : this.r, 0); } else if (k === 'End') { e.preventDefault(); this.sec(c ? 1e6 : this.r, this.sut.length - 1); }
    else if (k === 'Delete' || k === 'Backspace') { e.preventDefault(); if (this.satir()?.d) this.yaz(this.satir(), this.sut[this.c], null); else this.duzenle(''); }
    else if (k.length === 1 && !c && !e.altKey) { e.preventDefault(); this.duzenle(k); }
  }
  ileri(y = 1) { let c = this.c + y; const t = this.satir()?.d; while (t && this.sut[c] && (this.sut[c].hesap || this.sut[c].sanal)) c += y; this.sec(this.r, c); }
  duzenle(ilk) {
    const s = this.sut[this.c], r = this.satir(); if (!s || !r || !this.o.yazilir?.(s, r)) return;
    if (s.tip === 'dosya') return this.dosya();
    const td = this.td(); if (!td) return; const e = document.createElement('input'); e.className = 'editor'; e.setAttribute('aria-label', s.baslik); e.autocomplete = 'off';
    const v = this.deger(s, r); e.value = ilk ?? (SAYISAL.has(s.tip) && v != null ? (s.tip === 'para' ? NF.format(v / 100) : NS.format(v)) : goster(s, v)); td.append(e); this.ed = {e, s, r, ilk: ilk == null ? e.value : undefined};
    e.focus(); if (ilk == null) e.select();
    if (s.tip === 'secim' || s.tip === 'ref') this.liste(ilk ?? '');
    e.oninput = () => (s.tip === 'secim' || s.tip === 'ref') && this.liste(e.value);
    e.onkeydown = x => {
      x.stopPropagation(); const l = this.ed?.l;
      if (x.key === 'Escape') { this.kapat(); this.ciz(); this.kap.focus(); }
      else if (l && (x.key === 'ArrowDown' || x.key === 'ArrowUp')) { x.preventDefault(); const d = $$('div', l), i = d.findIndex(q => q.classList.contains('v')); d[i]?.classList.remove('v'); const y = d[(i + (x.key === 'ArrowDown' ? 1 : -1) + d.length) % d.length]; y?.classList.add('v'); y?.scrollIntoView({block: 'nearest'}); }
      else if (x.key === 'Enter' || x.key === 'Tab') { x.preventDefault(); if (this.bitir()) { this.kap.focus(); r.d ? this.ileri(x.shiftKey ? -1 : 1) : x.key === 'Enter' ? this.sec(this.r + 1, this.c) : this.sec(this.r, this.c + 1); } }
    };
    e.onblur = () => setTimeout(() => { if (this.ed?.e === e && document.activeElement !== e && !document.querySelector('dialog[open]')) this.bitir(true); }, 150);
    if (s.tip === 'tarih') { const b = document.createElement('input'); b.type = 'date'; b.tabIndex = -1; b.value = v || S.ben.bugun; b.style.cssText = 'position:absolute;right:2px;top:4px;width:26px;height:calc(100% - 8px);z-index:5;border:0;padding:0;background:#fff'; b.setAttribute('aria-label', 'Takvimden seç'); b.onmousedown = x => { x.preventDefault(); x.stopPropagation(); b.showPicker?.(); }; b.onchange = () => { e.value = tarih(b.value); this.bitir(); this.kap.focus(); }; td.append(b); }
  }
  liste(q) {
    const {e, s, r} = this.ed; this.ed.l?.remove(); const l = document.createElement('div'); l.className = 'liste'; q = kucuk(q);
    let L = s.tip === 'secim' ? s.secenek.map(x => ({id: x, ad: x})) : (S.sec[s.ref] || []).filter(x => x.onay === 'onayli' && (!s.proje_suz || !(r.d ?? r).proje_id || !x.proje_id || x.proje_id === (r.d ?? r).proje_id));
    L = this.o.secenekSuz?.(s, r.d ?? r, L) ?? L; L = L.filter(x => !q || kucuk(x.ad).includes(q)).slice(0, 200);
    l.innerHTML = L.map((x, i) => `<div data-i="${i}" class="${i === 0 && (q || s.tip === 'secim') ? 'v' : ''}">${kac(x.ad)}${x.toplam || x.tutar ? ` <span class="soluk">${para(x.toplam || x.tutar)}</span>` : ''}</div>`).join('') || '<div class="soluk">Bulunamadı</div>';
    if (s.tip === 'ref' && this.o.yeniRef?.(s)) l.insertAdjacentHTML('beforeend', `<div class="yeni" data-y>＋ Yeni ekle${q ? `: ${kac(e.value)}` : ''}</div>`);
    const k = e.getBoundingClientRect(); document.body.append(l); l.style.left = Math.min(k.left, innerWidth - l.offsetWidth - 8) + 'px'; l.style.top = (k.bottom + l.offsetHeight > innerHeight ? Math.max(4, k.top - l.offsetHeight) : k.bottom) + 'px';
    l.onmousedown = x => { x.preventDefault(); const d = x.target.closest('div[data-i],div[data-y]'); if (!d) return; if ('y' in d.dataset) { const m = e.value; this.kapat(); this.ciz(); return this.o.yeniRef(s, true, m, r); } this.ed.sec = L[+d.dataset.i].id; this.bitir(); this.kap.focus(); if (r.d) this.ileri(); };
    this.ed.l = l; this.ed.L = L;
  }
  kapat() { this.ed?.l?.remove(); const e = this.ed?.e; this.ed = null; e?.remove(); }
  bitir(zorla) {
    const d = this.ed; if (!d) return true; const {e, s, r} = d; let v = e.value.trim(), h;
    if (d.sec !== undefined) v = d.sec;
    else if (v === d.ilk && !('sec' in d) && (v || s.tip !== 'secim')) { const i = $('.v', d.l || document.createElement('i')); if (!i || v) { this.kapat(); this.ciz(); return true; } v = d.L[+i.dataset.i]?.id ?? null; }
    else if (s.tip === 'secim' || s.tip === 'ref') { const i = $('.v', d.l || document.createElement('i')); if (v === '' && (!i || zorla)) v = null; else if (zorla && !v) v = null; else { const x = i && d.L[+i.dataset.i]; if (!x) h = 'Listeden seçin.'; else v = x.id; } }
    else if (SAYISAL.has(s.tip)) { v = sayiCoz(v); if (Number.isNaN(v)) h = 'Sayı anlaşılamadı. Örnek: 12.500,50'; else if (v != null && s.tip === 'para') v = Math.round(v * 100); }
    else if (s.tip === 'tarih') { v = tarihCoz(v); if (Number.isNaN(v)) h = 'Tarih anlaşılamadı. Örnek: 05.01.2027'; }
    else v = v || null;
    if (h) { bildir(h, true); if (!zorla) { e.focus(); e.select(); return false; } this.kapat(); this.ciz(); return true; }
    this.kapat(); this.yaz(r, s, v); return true;
  }
  yaz(r, s, v) { if (r.d) { r.d[s.ad] = v; r.e[s.ad] = 1; delete r.h[s.ad]; this.o.degisti?.(r, s, v); this.hazirla(); this.ciz(); this.secildi(); } else { this.ciz(); if ((r[s.ad] ?? null) !== v) this.o.duzelt(r, s, v); } }
  dosya(f) { const s = this.sut[this.c], r = this.satir(); if (!this.o.yazilir(s, r)) return; const git = async x => { try { bildir('Yükleniyor…'); const b = await belgeYukle(x, this.o.sayfa); bildir(`Yüklendi: ${b.ad}`); this.yaz(r, s, b.id); } catch (e) { bildir(e.message, true); } }; if (f) return git(f); const i = document.createElement('input'); i.type = 'file'; i.accept = '.pdf,.jpg,.jpeg,.png,.webp,.heic,.xlsx,.xls,.csv,.docx,.doc,.xml,.zip'; i.onchange = () => i.files[0] && git(i.files[0]); i.click(); }
  kopyala(e) { if (this.ed) return; const L = []; for (let i = Math.min(this.r, this.r2); i <= Math.max(this.r, this.r2); i++) { const q = []; for (let j = Math.min(this.c, this.c2); j <= Math.max(this.c, this.c2); j++) q.push(goster(this.sut[j], this.deger(this.sut[j], this.L[i]))); L.push(q.join('\t')); } e.clipboardData.setData('text/plain', L.join('\n')); e.preventDefault(); }
  yapistir(e) {
    if (this.ed || !this.satir()?.d) return; e.preventDefault(); const L = e.clipboardData.getData('text/plain').replace(/\r?\n$/, '').split(/\r?\n/).map(x => x.split('\t')); let t = this.taslak.indexOf(this.satir()), at = 0;
    for (const q of L) { if (!this.taslak[t]) this.taslak.push(this.bosTaslak()); const r = this.taslak[t++]; q.forEach((m, j) => { const s = this.sut[this.c + j]; m = m.trim(); if (!s || s.hesap || s.sanal || s.tip === 'dosya' || !m) return; let v = m; if (SAYISAL.has(s.tip)) { v = sayiCoz(m); if (s.tip === 'para') v = Math.round(v * 100); } else if (s.tip === 'tarih') v = tarihCoz(m); else if (s.tip === 'secim') v = s.secenek.find(x => kucuk(x) === kucuk(m)) ?? NaN; else if (s.tip === 'ref') v = (S.sec[s.ref] || []).find(x => kucuk(x.ad) === kucuk(m))?.id ?? NaN; if (Number.isNaN(v)) { at++; r.h[s.ad] = `Anlaşılamadı: ${m}`; r.e[s.ad] = 1; } else { r.d[s.ad] = v; r.e[s.ad] = 1; } }); }
    this.hazirla(); this.ciz(); bildir(at ? `${L.length} satır yapıştırıldı, ${at} hücre anlaşılamadı (kırmızı).` : `${L.length} satır yapıştırıldı. Kontrol edip kaydedin.`, !!at);
  }
  async suzgec(i) { const s = this.sut[i], y = await pencere({baslik: s.baslik, alanlar: [{ad: 'suz', baslik: 'İçinde geçen', vars: this.suz[i] || '', ipucu: 'Boş bırakırsanız hepsi görünür.'}, {ad: 'sira', baslik: 'Sıralama', tip: 'secim', secenek: [['0', 'Değiştirme'], ['1', "A'dan Z'ye / küçükten büyüğe"], ['-1', "Z'den A'ya / büyükten küçüğe"]]}], tamam: 'Uygula'}); if (!y) return; if (y.suz) this.suz[i] = y.suz; else delete this.suz[i]; this.sira = +y.sira ? [i, +y.sira] : this.sira; this.hazirla(); this.sec(0, i); }
  yenile(L) { this.ham = L; if (this.ed) return; this.hazirla(); this.ciz(); }
}
/* Ekranda yalnızca görünen satırlar çizilir; yazdırırken hepsi çizilir. */
for (const [olay, hepsi] of [['beforeprint', true], ['afterprint', false]]) addEventListener(olay, () => { if (S.tablo) { S.tablo.hepsi = hepsi; S.tablo.ciz(); } });

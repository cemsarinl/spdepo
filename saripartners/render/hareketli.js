#!/usr/bin/env node
// Sarı Avukatlık Ortaklığı: hareketli grafik (motion graphics) Reels üreticisi.
// Kullanım: node render/hareketli.js <hareketli.json> <çıktı.mp4> [--kapak <saniye>] [--kare <saniye,saniye,...>] [--bv <bit hızı, örn. 3400k>]
//
// Tek sayfada kesintisiz bir zaman çizelgesi kurulur; her kare için seek(t) çağrılır (deterministik).
// spec: { etiket?, sahneler: [ {tip, sure?, ...} ] }
// Sahne tipleri:
//   tahmin   {soru, secenekler[3], dogru (0-2), ust?, sayi:{deger, ondalik, on?, son?}, alt}
//   grafik   {soru, damga, cubuklar[12] (0-1, şematik), cubuk_notu, cizgi_notu, yanlis, dogru, alt?}
//   hesap    {soru, etiket1, tutar1, rozet, etiket2, tutar2, birim, notlar[]}
//   uyarilar {soru, kartlar:[{ikon: takvim|belge|terazi|saat|kalkan|ev, baslik, aciklama?}]}
//   kontrol  {soru, maddeler[] (metin ya da {baslik, aciklama}), kapanis, kaynak, aralik?}
//   karar    {soru, secenekler[2-3], dogru, ust?, punto?, damga ("satır\n**VURGU.**", damga gibi iner), alt}
//   zaman    {soru, hucreler (kutu sayısı), duzen?: "izgara"|"serit", satir? (ızgarada satır başına kutu),
//             sayac?: {deger, birim, etiket?}, dolum?: {sure} (kutular sırayla dolar, sayaç birlikte sayar),
//             isaretler?: [{no, etiket, tur?: "no"}], ek?: {etiket, birim?} (dizinin sonuna eklenen vurgulu pencere),
//             alt_sol?, alt_sag?, notlar[], aralik?}
//   akis     {soru, adimlar:[{baslik, aciklama?, ikon?}], alt?, aralik?}   ikon yoksa adım numarası yazılır
//   sema     {soru, cizim: "parsel"|"mirascilar", notlar:[metin ya da {baslik, aciklama}], aralik?}
//             parsel     {sol, sag, sinir, tasma}: iki parsel, sınır çizgisi ve sınırı aşan duvar
//             mirascilar {ust, kisiler[] (true = imza var), yok}: ortak ev ve mirasçı simgeleri
// İkonlar: takvim, belge, terazi, saat, kalkan, ev, kisiler, cekic.
// Metin biçimi: **altın kalın**, \n satır sonu.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.join(__dirname, '..');
const specPath = path.resolve(process.argv[2]);
const out = path.resolve(process.argv[3]);
const arg = n => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : null; };
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const brand = JSON.parse(fs.readFileSync(path.join(ROOT, 'marka.json'), 'utf8'));
const C = brand.renkler;
const W = 1080, H = 1920, FPS = 30;
const FONTS = 'file://' + path.join(ROOT, 'marka', 'fonts', 'fonts.css');
const LOGO = 'file://' + path.join(ROOT, brand.logo);
const etiket = spec.etiket || brand.seriler[spec.seri] || '';

const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const fmt = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\n/g, '<br>');
const A = (fx, at, d = 0.5) => `data-a="${fx},${at},${d}"`;
// Sözcük sözcük beliren başlık.
function words(text, at, step = 0.09) {
  let k = 0;
  return String(text).split('\n').map(line => line.split(' ').map(w => {
    const bold = /^\*\*.*\*\*[.,?!]?$/.test(w);
    return `<span class="w${bold ? ' g' : ''}" ${A('up', (at + step * k++).toFixed(2), 0.4)}>${esc(w.replace(/\*\*/g, ''))}</span>`;
  }).join(' ')).join('<br>');
}
const sounds = []; // {t, tip}
const snd = (t, tip) => sounds.push({ t, tip });

const IKON = {
  takvim: '<rect x="8" y="14" width="48" height="42" rx="6"/><path d="M8 26h48M20 8v12M44 8v12"/><path d="M22 40l7 7 13-14"/>',
  belge: '<path d="M16 6h22l12 12v40H16z"/><path d="M38 6v12h12M24 30h18M24 40h18M24 50h10"/>',
  terazi: '<path d="M32 8v48M18 56h28M10 18h44"/><path d="M10 18l-7 18a8 8 0 0 0 14 0zM54 18l-7 18a8 8 0 0 0 14 0z"/>',
  saat: '<circle cx="32" cy="32" r="24"/><path d="M32 16v16l11 7"/>',
  kalkan: '<path d="M32 6l22 8v16c0 14-9 23-22 28C19 53 10 44 10 30V14z"/><path d="M22 31l7 7 13-14"/>',
  ev: '<path d="M6 30L32 8l26 22"/><path d="M14 26v30h36V26M26 56V38h12v18"/>',
  kisiler: '<circle cx="20" cy="20" r="9"/><circle cx="44" cy="20" r="9"/><path d="M5 54c0-12 6-18 15-18s15 6 15 18M29 54c0-12 6-18 15-18s15 6 15 18"/>',
  cekic: '<path d="M33 7l15 15-11 11-15-15z"/><path d="M32 28L10 50"/><path d="M30 57h26"/>'
};
const ikon = (ad, at) => `<svg class="ic" viewBox="0 0 64 64">${(IKON[ad] || IKON.belge).replace(/<(rect|path|circle) /g, `<$1 pathLength="1" ${A('draw', at, 0.9)} `)}</svg>`;
const tik = at => `<svg class="tk" viewBox="0 0 64 64"><path pathLength="1" ${A('draw', at, 0.35)} d="M14 33l12 12 24-27"/></svg>`;

// "sema" sahnesinin hazır çizimleri. Her biri {svg, son} döndürür; son = çizimin bittiği saniye.
const drawAttr = (svg, at, d = 0.9) => svg.replace(/<(rect|path|circle|line|polygon) /g, `<$1 pathLength="1" ${A('draw', at, d)} `);
const ikonG = (ad, at, x, y, k, renk) => `<g transform="translate(${x},${y}) scale(${k})" fill="none" stroke="${renk}" stroke-width="${(4.5 / k + 1.2).toFixed(1)}" stroke-linecap="round" stroke-linejoin="round">${drawAttr(IKON[ad], at)}</g>`;
const CIZIM = {
  // İki komşu parsel, ortak sınır ve sınırı aşan duvar (kuşbakışı). {sol, sag, sinir, tasma}
  parsel(s) {
    const K = C.krem, G = C.altin_acik;
    snd(0.8, 'vis'); snd(1.9, 'pop'); snd(2.6, 'vis'); snd(3.4, 'damga');
    return { son: 4.3, svg: `<svg class="sv" viewBox="0 0 896 372" height="372">
      <rect pathLength="1" ${A('draw', 0.8, 0.9)} x="3" y="50" width="445" height="318" rx="16" fill="rgba(255,255,255,.04)" stroke="${K}" stroke-opacity=".45" stroke-width="3"/>
      <rect pathLength="1" ${A('draw', 1.0, 0.9)} x="448" y="50" width="445" height="318" rx="16" fill="rgba(255,255,255,.04)" stroke="${K}" stroke-opacity=".45" stroke-width="3"/>
      ${ikonG('ev', 1.2, 44, 150, 1.5, K)}${ikonG('ev', 1.4, 720, 150, 1.5, K)}
      <text ${A('fade', 1.3, 0.4)} x="34" y="112" font-size="34">${esc(s.sol)}</text>
      <text ${A('fade', 1.5, 0.4)} x="862" y="112" font-size="34" text-anchor="end">${esc(s.sag)}</text>
      <line pathLength="1" ${A('draw', 1.9, 0.6)} x1="448" y1="10" x2="448" y2="368" stroke="${G}" stroke-width="5"/>
      <g ${A('pop', 2.1, 0.4)}><rect x="462" y="0" width="${s.sinir.length * 13 + 32}" height="42" rx="10" fill="${G}"/><text x="477" y="30" font-size="26" style="fill:${C.antrasit}">${esc(s.sinir)}</text></g>
      <polygon class="gt" ${A('growy', 2.6, 0.7)} points="452,62 500,62 420,356 372,356" fill="${K}" fill-opacity=".9"/>
      <polygon ${A('fade', 3.4, 0.4)} points="448,77 448,253 420,356 372,356" fill="#D9534F"/>
      <g ${A('pop', 3.5, 0.45)}><path d="M384 296H300" stroke="#E9A29F" stroke-width="4" fill="none"/><rect x="${300 - (s.tasma.length * 14 + 34)}" y="272" width="${s.tasma.length * 14 + 34}" height="48" rx="10" fill="${C.antrasit}" stroke="#E9A29F" stroke-width="3"/><text x="${283 - s.tasma.length * 14}" y="306" font-size="28" style="fill:#F1B9B6">${esc(s.tasma)}</text></g>
    </svg>` };
  },
  // Ortak bir ev ve mirasçılar; kisiler[] içinde true = imza var, false = imza yok. {ust, kisiler[], yok}
  mirascilar(s) {
    const K = C.krem, G = C.altin_acik, R = '#D9534F', ks = s.kisiler, n = ks.length;
    const xs = ks.map((_, i) => 112 + i * (672 / (n - 1)));
    snd(0.8, 'vis');
    ks.forEach((v, i) => snd(2.8 + i * 0.4, v ? 'tik' : 'damga'));
    const son = 2.8 + n * 0.4 + 0.5;
    return { son, svg: `<svg class="sv" viewBox="0 0 896 372" height="372">
      ${ikonG('ev', 0.8, 394, 0, 1.7, G)}
      <text ${A('fade', 1.1, 0.4)} x="524" y="70" font-size="30">${esc(s.ust)}</text>
      <path pathLength="1" ${A('draw', 1.4, 0.7)} d="M448 116v34M${xs[0]} 182v-32H${xs[n - 1]}v32${xs.slice(1, -1).map(x => `M${x} 150v32`).join('')}" fill="none" stroke="${K}" stroke-opacity=".5" stroke-width="3"/>
      ${ks.map((v, i) => { const x = xs[i], at = 1.8 + i * 0.15, bt = 2.8 + i * 0.4; return `
        <g fill="none" stroke="${v ? G : K}" stroke-opacity="${v ? 1 : .5}" stroke-width="5" stroke-linecap="round">
          <circle pathLength="1" ${A('draw', at, 0.6)} cx="${x}" cy="222" r="28"/><path pathLength="1" ${A('draw', at + 0.1, 0.6)} d="M${x - 54} 322c0-34 22-56 54-56s54 22 54 56"/></g>
        <g ${A('pop', bt, 0.4)}><circle cx="${x + 44}" cy="300" r="26" fill="${v ? G : R}"/><path d="${v ? `M${x + 32} 301l9 9 16-18` : `M${x + 34} 290l20 20M${x + 54} 290l-20 20`}" fill="none" stroke="${v ? C.antrasit : '#fff'}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></g>
        ${v ? '' : `<text ${A('fade', bt + 0.2, 0.4)} x="${Math.min(x, 896 - s.yok.length * 8.5)}" y="364" font-size="30" text-anchor="middle" style="fill:#F1B9B6">${esc(s.yok)}</text>`}`; }).join('')}
    </svg>` };
  }
};

const SCENES = {
  tahmin(s) {
    const cdAt = 2.3, n = 3, each = 0.75, rev = cdAt + n * each;
    for (let i = 0; i < 3; i++) snd(1.3 + i * 0.22, 'pop');
    for (let i = 0; i < n; i++) snd(cdAt + i * each, 'tik');
    snd(rev, 'ding');
    const harf = ['A', 'B', 'C'];
    return { sure: s.sure || 8.6, html: `
      <div class="kick" ${A('fade', 0.1, 0.4)}>${esc(s.ust || 'Tahmin edin.')}</div>
      <h2>${words(s.soru, 0.25)}</h2>
      <div class="opts">${s.secenekler.map((o, i) => `
        <div class="opt" ${A('pop', (1.3 + i * 0.22).toFixed(2), 0.5)} data-on="${i === s.dogru ? 'ok' : 'no'}@${rev}">
          <i>${harf[i]}</i><span>${esc(o)}</span>${i === s.dogru ? tik(rev + 0.05) : ''}</div>`).join('')}
      </div>
      <div class="slot">
        <div class="cd" data-cd="${cdAt},${n},${each}"><svg viewBox="0 0 200 200"><circle class="bg" cx="100" cy="100" r="86"/><circle class="fg" cx="100" cy="100" r="86" pathLength="1"/></svg><b></b></div>
        <div class="reveal" ${A('pop', rev + 0.1, 0.6)}>
          <div class="big"><span data-count="0,${s.sayi.deger},${s.sayi.ondalik || 0},${rev + 0.1},1.1,${s.sayi.on || ''},${s.sayi.son || ''}"></span></div>
        </div>
      </div>
      <p class="sub" ${A('up', rev + 1.3, 0.5)}>${fmt(s.alt)}</p>` };
  },
  grafik(s) {
    const n = s.cubuklar.length, bAt = 1.5, lineAt = bAt + n * 0.07 + 0.5;
    snd(0.9, 'damga'); snd(lineAt, 'vis'); snd(lineAt + 1.2, 'pop'); snd(lineAt + 1.7, 'ding');
    const ort = s.cubuklar.reduce((a, b) => a + b, 0) / n;
    return { sure: s.sure || 8.6, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      <div class="stamp" ${A('stamp', 0.9, 0.35)}>${esc(s.damga)}</div>
      <div class="chart">
        <div class="bars">${s.cubuklar.map((v, i) => `<i style="height:${(v * 100).toFixed(0)}%" ${A('growy', (bAt + i * 0.07).toFixed(2), 0.5)}></i>`).join('')}</div>
        <div class="avg" style="bottom:${(ort * 100).toFixed(1)}%"><u ${A('growx', lineAt, 0.8)}></u><em ${A('pop', lineAt + 0.7, 0.4)}>${esc(s.cizgi_notu)}</em></div>
      </div>
      <div class="cap" ${A('fade', bAt + 0.4, 0.5)}>${esc(s.cubuk_notu)}</div>
      <div class="vs">
        <div class="pill no" ${A('left', lineAt + 1.2, 0.45)}><span>${esc(s.yanlis)}</span><u ${A('growx', lineAt + 1.6, 0.3)}></u></div>
        <div class="pill ok" ${A('right', lineAt + 1.7, 0.45)}>${tik(lineAt + 2.0)}<span>${esc(s.dogru)}</span></div>
      </div>
      ${s.alt ? `<p class="sub" ${A('up', lineAt + 2.5, 0.5)}>${fmt(s.alt)}</p>` : ''}` };
  },
  hesap(s) {
    snd(0.8, 'pop'); snd(1.7, 'vis'); snd(2.2, 'say'); snd(3.6, 'ding');
    (s.notlar || []).forEach((_, i) => snd(4.3 + i * 0.6, 'pop'));
    return { sure: s.sure || 7.6, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      <div class="calc">
        <div class="row" ${A('up', 0.8, 0.5)}><small>${esc(s.etiket1)}</small><strong>${esc(s.tutar1.toLocaleString('tr-TR'))} ${esc(s.birim)}</strong>
          <div class="track"><u style="width:${(s.tutar1 / s.tutar2 * 100).toFixed(1)}%" ${A('growx', 1.0, 0.6)}></u></div></div>
        <div class="plus" ${A('pop', 1.7, 0.5)}>${esc(s.rozet)}</div>
        <div class="row hi" ${A('up', 2.1, 0.5)}><small>${esc(s.etiket2)}</small><strong><span data-count="${s.tutar1},${s.tutar2},0,2.2,1.4,, ${s.birim}"></span></strong>
          <div class="track"><u class="g" style="width:100%" ${A('growx', 2.2, 1.4)}></u></div></div>
      </div>
      <div class="notes">${(s.notlar || []).map((t, i) => `<p ${A('up', (4.3 + i * 0.6).toFixed(2), 0.5)}>${fmt(t)}</p>`).join('')}</div>` };
  },
  uyarilar(s) {
    const gap = s.aralik || 1.7;
    s.kartlar.forEach((_, i) => snd(0.9 + i * gap, 'vis'));
    return { sure: s.sure || (1.6 + s.kartlar.length * gap + 1.4), html: `
      <h2 class="warn">${words(s.soru, 0.2)}</h2>
      <div class="cards">${s.kartlar.map((k, i) => { const at = 0.9 + i * gap; return `
        <div class="card" ${A(i % 2 ? 'right' : 'left', at.toFixed(2), 0.55)}>${ikon(k.ikon, (at + 0.25).toFixed(2))}
          <div><h3>${fmt(k.baslik)}</h3>${k.aciklama ? `<p>${fmt(k.aciklama)}</p>` : ''}</div></div>`; }).join('')}
      </div>` };
  },
  karar(s) {
    const n = s.secenekler.length, cdAt = 2.4, k = 3, each = 0.7, rev = +(cdAt + k * each).toFixed(2);
    for (let i = 0; i < n; i++) snd(1.3 + i * 0.22, 'pop');
    for (let i = 0; i < k; i++) snd(cdAt + i * each, 'tik');
    snd(rev, 'ding'); snd(rev + 0.15, 'damga');
    const harf = ['A', 'B', 'C'];
    return { sure: s.sure || rev + 3.8, html: `
      <div class="kick" lang="tr" ${A('fade', 0.1, 0.4)}>${esc(s.ust || 'Tahmin edin.')}</div>
      <h2${s.punto ? ` style="font-size:${+s.punto}px"` : ''}>${words(s.soru, 0.25, 0.07)}</h2>
      <div class="opts${n === 2 ? ' duo' : ''}">${s.secenekler.map((o, i) => `
        <div class="opt" ${A('pop', (1.3 + i * 0.22).toFixed(2), 0.5)} data-on="${i === s.dogru ? 'ok' : 'no'}@${rev}">
          <i>${harf[i]}</i><span>${esc(o)}</span>${i === s.dogru ? tik(rev + 0.05) : ''}</div>`).join('')}
      </div>
      <div class="slot vslot">
        <div class="cd" data-cd="${cdAt},${k},${each}"><svg viewBox="0 0 200 200"><circle class="bg" cx="100" cy="100" r="86"/><circle class="fg" cx="100" cy="100" r="86" pathLength="1"/></svg><b></b></div>
        <div class="verdict" ${A('stamp', rev + 0.15, 0.35)}>${String(s.damga).split('\n').map(l => /\*\*/.test(l) ? `<b>${esc(l.replace(/\*\*/g, ''))}</b>` : `<span>${esc(l)}</span>`).join('')}</div>
      </div>
      <p class="sub" ${A('up', rev + 1.3, 0.5)}>${fmt(s.alt)}</p>` };
  },
  zaman(s) {
    const N = s.hucreler, serit = s.duzen === 'serit', per = s.satir || 6, ek = s.ek;
    const cAt = 0.9, cStep = serit ? 0.05 : 0.04, fAt = +(cAt + N * cStep + 0.4).toFixed(2);
    const dol = s.dolum ? (s.dolum.sure || 2.6) : 0, fStep = dol / N;
    let t = fAt + dol + (dol ? 0.35 : 0);
    const ekAt = +t.toFixed(2); if (ek) t += 0.9;
    const marks = (s.isaretler || []).map((m, i) => ({ ...m, at: +(t + i * 1.0).toFixed(2) }));
    t += marks.length * 1.0;
    const nAt = t + 0.1, nGap = s.aralik || 1.4, notlar = s.notlar || [];
    snd(cAt, 'vis');
    if (dol) { for (let i = 0; i < N; i++) snd(fAt + i * fStep, 'tik'); snd(fAt + dol, 'ding'); }
    marks.forEach(m => snd(m.at, m.tur === 'no' ? 'damga' : 'pop'));
    if (ek) snd(ekAt, 'ding');
    notlar.forEach((_, i) => snd(nAt + i * nGap, 'pop'));
    const cells = [...Array(N)].map((_, i) => {
      const m = marks.find(x => x.no === i + 1);
      const on = m ? `data-on="mk@${m.at}"` : dol ? `data-on="dolu@${(fAt + (i + 1) * fStep).toFixed(2)}"` : '';
      return `<i class="z${i === N - 1 ? ' son' : ''}${m && m.tur === 'no' ? ' neg' : ''}" ${A('pop', (cAt + i * cStep).toFixed(2), 0.35)} ${on}>${serit ? '' : `<span>${i + 1}</span>`}${m ? `<em>${esc(m.etiket)}</em>` : ''}</i>`;
    }).join('');
    const cols = serit ? `repeat(${N},1fr)${ek ? ` ${ek.birim || 3}fr` : ''}` : `repeat(${per},1fr)`;
    return { sure: s.sure || nAt + notlar.length * nGap + 1.6, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      ${s.sayac ? `<div class="zc" ${A('up', 0.7, 0.5)}><b><span data-count="0,${s.sayac.deger},0,${dol ? (fAt + fStep / 2).toFixed(2) : fAt},${dol || 1}${dol ? ',,,1' : ''}"></span></b><div><strong>${esc(s.sayac.birim)}</strong>${s.sayac.etiket ? `<small>${esc(s.sayac.etiket)}</small>` : ''}</div></div>` : ''}
      <div class="zg${serit ? ' serit' : ''}" style="grid-template-columns:${cols}">${cells}${ek ? `<i class="z ek" ${serit ? '' : `style="grid-column:span ${ek.birim || 1}"`} ${A('pop', ekAt, 0.5)}>${esc(ek.etiket)}</i>` : ''}</div>
      ${s.alt_sol || s.alt_sag ? `<div class="zl" ${A('fade', fAt, 0.5)}><span>${esc(s.alt_sol || '')}</span><span>${esc(s.alt_sag || '')}</span></div>` : ''}
      <div class="notes nb">${notlar.map((x, i) => `<p ${A('up', (nAt + i * nGap).toFixed(2), 0.5)}>${fmt(x)}</p>`).join('')}</div>` };
  },
  akis(s) {
    const gap = s.aralik || 1.9, n = s.adimlar.length;
    s.adimlar.forEach((_, i) => { snd(0.9 + i * gap, 'pop'); if (i < n - 1) snd(0.9 + i * gap + 0.9, 'vis'); });
    snd(0.9 + (n - 1) * gap + 0.4, 'ding');
    return { sure: s.sure || 0.9 + n * gap + 1.2, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      <div class="flow">${s.adimlar.map((a, i) => { const at = 0.9 + i * gap; return `
        <div class="st${i === n - 1 ? ' end' : ''}">
          <div class="rail"><div class="nd" ${A('pop', at.toFixed(2), 0.5)} data-on="on@${(at + 0.3).toFixed(2)}">${a.ikon ? ikon(a.ikon, (at + 0.2).toFixed(2)) : i + 1}</div>${i < n - 1 ? `<u ${A('growy', (at + 0.9).toFixed(2), gap - 0.9)}></u>` : ''}</div>
          <div class="tx" ${A('up', (at + 0.15).toFixed(2), 0.5)}><h3>${fmt(a.baslik)}</h3>${a.aciklama ? `<p>${fmt(a.aciklama)}</p>` : ''}</div>
        </div>`; }).join('')}
      </div>
      ${s.alt ? `<p class="sub" ${A('up', (0.9 + n * gap - 0.4).toFixed(2), 0.5)}>${fmt(s.alt)}</p>` : ''}` };
  },
  sema(s) {
    const d = CIZIM[s.cizim](s), gap = s.aralik || 1.6, notlar = s.notlar || [];
    notlar.forEach((_, i) => snd(d.son + i * gap, 'pop'));
    return { sure: s.sure || d.son + notlar.length * gap + 1.4, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      ${d.svg}
      <div class="pts">${notlar.map((x, i) => `<div class="pt" ${A('up', (d.son + i * gap).toFixed(2), 0.5)}><h3>${fmt(x.baslik || x)}</h3>${x.aciklama ? `<p>${fmt(x.aciklama)}</p>` : ''}</div>`).join('')}</div>` };
  },
  kontrol(s) {
    const gap = s.aralik || 1.25, end = 0.9 + s.maddeler.length * gap + 0.3;
    s.maddeler.forEach((_, i) => { snd(0.9 + i * gap, 'pop'); snd(0.9 + i * gap + 0.45, 'tik'); });
    snd(end, 'ding');
    return { sure: s.sure || end + 2.6, html: `
      <h2>${words(s.soru, 0.2)}</h2>
      <div class="list">${s.maddeler.map((m, i) => { const at = 0.9 + i * gap; return `
        <div class="li" ${A('up', at.toFixed(2), 0.45)} data-on="done@${(at + 0.45).toFixed(2)}"><div class="box">${tik((at + 0.45).toFixed(2))}</div><span>${typeof m === 'string' ? fmt(m) : `${fmt(m.baslik)}${m.aciklama ? `<small>${fmt(m.aciklama)}</small>` : ''}`}</span></div>`; }).join('')}
      </div>
      <div class="save" ${A('pop', end, 0.6)}><svg viewBox="0 0 64 64"><path pathLength="1" ${A('draw', end + 0.1, 0.7)} d="M16 6h32v52L32 44 16 58z"/></svg><span>${esc(s.kapanis)}</span></div>
      <p class="src" ${A('fade', end + 0.6, 0.5)}>${esc(s.kaynak)}</p>` };
  }
};

function hex(cx, cy, r, op, fill = 'none') {
  const pts = [...Array(6)].map((_, k) => { const a = Math.PI / 180 * (60 * k - 90); return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`; }).join(' ');
  return `<polygon points="${pts}" fill="${fill}" stroke="${C.altin_acik}" stroke-width="2" opacity="${op}"/>`;
}

function build() {
  let t0 = 0; const tl = [];
  const secs = spec.sahneler.map((s, i) => {
    const base = sounds.length;
    const r = SCENES[s.tip](s);
    for (let j = base; j < sounds.length; j++) sounds[j].t += t0;
    if (i > 0) snd(t0 - 0.12, 'gecis');
    tl.push({ start: t0, dur: r.sure }); t0 += r.sure;
    return `<section class="sc sc-${s.tip}" data-i="${i}">${r.html}</section>`;
  });
  const r = 120, w = r * Math.sqrt(3);
  const html = `<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>
  @import url('${FONTS}');
  *{box-sizing:border-box;margin:0;padding:0}
  html,body{width:${W}px;height:${H}px}
  body{background:${C.antrasit};color:${C.krem};font-family:'Manrope',sans-serif;-webkit-font-smoothing:antialiased;position:relative;overflow:hidden}
  body:before{content:'';position:absolute;inset:0;background:radial-gradient(900px 700px at 100% 0%, rgba(225,176,67,.10), transparent 70%),
     repeating-linear-gradient(135deg, rgba(255,255,255,.025) 0 1px, transparent 1px 14px)}
  .hc{position:absolute;right:-40px;top:230px}
  .fl{position:absolute;left:0;top:0}
  .wm{position:absolute;right:-30px;bottom:300px;font-family:'Playfair Display',serif;font-weight:700;font-size:420px;line-height:1;color:transparent;
      -webkit-text-stroke:2px rgba(244,239,228,.06);letter-spacing:-.02em}
  .badge{position:absolute;left:92px;top:290px;display:inline-flex;align-items:center;gap:14px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.12);
      border-radius:999px;padding:14px 26px;font-size:24px;font-weight:600}
  .badge i{width:12px;height:12px;border-radius:50%;background:${C.altin_acik};box-shadow:0 0 0 6px rgba(225,176,67,.18)}
  .prog{position:absolute;left:92px;right:92px;top:236px;display:flex;gap:10px}
  .prog div{flex:1;height:6px;border-radius:3px;background:rgba(225,176,67,.2);overflow:hidden}
  .prog i{display:block;height:100%;background:${C.altin_acik};transform-origin:left;transform:scaleX(0)}
  .foot{position:absolute;left:92px;bottom:310px}
  .chip{background:${C.krem_acik};border-radius:20px;padding:10px 18px;display:inline-block}
  .logo{height:84px;display:block}
  .sweep{position:absolute;top:-200px;bottom:-200px;width:520px;left:0;background:linear-gradient(90deg,transparent,rgba(225,176,67,.85) 45%,${C.altin_acik} 55%,transparent);transform:translateX(-900px) skewX(-18deg);opacity:0}
  .sc{position:absolute;left:92px;right:92px;top:390px;bottom:440px;display:flex;flex-direction:column;justify-content:center;opacity:0}
  [data-a]{opacity:0;will-change:transform,opacity}
  .w{display:inline-block}
  .w.g,b{color:${C.altin_acik};font-weight:800}
  h2{font-family:'Playfair Display',serif;font-weight:600;font-size:70px;line-height:1.12;letter-spacing:-.015em;margin-bottom:36px}
  h2 .w.g{font-weight:700;font-style:italic}
  h2.warn{font-size:96px;color:${C.altin_acik}}
  .kick{font-size:26px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:${C.altin_acik};margin-bottom:26px}
  .sub{font-size:36px;line-height:1.4;color:#C9CCCE;margin-top:24px}
  svg.tk,svg.ic,.save svg{fill:none;stroke:${C.altin_acik};stroke-width:5;stroke-linecap:round;stroke-linejoin:round}
  [data-a^="draw"]{opacity:1;stroke-dasharray:1;stroke-dashoffset:1}
  /* tahmin */
  .opts{display:flex;flex-direction:column;gap:18px}
  .opt{display:flex;align-items:center;gap:26px;border:2px solid rgba(244,239,228,.22);border-radius:26px;padding:16px 28px;font-size:48px;font-weight:700;background:rgba(255,255,255,.04)}
  .opt i{font-style:normal;width:68px;height:68px;border-radius:50%;display:grid;place-items:center;font-size:32px;border:2px solid ${C.altin_acik};color:${C.altin_acik}}
  .opt .tk{width:60px;height:60px;margin-left:auto;stroke:${C.antrasit};stroke-width:8}
  .opt.ok{background:${C.altin_acik};border-color:${C.altin_acik};color:${C.antrasit}}
  .opt.ok i{border-color:${C.antrasit};color:${C.antrasit}}
  .opt.no{opacity:.32 !important}
  .slot{position:relative;height:220px;margin-top:26px}
  .cd{position:absolute;left:0;top:10px;width:200px;height:200px;opacity:0}
  .cd svg{position:absolute;inset:0;transform:rotate(-90deg)}
  .cd circle{fill:none;stroke-width:10}.cd .bg{stroke:rgba(225,176,67,.2)}.cd .fg{stroke:${C.altin_acik};stroke-dasharray:1;stroke-linecap:round}
  .cd b{position:absolute;inset:0;display:grid;place-items:center;font-size:110px;font-weight:800;color:${C.krem}}
  .reveal{position:absolute;left:0;top:0;transform-origin:left center}
  .big{font-weight:800;font-size:190px;line-height:1.15;letter-spacing:-.04em;color:${C.altin_acik};font-variant-numeric:tabular-nums}
  /* grafik */
  .stamp{align-self:flex-start;border:4px solid ${C.altin_acik};color:${C.altin_acik};border-radius:14px;padding:12px 26px;font-size:36px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;margin-bottom:40px}
  .chart{position:relative;height:330px;border-bottom:3px solid rgba(244,239,228,.35)}
  .bars{position:absolute;inset:0;display:flex;align-items:flex-end;gap:16px}
  .bars i{flex:1;background:linear-gradient(180deg,rgba(244,239,228,.75),rgba(244,239,228,.3));border-radius:8px 8px 0 0;transform-origin:bottom}
  .avg{position:absolute;left:0;right:0;height:0}
  .avg u{position:absolute;left:0;right:0;top:-3px;height:6px;background:repeating-linear-gradient(90deg,${C.altin_acik} 0 26px,transparent 26px 40px);transform-origin:left}
  .avg em{position:absolute;right:0;top:-74px;font-style:normal;background:${C.altin_acik};color:${C.antrasit};font-weight:800;font-size:30px;padding:10px 20px;border-radius:12px}
  .cap{font-size:26px;color:#9EA3A6;margin-top:16px}
  .vs{display:flex;flex-direction:column;gap:20px;margin-top:40px}
  .pill{position:relative;align-self:flex-start;display:flex;align-items:center;gap:18px;font-size:44px;font-weight:700;padding:18px 30px;border-radius:20px;border:2px solid rgba(244,239,228,.22)}
  .pill.no{color:#9EA3A6}.pill.no u{position:absolute;left:22px;right:22px;top:50%;height:5px;background:#D9534F;transform-origin:left}
  .pill.ok{border-color:${C.altin_acik};color:${C.krem}}.pill .tk{width:48px;height:48px;stroke-width:8}
  /* hesap */
  .calc{display:flex;flex-direction:column;gap:26px}
  .row{border:2px solid rgba(244,239,228,.2);border-radius:28px;padding:30px 34px;background:rgba(255,255,255,.04)}
  .row small{display:block;font-size:30px;font-weight:600;color:#B9BCBE;margin-bottom:8px}
  .row strong{display:block;font-size:84px;font-weight:800;letter-spacing:-.03em;font-variant-numeric:tabular-nums}
  .row.hi{border-color:${C.altin_acik}}.row.hi strong{color:${C.altin_acik}}
  .track{height:14px;border-radius:7px;background:rgba(244,239,228,.1);margin-top:20px;overflow:hidden}
  .track u{display:block;height:100%;background:rgba(244,239,228,.6);border-radius:7px;transform-origin:left}.track u.g{background:${C.altin_acik}}
  .plus{align-self:center;background:${C.altin_acik};color:${C.antrasit};font-weight:800;font-size:46px;padding:12px 34px;border-radius:999px}
  .notes{margin-top:40px}.notes p{font-size:40px;line-height:1.4;font-weight:600;margin-bottom:16px}
  /* uyarilar */
  .cards{display:flex;flex-direction:column;gap:26px}
  .card{display:flex;gap:30px;align-items:center;border-left:8px solid ${C.altin_acik};background:rgba(255,255,255,.06);border-radius:0 26px 26px 0;padding:32px 34px}
  .card .ic{width:104px;height:104px;flex:none;stroke-width:3.5}
  .card h3{font-size:44px;line-height:1.25;font-weight:800}
  .card p{font-size:32px;line-height:1.4;color:#C9CCCE;margin-top:10px}
  /* kontrol */
  .list{display:flex;flex-direction:column;gap:30px}
  .li{display:flex;gap:30px;align-items:center;font-size:46px;line-height:1.3;font-weight:700}
  .box{width:84px;height:84px;flex:none;border:4px solid ${C.altin_acik};border-radius:20px;display:grid;place-items:center}
  .box .tk{width:60px;height:60px;stroke-width:8}
  .li.done .box{background:rgba(225,176,67,.16)}
  .save{display:flex;align-items:center;gap:22px;margin-top:60px;align-self:flex-start;background:${C.altin_acik};color:${C.antrasit};font-size:56px;font-weight:800;padding:20px 40px;border-radius:24px;transform-origin:left center}
  .save svg{width:60px;height:60px;stroke:${C.antrasit};stroke-width:6}
  .src{font-size:22px;line-height:1.45;color:#9EA3A6;margin-top:34px}
  .li small{display:block;font-size:30px;line-height:1.35;font-weight:500;color:#C9CCCE;margin-top:6px}
  /* karar */
  .opts.duo{flex-direction:row}.opts.duo .opt{flex:1;padding:36px 28px}
  .vslot{height:250px}
  .verdict{position:absolute;left:10px;top:16px;display:flex;flex-direction:column;border:6px solid ${C.altin_acik};border-radius:20px;padding:12px 36px 18px;background:rgba(30,36,39,.6)}
  .verdict span{font-size:54px;line-height:1.15;font-weight:700;color:${C.krem}}
  .verdict b{font-size:92px;line-height:1.1;letter-spacing:-.02em}
  /* zaman */
  .zc{display:flex;align-items:center;gap:28px;margin-bottom:30px}
  .zc b{font-size:150px;line-height:1;letter-spacing:-.04em;font-variant-numeric:tabular-nums;min-width:190px}
  .zc strong{display:block;font-size:60px;line-height:1.1;font-weight:800}.zc small{display:block;font-size:34px;font-weight:600;color:#C9CCCE;margin-top:6px}
  .zg{display:grid;gap:14px}
  .z{position:relative;font-style:normal;height:104px;border-radius:18px;border:2px solid rgba(244,239,228,.22);background:rgba(255,255,255,.04);display:grid;place-items:center;font-size:40px;font-weight:700;color:#B9BCBE}
  .z.dolu{background:rgba(225,176,67,.22);border-color:${C.altin_acik};color:${C.krem}}
  .z.mk,.z.ek,.zg:not(.serit) .z.son.dolu{background:${C.altin_acik};border-color:${C.altin_acik};color:${C.antrasit}}
  .z em{display:none;font-style:normal;font-size:28px;font-weight:800}.z.mk em{display:block}.z.mk span{display:none}
  .z.ek{font-size:34px;font-weight:800}
  .zg.serit{gap:6px;margin-top:84px}.zg.serit .z{height:120px;border-radius:10px}
  .zg.serit .z em{position:absolute;left:50%;bottom:calc(100% + 16px);transform:translateX(-50%);white-space:nowrap;background:${C.altin_acik};color:${C.antrasit};padding:8px 18px;border-radius:10px}
  .z.neg.mk{background:rgba(217,83,79,.35);border-color:#D9534F}.zg.serit .z.neg em{background:${C.antrasit};border:3px solid #E9A29F;color:#F1B9B6}
  .zl{display:flex;justify-content:space-between;gap:20px;margin-top:16px;font-size:28px;font-weight:600;color:#9EA3A6}
  .notes.nb p{border-left:6px solid ${C.altin_acik};padding-left:26px;margin-bottom:22px}
  /* akis */
  .flow{display:flex;flex-direction:column}
  .st{display:flex;gap:30px;align-items:stretch}
  .rail{width:104px;flex:none;display:flex;flex-direction:column;align-items:center}
  .nd{width:104px;height:104px;flex:none;border-radius:50%;border:4px solid ${C.altin_acik};display:grid;place-items:center;font-size:44px;font-weight:800;color:${C.altin_acik}}
  .nd.on{background:rgba(225,176,67,.16)}.nd .ic{width:62px;height:62px;stroke-width:4.5}
  .rail u{flex:1;width:6px;min-height:28px;background:${C.altin_acik};border-radius:3px;margin:8px 0;transform-origin:top}
  .tx{padding:10px 0 50px;align-self:center}.st.end .tx{padding-bottom:8px}
  .tx h3{font-size:46px;line-height:1.22;font-weight:800}.tx p{font-size:32px;line-height:1.38;color:#C9CCCE;margin-top:8px}
  /* sema */
  .sv{display:block;width:100%;margin-bottom:28px;overflow:visible}
  .sv [data-a]{transform-box:fill-box;transform-origin:center}.sv .gt{transform-origin:top}
  .sv text{font-family:'Manrope',sans-serif;font-weight:700;fill:${C.krem}}
  .pts{display:flex;flex-direction:column;gap:20px}
  .pt{border-left:6px solid ${C.altin_acik};padding:4px 0 4px 26px}
  .pt h3{font-size:40px;line-height:1.25;font-weight:800}.pt p{font-size:30px;line-height:1.4;color:#C9CCCE;margin-top:4px}
  </style></head><body>
    <svg class="hc" width="420" height="480" viewBox="0 0 420 480">${hex(300, 130, r, .22)}${hex(300 - w / 2, 130 + r * 1.5, r, .16)}${hex(300 + w / 2, 130 + r * 1.5, r, .1)}${hex(300, 130, r * .42, .5, C.altin_acik)}</svg>
    <svg class="fl" width="${W}" height="${H}">${[[120, 1500, 46], [930, 1180, 30], [200, 620, 22], [860, 1560, 58], [60, 1050, 34]].map(([x, y, rr], i) => `<g class="fh" data-i="${i}">${hex(x, y, rr, .14)}</g>`).join('')}</svg>
    <div class="wm">Sarı</div>
    <div class="prog">${tl.map(() => '<div><i></i></div>').join('')}</div>
    ${etiket ? `<div class="badge"><i></i>${esc(etiket)}</div>` : ''}
    ${secs.join('')}
    <div class="foot"><span class="chip"><img class="logo" src="${LOGO}"></span></div>
    <div class="sweep"></div>
  <script>
  const TL=${JSON.stringify(tl)};
  const cl=(x)=>Math.max(0,Math.min(1,x)), eo=p=>1-Math.pow(1-p,3), eb=p=>{const c=1.70158,c3=c+1;return 1+c3*Math.pow(p-1,3)+c*Math.pow(p-1,2)};
  const nf=(v,d)=>v.toLocaleString('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d});
  const secs=[...document.querySelectorAll('.sc')].map(sc=>({el:sc,
    an:[...sc.querySelectorAll('[data-a]')].map(e=>{const [fx,at,d]=e.dataset.a.split(',');return{e,fx,at:+at,d:+d}}),
    on:[...sc.querySelectorAll('[data-on]')].map(e=>{const [c,t]=e.dataset.on.split('@');return{e,c,t:+t}}),
    cnt:[...sc.querySelectorAll('[data-count]')].map(e=>{const [a,b,d,at,du,pre,suf,lin]=e.dataset.count.split(',');return{e,a:+a,b:+b,d:+d,at:+at,du:+du,pre:pre||'',suf:suf||'',lin:!!lin}}),
    cd:[...sc.querySelectorAll('[data-cd]')].map(e=>{const [at,n,each]=e.dataset.cd.split(',');return{e,at:+at,n:+n,each:+each}})}));
  const bars=[...document.querySelectorAll('.prog i')], sweep=document.querySelector('.sweep'), hc=document.querySelector('.hc'), fh=[...document.querySelectorAll('.fh')];
  window.seek=function(t){
    const total=TL[TL.length-1].start+TL[TL.length-1].dur;
    hc.style.transform='translateY('+(-40*t/total)+'px) rotate('+(6*Math.sin(t/3))+'deg)';
    fh.forEach((g,i)=>{g.style.transform='translate('+(18*Math.sin(t/2.3+i*1.7))+'px,'+(-24*Math.cos(t/2.9+i))+'px)'});
    let sw=0;
    TL.forEach((s,i)=>{
      const lt=t-s.start, S=secs[i], last=i===TL.length-1;
      bars[i].style.transform='scaleX('+cl(lt/s.dur)+')';
      if(i>0){const p=(lt+0.22)/0.5; if(p>0&&p<1){sweep.style.opacity=Math.sin(p*Math.PI);sweep.style.transform='translateX('+(-900+p*2400)+'px) skewX(-18deg)';sw=1}}
      if(lt<-0.01||lt>=s.dur){S.el.style.opacity=0;return}
      const pin=eo(cl(lt/0.4)), pout=last?eo(cl((s.dur-lt)/0.5)):cl((s.dur-lt)/0.25);
      S.el.style.opacity=Math.min(pin,pout);
      S.el.style.transform='translateY('+((1-pin)*70-(1-pout)*(last?0:70))+'px) scale('+(0.96+0.04*pin)+')';
      S.an.forEach(a=>{const raw=cl((lt-a.at)/a.d), p=eo(raw), e=a.e;
        if(a.fx==='draw'){e.style.strokeDashoffset=1-p;return}
        e.style.opacity=a.fx==='growy'||a.fx==='growx'?(raw>0?1:0):cl(raw*2);
        e.style.transform=a.fx==='up'?'translateY('+(1-p)*46+'px)':a.fx==='left'?'translateX('+(-(1-p)*260)+'px)':a.fx==='right'?'translateX('+((1-p)*260)+'px)'
          :a.fx==='pop'?'scale('+(raw>0?eb(raw):0)+')':a.fx==='stamp'?'rotate(-5deg) scale('+(1+(1-p)*1.6)+')':a.fx==='growy'?'scaleY('+p+')':a.fx==='growx'?'scaleX('+p+')':'none'});
      S.on.forEach(o=>o.e.classList.toggle(o.c,lt>=o.t));
      S.cnt.forEach(c=>{const r=cl((lt-c.at)/c.du),p=c.lin?r:eo(r);c.e.textContent=c.pre+nf(c.a+(c.b-c.a)*p,c.d)+c.suf});
      S.cd.forEach(c=>{const x=lt-c.at, k=Math.floor(x/c.each);
        if(x<-0.3||k>=c.n){c.e.style.opacity=x<0?0:cl(1-(x-c.n*c.each)/0.12);if(k>=c.n)return}
        if(x<0){c.e.style.opacity=cl((x+0.3)/0.3);c.e.querySelector('b').textContent=c.n;c.e.querySelector('.fg').style.strokeDashoffset=0;return}
        c.e.style.opacity=1;const f=(x-k*c.each)/c.each;c.e.querySelector('b').textContent=c.n-k;
        c.e.querySelector('b').style.transform='scale('+(1.25-0.25*eo(cl(f*3)))+')';c.e.querySelector('.fg').style.strokeDashoffset=f});
    });
    if(!sw)sweep.style.opacity=0;
  };
  </script></body></html>`;
  return { html, total: t0 };
}

// Ses efektleri: kısa, sentezlenmiş tonlar (telif içermez).
function wav(total, file) {
  const SR = 44100, N = Math.ceil(total * SR), buf = new Float32Array(N);
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647 * 2 - 1;
  const tone = (t0, f, dur, vol, f2) => { const s = Math.floor(t0 * SR); for (let i = 0; i < dur * SR && s + i < N; i++) { const x = i / SR, fr = f2 ? f + (f2 - f) * x / dur : f;
    if (s + i >= 0) buf[s + i] += vol * Math.sin(2 * Math.PI * fr * x) * Math.exp(-x / (dur / 4)) * Math.min(1, i / 60); } };
  const noise = (t0, dur, vol) => { const s = Math.floor(t0 * SR); let lp = 0; for (let i = 0; i < dur * SR && s + i < N; i++) { const p = i / (dur * SR); lp += (rnd() - lp) * (0.02 + 0.2 * p);
    if (s + i >= 0) buf[s + i] += vol * lp * Math.sin(Math.PI * p); } };
  for (const { t, tip } of sounds) {
    if (tip === 'pop') tone(t, 520, 0.12, 0.22, 760);
    else if (tip === 'tik') tone(t, 1040, 0.07, 0.18);
    else if (tip === 'ding') { tone(t, 784, 0.7, 0.2); tone(t + 0.09, 1175, 0.8, 0.16); }
    else if (tip === 'damga') { tone(t + 0.3, 120, 0.25, 0.45, 60); noise(t + 0.28, 0.12, 0.25); }
    else if (tip === 'vis') noise(t, 0.35, 0.3);
    else if (tip === 'gecis') noise(t, 0.5, 0.4);
    else if (tip === 'say') for (let k = 0; k < 14; k++) tone(t + k * 0.09, 880 + k * 18, 0.04, 0.08);
  }
  const b = Buffer.alloc(44 + N * 2);
  b.write('RIFF', 0); b.writeUInt32LE(36 + N * 2, 4); b.write('WAVEfmt ', 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(N * 2, 40);
  for (let i = 0; i < N; i++) b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, buf[i])) * 32767 * 0.8), 44 + i * 2);
  fs.writeFileSync(file, b);
}

(async () => {
  const { html, total } = build();
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sph-'));
  const hf = path.join(tmp, 'v.html'); fs.writeFileSync(hf, html);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.goto('file://' + hf, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  // Taşma kontrolü: her sahnenin içeriği kendi kutusuna sığmalı.
  const over = await page.evaluate(() => [...document.querySelectorAll('.sc')].map((s, i) => s.scrollHeight > s.clientHeight + 2 ? i + 1 : 0).filter(Boolean));
  if (over.length) console.error('UYARI: sığmayan sahneler: ' + over.join(', '));
  const kare = arg('--kare');
  if (kare) { // yalnızca önizleme kareleri
    for (const t of kare.split(',')) { await page.evaluate(x => window.seek(x), +t); await page.screenshot({ path: `${out}-${t}.jpg`, type: 'jpeg', quality: 85 }); }
    await browser.close(); return;
  }
  const fdir = path.join(tmp, 'f'); fs.mkdirSync(fdir);
  const frames = Math.round(total * FPS);
  for (let f = 0; f < frames; f++) {
    await page.evaluate(x => window.seek(x), f / FPS);
    await page.screenshot({ path: path.join(fdir, String(f).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 90 });
  }
  const kapak = arg('--kapak');
  if (kapak) {
    const gd = path.join(path.dirname(out), 'gorseller'); fs.mkdirSync(gd, { recursive: true });
    await page.evaluate(x => window.seek(x), +kapak); await page.screenshot({ path: path.join(gd, '01.jpg'), type: 'jpeg', quality: 93 });
  }
  await browser.close();
  const wf = path.join(tmp, 'a.wav'); wav(total, wf);
  const bv = arg('--bv') || '4000k';
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(fdir, '%05d.jpg'), '-i', wf,
    '-c:v', 'libx264', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-r', String(FPS), '-b:v', bv, '-maxrate', Math.round(parseInt(bv) * 1.25) + 'k', '-bufsize', '10M',
    '-c:a', 'aac', '-b:a', '128k', '-ac', '2', '-ar', '44100', '-shortest', '-movflags', '+faststart', out]);
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(`${out} (${total.toFixed(1)} sn)`);
})();

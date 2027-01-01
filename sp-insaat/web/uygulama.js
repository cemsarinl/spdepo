'use strict';
const GRUP = ['Başlangıç', 'Tanımlar', 'Satın Alma', 'Finans', 'Denetim', 'Raporlar', 'Yönetici'];
const OZEL = {baslangic: ['Başlangıç', 'Başlangıç'], onay: ['Denetim', 'Onay Kutusu'], ekstreler: ['Denetim', 'Banka / Kart Ekstreleri'], pano: ['Yönetici', 'Yönetici Panosu'], ajanlar: ['Yönetici', 'Ajanlar'], islem_kaydi: ['Yönetici', 'İşlem Kaydı'], kullanicilar: ['Yönetici', 'Kullanıcılar'], ayarlar: ['Yönetici', 'Ayarlar ve Güncelleme']};
const YO = () => S.ben.rol === 'yonetici';
function sayfalar(g) {
  const b = S.ben, L = Object.values(b.sayfalar).filter(x => x.grup === g).map(x => [x.ad, x.baslik]);
  for (const [a, [gr, ad]] of Object.entries(OZEL)) if (gr === g && (g !== 'Yönetici' || YO()) && (a !== 'ekstreler' || b.ekstre)) L.push([a, a === 'onay' && !YO() ? 'Taleplerim' : ad]);
  if (g === 'Raporlar') L.push(...Object.entries(b.raporlar).map(([a, ad]) => ['rapor:' + a, ad]));
  return L;
}
const grupBul = s => s.startsWith('rapor:') ? 'Raporlar' : OZEL[s]?.[0] || S.ben.sayfalar[s]?.grup;

/* --- giriş --- */
/* Giriş resmi: cephe çizimi gibi kat kat yükselen tablo hücreleri */
function pafta() {
  const K = [3, 5, 4, 6, 2], g = 84, y = 44, x0 = 74, t = 372; let s = '';
  for (let i = 0; i <= 15; i++) s += `<path d="M${i * 36} 0V440" stroke="#fff" stroke-opacity=".07"/>`; for (let i = 0; i <= 12; i++) s += `<path d="M0 ${i * 36 + 12}H540" stroke="#fff" stroke-opacity=".07"/>`;
  K.forEach((n, i) => { for (let k = 0; k < n; k++) { const son = i === 3 && k === n - 1; s += `<rect x="${x0 + i * g}" y="${t - (k + 1) * y}" width="${g}" height="${y}" fill="${son ? '#ffc933' : (i * 2 + k * 3) % 5 < 2 ? '#125b87' : '#0e4a6f'}" stroke="#dbe9f1" stroke-width="1.5"/>${son ? '' : `<path d="M${x0 + i * g + 16} ${t - k * y - y / 2}h${[34, 48, 40, 52][(i + k) % 4]}" stroke="#dbe9f1" stroke-opacity=".55" stroke-width="3"/>`}`; } s += `<text x="${x0 + (i + .5) * g}" y="${t + 26}">${harf(i)}</text>`; });
  for (let k = 0; k < 6; k++) s += `<text x="${x0 - 22}" y="${t - k * y - y / 2 + 5}">${k + 1}</text>`;
  return `<svg class="pafta" viewBox="0 0 540 440" preserveAspectRatio="xMidYMax meet" aria-hidden="true">${s}<path d="M30 ${t}H524" stroke="#fff" stroke-width="3"/><rect x="${x0 + 3 * g}" y="${t - 6 * y}" width="${g}" height="${y}" fill="none" stroke="#fff" stroke-width="4"/></svg>`;
}
function girisEkrani(kurulum) {
  const f = kurulum ? [{ad: 'kod', baslik: 'Kurulum kodu', zorunlu: true, vars: location.hash.match(/^#kod=(\w+)$/)?.[1], ipucu: 'Sunucu kurulumu bitince ekranda yazar.'}, {ad: 'ad', baslik: 'Adınız soyadınız', zorunlu: true}, {ad: 'kullanici', baslik: 'Kullanıcı adı', zorunlu: true}, {ad: 'eposta', baslik: 'E-posta', tip: 'eposta'}, {ad: 'sifre', baslik: 'Şifre (en az 10 karakter)', tip: 'sifre', yeni: true, zorunlu: true}] : [{ad: 'kullanici', baslik: 'Kullanıcı adı', zorunlu: true}, {ad: 'sifre', baslik: 'Şifre', tip: 'sifre', zorunlu: true}];
  $('#kok').innerHTML = `<div class="giris"><header><div class="ad">${MARKA}SP Denetim</div><p>İnşaat alım, satım ve finans takibi</p>${pafta()}</header><form><h1>${kurulum ? 'İlk kurulum' : 'Giriş'}</h1>${kurulum ? '<p>Yönetici hesabını oluşturun. Diğer kullanıcıları sonra siz eklersiniz.</p>' : ''}<div class="form">${f.map(formAlani).join('')}<label class="gizli" id="kodk"><span>Telefondaki 6 haneli kod</span><input name="kod2" inputmode="numeric" autocomplete="one-time-code"></label></div><p class="hatay" role="alert"></p><button class="dg ana">${kurulum ? 'Hesabı oluştur' : 'Giriş yap'}</button></form></div>`;
  ($$('input').find(i => !i.value) || $('input')).focus();
  $('form').onsubmit = async e => { e.preventDefault(); try { const g = await formOku(document, f); if (!kurulum) g.kod = $('[name=kod2]').value; const r = await post(kurulum ? 'kurulum' : 'giris', g); if (r.kod_gerekli) { $('#kodk').classList.remove('gizli'); $('[name=kod2]').focus(); return; } await basla(); } catch (x) { $('.hatay').textContent = x.message; } };
}
async function sifreDegis(zorunlu) { const r = await pencere({baslik: 'Şifre değiştir', metin: zorunlu ? 'Devam etmeden önce kendi şifrenizi belirleyin.' : '', iptal: zorunlu ? null : 'Vazgeç', alanlar: [{ad: 'sifre', baslik: 'Şimdiki şifre', tip: 'sifre', zorunlu: true}, {ad: 'yeni', baslik: 'Yeni şifre (en az 10 karakter)', tip: 'sifre', yeni: true, zorunlu: true}, ...(S.ben.iki_adim ? [{ad: 'kod', baslik: '6 haneli kod', zorunlu: true}] : [])], tamam: 'Değiştir', uygula: f => post('sifre', f)}); if (r) bildir('Şifreniz değişti.'); else if (zorunlu) return sifreDegis(true); }
async function hesabim() {
  const s = await pencere({baslik: S.ben.ad, metin: `${S.ben.rol_adi}. İki adımlı giriş: ${S.ben.iki_adim ? 'açık' : 'kapalı'}.`, alanlar: [{ad: 'is', baslik: 'Ne yapmak istiyorsunuz?', tip: 'secim', secenek: [['cik', 'Çıkış yap'], ['sifre', 'Şifremi değiştir'], ['iki', S.ben.iki_adim ? 'İki adımlı girişi kapat' : 'İki adımlı girişi aç (önerilir)']]}]}); if (!s) return;
  if (s.is === 'cik') { await post('cikis'); delete localStorage[taslakAd()]; S.ben = null; return girisEkrani(); }
  if (s.is === 'sifre') return sifreDegis();
  if (S.ben.iki_adim) { if (await pencere({baslik: 'İki adımlı girişi kapat', alanlar: [{ad: 'sifre', baslik: 'Şifre', tip: 'sifre', zorunlu: true}, {ad: 'eski_kod', baslik: '6 haneli kod', zorunlu: true}], tamam: 'Kapat', uygula: f => post('iki_adim', {...f, adim: 'kapat'})})) await basla(); return; }
  const h = await post('iki_adim', {adim: 'hazirla'});
  if (await pencere({baslik: 'İki adımlı giriş', html: `<p>Telefonunuza Google Authenticator gibi bir uygulama kurun, "kurulum anahtarı gir" deyip şu anahtarı yazın:</p><p><b style="font-size:19px;letter-spacing:1px;user-select:all">${h.gizli.match(/.{4}/g).join(' ')}</b></p>`, alanlar: [{ad: 'kod', baslik: 'Uygulamadaki 6 haneli kod', zorunlu: true}, {ad: 'sifre', baslik: 'Şifreniz', tip: 'sifre', zorunlu: true}], tamam: 'Aç', uygula: f => post('iki_adim', {...f, gizli: h.gizli, adim: 'ac'})})) { bildir('İki adımlı giriş açıldı.'); await basla(); }
}

/* --- iskelet --- */
async function basla() {
  try { S.ben = await api('ben'); } catch (e) { const k = await api('kurulum').catch(() => null); return girisEkrani(k?.gerekli); }
  if (S.ben.sifre_degismeli) { $('#kok').innerHTML = ''; await sifreDegis(true); return basla(); }
  try { TASLAK = JSON.parse(localStorage[taslakAd()] || '{}'); } catch { TASLAK = {}; }
  await secenekYukle(); if (!S.harita.projeler?.has(S.proje)) S.proje = null;
  $('#kok').innerHTML = `<div class="baslik"><div class="marka">${MARKA}<b title="${kac(S.ben.sirket)}">${kac(S.ben.sirket)}</b></div><nav class="sekmeler" id="sek" aria-label="Bölümler"></nav><div class="hesap-tus"><button id="uyari"></button><button id="hesabim" title="Hesabım: ${kac(S.ben.ad)}">${ik('kisi')}<span>${kac(S.ben.ad)}</span></button></div></div><div class="serit-kap"><h1 class="sayfa-adi" id="bas"></h1><div class="serit" id="serit"></div></div><div class="formul"><div class="ad" id="fad"></div><div class="fx">fx</div><div class="ic" id="fic"></div></div><main class="govde" id="gov"></main><nav class="sayfalar" id="say" aria-label="Sayfalar"></nav><div class="durum"><span id="dur">Hazır</span><span class="b" id="top"></span><button id="kuc" aria-label="Küçült">−</button><span id="zoom"></span><button id="buy" aria-label="Büyüt">＋</button></div>`;
  $('#hesabim').onclick = dene(hesabim); $('#uyari').onclick = () => S.durum?.vade ? git('rapor:vade') : git('baslangic');
  const z = y => { const v = Math.min(1.8, Math.max(.8, (+localStorage.zoom || 1) + y)); localStorage.zoom = v.toFixed(1); document.documentElement.style.setProperty('--z', v); $('#zoom').textContent = `%${Math.round(v * 100)}`; S.tablo?.ciz(); }; $('#kuc').onclick = () => z(-.1); $('#buy').onclick = () => z(.1); z(0);
  $('#sek').onclick = e => { const g = e.target.closest('button')?.dataset.g; if (g) git(sayfalar(g)[0][0]); };
  $('#say').onclick = e => { const s = e.target.closest('button')?.dataset.s; if (s) git(s); };
  $('#gov').addEventListener('click', e => { const t = e.target.closest('[data-git],[data-rapor]'); if (!t) return; if (t.dataset.rapor) git('rapor:' + t.dataset.rapor); else if (t.dataset.git === 'ekstreler') { git('ekstreler'); ekstreYukle(); } else git(t.dataset.git, {sona: true}); });
  await durumSor(); clearInterval(S.sayac); S.sayac = setInterval(() => S.ben && durumSor(true), 30000);
  await git(YO() ? 'pano' : 'baslangic');
}
async function durumSor(tazele) {
  let d; try { d = await api('durum'); } catch { $('#dur') && ($('#dur').textContent = 'Bağlantı yok'); return; }
  const de = S.durum && d.degisim !== S.durum.degisim; S.durum = d; if (!$('#sek')) return; $('#dur').textContent = d.okunan ? 'Ekstre okunuyor…' : 'Hazır';
  sekmeCiz(); const v = d.vade; $('#uyari').innerHTML = v ? `${ik('zil')}Vade${v.sayi ? `<span class="rozet">${v.sayi}</span>` : ''}` : ik('zil'); $('#uyari').setAttribute('aria-label', 'Vade uyarıları'); $('#uyari').title = v ? `${v.gecikti} gecikmiş, ${v.bugun} bugün` : '';
  if (tazele && de && !document.querySelector('dialog[open]')) { await secenekYukle(); if (S.ben.sayfalar[S.sayfa] && S.tablo && !S.tablo.ed) S.tablo.yenile((await api(`s/${S.sayfa}${S.proje ? '?proje=' + S.proje : ''}`)).satirlar); else if (S.sayfa === 'ekstreler' && !S.ekstre || S.sayfa === 'onay') ac(); }
}
function sekmeCiz() {
  const d = S.durum || {}, r = (n, acil) => n ? `<span class="rozet${acil ? ' acil' : ''}">${n}</span>` : '', g = grupBul(S.sayfa || 'baslangic'), yn = (d.bulgu?.yeni || 0) + (d.rapor || 0);
  $('#sek').innerHTML = GRUP.filter(x => sayfalar(x).length).map(x => `<button data-g="${x}" class="${x === g ? 'secili' : ''}">${x}${x === 'Denetim' ? r(d.talep) : x === 'Yönetici' ? r(d.bulgu?.acil || yn, d.bulgu?.acil) : ''}</button>`).join('');
  $('#say').innerHTML = sayfalar(g).map(([s, b]) => `<button data-s="${s}" class="${s === S.sayfa ? 'secili' : ''}">${kac(b)}${s === 'onay' ? r(d.talep || d.taleplerim) : s === 'ajanlar' ? r(yn || d.bulgu?.acil) : ''}</button>`).join('');
}
/* Kaydedilmemiş satırlar tarayıcıda saklanır; elektrik kesilse de kaybolmaz. Çıkışta silinir. */
let TASLAK = {};
const taslakAd = () => `taslak:${S.ben.id}`;
function taslakYaz() { if (S.ben) localStorage[taslakAd()] = JSON.stringify(Object.fromEntries(Object.entries(TASLAK).map(([s, L]) => [s, L.filter(r => Object.keys(r.e).length)]).filter(x => x[1].length))); }
addEventListener('beforeunload', taslakYaz); setInterval(taslakYaz, 5000);
async function git(s, secenek = {}) { if (S.tablo?.ed) S.tablo.bitir(true); if (s !== S.sayfa) S.ekstre = null; S.sayfa = s; S.q = s.startsWith('rapor:') ? (secenek.q || {}) : null; return ac(secenek); }
/* Yavaş gelen eski ekran, sonradan açılan ekranın tablosunun yerine geçmesin */
{ let t = null; Object.defineProperty(S, 'tablo', {get: () => t, set: x => { if (!x || x.kap.isConnected) t = x; }}); }
const ac = dene(async (o = {}) => {
  const s = S.sayfa, k = $('#gov'), y = k.cloneNode(false); /* eski dinleyicileri at */ y.onclick = null; k.replaceWith(y); y.style.cssText = ''; y.tabIndex = -1;
  y.addEventListener('click', e => { const t = e.target.closest('[data-git],[data-rapor]'); if (!t) return; if (t.dataset.rapor) git('rapor:' + t.dataset.rapor); else if (t.dataset.git === 'ekstreler') { git('ekstreler'); ekstreYukle(); } else git(t.dataset.git, {sona: true}); });
  S.tablo = null; S.secim = null; sekmeCiz(); $('#fad').textContent = ''; $('#fic').textContent = ''; $('#top').textContent = '';
  const ad = sayfalar(grupBul(s)).find(x => x[0] === s)?.[1] || ''; $('#bas').innerHTML = kac(ad) + (S.proje ? `<small>${kac(refAd('projeler', S.proje))}</small>` : ''); document.title = `${ad} · SP Denetim`;
  try { if (s.startsWith('rapor:')) await raporAc(y); else if (E[s]) { y.innerHTML = '<div class="sayfa">Yükleniyor…</div>'; await E[s](y); } else await sayfaAc(y, s, o); } catch (x) { if (y.isConnected) throw x; }
  if (y.isConnected) { seritCiz(); const t = !!S.tablo; $('.formul').classList.toggle('gizli', !t); $('#serit').classList.toggle('gizli', !$('#serit').children.length); S.tablo?.ciz(); }
});
function secildi(h) { S.secim = h; if (!h) return; $('#fad').textContent = h.ad; const ha = h.satir?.d && h.satir.h[h.sutun.ad], ip = ha || h.satir?.d && h.sutun.ipucu; $('#fic').innerHTML = h.metin && h.sutun.tip !== 'dosya' ? kac(h.metin) : ip ? `<span class="${ha ? 'eksi' : 'ip'}">${ha ? '' : kac(h.sutun.baslik) + ': '}${kac(ip)}</span>` : `<span class="soluk">${kac(h.sutun.baslik)}</span>`; $('#top').textContent = h.adet > 1 ? `Ortalama: ${NF.format(h.toplam / h.adet)}     Sayı: ${h.adet}     Toplam: ${NF.format(h.toplam)}` : ''; const r = h.satir; if (r !== S._sr) { S._sr = r; seritCiz(); } }

/* --- kayıt sayfaları --- */
async function sayfaAc(k, s, o) {
  const T = S.ben.sayfalar[s], yet = T.yetki === 2, {satirlar: L} = await api(`s/${s}${S.proje ? '?proje=' + S.proje : ''}`);
  const sut = [...T.alanlar, {ad: 'giren', baslik: 'Giren', gen: 130, sanal: true}, {ad: 'olusturma', baslik: 'Giriş Zamanı', gen: 150, sanal: true}], tas = TASLAK[s] ||= [];
  const bos = (a, r) => (r[a.ad] ?? null) === null && (S.ben.tamamlanabilir[s] || []).includes(a.ad);
  const t = S.tablo = new Tablo(k, {sayfa: s, sutunlar: sut, satirlar: L, ekle: yet, taslaklar: tas, sona: o.sona ?? (yet && !o.id), secildi,
    yazilir: (a, r) => yet && !a.hesap && !a.sanal && (r.d || r.onay !== 'red'), doldurulur: (a, r) => yet && bos(a, r), kaydet: r => kaydet(s, r), degisti: (r, a, v) => otomatik(s, r, a, v), duzelt: (r, a, v) => duzelt(s, r, a, v, bos(a, r)), secenekSuz: (a, d, X) => suzSecenek(s, a, d, X),
    yeniRef: (a, ac_, m, r) => { const y = S.ben.sayfalar[a.ref]?.yetki === 2 && ['cariler', 'hesaplar', 'projeler'].includes(a.ref); if (!ac_) return y; yeniKayit(a.ref, m).then(id => { if (id) t.yaz(r, a, id); }); }});
  if (o.taslak) { const r = t.taslak.at(-1); for (const a in o.taslak) if (o.taslak[a] != null) { r.d[a] = o.taslak[a]; r.e[a] = 1; } onizle(s, r.d); t.hazirla(); const i = t.L.indexOf(r), b = sut.findIndex(a => a.zorunlu && !a.hesap && (r.d[a.ad] ?? null) === null); t.sec(i, Math.max(b, 0)); }
  if (o.id) { const i = t.L.findIndex(r => r.id === o.id); if (i >= 0) t.sec(i, 0); else bildir('Kayıt bu listede yok (silinmiş olabilir).', true); }
  k.oncontextmenu = e => { if (t.hucre(e.target)) { e.preventDefault(); satirMenu(); } }; k.focus({preventScroll: true});
}
function suzSecenek(s, a, d, L) {
  if (a.ref === 'hesaplar') { const y = d.yontem; if (s === 'odemeler' && y) L = L.filter(x => x.tur === {Nakit: 'Kasa', 'Havale/EFT': 'Banka', 'Kredi Kartı': 'Kredi Kartı'}[y]); else if (s === 'tahsilatlar' && y) L = L.filter(x => x.tur === (y === 'Nakit' ? 'Kasa' : 'Banka')); else if (s === 'kasa_sayimlari') L = L.filter(x => x.tur === 'Kasa'); else if (s === 'cekler') L = L.filter(x => x.tur === 'Banka'); }
  if (d.cari_id && ['alis_faturalari', 'satis_faturalari', 'siparisler', 'taksitler'].includes(a.ref) && !(s === 'satis_faturalari')) L = L.filter(x => x.cari_id === d.cari_id);
  if (a.ref === 'taksitler') L = L.filter(x => x.yon === (s === 'tahsilatlar' ? 'Alacağımız' : s === 'odemeler' ? 'Borcumuz' : x.yon));
  return L;
}
function onizle(s, d) {
  if ((d.matrah || d.brut || 'matrah' in d) && ['alis_faturalari', 'satis_faturalari'].includes(s)) { const o = +d.kdv_orani || 0, m = d.matrah || (d.brut ? Math.round(d.brut * 100 / (100 + o)) : 0), k = d.brut && Math.abs(m + Math.round(m * o / 100) - d.brut) <= 5 ? d.brut - m : Math.round(m * o / 100), [p, q] = (d.tevkifat || 'Yok') === 'Yok' ? [0, 1] : d.tevkifat.split('/').map(Number), t = m + k - Math.round(k * p / q) - Math.round(m * (d.stopaj_orani || 0) / 100); d.kdv_tutari = k; d.toplam = t; d.toplam_tl = Math.round(t * (d.para_birimi !== 'TL' && d.kur || 1)); }
  if (d.miktar && d.birim_fiyat && ['siparisler', 'teklifler'].includes(s)) d.tutar = Math.round(d.miktar * d.birim_fiyat * 100);
  if (d.tutar && ['odemeler', 'tahsilatlar', 'diger_hareketler'].includes(s)) d.tutar_tl = Math.round(d.tutar * (d.para_birimi !== 'TL' && d.kur || 1));
}
/* Bir hücre dolunca bilinenleri kendiliğinden doldurur */
function otomatik(s, r, a, v) {
  const d = r.d, x = a.tip === 'ref' && S.harita[a.ref]?.get(v), koy = (k, y) => { if (y != null && (d[k] ?? null) === null) { d[k] = y; delete r.h[k]; } };
  if (x) {
    if (a.ref !== 'projeler' && x.proje_id) koy('proje_id', x.proje_id);
    if (['siparisler', 'alis_faturalari', 'taksitler', 'teklifler'].includes(a.ref) && !(s === 'satis_faturalari') || a.ref === 'satis_faturalari') koy('cari_id', x.cari_id);
    if (['siparisler', 'teklifler', 'is_kalemleri'].includes(a.ref) && ['Mal', 'Hizmet'].includes(x.tur)) koy('tur', x.tur);
    if (s === 'siparisler' && a.ref === 'teklifler') { koy('birim', x.birim); koy('birim_fiyat', x.birim_fiyat); }
    if (a.ref === 'is_kalemleri') koy('birim', x.birim);
    if (/fatura_id$/.test(a.ad) && ['odemeler', 'tahsilatlar'].includes(s)) koy('tutar', x.toplam); if (a.ref === 'taksitler') koy('tutar', x.tutar);
    if (s === 'satis_faturalari' && a.ref === 'projeler') koy('cari_id', x.musteri_id);
    if (a.ref === 'hesaplar' && 'para_birimi' in d) d.para_birimi = x.para_birimi;
  }
  if (a.ad === 'yontem' && v === 'Çek / Senet') { const y = {proje_id: d.proje_id, cari_id: d.cari_id, tutar: d.tutar, siparis_id: s === 'odemeler' ? d.siparis_id : null, [s === 'odemeler' ? 'alis_fatura_id' : 'satis_fatura_id']: d.fatura_id}; const i = TASLAK[s].indexOf(r); if (i >= 0) TASLAK[s].splice(i, 1); setTimeout(() => s === 'odemeler' ? cekleOde(y) : git('cekler', {taslak: {...y, yon: 'Alınan (müşteriden)'}})); return; }
  if (a.ad === 'yontem' && S.sec.hesaplar) { const h = suzSecenek(s, {ref: 'hesaplar'}, d, S.sec.hesaplar.filter(q => q.onay === 'onayli')); if (h.length === 1) { d.hesap_id = h[0].id; d.para_birimi = h[0].para_birimi; delete r.h.hesap_id; delete r.h.para_birimi; } else if (d.hesap_id && !h.some(q => q.id === d.hesap_id)) d.hesap_id = null; }
  if (s === 'cekler' && a.ad === 'yon') { if (v?.startsWith('Verilen')) d.kesideci_tipi = 'SP İnşaat'; else if (d.kesideci_tipi === 'SP İnşaat') d.kesideci_tipi = null; }
  onizle(s, d);
}
async function cekleOde(y) {
  const f = await pencere({baslik: 'Çek ile ödeme', alanlar: [{ad: 'ne', baslik: 'Hangi çekle ödüyoruz?', tip: 'secim', secenek: [['bizim', 'Kendi çekimizi / senedimizi veriyoruz'], ['ciro', 'Müşteriden aldığımız çeki ciro ediyoruz']]}], tamam: 'Devam'}); if (!f) return;
  if (f.ne === 'bizim') return git('cekler', {taslak: {...y, yon: 'Verilen (biz keşide ettik)', kesideci_tipi: 'SP İnşaat'}});
  const L = (await api('s/cekler')).satirlar.filter(x => x.durum === 'Portföyde' && x.onay === 'onayli'); if (!L.length) return bildir('Elimizde ciro edilebilecek müşteri çeki yok.', true);
  const c = await pencere({baslik: 'Hangi çeki ciro ediyoruz?', alanlar: [{ad: 'id', baslik: 'Elimizdeki çekler', tip: 'secim', secenek: L.map(x => [x.id, `${x.seri_no}, ${x.kesideci_ad || ''}, vade ${tarih(x.vade)}, ${para(x.tutar)} TL`])}], tamam: 'Devam'}); if (!c) return;
  await cekIslem(L.find(x => x.id === +c.id), ['Ciro et'], y);
}
const kaydet = dene(async (s, r) => {
  const t = S.tablo, d = {}, T = S.ben.sayfalar[s]; if (r._k) return; for (const a of T.alanlar) if (!a.hesap && !a.sanal) d[a.ad] = r.d[a.ad] ?? null;
  for (const a of T.alanlar) if (a.zorunlu && !a.hesap && d[a.ad] == null) r.h[a.ad] = `${a.baslik} boş bırakılamaz.`;
  const ilk = () => { const i = t.sut.findIndex(a => r.h[a.ad]); t.sec(t.L.indexOf(r), Math.max(i, 0)); };
  if (Object.keys(r.h).length) { ilk(); return bildir(Object.values(r.h)[0], true); }
  if (!YO() && T.grup === 'Finans' && !await pencere({baslik: 'Kaydedilsin mi?', html: `<table class="duz">${T.alanlar.filter(a => r.d[a.ad] != null && !a.sanal).map(a => `<tr><td>${kac(a.baslik)}</td><td><b>${a.tip === 'dosya' ? 'Eklendi' : kac(goster(a, r.d[a.ad]))}</b></td></tr>`).join('')}</table><p>Kaydettikten sonra düzeltmek için yönetici onayı gerekir.</p>`, tamam: 'Evet, kaydet', iptal: 'Geri dön'})) return;
  r._k = 1;
  try { const c = await post('s/' + s, d); TASLAK[s].splice(TASLAK[s].indexOf(r), 1); S.kayitli.add(s + ':' + c.id); bildir(c.onay_bekliyor ? `Kaydedildi, yönetici onayına gönderildi: ${c.onay_bekliyor}.` : 'Kaydedildi.'); await secenekYukle(); await ac({sona: true}); durumSor(); if (s === 'projeler' && await pencere({baslik: 'İş kalemleri eklensin mi?', metin: "Bir inşaatın başından sonuna tüm iş kalemleri (hafriyat, beton, elektrik, fayans…) bu projeye hazır liste olarak eklenebilir.", tamam: 'Ekle', iptal: 'Şimdi değil'})) await sablonEkle(c.id); }
  catch (e) { r.h = e.alanlar; ilk(); throw Object.keys(e.alanlar).length ? Object.assign(new Error(Object.values(e.alanlar)[0]), {alanlar: {}}) : e; } finally { delete r._k; }
});
const sablonEkle = dene(async id => { const c = await post('sablon/' + id); bildir(`${c.adet} iş kalemi eklendi.`); await secenekYukle(); S.proje = id; localStorage.proje = id; git('is_kalemleri', {sona: false}); });
const duzelt = dene(async (s, r, a, v, bos) => {
  const taz = async () => { await secenekYukle(); await ac({id: r.id}); durumSor(); };
  if (bos && v != null) { await post(`s/${s}/${r.id}/tamamla`, {[a.ad]: v}); bildir('Eklendi.'); return taz(); }
  const g = x => a.tip === 'dosya' ? (x ? 'dosya' : '(boş)') : goster(a, x) || '(boş)';
  const f = await pencere({baslik: YO() ? 'Kaydı değiştir' : 'Düzeltme talebi', html: `<table class="duz"><tr><th>${kac(a.baslik)}</th><th>Yeni</th></tr><tr><td>${kac(g(r[a.ad]))}</td><td><b>${kac(g(v))}</b></td></tr></table>${YO() ? '' : '<p>Kayıtlı satırlar kilitlidir. Bu değişiklik yönetici onaylayınca uygulanır.</p>'}`, alanlar: YO() ? [] : [{ad: 'neden', baslik: 'Neden düzeltiliyor?', tip: 'uzun', zorunlu: true}], tamam: YO() ? 'Değiştir' : 'Talebi gönder', uygula: f => api(`s/${s}/${r.id}`, {m: 'PUT', g: {alanlar: {[a.ad]: v}, neden: f.neden}})});
  if (f) { bildir(f.sonuc === 'talep' ? 'Talep yöneticiye gönderildi.' : 'Değiştirildi.'); await taz(); }
});
async function yeniKayit(s, ilk) { const T = S.ben.sayfalar[s], L = T.alanlar.filter(a => !a.hesap && !a.sanal && (a.zorunlu || ['musteri_id', 'vergi_no', 'telefon', 'eposta', 'iban', 'banka'].includes(a.ad))).map(a => ({...a, vars: a.ad === T.etiket ? ilk : a.vars})); const c = await pencere({baslik: `Yeni: ${T.baslik}`, alanlar: L, tamam: 'Ekle', uygula: f => post('s/' + s, f)}); if (!c) return; await secenekYukle(); if (c.onay_bekliyor) { bildir('Yönetici onayına gönderildi, onaylanınca kullanılabilir.'); return; } return c.id; }

/* --- satır işlemleri (şeritte ve sağ tıkta aynı liste) --- */
function satirIsleri() {
  const s = S.sayfa, r = S.secim?.satir; if (!r) return [];
  if (s === 'ekstreler' && S.ekstre) return !r.eslesen && !r.mukerrer && S.ben.sayfalar.odemeler?.yetki === 2 ? [['arti', 'Sisteme İşle', () => eksikKayit(r)]] : [];
  const T = S.ben.sayfalar[s]; if (!T) return [];
  if (r.d) return Object.keys(r.e).length ? [['carpi', 'Satırı Boşalt', () => { TASLAK[s].splice(TASLAK[s].indexOf(r), 1); ac(); }]] : [];
  const g = T.yetki === 2, o = x => S.ben.sayfalar[x]?.yetki === 2, L = [], tam = r.onay === 'onayli';
  if (s === 'projeler') { if (o('is_kalemleri')) L.push(['kalemler', 'A-Z İş Kalemleri', () => sablonEkle(r.id)]); L.push(['ara', 'Bu Projeye Geç', () => projeSec(r.id)]); }
  if (s === 'cariler' && S.ben.raporlar.cari_ekstre) L.push(['defter', 'Cari Ekstresi', () => git('rapor:cari_ekstre', {q: {cari: r.id}})]);
  if (s === 'teklifler' && o('siparisler')) L.push(['siparis', 'Siparişe Çevir', () => git('siparisler', {taslak: {proje_id: r.proje_id, kalem_id: r.kalem_id, cari_id: r.cari_id, tur: r.tur, aciklama: r.aciklama, teklif_id: r.id, miktar: r.miktar, birim: r.birim, birim_fiyat: r.birim_fiyat, para_birimi: r.para_birimi, kur: r.kur}})]);
  if (s === 'siparisler') {
    if (o('alis_faturalari')) L.push(['fatura', 'Faturasını Gir', () => git('alis_faturalari', {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, siparis_id: r.id, tur: r.tur, aciklama: r.aciklama, miktar: r.miktar, birim: r.birim, matrah: r.para_birimi === 'TL' ? Math.max(r.tutar - (r.faturalanan || 0), 0) || null : r.faturalanan ? null : r.tutar, para_birimi: r.para_birimi, kur: r.kur}})]);
    if (o('odemeler')) L.push(['odeme', 'Ödeme Yap', () => git('odemeler', {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, siparis_id: r.id}})]);
    if (g) L.push(['arti', 'Ek Sipariş', () => git('siparisler', {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, kalem_id: r.kalem_id, ana_siparis_id: r.ana_siparis_id || r.id, tur: r.tur}})]);
    if (g && r.durum === 'Açık') L.push(['kilit', 'Hesabı Kapat', dene(async () => { await post(`siparis/${r.id}/kapat`); bildir('Hesap kapandı.'); ac({id: r.id}); })]);
    if (YO()) L.push([r.durum === 'Açık' ? 'iptal' : 'kilit_ac', r.durum === 'Açık' ? 'İptal Et' : 'Yeniden Aç', dene(async () => { await post(`siparis/${r.id}/durum`, {durum: r.durum === 'Açık' ? 'İptal' : 'Açık'}); ac({id: r.id}); })]);
  }
  if (s === 'alis_faturalari') {
    if (o('odemeler') && r.kalan > 0) L.push(['odeme', 'Bunu Öde', () => git('odemeler', {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, siparis_id: r.siparis_id, fatura_id: r.id, tutar: r.para_birimi === 'TL' ? r.kalan : null}})]);
    const p = S.harita.projeler?.get(r.proje_id); if (o('satis_faturalari') && p?.sinif.startsWith('3.')) L.push(['satis', 'Müşteriye Fatura Et', async () => { const f = await pencere({baslik: 'Müşteriye fatura et', metin: `Alış tutarı (KDV hariç): ${para(r.matrah)} ${r.para_birimi}`, alanlar: [{ad: 'k', baslik: 'Kâr %', vars: NS.format(S.harita.siparisler?.get(r.siparis_id)?.kar_orani ?? (p.kar_modeli?.startsWith('Birebir') ? 0 : p.kar_orani ?? 0)), ipucu: 'Birebir yansıtmak için 0 yazın.'}], tamam: 'Hazırla'}); if (!f) return; const k = sayiCoz(f.k ?? '0'); if (Number.isNaN(k)) return bildir('Kâr oranı anlaşılamadı.', true); git('satis_faturalari', {taslak: {proje_id: r.proje_id, cari_id: p.musteri_id, siparis_id: r.siparis_id, alis_fatura_id: r.id, tur: r.tur, aciklama: r.aciklama, matrah: Math.round(r.matrah * (1 + k / 100)), kdv_orani: r.kdv_orani, para_birimi: r.para_birimi, kur: r.kur}}); }]);
  }
  if (s === 'satis_faturalari') { if (r.durum === 'Kesilecek' && g) L.push(['tamam', 'Kesildi Yap', async () => { if (await pencere({baslik: 'Fatura kesildi', alanlar: [{ad: 'tarih', baslik: 'Fatura tarihi', tip: 'tarih', zorunlu: true, vars: S.ben.bugun}, ...(r.belge_no ? [] : [{ad: 'belge_no', baslik: 'Fatura no', zorunlu: true}]), ...(r.dosya ? [] : [{ad: 'dosya', baslik: 'Fatura dosyası', tip: 'dosya', sayfa: s, zorunlu: true}])], tamam: 'Kaydet', uygula: f => post(`s/${s}/${r.id}/tamamla`, {...f, durum: 'Kesildi'})})) { bildir('Fatura işlendi.'); ac({id: r.id}); } }]); else if (o('tahsilatlar') && r.kalan > 0) L.push(['tahsilat', 'Tahsilat Gir', () => git('tahsilatlar', {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, fatura_id: r.id, tutar: r.para_birimi === 'TL' ? r.kalan : null}})]); if (o('taksitler') && r.durum === 'Kesildi' && r.kalan > 0) L.push(['taksit', 'Taksitlendir', () => taksitlendir(r)]); }
  if (s === 'taksitler' && r.kalan > 0) { const al = r.yon === 'Alacağımız', h = al ? 'tahsilatlar' : 'odemeler'; if (o(h)) L.push([al ? 'tahsilat' : 'odeme', al ? 'Tahsil Edildi' : 'Ödendi', () => git(h, {taslak: {proje_id: r.proje_id, cari_id: r.cari_id, taksit_id: r.id, tutar: r.kalan, yontem: r.yontem === 'Çek / Senet' ? null : r.yontem}})]); }
  if (s === 'cekler' && g) { const G = S.ben.cek_gecis.filter(x => x[0] === r.durum).map(x => x[1]); if (G.length) L.push(['yenile', 'Çek İşlemi', () => cekIslem(r, G)]); if (YO() && !['Portföyde', 'Verildi'].includes(r.durum)) L.push(['geri', 'Son İşlemi Geri Al', dene(async () => { await post(`cek/${r.id}/geri_al`); ac({id: r.id}); })]); }
  L.push(['saat', 'Geçmişi', () => gecmis(s, r.id)]);
  if (g) L.push(['sil', YO() ? 'Sil' : 'Silme Talebi', async () => { const f = await pencere({baslik: YO() ? 'Kayıt silinsin mi?' : 'Silme talebi', metin: `${T.baslik}, ${r.id} numaralı kayıt`, alanlar: YO() ? [] : [{ad: 'neden', baslik: 'Neden silinmeli?', tip: 'uzun', zorunlu: true}], tamam: YO() ? 'Sil' : 'Talebi gönder', tehlike: true, uygula: f => post(`s/${s}/${r.id}/sil`, f)}); if (f) { bildir(f.sonuc === 'talep' ? 'Talep yöneticiye gönderildi.' : 'Silindi.'); await secenekYukle(); ac(); durumSor(); } }]);
  return tam ? L : L.slice(-2);
}
async function cekIslem(r, G, y = {}) {
  const baslik = `${r.tur} ${r.seri_no}, ${para(r.tutar)} TL`, f = G.length === 1 ? {islem: G[0]} : await pencere({baslik, alanlar: [{ad: 'islem', baslik: 'Ne oldu?', tip: 'secim', secenek: G, vars: G[0]}], tamam: 'Devam'}); if (!f) return;
  const c = f.islem === 'Ciro et', p = /Tahsil|Ödendi/.test(f.islem) && r.durum !== 'Ciro edildi', geri = /Karşılıksız|İade/.test(f.islem);
  // Önce firma, sonra yalnızca o firmanın faturaları sorulur.
  const k = c ? y.cari_id ? {cari_id: y.cari_id} : await pencere({baslik: `Ciro: ${baslik}`, alanlar: [{ad: 'cari_id', baslik: 'Kime ciro edildi?', tip: 'ref', ref: 'cariler', zorunlu: true}], tamam: 'Devam'}) : {}; if (!k) return;
  const onun = x => x.cari_id === k.cari_id;
  if (await pencere({baslik: c ? `${S.harita.cariler.get(k.cari_id)?.ad} firmasına ciro` : f.islem, metin: baslik, alanlar: [{ad: 'tarih', baslik: 'Tarih', tip: 'tarih', vars: S.ben.bugun, zorunlu: true}, ...(c ? [{ad: 'fatura_id', baslik: 'Hangi faturanın ödemesi?', tip: 'ref', ref: 'alis_faturalari', suz: onun, vars: y.alis_fatura_id}, {ad: 'siparis_id', baslik: 'Hangi sipariş için?', tip: 'ref', ref: 'siparisler', suz: onun, vars: y.siparis_id}] : []), ...(p ? [{ad: 'hesap_id', baslik: 'Hangi hesap?', tip: 'ref', ref: 'hesaplar', suz: x => x.tur === 'Banka' || x.tur === 'Kasa' && r.durum === 'Portföyde', vars: r.hesap_id, zorunlu: true}] : []), {ad: 'belge_id', baslik: p ? 'Dekont' : geri ? 'Banka şerhi ya da teslim tutanağı' : 'Belge (ön ve arka yüz)', tip: 'dosya', sayfa: 'cekler', zorunlu: p || geri && !YO()}, {ad: 'aciklama', baslik: 'Açıklama'}], tamam: 'Kaydet', uygula: g => post(`cek/${r.id}/islem`, {...g, ...k, islem: f.islem})})) { bildir('İşlendi.'); await secenekYukle(); S.sayfa === 'cekler' ? ac({id: r.id}) : git('cekler', {id: r.id}); durumSor(); }
}
const ISLEM = {ekle: 'Girildi', duzelt: 'Değiştirildi', sil: 'Silindi', tamamla: 'Eksik bilgi tamamlandı', onayla: 'Onaylandı', reddet: 'Reddedildi', talep_duzeltme: 'Düzeltme istendi', talep_silme: 'Silme istendi', cek_islem: 'Çek işlemi', cek_geri_al: 'Çek işlemi geri alındı', hesap_kapat: 'Hesap kapatıldı', siparis_durum: 'Durum değişti', giris: 'Giriş yaptı', giris_hatali: 'HATALI GİRİŞ', belge: 'Belge yüklendi', ekstre_yukle: 'Ekstre yüklendi', ekstre_okundu: 'Ekstre okundu', ayar: 'Ayar değişti', excel: "Excel'e aktarıldı", guncelleme: 'Sunucu güncellendi', kullanici: 'Kullanıcı değişti', kurulum: 'Kurulum', sifre_degisti: 'Şifre değişti', sifre_hatali: 'HATALI ŞİFRE', yedek_indir: 'Yedek indirildi', bulgu_kapali: 'Uyarı kapatıldı', bulgu_acik: 'Uyarı yeniden açıldı', iki_adim_acildi: 'İki adımlı giriş açıldı', iki_adim_kapandi: 'İki adımlı giriş kapatıldı'};
const gecmis = dene(async (s, id) => { const v = await api(`s/${s}/${id}/gecmis`), T = Object.fromEntries(S.ben.sayfalar[s].alanlar.map(a => [a.ad, a])), y = (a, x) => x == null ? '(boş)' : T[a] ? T[a].tip === 'dosya' ? 'belge ' + x : goster(T[a], x) : String(x); pencere({baslik: `Kaydın geçmişi: ${id}`, iptal: null, tamam: 'Kapat', html: v.gecmis.map(g => `<div class="kutu"><b>${ISLEM[g.islem] || kac(g.islem)}</b>, ${kac(g.kim)}, ${tarih(g.zaman)} ${g.zaman.slice(11, 16)}<br>${['duzelt', 'tamamla'].includes(g.islem) ? Object.entries(g.detay || {}).map(([a, [e, n]]) => `${kac(v.basliklar[a] || a)}: ${kac(y(a, e))} → <b>${kac(y(a, n))}</b>`).join('<br>') : g.detay?.neden ? kac(g.detay.neden) : g.detay?.durum && Array.isArray(g.detay.durum) ? g.detay.durum.map(kac).join(' → ') : ''}</div>`).join('') || '<p>Geçmiş yok.</p>'}); });
async function satirMenu() { const L = satirIsleri(); if (!L.length) return; const f = await pencere({baslik: 'Satır işlemleri', alanlar: [{ad: 'i', baslik: 'İşlem', tip: 'secim', secenek: L.map((x, i) => [i, x[1]])}]}); if (f) L[+f.i][2](); }
function projeSec(id) { S.proje = id || null; localStorage.proje = id || ''; ac(); }

/* --- şerit --- */
function seritCiz() {
  const s = S.sayfa, T = S.ben.sayfalar[s], D = [], d = (i, a, f, x = {}) => ({i, a, f, ...x}); let A = [], R = null;
  const projeli = T?.alanlar.some(a => a.ad === 'proje_id') || ['rapor:mizan', 'rapor:kar_zarar', 'rapor:siparis_kar', 'rapor:vade', 'rapor:eksik_belge', 'rapor:teklif_karsilastirma', 'rapor:yevmiye', 'baslangic'].includes(s);
  if (T) { const r = S.secim?.satir; if (T.yetki === 2) A.push(d('arti', 'Yeni Satır', () => { const t = S.tablo; t.sec(t.L.length - 1, t.ilkSutun()); t.kap.focus(); }, {ana: 1}), d('kaydet', 'Kaydet', () => { const q = S.tablo.satir()?.d ? S.tablo.satir() : TASLAK[s].find(x => Object.keys(x.e).length); q ? kaydet(s, q) : bildir('Kaydedilecek yeni satır yok.'); })); if (s === 'taksitler' && T.yetki === 2) A.push(d('taksit', 'Taksitlendir', () => taksitlendir())); if (s === 'odemeler' && T.yetki === 2) A.push(d('cek', 'Çekle Öde', () => cekleOde({}))); A.push(d('excel', "Excel'e Aktar", () => indir(`excel/sayfa/${s}${S.proje ? '?proje=' + S.proje : ''}`))); D.push(A); }
  else if (s.startsWith('rapor:')) D.push([d('excel', "Excel'e Aktar", () => indir(`excel/rapor/${s.slice(6)}?${raporQ()}`)), d('yazdir', 'Yazdır', () => print())]);
  else if (s === 'ekstreler') { D.push([...(S.ben.ekstre === 2 ? [d('yukle', 'Ekstre Yükle', ekstreYukle, {ana: 1})] : []), ...(S.ekstre ? [d('geri', 'Listeye Dön', () => { S.ekstre = null; ac(); })] : [])]); }
  else if (s === 'ajanlar') D.push([d('ara', 'Şimdi Denetle', dene(async () => { bildir('Denetleniyor…'); const r = await post('ajanlar/tara'); bildir(`Denetim bitti, kurallara takılan ${r.adet} durum var.`); ac(); }), {ana: 1}), d('rapor', 'Raporu Şimdi Üret', dene(async () => { await post('ajanlar/calistir'); bildir('Raporlar hazırlanıyor. Birkaç dakika sonra burada görünecek.'); setTimeout(() => S.sayfa === 'ajanlar' && ac(), 4000); }))]);
  else if (s === 'pano') D.push([d('yenile', 'Yenile', () => ac()), d('yazdir', 'Yazdır', () => print())]);
  const I = satirIsleri(); if (I.length) D.push(I.map(([i, a, f]) => d(i, a, f)));
  const e = $('#serit'), F = D.flat(); let n = 0;
  e.innerHTML = (projeli ? `<div class="grup"><label>Proje<select id="pr"><option value="">Tüm projeler</option>${(S.sec.projeler || []).map(p => `<option value="${p.id}"${p.id === S.proje ? ' selected' : ''}>${kac(p.ad)}</option>`).join('')}</select></label></div>` : '') + (s.startsWith('rapor:') ? raporSuz() : '') + D.filter(x => x.length).map(x => `<div class="grup">${x.map(y => `<button class="d ${y.ana ? 'ana' : ''}" data-n="${n++}">${ik(y.i)}${kac(y.a)}</button>`).join('')}</div>`).join('');
  e.onmousedown = x => { if (x.target.closest('button')) { x.preventDefault(); S.tablo?.ed && S.tablo.bitir(); } };
  e.onclick = x => { const b = x.target.closest('[data-n]'); if (b) F[+b.dataset.n].f(); };
  e.onchange = x => { if (x.target.id === 'pr') projeSec(+x.target.value); else if (x.target.dataset.q) { S.q[x.target.dataset.q] = x.target.value; ac(); } };
}
async function taksitlendir(f) { const c = await pencere({baslik: 'Taksit planı oluştur', alanlar: [{ad: 'yon', baslik: 'Kim ödeyecek?', tip: 'secim', secenek: [['Alacağımız', 'Müşteri bize ödeyecek'], ['Borcumuz', 'Biz ödeyeceğiz']]}, {ad: 'cari_id', baslik: 'Cari', tip: 'ref', ref: 'cariler', zorunlu: true, vars: f?.cari_id}, {ad: 'proje_id', baslik: 'Proje', tip: 'ref', ref: 'projeler', vars: f?.proje_id ?? S.proje}, {ad: 'toplam', baslik: 'Toplam tutar (TL)', tip: 'para', zorunlu: true, vars: f?.kalan}, {ad: 'adet', baslik: 'Taksit sayısı', zorunlu: true}, {ad: 'ilk_vade', baslik: 'İlk taksit tarihi', tip: 'tarih', zorunlu: true}, {ad: 'yontem', baslik: 'Nasıl ödenecek?', tip: 'secim', secenek: ['Nakit', 'Havale/EFT', 'Çek / Senet', 'Kredi Kartı']}, {ad: 'aciklama', baslik: 'Açıklama'}, {ad: 'sozlesme', baslik: 'Ödeme planı belgesi', tip: 'dosya', sayfa: 'taksitler'}], tamam: 'Oluştur', uygula: g => post('taksit_olustur', {...g, satis_fatura_id: f?.id})}); if (c) { bildir(`${c.adet} taksit oluşturuldu.`); await secenekYukle(); f ? git('taksitler') : await ac({sona: true}); durumSor(); } }

/* --- raporlar --- */
function raporQ() { const q = new URLSearchParams(); if (S.proje) q.set('proje', S.proje); for (const k in S.q || {}) if (S.q[k]) q.set(k, S.q[k]); return q; }
function raporSuz() { const a = S.sayfa.slice(6), y = +S.ben.bugun.slice(0, 4), t = (k, b) => `<label>${b}<input type="date" data-q="${k}" value="${kac(S.q[k] || '')}"></label>`; let h = ''; if (a === 'cari_ekstre') h += `<label>Cari<select data-q="cari"><option value="">Seçin</option>${(S.sec.cariler || []).map(c => `<option value="${c.id}"${c.id === +S.q.cari ? ' selected' : ''}>${kac(c.ad)}</option>`).join('')}</select></label>`; if (['cari_ekstre', 'mizan', 'yevmiye'].includes(a)) h += t('bas', 'Başlangıç') + t('bit', 'Bitiş'); if (['kar_zarar', 'kdv'].includes(a)) h += `<label>Yıl<select data-q="yil">${[y, y - 1, y - 2, y - 3].map(x => `<option${x === +(S.q.yil || y) ? ' selected' : ''}>${x}</option>`).join('')}</select></label>`; return h && `<div class="grup">${h}</div>`; }
async function raporAc(k) {
  const a = S.sayfa.slice(6); if (a === 'cari_ekstre' && !S.q.cari) { k.innerHTML = '<div class="sayfa"><p>Yukarıdan bir cari seçin.</p></div>'; return; }
  const r = await api(`rapor/${a}?${raporQ()}`), s = r.sutunlar.map(([b, tip, gen], i) => ({ad: 'k' + i, baslik: b, tip, gen}));
  S.tablo = new Tablo(k, {sutunlar: s, toplam: r.toplam, secildi, satirlar: r.satirlar.map(L => Object.fromEntries(L.map((v, i) => ['k' + i, v])))});
  if (!r.satirlar.length) $('tbody', k).innerHTML = `<tr><td class="no"></td><td colspan="${s.length}">Gösterilecek kayıt yok.</td></tr>`;
}
basla();

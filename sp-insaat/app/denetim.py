"""Sürekli denetim kuralları. Yapay zekâ olmadan, her zaman çalışır. Bulguları yalnızca yönetici görür.

Bulgu bir suçlama değildir; kontrol edilmesi gereken bir işarettir.
ajan: fraud | finans | insaat | mudur    onem: 3 acil, 2 önemli, 1 bilgi
"""
import json, re
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import muhasebe as M
from .kayit import GIDER_TURLERI, _tl
from .veritabani import ayar, ayar_sayi, bugun, damga, kucuk, yaz, zincir_kontrol


def tl(k):
    s = f"{abs(k) / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{'-' if k < 0 else ''}{s} TL"


def gun(a, b):
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def cikislar(d):
    """Şirketten değer çıkaran her kayıt: ödeme, verilen çek/senet, ciro, diğer gider ve aktarım."""
    un = {r[0]: r[1] for r in d.execute("SELECT id,unvan FROM cariler")}
    ku = {r["id"]: r for r in d.execute("SELECT id,ad,rol FROM kullanicilar")}
    he = {r[0]: r[1] for r in d.execute("SELECT id,ad FROM hesaplar")}
    L = []

    def ek(sayfa, r, ne, tutar, tarih, cari=None, kime="", olusturan=None, giris=None, **k):
        u = ku.get(olusturan or r["olusturan"])
        L.append(dict(dict(cari_id=cari, siparis_id=None, fatura_id=None, taksit_id=None, yontem=None), sayfa=sayfa, id=r["id"], ne=ne, tutar_tl=tutar, tarih=tarih, kime=un.get(cari, kime), giren=u and u["ad"], rol=u and u["rol"], giris=giris or r["olusturma"], **k))
    for r in M.satirlar(d, "odemeler"):
        ek("odemeler", r, "Ödeme, " + r["yontem"], r["tutar_tl"], r["tarih"], r["cari_id"], siparis_id=r["siparis_id"], fatura_id=r["fatura_id"], taksit_id=r["taksit_id"], yontem=r["yontem"])
    C = {c["id"]: c for c in M.satirlar(d, "cekler")}
    for c in C.values():
        if c["yon"].startswith("Verilen") and c["durum"] not in ("İade alındı",):
            ek("cekler", c, "Verilen " + c["tur"].lower(), c["tutar"], c["keside_tarihi"], c["cari_id"], siparis_id=c["siparis_id"], fatura_id=c["alis_fatura_id"], taksit_id=c["taksit_id"])
    for h in d.execute("SELECT * FROM cek_hareketleri WHERE silindi=0 AND islem='Ciro et'"):
        if c := C.get(h["cek_id"]):
            ek("cekler", c, "Ciro", c["tutar"], h["tarih"], h["cari_id"], olusturan=h["olusturan"], giris=h["olusturma"], siparis_id=h["siparis_id"], fatura_id=h["fatura_id"])
    for r in M.satirlar(d, "diger_hareketler"):
        if r["tur"] in GIDER_TURLERI:
            ek("diger_hareketler", r, r["tur"], r["tutar_tl"], r["tarih"], kime=r["aciklama"])
    for r in M.satirlar(d, "virmanlar"):
        ek("virmanlar", r, "Aktarım", _tl(d, r), r["tarih"], kime=f"{he.get(r['kaynak_id'])} → {he.get(r['hedef_id'])}")
    return L


def sade_unvan(s):
    return " ".join(w for w in kucuk(s).replace(".", " ").split() if w not in ("ltd", "şti", "a", "ş", "aş", "tic", "san", "ve", "ticaret", "sanayi", "limited", "anonim", "şirketi"))


def tara(d):
    B, E = [], lambda ad: ayar_sayi(d, ad)
    c = {r["id"]: dict(r) for r in d.execute("SELECT * FROM cariler")}
    un = lambda i: (c.get(i) or {}).get("unvan", "?")
    ku = {r["id"]: dict(r) for r in d.execute("SELECT * FROM kullanicilar")}
    bug, T = bugun(), M.tr_tarih
    CK = cikislar(d)
    CO = [r for r in CK if r["cari_id"]]  # cariye giden her şey (ödeme, çek, ciro)
    A, O, H = M.satirlar(d, "alis_faturalari"), M.satirlar(d, "odemeler"), {h["id"]: h for h in M.satirlar(d, "hesaplar")}
    SP, PR = {s["id"]: s for s in M.satirlar(d, "siparisler")}, {p["id"]: p for p in M.satirlar(d, "projeler")}
    K = M._kapatan(d)
    S = M.siparis_durumu(d, K)

    def b(ajan, kural, onem, baslik, acik, oneri, sayfa=None, id=None, tutar=None, ek=""):
        B.append(dict(anahtar=f"{kural}:{sayfa}:{id}:{ek}", ajan=ajan, kural=kural, onem=onem, baslik=baslik, aciklama=acik, oneri=oneri, sayfa=sayfa, kayit_id=id, tutar=tutar))

    # --- FRAUD -------------------------------------------------------------
    z = zincir_kontrol(d)
    if z:
        b("fraud", "zincir", 3, "İşlem kaydı kurcalanmış", f"{z} numaralı işlem kaydı, kaydedildiği günkü haliyle uyuşmuyor. Veritabanı dosyasına program dışından müdahale edilmiş olabilir.", "Sunucuya kimlerin eriştiğini kontrol edin, son sağlam yedekle karşılaştırın.", ek=str(z))
    G = defaultdict(list)
    for r in A:
        G[(r["cari_id"], kucuk(r["belge_no"]), r["tur"], r["kdv_orani"])].append(r)
    for (ci, no, *_), L in G.items():
        if len(L) > 1:
            b("fraud", "ayni_belge_no", 3, f"Aynı belge numarası {len(L)} kez girilmiş", f"{un(ci)} firmasının {L[0]['belge_no']} numaralı belgesi {', '.join(tl(x['toplam_tl']) for x in L)} tutarlarıyla kayıtlı.", "Belgelerin aslını karşılaştırın.", "alis_faturalari", L[-1]["id"], L[-1]["toplam_tl"])
    G = defaultdict(list)
    for r in A:
        G[(r["cari_id"], r["matrah"])].append(r)
    for L in G.values():
        L.sort(key=lambda r: r["tarih"])
        for x, y in zip(L, L[1:]):
            if gun(x["tarih"], y["tarih"]) <= 30 and kucuk(x["belge_no"]) != kucuk(y["belge_no"]):
                b("fraud", "ayni_tutar", 2, "30 gün içinde aynı firmadan aynı tutarda iki fatura", f"{un(x['cari_id'])}: {x['belge_no']} ({T(x['tarih'])}) ve {y['belge_no']} ({T(y['tarih'])}), her biri {tl(y['toplam_tl'])}.", "İkinci teslimatın gerçekten yapıldığını irsaliyeden doğrulayın.", "alis_faturalari", y["id"], y["toplam_tl"])
    dos = defaultdict(set)
    for s, a in (("alis_faturalari", "dosya"), ("odemeler", "dekont"), ("tahsilatlar", "dekont"), ("cekler", "gorsel"), ("virmanlar", "dekont"), ("diger_hareketler", "belge")):
        for r in d.execute(f"SELECT t.id, b.sha FROM {s} t JOIN belgeler b ON b.id=t.{a} WHERE t.silindi=0 AND t.onay<>'red'"):
            dos[r["sha"]].add((s, r["id"]))
    for sha, L in dos.items():
        # Aynı faturanın mal ve hizmet satırları aynı dosyayı kullanabilir.
        nolar = {(next((x["cari_id"], kucuk(x["belge_no"])) for x in A if x["id"] == i) if s == "alis_faturalari" and any(x["id"] == i for x in A) else (s, i)) for s, i in L}
        if len(nolar) > 1:
            s, i = max(L, key=lambda q: q[1])
            b("fraud", "ayni_dosya", 3, "Aynı belge dosyası birden fazla kayıtta kullanılmış", "Aynı dosya şu kayıtlara eklenmiş: " + ", ".join(f"{M_BASLIK[s_]} {i_}" for s_, i_ in sorted(L)) + ".", "Her kaydın kendi belgesini isteyin.", s, i, ek=sha[:12])
    for r in d.execute("SELECT * FROM belgeler WHERE supheli IS NOT NULL AND uzanti IN ('pdf','jpg','jpeg','png','webp')"):
        b("fraud", "supheli_dosya", 2, "Düzenlenmiş olabilecek belge", f"{r['ad']}: {r['supheli']} (yükleyen: {(ku.get(r['yukleyen']) or {}).get('ad')})", "Belgenin aslını gönderen firmadan ya da bankadan isteyin.", "belgeler", r["id"])
    ib = defaultdict(list)
    for x in c.values():
        if x["iban"] and not x["silindi"]:
            ib[x["iban"]].append(x)
    for i, L in ib.items():
        if len(L) > 1:
            b("fraud", "ortak_iban", 3, "Aynı IBAN birden fazla caride", f"{i}: " + ", ".join(x["unvan"] for x in L), "Bu firmaların gerçekten farklı olup olmadığını kontrol edin.", "cariler", L[-1]["id"], ek=i)
    for r in d.execute("SELECT * FROM islem_kaydi WHERE sayfa='cariler' AND islem='duzelt' AND detay LIKE '%\"iban\"%'"):
        v = json.loads(r["detay"]).get("iban")
        if v and v[0] and gun(r["zaman"], bug) <= 60:
            b("fraud", "iban_degisti", 2, "Cari IBAN'ı değiştirilmiş", f"{un(r['kayit_id'])}: {v[0]} → {v[1]} ({T(r['zaman'][:10])})", "Yeni IBAN'ı firmayı kendi bildiğiniz telefondan arayarak doğrulayın.", "cariler", r["kayit_id"], ek=str(r["id"]))
    es_gun, es_tut = E("esik_yeni_cari_gun"), E("esik_yeni_cari_tutar") * 100
    G = defaultdict(list)
    for r in CO:
        x = c.get(r["cari_id"])
        if x and x["olusturma"] and (ku.get(x["olusturan"]) or {}).get("rol") != "yonetici" and gun(x["olusturma"], r["tarih"]) <= es_gun:
            G[x["id"]].append(r)
    for ci, L in G.items():
        x, t, r = c[ci], sum(r["tutar_tl"] for r in L), L[-1]
        if t >= es_tut:
            eks = [n for n, a in (("vergi numarası", "vergi_no"), ("IBAN", "iban"), ("telefon", "telefon")) if not x[a]]
            b("fraud", "yeni_cari", 2 + bool(eks or t >= 5 * es_tut), "Yeni açılan cariye yüksek ödeme", f"{x['unvan']} {T(x['olusturma'][:10])} tarihinde {(ku.get(x['olusturan']) or {}).get('ad')} tarafından açıldı; ilk {int(es_gun)} günde {len(L)} ödeme / çek ile {tl(t)} çıktı." + (f" Kartta eksik: {', '.join(eks)}." if eks else ""), "Firmanın varlığını vergi levhasından ve adresinden doğrulayın.", r["sayfa"], r["id"], t, ek=f"c{ci}")
    G = defaultdict(list)
    for x in c.values():
        if not x["silindi"]:
            G[sade_unvan(x["unvan"])].append(x)
            if x["acilis_bakiye"] and (ku.get(x["olusturan"]) or {}).get("rol") != "yonetici":
                b("fraud", "devir_bakiye", 3 if x["acilis_bakiye"] < 0 else 2, "Finansın girdiği devir bakiyesi", f"{x['unvan']}: {tl(x['acilis_bakiye'])} ({'biz borçluyuz' if x['acilis_bakiye'] < 0 else 'bize borçlu'}).", "Eski defterle ya da firmayla mutabakat yapın.", "cariler", x["id"], x["acilis_bakiye"])
    for L in G.values():
        if len(L) > 1:
            b("fraud", "benzer_unvan", 3, "Aynı ünvanla birden fazla cari kart", ", ".join(f"{x['kod']} {x['unvan']} (IBAN {x['iban'] or 'yok'})" for x in L), "Hangisinin gerçek firma olduğunu doğrulayıp diğerini sildirin.", "cariler", L[-1]["id"])
    esb = E("esik_bolme_tutar") * 100
    G = defaultdict(list)
    for r in CO:
        G[r["cari_id"]].append(r)
    for ci, L in G.items():
        L.sort(key=lambda r: r["tarih"])
        for i, r in enumerate(L):
            g = [x for x in L[i:] if gun(r["tarih"], x["tarih"]) <= 7 and x["tutar_tl"] < esb]
            if len(g) >= 3 and sum(x["tutar_tl"] for x in g) >= esb:
                b("fraud", "bolunmus", 2, "Ödeme parçalara bölünmüş olabilir", f"{un(ci)} firmasına 7 gün içinde {len(g)} ayrı ödeme, toplam {tl(sum(x['tutar_tl'] for x in g))}. Hiçbiri tek başına {tl(int(esb))} sınırını geçmiyor.", "Neden tek seferde ödenmediğini sorun.", g[-1]["sayfa"], g[-1]["id"], sum(x["tutar_tl"] for x in g))
                break
    ns = E("esik_nakit_sinir") * 100
    G = defaultdict(int)
    sn = {}
    for r in O:
        if r["yontem"] == "Nakit":
            G[(r["cari_id"], r["fatura_id"] or f"g{r['tarih']}")] += r["tutar_tl"]
            sn[(r["cari_id"], r["fatura_id"] or f"g{r['tarih']}")] = r["id"]
    for k, t in G.items():
        if t > ns:
            b("finans", "nakit_sinir", 3, "Nakit ödeme yasal sınırı aşıyor olabilir", f"{un(k[0])} firmasına aynı iş için toplam {tl(t)} nakit ödenmiş. Tanımlı sınır {tl(int(ns))}.", "Sınırı aşan ödemelerin banka üzerinden yapılması gerekir; mali müşavirinize danışın.", "odemeler", sn[k], t, ek=str(k[1]))
    FA = {r["id"]: r for r in A}
    for fid, t in K["alis"].items():
        f = FA.get(fid)
        if f and t > f["toplam_tl"]:
            b("fraud", "fazla_odeme", 3, "Faturadan fazla ödeme", f"{un(f['cari_id'])} {f['belge_no']}: fatura {tl(f['toplam_tl'])}, ödenen {tl(t)}.", "Fazla ödemenin gerekçesini ya da iadesini isteyin.", "alis_faturalari", fid, t - f["toplam_tl"])
    for sid, x in S.items():
        s = SP.get(sid)
        if s:
            t = M._tl(s, s["tutar"])
            if x["faturalanan"] > t * 1.02:
                b("fraud", "siparis_asimi", 3, "Faturalar sipariş tutarını aşıyor", f"{s['kod']} {un(s['cari_id'])}: sipariş {tl(t)}, gelen fatura {tl(x['faturalanan'])} (KDV hariç).", "Aşan kısım için ek sipariş ya da sözleşme isteyin.", "siparisler", sid, x["faturalanan"] - t)
    gb = E("esik_geriye_donuk_gun")
    for sayfa, L in (("alis_faturalari", A), ("odemeler", O), ("tahsilatlar", M.satirlar(d, "tahsilatlar")), ("diger_hareketler", M.satirlar(d, "diger_hareketler"))):
        for r in L:
            if r["olusturma"] and (ku.get(r["olusturan"]) or {}).get("rol") != "yonetici" and gun(r["tarih"], r["olusturma"]) > gb:
                b("fraud", "geriye_donuk", 1 if sayfa == "alis_faturalari" else 2, "Geriye dönük kayıt", f"{M_BASLIK[sayfa]} {r['id']}: belge tarihi {T(r['tarih'])}, sisteme giriş {T(r['olusturma'][:10])}, tutar {tl(r.get('toplam_tl') or r.get('tutar_tl') or 0)}.", "Neden zamanında girilmediğini sorun.", sayfa, r["id"], r.get("toplam_tl") or r.get("tutar_tl"))
    yt = E("esik_yuvarlak_tutar") * 100
    TS = {r["id"]: r for r in M.satirlar(d, "taksitler")}
    # Dayanağı olmayan taksit planına bağlamak ödemeyi belgeli yapmaz.
    dayanak = lambda r: r["fatura_id"] or r["siparis_id"] or (r["taksit_id"] in TS and (TS[r["taksit_id"]]["alis_fatura_id"] or TS[r["taksit_id"]]["sozlesme"]))
    for r in CO:
        if r["tutar_tl"] >= yt and not dayanak(r):
            yuv = r["tutar_tl"] % 1000000 == 0
            b("fraud", "yuvarlak", 3, "Faturasız ve siparişsiz " + ("yuvarlak tutarlı " if yuv else "yüksek ") + ("ödeme" if r["sayfa"] == "odemeler" else "çek / ciro"), f"{r['ne']}: {un(r['cari_id'])} firmasına {T(r['tarih'])} tarihinde {tl(r['tutar_tl'])}.", "Ödemenin hangi iş için yapıldığını belgeleyin.", r["sayfa"], r["id"], r["tutar_tl"])
    for r in TS.values():
        if r["yon"] == "Borcumuz" and not r["alis_fatura_id"] and not r["sozlesme"]:
            b("fraud", "dayanaksiz_taksit", 2, "Belgesiz borç taksiti", f"{un(r['cari_id'])}, {T(r['vade'])}, {tl(r['tutar'])}: fatura ya da ödeme planı belgesi bağlı değil.", "Borcun neye ait olduğunu belgeletin.", "taksitler", r["id"], r["tutar"])
    for r in CK:
        if r["sayfa"] == "diger_hareketler" and r["rol"] != "yonetici" and r["tutar_tl"] >= yt:
            b("fraud", "yuksek_gider", 2, "Cariye bağlı olmayan yüksek gider", f"{r['ne']}: {tl(r['tutar_tl'])}, {r['kime']} ({T(r['tarih'])}, giren {r['giren']}).", "Tahakkuk fişini ya da bordroyu kendiniz görün.", "diger_hareketler", r["id"], r["tutar_tl"])
    # Kur: aynı dövizin en yakın tarihli diğer kaydıyla karşılaştırılır.
    KR = [(s, r["id"], r["para_birimi"], r["tarih"], r["kur"], r["olusturan"]) for s in ("alis_faturalari", "satis_faturalari", "odemeler", "tahsilatlar", "diger_hareketler") for r in M.satirlar(d, s) if (r["para_birimi"] or "TL") != "TL" and r["kur"]]
    KR += [("hesaplar", h["id"], h["para_birimi"], h["acilis_tarihi"] or h["olusturma"][:10], h["acilis_kuru"], None) for h in H.values() if h["acilis_kuru"]]
    for r in M.satirlar(d, "virmanlar"):
        x, y = H[r["kaynak_id"]], H[r["hedef_id"]]
        if x["para_birimi"] != y["para_birimi"] and "TL" in (x["para_birimi"], y["para_birimi"]) and r["hedef_tutar"]:
            KR.append(("virmanlar", r["id"], y["para_birimi"] if x["para_birimi"] == "TL" else x["para_birimi"], r["tarih"], r["tutar"] / r["hedef_tutar"] if x["para_birimi"] == "TL" else r["hedef_tutar"] / r["tutar"], r["olusturan"]))
    for s, i, pb, t, kr, ol in KR:
        if (ku.get(ol) or {}).get("rol") in (None, "yonetici"):
            continue
        D = sorted((abs(gun(t, q[3])), q[4]) for q in KR if q[2] == pb and (q[0], q[1]) != (s, i))
        if not D:
            b("finans", "kur_tek", 2, "Kuru doğrulanamayan döviz kaydı", f"{M_BASLIK[s]} {i}: {pb} kuru {kr:,.4f}. Karşılaştırılacak başka kayıt yok.", "O günün TCMB kuruyla karşılaştırın.", s, i)
        elif abs(kr / D[0][1] - 1) > 0.05 + 0.002 * min(D[0][0], 180):
            b("fraud", "kur_sapma", 3, "Kur olağan dışı", f"{M_BASLIK[s]} {i}: {pb} kuru {kr:,.4f}, en yakın tarihli kayıtta {D[0][1]:,.4f}.", "O günün TCMB kuruyla karşılaştırın.", s, i)
    for ci in {r["cari_id"] for r in A}:
        L = sorted((r for r in A if r["cari_id"] == ci), key=lambda r: r["tarih"])
        n = [int("".join(filter(str.isdigit, r["belge_no"]))[-9:] or -1) for r in L]
        art = [(i, L[i + 1]) for i in range(len(n) - 1) if n[i] > 0 and n[i + 1] - n[i] == 1 and gun(L[i]["tarih"], L[i + 1]["tarih"]) >= 7]
        if len(art) >= 2:
            b("fraud", "ardisik_no", 2, "Fatura numaraları peş peşe", f"{un(ci)} firması haftalar boyunca yalnızca bize fatura kesmiş görünüyor (numaralar hiç atlamıyor).", "Paravan firma ihtimaline karşı başka müşterisi olup olmadığını araştırın.", "cariler", ci)
    for r in d.execute("SELECT h.*,c.tutar,c.seri_no,c.cari_id AS kim FROM cek_hareketleri h JOIN cekler c ON c.id=h.cek_id WHERE h.silindi=0 AND c.silindi=0 AND h.islem IN ('İade et','Karşılıksız')"):
        b("fraud", "cek_iade", 2, "Müşteri çeki " + ("iade edilmiş" if r["islem"] == "İade et" else "karşılıksız yazılmış"), f"{un(r['kim'])}, {r['seri_no']}, {tl(r['tutar'])} ({T(r['tarih'])}, işleyen {(ku.get(r['olusturan']) or {}).get('ad')}).", "Çekin gerçekten geri verildiğini müşteriyi arayarak doğrulayın; tahsil edilmiş olabilir.", "cekler", r["cek_id"], r["tutar"], ek=str(r["id"]))
    for r in M.satirlar(d, "cekler", "AND yon LIKE 'Alınan%'"):
        v = (TS.get(r["taksit_id"]) or {}).get("vade")
        if (v and gun(v, r["vade"]) > 60) or gun(r["keside_tarihi"], r["vade"]) > 365:
            b("fraud", "uzak_vade", 3, f"Alacak uzak vadeli bir {r['tur'].lower()} ile kapatılmış", f"{un(r['cari_id'])}, {r['seri_no']}: {tl(r['tutar'])}, vade {T(r['vade'])}" + (f", bağlandığı taksidin vadesi {T(v)}" if v else "") + ".", "Müşteriyi arayıp parayı nakit ödeyip ödemediğini sorun.", "cekler", r["id"], r["tutar"])
    for r in d.execute("SELECT i.*,t.tarih,t.tutar_tl,t.cari_id FROM islem_kaydi i JOIN tahsilatlar t ON t.id=i.kayit_id WHERE i.sayfa='tahsilatlar' AND i.islem='tamamla' AND t.silindi=0"):
        if gun(r["tarih"], r["zaman"]) > 7 and (ku.get(r["kullanici_id"]) or {}).get("rol") != "yonetici":
            b("fraud", "gec_baglama", 2, "Eski tahsilat sonradan bir borca bağlanmış", f"{un(r['cari_id'])}: {T(r['tarih'])} tarihli {tl(r['tutar_tl'])} tahsilat, {T(r['zaman'][:10])} günü bir fatura ya da taksite bağlandı.", "Yeni ödemenin cebe atılıp eskisiyle kapatılmadığını müşteriden doğrulayın.", "tahsilatlar", r["kayit_id"], r["tutar_tl"], ek=str(r["id"]))
    # ekstre karşılaştırmaları
    EK = [dict(r) for r in d.execute("SELECT * FROM ekstreler WHERE silindi=0 AND durum NOT IN ('Hata','Okunuyor') ORDER BY hesap_id,baslangic,bitis")]
    aralik = defaultdict(list)
    for e in EK:
        aralik[e["hesap_id"]].append((e["baslangic"], e["bitis"]))
        for i, u in enumerate(json.loads(e["uyarilar"])):
            if "TUTARSIZ" in u or "ŞÜPHE" in u:
                b("fraud", "ekstre_supheli", 1 if "elle değiştirilebilir" in u else 3, "Ekstrede tutarsızlık", f"{H.get(e['hesap_id'], {}).get('ad')} ({T(e['baslangic'])} - {T(e['bitis'])}): {u}", "Ekstreyi bankanın internet şubesinden kendiniz indirip karşılaştırın.", "ekstreler", e["id"], ek=str(i))
    for r in d.execute("SELECT s.*, h.ad AS hesap FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id JOIN hesaplar h ON h.id=s.hesap_id WHERE e.silindi=0 AND s.mukerrer=0 AND s.eslesen IS NULL"):
        cik = r["tutar"] < 0
        # Havale açıklamasını gönderen yazar: kelime tek başına masraf sayılmaz.
        mas = abs(r["tutar"]) <= 100000 and not r["karsi_ad"] and not r["karsi_iban"] and any(w in kucuk(r["aciklama"]) for w in ("komisyon", "bsmv", "masraf", "ücret", "faiz", "kkdf"))
        b("finans" if mas else "fraud", "ekstre_kayitsiz", 1 if mas else 3 if cik else 2, "Bankadan çıkan para sistemde yok" if cik else "Bankaya gelen para sistemde yok", f"{r['hesap']}, {T(r['tarih'])}: {tl(r['tutar'])}. Açıklama: {r['aciklama']}", "Banka masrafı ise 'Diğer Gelir / Gider' sayfasına girilmeli." if mas else "Bu hareketin ne olduğunu sorun ve belgesini isteyin.", "ekstreler", r["ekstre_id"], r["tutar"], ek=str(r["id"]))
    es = {r["eslesen"]: dict(r) for r in d.execute("SELECT s.* FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id WHERE e.silindi=0 AND s.mukerrer=0 AND s.eslesen IS NOT NULL")}
    from .ekstre import _benzer
    OI = {r["id"]: r for r in O}
    for hid, L in M.hesap_hareketleri(d).items():
        if H.get(hid, {}).get("tur") == "Kasa":
            continue
        for t, tutar, a, ci in L:
            s, i = a.split(":")[:2]
            sayfa, i = ("cekler", d.execute("SELECT cek_id FROM cek_hareketleri WHERE id=?", (i,)).fetchone()[0]) if s == "cek_hareketleri" else (s, int(i))
            if a not in es:
                pay = timedelta(days=3)
                g = date.fromisoformat(t)
                if any(x and y and x <= (g - pay).isoformat() and (g + pay).isoformat() <= y for x, y in aralik[hid]) or any(x and y and x <= t <= y and gun(t, y) >= 0 and gun(y, bug) > 3 and gun(t, y) > 3 for x, y in aralik[hid]):
                    b("fraud", "bankada_yok", 3, "Sistemde var, ekstrede yok", f"{H.get(hid, {}).get('ad')}, {T(t)}: {tl(tutar)} {un(ci) if ci else ''}. Bu dönemin ekstresinde karşılığı bulunamadı.", "Dekontun gerçekliğini bankadan doğrulayın.", sayfa, i, tutar, ek=a)
            elif tutar < 0:
                x = es[a]
                ib_ = ("".join((x["karsi_iban"] or "").split()).upper() or next(iter(re.findall(r"TR\d{24}", "".join(x["aciklama"].split()).upper())), ""))
                if re.search(r"\batm\b|nakit çek|para çek", kucuk(x["aciklama"])) and s != "virmanlar":
                    b("fraud", "atm_odeme", 3, "Nakit çekim, ödeme gibi kaydedilmiş", f"Bankada '{x['aciklama']}' ({tl(tutar)}, {T(t)}), sistemde {M_BASLIK[sayfa]} {i}.", "Nakit çekilen para önce kasaya aktarılmalı, elden ödeme onayınıza gelmeli.", sayfa, i, tutar)
                if s == "diger_hareketler" and (x["karsi_ad"] or ib_):
                    b("fraud", "gider_alici", 2, "Gider olarak yazılan paranın alıcısı var", f"{M_BASLIK[sayfa]} {i}: {tl(tutar)}, bankadaki alıcı {x['karsi_ad'] or ib_}.", "Alıcının kurum mu kişi mi olduğuna bakın.", sayfa, i, tutar)
                elif s in ("odemeler", "cek_hareketleri") and ci in c:
                    if ib_ and c[ci]["iban"] and ib_ != c[ci]["iban"]:
                        b("fraud", "alici_iban", 3, "Para, carinin IBAN'ından farklı bir hesaba gitmiş", f"{un(ci)} adına kayıtlı {tl(tutar)} ödeme {ib_} ({x['karsi_ad'] or 'ad yok'}) hesabına gönderilmiş. Kayıtlı IBAN: {c[ci]['iban']}", "Alıcı hesabın kime ait olduğunu bankadan öğrenin.", sayfa, i, tutar)
                    elif s == "odemeler" and not (ib_ and ib_ == c[ci]["iban"]) and _benzer(x, un(ci)) < 0.6:
                        if x["karsi_ad"]:
                            b("fraud", "alici_ad", 3, "Ekstredeki alıcı adı cari ile uyuşmuyor", f"Sistemde {un(ci)} yazıyor, bankada alıcı {x['karsi_ad']} ({tl(tutar)}, {T(t)}).", "Ödemenin neden başka birine yapıldığını sorun.", "odemeler", i, tutar)
                        else:
                            b("fraud", "alici_belirsiz", 2, "Ödemenin alıcısı ekstreden doğrulanamadı", f"Sistemde {un(ci)} yazıyor, banka açıklaması: '{x['aciklama']}' ({tl(tutar)}, {T(t)}).", "Dekonttaki alıcı adına bakın.", "odemeler", i, tutar)
    # Aynı hareketi gösteren iki ekstre aynı alıcıyı da göstermeli.
    for r in d.execute("SELECT s.* FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id WHERE e.silindi=0 AND s.mukerrer=1").fetchall():
        L = d.execute("SELECT s.* FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id WHERE e.silindi=0 AND s.mukerrer=0 AND s.hesap_id=? AND s.tarih=? AND s.tutar=?", (r["hesap_id"], r["tarih"], r["tutar"])).fetchall()
        ayni = lambda x: not (x["karsi_iban"] and r["karsi_iban"] and "".join(x["karsi_iban"].split()) != "".join(r["karsi_iban"].split())) and not (x["karsi_ad"] and r["karsi_ad"] and _benzer(dict(aciklama="", karsi_ad=x["karsi_ad"]), r["karsi_ad"]) < 0.6)
        if L and not any(ayni(x) for x in L):
            b("fraud", "ekstre_alici", 3, "İki ekstre aynı hareket için farklı alıcı gösteriyor", f"{T(r['tarih'])} {tl(r['tutar'])}: birinde {L[0]['karsi_ad'] or L[0]['karsi_iban']}, diğerinde {r['karsi_ad'] or r['karsi_iban']}.", "Ekstrelerden biri değiştirilmiş; bankadan kendiniz indirin.", "ekstreler", r["ekstre_id"], r["tutar"], ek=str(r["id"]))
    KH = M.hesap_hareketleri(d)
    for hid, h in H.items():
        if h["tur"] == "Kasa":
            continue
        L = [e for e in EK if e["hesap_id"] == hid]
        bak = lambda t: (h["acilis_bakiye"] or 0) + sum(x[1] for x in KH[hid] if x[0] < t)
        if h["tur"] == "Banka":
            e = next((e for e in L if e["acilis"] is not None and e["baslangic"]), None)
            if e and e["acilis"] != bak(e["baslangic"]):
                b("fraud", "ekstre_acilis", 3, "Ekstrenin açılışı sistemdeki bakiyeyi tutmuyor", f"{h['ad']} {T(e['baslangic'])}: ekstrede {tl(e['acilis'])}, sistemde {tl(bak(e['baslangic']))}.", "Arada girilmemiş hareket var ya da ekstre değiştirilmiş; bankadan kendiniz indirin.", "ekstreler", e["id"], e["acilis"] - bak(e["baslangic"]))
            if (t := bak("9999")) < 0:
                b("fraud", "banka_eksi", 2, "Banka hesabı sistemde eksi görünüyor", f"{h['ad']}: {tl(t)}.", "Kredili hesap değilse girilmemiş tahsilat ya da gerçek olmayan ödeme vardır.", "hesaplar", hid, t)
        for donem in ("Haftalık", "Aylık"):
            D = [e for e in L if e["donem"] == donem]
            for x, y in zip(D, D[1:]):
                if x["kapanis"] is not None and y["acilis"] is not None and x["bitis"] and y["baslangic"] and 0 <= gun(x["bitis"], y["baslangic"]) <= 1 and x["kapanis"] != y["acilis"]:
                    b("fraud", "ekstre_zincir", 3, "Ekstreler birbirini tutmuyor", f"{h['ad']}: {T(x['bitis'])} kapanışı {tl(x['kapanis'])}, sonraki ekstrenin açılışı {tl(y['acilis'])}.", "Ekstreleri bankadan kendiniz indirin.", "ekstreler", y["id"], y["acilis"] - x["kapanis"])
                elif x["bitis"] and y["baslangic"] and gun(x["bitis"], y["baslangic"]) > 1:
                    b("fraud", "ekstre_bosluk", 2, "Ekstre dönemleri arasında boşluk", f"{h['ad']} ({donem.lower()}): {T(x['bitis'])} ile {T(y['baslangic'])} arası yüklenmemiş.", "Eksik dönemin ekstresini isteyin.", "ekstreler", y["id"])
        # aynı dönemi kapsayan iki ekstre aynı hareketleri göstermeli
        for i, x in enumerate(L):
            for y in L[i + 1:]:
                if not all((x["baslangic"], x["bitis"], y["baslangic"], y["bitis"])):
                    continue
                bas, bit = max(x["baslangic"], y["baslangic"]), min(x["bitis"], y["bitis"])
                if bas < bit:
                    q = [Counter((r[0], r[1]) for r in d.execute("SELECT tarih,tutar FROM ekstre_satirlari WHERE ekstre_id=? AND tarih BETWEEN ? AND ?", (e["id"], bas, bit))) for e in (x, y)]
                    f = list(((q[0] - q[1]) + (q[1] - q[0])).elements())
                    if f:
                        b("fraud", "ekstre_celiski", 3, "Haftalık ve aylık ekstre çelişiyor", f"{h['ad']} {T(bas)} - {T(bit)}: bir ekstrede olup diğerinde olmayan {len(f)} hareket var. İlki {T(f[0][0])} {tl(f[0][1])}.", "Ekstrelerden biri değiştirilmiş olabilir; bankadan kendiniz indirin.", "ekstreler", y["id"], f[0][1], ek=str(x["id"]))
        son = max((e["bitis"] for e in L if e["bitis"]), default=None)
        ref = son or (h["acilis_tarihi"] or h["olusturma"][:10])
        if gun(ref, bug) > E("esik_ekstre_gun"):
            b("fraud", "ekstre_gecikti", 2, "Ekstre yüklenmesi gecikti", f"{h['ad']} için " + (f"son ekstre {T(son)} tarihli." if son else "hiç ekstre yüklenmemiş."), "Haftalık ekstrenin yüklenmesini isteyin.", "hesaplar", hid)
    for hid, h in H.items():
        if h["tur"] != "Kasa":
            continue
        for r in d.execute("SELECT * FROM kasa_sayimlari WHERE hesap_id=? AND silindi=0 ORDER BY tarih DESC,id DESC LIMIT 8", (hid,)).fetchall():
            sis = (h["acilis_bakiye"] or 0) + sum(x[1] for x in KH[hid] if x[0] <= r["tarih"])
            if sis != r["sayilan"]:
                b("fraud", "kasa_farki", 3, "Kasa sayımı sistemi tutmuyor", f"{h['ad']} {T(r['tarih'])}: sistemde {tl(sis)}, sayılan {tl(r['sayilan'])}, fark {tl(r['sayilan'] - sis)}.", "Kasayı kendiniz ya da başka biriyle yeniden sayın.", "kasa_sayimlari", r["id"], r["sayilan"] - sis)
        son = d.execute("SELECT MAX(tarih) FROM kasa_sayimlari WHERE hesap_id=? AND silindi=0", (hid,)).fetchone()[0]
        if KH[hid] and gun(son or h["olusturma"], bug) > E("esik_ekstre_gun"):
            b("fraud", "sayim_gecikti", 2, "Kasa sayımı gecikti", f"{h['ad']} için " + (f"son sayım {T(son)}." if son else "hiç sayım yapılmamış."), "Haftalık sayım tutanağı isteyin.", "hesaplar", hid)
        t, bak = None, h["acilis_bakiye"] or 0
        for x in sorted(KH[hid], key=lambda q: (q[0], -q[1])):
            bak += x[1]
            if bak < 0:
                b("fraud", "kasa_eksi", 3, "Kasa eksiye düşmüş", f"{h['ad']} {T(x[0])} tarihinde {tl(bak)} görünüyor. Fiziki kasa eksi olamaz; girilmemiş tahsilat ya da gerçek olmayan ödeme olabilir.", "O güne kadarki kasa hareketlerini belgeleriyle kontrol edin.", "hesaplar", hid, bak)
                break
    tal = Counter(r["isteyen"] for r in d.execute("SELECT * FROM talepler WHERE tur IN ('duzeltme','silme')") if gun(r["zaman"], bug) <= 30)
    for u, n in tal.items():
        if n >= 10:
            b("fraud", "cok_talep", 2, "Çok sayıda düzeltme / silme talebi", f"{(ku.get(u) or {}).get('ad')} son 30 günde {n} talep açtı.", "Taleplerin ortak noktasına bakın (aynı cari, aynı hesap).", "talepler", u, ek=bug[:7])
    for r in d.execute("SELECT * FROM talepler WHERE durum='reddedildi' AND tur='onay'"):
        b("fraud", "red_nakit", 2, "Reddedilen nakit kaydı", f"{M_BASLIK.get(r['sayfa'])} {r['kayit_id']} reddedildi. Para kasadan çıktıysa kasada eksik görünecektir.", "Kasadaki paranın yerinde olduğunu sayımla doğrulayın.", r["sayfa"], r["kayit_id"])
    for r in d.execute("SELECT * FROM islem_kaydi WHERE islem='ekle' AND sayfa IN ('odemeler','virmanlar','diger_hareketler')"):
        sa = int(r["zaman"][11:13])
        if (ku.get(r["kullanici_id"]) or {}).get("rol") != "yonetici" and (sa < 6 or sa >= 22) and gun(r["zaman"], bug) <= 30:
            b("fraud", "mesai_disi", 1, "Mesai dışı para çıkışı kaydı", f"{M_BASLIK[r['sayfa']]} {r['kayit_id']} saat {r['zaman'][11:16]}'de girilmiş.", "Alışılmış bir durum değilse sorun.", r["sayfa"], r["kayit_id"])

    # --- FİNANS DENETÇİSİ ---------------------------------------------------
    bg = E("esik_belge_gun")
    for s in SP.values():
        x = S.get(s["id"], {})
        f = x.get("odenen", 0) - x.get("fatura_toplam", 0)
        if f > 0:
            ot = min((r["tarih"] for r in O if r["siparis_id"] == s["id"]), default=s["tarih"])
            if gun(ot, bug) > bg:
                b("finans", "fatura_gelmedi", 2, "Ödemesi yapılan işin faturası gelmedi", f"{s['kod']} {un(s['cari_id'])}: {tl(f)} ödendi, belgesi yok. İlk ödeme {T(ot)}.", "Tedarikçiden fatura ya da fiş isteyin.", "siparisler", s["id"], f)
        if s["durum"] == "Açık" and not s["sozlesme"] and not (SP.get(s["ana_siparis_id"]) or {}).get("sozlesme") and gun(s["tarih"], bug) > bg:
            b("finans", "sozlesme_yok", 2, "Sözleşmesi yüklenmemiş sipariş", f"{s['kod']} {un(s['cari_id'])}, {tl(M._tl(s, s['tutar']))}.", "İmzalı sözleşmeyi yükletin.", "siparisler", s["id"], s["tutar"])
    for r in CO:
        if r["tutar_tl"] < yt and not dayanak(r) and gun(r["tarih"], bug) > bg:
            b("finans", "bagsiz_odeme", 2, "Neye ait olduğu belli olmayan ödeme", f"{r['ne']}: {un(r['cari_id'])} {T(r['tarih'])} {tl(r['tutar_tl'])}. Fatura, sipariş ya da belgeli taksit seçilmemiş.", "İlgili faturaya bağlatın.", r["sayfa"], r["id"], r["tutar_tl"])
    for v in M.vadeler(d):
        g = gun(v["vade"], bug)
        if g > 0 and v["tur"] in ("Çek", "Senet"):
            b("finans", "cek_vadesi_gecti", 3, f"Vadesi geçen {v['tur'].lower()} kapatılmamış", f"{v['cari']}: {v['aciklama']}, vade {T(v['vade'])}, {tl(v['kalan'])}.", "Ödendi / tahsil edildi / karşılıksız işlemini girdirin.", "cekler", v["id"], v["kalan"])
        elif g > 30 and v["yon"] > 0:
            b("finans", "alacak_gecikti", 2, "30 günden fazla geciken alacak", f"{v['cari']}: {v['aciklama']}, vade {T(v['vade'])}, {tl(v['kalan'])}.", "Müşteriyle görüşün.", v["sayfa"], v["id"], v["kalan"])
    for r in A:
        if r["proje_id"] and r["tur"] == "Mal" and not r["irsaliye"] and not r["teslim_alan"] and r["toplam_tl"] >= es_tut and gun(r["tarih"], bug) > bg:
            b("insaat", "teslim_kaniti", 2, "Malın şantiyeye geldiği belgelenmemiş", f"{un(r['cari_id'])} {r['belge_no']}: {tl(r['toplam_tl'])}. İrsaliye ve teslim alan yazılmamış.", "Şantiyeden teslim teyidi alın.", "alis_faturalari", r["id"], r["toplam_tl"])

    # --- İNŞAAT / SATIN ALMA UZMANI ------------------------------------------
    sap = E("esik_fiyat_sapma")
    TK = M.satirlar(d, "teklifler")
    G = defaultdict(list)
    for t in TK:
        G[(t["proje_id"], t["kalem_id"], t["tur"], t["birim"])].append(t)
    for s in SP.values():
        fiy = s["birim_fiyat"] * (s["kur"] or 1)
        L = [t for t in G.get((s["proje_id"], s["kalem_id"], s["tur"], s["birim"]), []) if s["kalem_id"]]
        if L:
            en = min(L, key=lambda t: t["birim_fiyat"] * (t["kur"] or 1))
            ef = en["birim_fiyat"] * (en["kur"] or 1)
            sec = next((t for t in L if t["id"] == s["teklif_id"]), None)
            if fiy > ef * 1.001 and not (sec and sec["secim_nedeni"]):
                b("insaat", "ucuz_teklif", 3 if fiy > ef * (1 + sap / 100) else 2, "En ucuz teklif seçilmemiş", f"{s['kod']} {s['aciklama']}: {un(s['cari_id'])} {fiy:,.2f} TL/{s['birim']}, en ucuz teklif {un(en['cari_id'])} {ef:,.2f} TL. Gerekçe yazılmamış.", "Seçim nedenini sorun.", "siparisler", s["id"], round((fiy - ef) * s["miktar"] * 100))
        if len({t["cari_id"] for t in L}) < 2 and M._tl(s, s["tutar"]) >= es_tut and not s["ana_siparis_id"]:
            b("insaat", "tek_teklif", 2, "Yeterli teklif alınmamış", f"{s['kod']} {un(s['cari_id'])}, {tl(M._tl(s, s['tutar']))}: bu iş kalemi için {len(L)} teklif kayıtlı.", "En az iki farklı firmadan teklif isteyin.", "siparisler", s["id"], s["tutar"])
        diger = [x["birim_fiyat"] * (x["kur"] or 1) for x in SP.values() if x["id"] != s["id"] and kucuk(x["aciklama"]) == kucuk(s["aciklama"]) and x["birim"] == s["birim"] and x["tur"] == s["tur"] and abs(gun(x["tarih"], s["tarih"])) <= 120]
        if diger and fiy > (o := sum(diger) / len(diger)) * (1 + sap / 100):
            b("insaat", "fiyat_sapma", 2, "Birim fiyat diğer alımlardan yüksek", f"{s['kod']} {s['aciklama']}: {fiy:,.2f} TL/{s['birim']}, diğer alımların ortalaması {o:,.2f} TL (%{100 * (fiy / o - 1):.0f} fazla).", "Fiyat farkının nedenini sorun.", "siparisler", s["id"], round((fiy - o) * s["miktar"] * 100))
        if s["durum"] == "Açık" and s["termin"] and s["termin"] < bug and S.get(s["id"], {}).get("faturalanan", 0) < M._tl(s, s["tutar"]):
            b("insaat", "termin", 1, "Teslim tarihi geçen sipariş", f"{s['kod']} {un(s['cari_id'])} {s['aciklama']}: teslim {T(s['termin'])}.", "Tedarikçiyi arayın.", "siparisler", s["id"])

    # --- GENEL MÜDÜR ----------------------------------------------------------
    satS, satA = defaultdict(int), set()
    for r in M.satirlar(d, "satis_faturalari", "AND durum='Kesildi'"):
        satA.add(r["alis_fatura_id"])
        satS[r["siparis_id"]] += M._tl(r, r["matrah"])
    yg = E("esik_yansitma_gun")
    for r in A:
        p = PR.get(r["proje_id"])
        if p and r["matrah"] > 0 and p["sinif"].startswith("3.") and r["yansit"] != "Hayır" and r["id"] not in satA and not (r["siparis_id"] and satS.get(r["siparis_id"])) and gun(r["tarih"], bug) > yg:
            b("mudur", "yansitilmadi", 3, "Müşteriye faturalanmamış alış", f"{p['ad']}: {un(r['cari_id'])} {r['belge_no']} ({tl(M._tl(r, r['matrah']))}) {gun(r['tarih'], bug)} gündür müşteriye kesilmedi.", "Satış faturasını kestirin.", "alis_faturalari", r["id"], M._tl(r, r["matrah"]))
    for sid, x in S.items():
        s = SP.get(sid)
        if s and x["satis"] and x["faturalanan"] and (PR.get(s["proje_id"]) or {}).get("sinif", "").startswith("3.") and x["satis"] < x["faturalanan"]:
            b("mudur", "zararina", 3, "Zararına satış", f"{s['kod']} {s['aciklama']}: alış {tl(x['faturalanan'])}, satış {tl(x['satis'])}.", "Eksik satış faturası mı var, kontrol edin.", "siparisler", sid, x["satis"] - x["faturalanan"])
    al = defaultdict(int)
    for r in A:
        al[r["proje_id"]] += M._tl(r, r["matrah"])
    for p in PR.values():
        if p["butce"] and al[p["id"]] > p["butce"] * 0.9:
            b("mudur", "butce", 3 if al[p["id"]] > p["butce"] else 2, "Proje bütçesi " + ("aşıldı" if al[p["id"]] > p["butce"] else "dolmak üzere"), f"{p['ad']}: bütçe {tl(p['butce'])}, alış {tl(al[p['id']])} (%{100 * al[p['id']] / p['butce']:.0f}).", "Kalan işlerin maliyetini gözden geçirin.", "projeler", p["id"], al[p["id"]] - p["butce"])
    for h in M.nakit_akis(d)["satirlar"]:
        if h[5] < 0:
            b("mudur", "nakit_acigi", 3, "Yaklaşan nakit açığı", f"{T(h[0])} haftasında para {tl(h[5])} seviyesine düşüyor (beklenen giriş {tl(h[3])}, çıkış {tl(h[4])}).", "Tahsilatları öne çekin ya da ödemeleri yeniden planlayın.", None, None, h[5])
            break
    Y = M.cari_bakiyeleri(M.yevmiye(d, bug))
    for ci, t in Y.items():
        if (r := c.get(ci)) and r["risk_limiti"] and t > r["risk_limiti"]:
            b("mudur", "risk_limiti", 2, "Müşteri risk limitini aştı", f"{r['unvan']}: bakiye {tl(t)}, limit {tl(r['risk_limiti'])}.", "Yeni iş almadan önce tahsilat yapın.", "cariler", ci, t - r["risk_limiti"])
    return B


from .sema import SAYFALAR  # noqa: E402
M_BASLIK = {k: v["baslik"] for k, v in SAYFALAR.items()}


def calistir(d):
    """Kuralları işletir; yeni bulguyu açar, düzelen bulguyu kendiliğinden kapatır. Yöneticinin kapattığı, ancak tutarı büyürse geri açılır."""
    from .ekstre import eslestir
    eslestir(d)
    B = tara(d)
    with yaz(d):
        var = {r["anahtar"]: r["durum"] for r in d.execute("SELECT anahtar,durum FROM bulgular WHERE kaynak='kural'")}
        yeni = set()
        for x in B:
            yeni.add(x["anahtar"])
            if x["anahtar"] in var:
                d.execute("UPDATE bulgular SET onem=?,baslik=?,aciklama=?,oneri=?,tutar=?,son=?,goruldu=CASE WHEN durum='kapali' AND ABS(COALESCE(?,0))>ABS(COALESCE(kapali_tutar,0))*1.01+100 THEN 0 ELSE goruldu END,durum=CASE WHEN durum='duzeldi' OR (durum='kapali' AND ABS(COALESCE(?,0))>ABS(COALESCE(kapali_tutar,0))*1.01+100) THEN 'acik' ELSE durum END WHERE anahtar=?",
                          (x["onem"], x["baslik"], x["aciklama"], x["oneri"], x["tutar"], damga(), x["tutar"], x["tutar"], x["anahtar"]))
            else:
                d.execute("INSERT INTO bulgular(anahtar,ajan,kural,onem,baslik,aciklama,oneri,sayfa,kayit_id,tutar,ilk,son) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          (x["anahtar"], x["ajan"], x["kural"], x["onem"], x["baslik"], x["aciklama"], x["oneri"], x["sayfa"], x["kayit_id"], x["tutar"], damga(), damga()))
        for a, du in var.items():
            if a not in yeni and du == "acik":
                d.execute("UPDATE bulgular SET durum='duzeldi', son=? WHERE anahtar=?", (damga(), a))
    return len(B)

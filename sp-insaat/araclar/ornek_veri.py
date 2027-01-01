#!/usr/bin/env python3
"""BOŞ bir deneme sunucusuna uydurma veri doldurur. Gerçek sunucuda kullanmayın.

  SP_VERI=./deneme SP_PORT=8601 python baslat.py
  python araclar/ornek_veri.py http://127.0.0.1:8601 ./deneme

Kişi, firma ve tutarların tamamı uydurmadır. İçine ajanların bulması gereken birkaç hile de konmuştur.
"""
import io, json, sys, time, urllib.error, urllib.request, uuid
from datetime import date, timedelta
from http.cookiejar import CookieJar
from pathlib import Path

SIFRE = "Deneme-12345"


class ApiHata(Exception):
    def __init__(self, kod, g):
        super().__init__(f"{kod}: {g}")
        self.kod, self.g = kod, g


class Istemci:
    def __init__(self, adres):
        self.adres = adres.rstrip("/")
        self.ac = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(CookieJar()))

    def istek(self, yontem, yol, govde=None, form=None, ham=False, baslik=None):
        h = {"X-SP": "1"} if yontem != "GET" else {}
        veri = None
        if govde is not None:
            h["Content-Type"], veri = "application/json", json.dumps(govde).encode()
        if form is not None:
            s, b = uuid.uuid4().hex, io.BytesIO()
            for k, v in form.items():
                b.write(f'--{s}\r\nContent-Disposition: form-data; name="{k}"'.encode())
                if isinstance(v, tuple):
                    b.write(f'; filename="{v[0]}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + v[1] + b"\r\n")
                else:
                    b.write(f"\r\n\r\n{v}\r\n".encode())
            b.write(f"--{s}--\r\n".encode())
            h["Content-Type"], veri = f"multipart/form-data; boundary={s}", b.getvalue()
        try:
            with self.ac.open(urllib.request.Request(self.adres + yol, veri, h | (baslik or {}), method=yontem), timeout=60) as r:
                c = r.read()
                return c if ham else json.loads(c)
        except urllib.error.HTTPError as e:
            c = e.read()
            try:
                c = json.loads(c)
            except ValueError:
                pass
            raise ApiHata(e.code, c) from None

    al = lambda s, yol, **k: s.istek("GET", "/api/" + yol, **k)
    ver = lambda s, yol, g=None, **k: s.istek("POST", "/api/" + yol, g or {}, **k)
    ekle = lambda s, sayfa, **g: s.ver("s/" + sayfa, g)["id"]

    def belge(s, sayfa, ad, ham=None):
        return s.istek("POST", "/api/belge", form={"sayfa": sayfa, "dosya": (ad, ham or pdf(ad))})["id"]


def pdf(metin):
    """Tek satırlık, açılabilen küçük PDF."""
    tr = metin.translate(str.maketrans("ığüşöçİĞÜŞÖÇ", "igusocIGUSOC")).encode("ascii", "replace").decode().replace("(", "[").replace(")", "]")
    ic = f"BT /F1 18 Tf 60 760 Td (ORNEK BELGE) Tj 0 -30 Td ({tr}) Tj ET".encode()
    P = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
         b"<</Length %d>>stream\n" % len(ic) + ic + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    c, yer = b"%PDF-1.4\n", []
    for i, p in enumerate(P, 1):
        yer.append(len(c))
        c += b"%d 0 obj" % i + p + b"endobj\n"
    x = len(c)
    return c + b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x


def iban(n):
    g = f"00010{n:017d}"[:22].ljust(22, "0")
    return f"TR{98 - int(g + '292700') % 97:02d}{g}"


def vkn(n):
    s = f"{n:09d}"
    t = 0
    for i in range(9):
        x = (int(s[i]) + 9 - i) % 10
        t += 9 if x == 9 else (x * 2 ** (9 - i)) % 9
    return s + str((10 - t % 10) % 10)


def doldur(adres, veri):
    Y = Istemci(adres)
    Y.ver("kurulum", dict(kod=(Path(veri) / "KURULUM_KODU.txt").read_text().strip(), kullanici="yonetici", ad="Deneme Yönetici", eposta="yonetici@example.com", sifre=SIFRE))
    Y.ver("kullanicilar", dict(kullanici="finans", ad="Deneme Finans", eposta="finans@example.com", rol="finans", sifre=SIFRE, yonetici_sifre=SIFRE, yetkiler={}))
    F = Istemci(adres)
    F.ver("giris", dict(kullanici="finans", sifre=SIFRE))
    F.ver("sifre", dict(sifre=SIFRE, yeni=SIFRE + "x"))
    b = date.fromisoformat(Y.al("ben")["bugun"])
    g = lambda n: (b + timedelta(days=n)).isoformat()
    TL = lambda x: round(x * 100)

    c = lambda i, unvan, tip, **k: Y.ekle("cariler", unvan=unvan, tip=tip, vergi_no=vkn(900000000 + i), iban=iban(i), telefon=f"0532 000 00 {i:02d}", **k)
    ayse, yilmazlar = c(1, "Ayşe Örnek", "Müşteri", eposta="ayse@example.com", risk_limiti=TL(1500000)), c(2, "Kıyı Evleri Ltd. Şti.", "Müşteri")
    elek, kablo, seramik, beton, nalbur, boya = (c(10, "Parlak Elektrik Taahhüt", "Taşeron"), c(11, "Voltaj Elektrik Malzeme", "Tedarikçi"), c(12, "Mavi Seramik A.Ş.", "Tedarikçi"),
                                                 c(13, "Sağlam Hazır Beton A.Ş.", "Tedarikçi"), c(14, "Köşe Nalburiye", "Nalbur"), c(15, "Renk Boya İşleri", "Taşeron"))
    seramik2 = c(16, "Ege Karo Dağıtım", "Tedarikçi")
    banka = Y.ekle("hesaplar", ad="Örnek Bank TL", tur="Banka", para_birimi="TL", banka="Örnek Bank", iban=iban(77), acilis_tarihi=g(-100), acilis_bakiye=TL(850000))
    kasa = Y.ekle("hesaplar", ad="Merkez Kasa", tur="Kasa", para_birimi="TL", acilis_tarihi=g(-100), acilis_bakiye=TL(60000))
    kart = Y.ekle("hesaplar", ad="Şirket Kartı", tur="Kredi Kartı", para_birimi="TL", banka="Örnek Bank", kart_son4="1234", kesim_gunu=5, son_odeme_gunu=15)
    villa = Y.ekle("projeler", ad="Çamlık Villa", sinif="3. Taraf (müşteri projesi)", musteri_id=ayse, kar_orani=18, butce=TL(4000000), sozlesme_bedeli=TL(4800000), baslangic=g(-95), sozlesme=Y.belge("projeler", "camlik-ana-sozlesme.pdf"))
    site = Y.ekle("projeler", ad="Kıyı Evleri Sitesi", sinif="3. Taraf (müşteri projesi)", musteri_id=yilmazlar, kar_orani=12, butce=TL(2500000), baslangic=g(-60))
    kendi = Y.ekle("projeler", ad="Lale Konutları", sinif="SP İnşaat (kendi projemiz)", butce=TL(9000000), baslangic=g(-80))
    Y.ekle("proje_kisileri", proje_id=villa, ad="Ayşe Örnek", eposta="ayse@example.com", bildir_cek="Evet", bildir_taksit="Evet")
    for p in (villa, site, kendi):
        Y.ver(f"sablon/{p}")
    kalem = {(k["proje_id"], k["kalem"]): k["id"] for k in Y.al("s/is_kalemleri")["satirlar"]}
    bul = lambda p, s: next(i for (q, k), i in kalem.items() if q == p and s.lower() in k.lower())

    def siparis(p, s, cari, tur, acik, mik, bir, fiyat, gun, **k):
        return Y.ekle("siparisler", proje_id=p, kalem_id=bul(p, s), cari_id=cari, tur=tur, aciklama=acik, miktar=mik, birim=bir, birim_fiyat=fiyat, tarih=g(gun), **{"sozlesme": Y.belge("siparisler", f"sozlesme-{acik}-{gun}.pdf")} | k)

    def alis(p, sip, cari, tur, acik, tutar, gun, no, kul=Y, **k):
        return kul.ekle("alis_faturalari", **dict(tarih=g(gun), proje_id=p, cari_id=cari, siparis_id=sip, belge_no=no, tur=tur, aciklama=acik, matrah=TL(tutar), vade=g(gun + 30), dosya=kul.belge("alis_faturalari", f"{no}.pdf")) | k)

    def satis(p, cari, sip, af, tur, acik, tutar, gun, no, **k):
        return Y.ekle("satis_faturalari", tarih=g(gun), proje_id=p, cari_id=cari, siparis_id=sip, alis_fatura_id=af, belge_no=no, tur=tur, aciklama=acik, matrah=TL(tutar), vade=g(gun + 20), dosya=Y.belge("satis_faturalari", f"{no}.pdf"), **k)

    def odeme(p, cari, tutar, gun, kul=Y, yontem="Havale/EFT", hesap=None, **k):
        return kul.ekle("odemeler", **dict(tarih=g(gun), proje_id=p, cari_id=cari, yontem=yontem, hesap_id=hesap or banka, tutar=TL(tutar), dekont=kul.belge("odemeler", f"dekont-{cari}-{gun}-{tutar}.pdf")) | k)

    def tahsil(p, cari, tutar, gun, **k):
        return Y.ekle("tahsilatlar", **dict(tarih=g(gun), proje_id=p, cari_id=cari, yontem="Havale/EFT", hesap_id=banka, tutar=TL(tutar), dekont=Y.belge("tahsilatlar", f"gelen-{cari}-{gun}-{tutar}.pdf")) | k)

    # beton: birebir yansıtılan; elektrik: işçilik ve malzeme ayrı; fayans: teklif karşılaştırmalı
    s1 = siparis(villa, "beton", beton, "Mal", "C30 hazır beton", 120, "m³", 3600, -85, kar_orani=0)
    f1 = alis(villa, s1, beton, "Mal", "C30 hazır beton", 432000, -80, "SHB2026000000118", irsaliye=Y.belge("alis_faturalari", "irsaliye-beton.pdf"), teslim_alan="Şantiye şefi")
    v1 = satis(villa, ayse, s1, f1, "Mal", "C30 hazır beton", 432000, -75, "SPI2026000000001")
    odeme(villa, beton, 518400, -50, siparis_id=s1, fatura_id=f1)
    tahsil(villa, ayse, 518400, -52, fatura_id=v1)
    s2 = siparis(villa, "elektrik", elek, "Hizmet", "Elektrik tesisatı işçiliği", 1, "Götürü", 240000, -60, teminat_orani=5)
    f2 = alis(villa, s2, elek, "Hizmet", "Elektrik işçiliği 1. hakediş", 120000, -35, "PRE2026000000041")
    v2 = satis(villa, ayse, s2, f2, "Hizmet", "Elektrik işçiliği 1. hakediş", 141600, -30, "SPI2026000000002")
    odeme(villa, elek, 144000, -28, siparis_id=s2, fatura_id=f2)
    tahsil(villa, ayse, 100000, -20, fatura_id=v2)
    s3 = siparis(villa, "elektrik", kablo, "Mal", "Kablo, priz ve anahtar takımı", 1, "Takım", 165000, -55)
    f3 = alis(villa, s3, kablo, "Mal", "Kablo, priz ve anahtar takımı", 165000, -48, "VLT2026000000310", teslim_alan="Şantiye şefi")
    satis(villa, ayse, s3, f3, "Mal", "Elektrik malzemesi", 194700, -44, "SPI2026000000003")
    odeme(villa, kablo, 198000, -40, kul=Y, yontem="Kredi Kartı", hesap=kart, siparis_id=s3, fatura_id=f3, taksit_sayisi=3)
    t = lambda cari, fiyat, **k: Y.ekle("teklifler", proje_id=site, kalem_id=bul(site, "seramik"), cari_id=cari, tarih=g(-45), tur="Mal", aciklama="60x60 granit seramik", miktar=900, birim="m²", birim_fiyat=fiyat, dosya=Y.belge("teklifler", f"teklif-{cari}.pdf"), **k)
    t1, _ = t(seramik, 610), t(seramik2, 480)
    s4 = siparis(site, "seramik", seramik, "Mal", "60x60 granit seramik", 900, "m²", 610, -40, teklif_id=t1)  # pahalı teklif, gerekçesiz
    f4 = alis(site, s4, seramik, "Mal", "60x60 granit seramik", 549000, -33, "MVS2026000000902")
    odeme(site, seramik, 300000, -30, siparis_id=s4, fatura_id=f4)
    tahsil(site, yilmazlar, 400000, -25)
    s5 = siparis(kendi, "beton", beton, "Mal", "C30 hazır beton", 200, "m³", 3650, -70)
    f5 = alis(kendi, s5, beton, "Mal", "C30 hazır beton", 730000, -62, "SHB2026000000164", teslim_alan="Şantiye şefi", yansit="Hayır")
    s6 = siparis(kendi, "boya", boya, "Hizmet", "İç cephe boya işçiliği", 1200, "m²", 190, -20, sozlesme=None)
    odeme(kendi, boya, 60000, -18, siparis_id=s6)  # avans, faturası gelmedi
    # çekler
    alinan = Y.ekle("cekler", tur="Çek", yon="Alınan (müşteriden)", kesideci_tipi="Proje sahibi", kesideci_ad="Ayşe Örnek", proje_id=villa, cari_id=ayse, seri_no="0045871", banka="Deniz Örnek Bankası", keside_tarihi=g(-15), vade=g(3), tutar=TL(250000), gorsel=Y.belge("cekler", "cek-0045871.pdf"))
    ciro = Y.ekle("cekler", tur="Çek", yon="Alınan (müşteriden)", kesideci_tipi="Proje sahibi", kesideci_ad="Ayşe Örnek", proje_id=villa, cari_id=ayse, seri_no="0045872", banka="Deniz Örnek Bankası", keside_tarihi=g(-15), vade=g(20), tutar=TL(200000), gorsel=Y.belge("cekler", "cek-0045872.pdf"))
    Y.ver(f"cek/{ciro}/islem", dict(islem="Ciro et", tarih=g(-12), cari_id=seramik, fatura_id=f4, siparis_id=s4))
    Y.ekle("cekler", tur="Çek", yon="Verilen (biz keşide ettik)", kesideci_tipi="SP İnşaat", proje_id=kendi, cari_id=beton, seri_no="7710021", banka="Örnek Bank", hesap_id=banka, keside_tarihi=g(-30), vade=g(6), tutar=TL(400000), siparis_id=s5, alis_fatura_id=f5, gorsel=Y.belge("cekler", "cek-7710021.pdf"))
    Y.ver("taksit_olustur", dict(yon="Alacağımız", proje_id=site, cari_id=yilmazlar, toplam=TL(360000), adet=6, ilk_vade=g(-2), yontem="Nakit", aciklama="Peyzaj işleri taksidi"))
    Y.ekle("diger_hareketler", tarih=g(-31), tur="Maaş", hesap_id=banka, tutar=TL(85000), aciklama="Personel maaşları")
    Y.ekle("diger_hareketler", tarih=g(-25), tur="Kira", hesap_id=banka, tutar=TL(35000), aciklama="Ofis kirası")
    # finans müdürünün girdikleri (bir kısmı şüpheli)
    n1 = F.ekle("odemeler", tarih=g(-1), proje_id=villa, cari_id=nalbur, yontem="Nakit", hesap_id=kasa, tutar=TL(8500), dekont=F.belge("odemeler", "nalbur-makbuz.pdf"), aciklama="Vida, silikon, dübel")
    alis(villa, None, nalbur, "Mal", "Vida, silikon, dübel", 7083.33, -1, "FIS-000871", kul=F, belge_turu="Fiş", vade=None)
    sahte = F.ekle("cariler", unvan="Hızlı Yapı Destek", tip="Taşeron", iban=iban(15))  # Renk Boya ile aynı IBAN
    odeme(villa, sahte, 90000, -1, kul=F, aciklama="Destek hizmeti")
    for i, tu in enumerate((24000, 26000, 27500)):
        odeme(site, boya, tu, -3 + i, kul=F)
    F.istek("PUT", f"/api/s/odemeler/{n1}", dict(alanlar={"tutar": TL(9500)}, neden="Makbuzda 9.500 yazıyor, yanlış girmişim"))
    # ekstre: iki hareket sistemde yok, biri başka IBAN'a gitmiş
    bas, S, bak = -31, [], 850000 - 518400 + 518400 - 144000 - 300000 + 400000
    for gun, a, ad, ib, tu in ((-31, "Maaş ödemesi", "", "", -85000), (-28, "EFT giden PARLAK ELEKTRİK", "Parlak Elektrik Taahhüt", iban(10), -144000), (-30, "EFT giden MAVİ SERAMİK", "Mavi Seramik A.Ş.", iban(12), -300000), (-25, "Kira", "", "", -35000),
                               (-25, "Gelen EFT KIYI EVLERİ", "Kıyı Evleri Ltd. Şti.", iban(2), 400000), (-20, "Gelen EFT AYŞE ÖRNEK", "Ayşe Örnek", iban(1), 100000), (-18, "EFT giden boya", "Mehmet Uydurma", iban(66), -60000), (-10, "EFT komisyon BSMV", "", "", -42.5), (-9, "EFT giden danışmanlık", "Mehmet Uydurma", iban(66), -47500)):
        S.append((gun, a, ad, ib, tu))
    S.sort(key=lambda r: r[0])
    bak, L = 850000, ["Tarih;Açıklama;Alıcı/Gönderen;IBAN;Tutar;Bakiye"]
    tr = lambda x: f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    for gun, a, ad, ib, tu in S:
        bak += tu
        L.append(f"{date.fromisoformat(g(gun)):%d.%m.%Y};{a};{ad};{ib};{tr(tu)};{tr(bak)}")
    bel = F.belge("ekstreler", "ornek-bank-aylik.csv", ("\n".join(L)).encode("cp1254"))
    F.ver("ekstreler", dict(hesap_id=banka, donem="Aylık", baslangic=g(bas), bitis=g(-8), belge_id=bel))
    F.ekle("kasa_sayimlari", tarih=g(-1), hesap_id=kasa, sayilan=TL(57000), tutanak=F.belge("kasa_sayimlari", "sayim.pdf"))  # 3.000 TL eksik
    for _ in range(40):
        if Y.al("ekstreler")["ekstreler"][0]["durum"] != "Okunuyor":
            break
        time.sleep(.25)
    Y.ver("ajanlar/tara")
    return Y, F, dict(villa=villa, site=site, kendi=kendi, banka=banka, kasa=kasa, ayse=ayse, elek=elek, n1=n1, f2=f2, f4=f4, s1=s1, s2=s2, s3=s3, s4=s4, alinan=alinan, ciro=ciro, sahte=sahte)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    doldur(sys.argv[1], sys.argv[2])
    print(f"Hazır. Kullanıcılar: yonetici / {SIFRE}   finans / {SIFRE}x")

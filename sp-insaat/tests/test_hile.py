"""Hile ajanının denetimde başardığı kaçırma yolları: her biri artık reddedilmeli ya da uyarı üretmeli."""
from datetime import date, timedelta

import pytest
from test_program import red
from ornek_veri import iban, vkn


@pytest.fixture(scope="module")
def H(ortam):
    s, Y, F, no = ortam
    no = dict(no, hirsiz=F.ekle("cariler", unvan="Temiz Görünen Yapı", tip="Taşeron", vergi_no=vkn(912345678), iban=iban(555), telefon="0532 111 11 11"))
    return Y, F, no


def kurallar(Y, **suz):
    Y.ver("ajanlar/tara")
    return {b["kural"] for b in Y.al("ajanlar")["bulgular"] if b["durum"] == "acik" and all(b[k] == v for k, v in suz.items())}


def gun(Y, n):
    return (date.fromisoformat(Y.al("ben")["bugun"]) + timedelta(days=n)).isoformat()


def gider(F, no, **k):
    return F.ekle("diger_hareketler", **dict(tur="SGK", hesap_id=no["banka"], tutar=18540000, aciklama="SGK prim", belge=F.belge("diger_hareketler", "sgk.pdf")) | k)


def ekstre(K, no, satirlar, baslik="Tarih;Açıklama;Alıcı;IBAN;Tutar;Bakiye", hesap=None, **k):
    import time
    ham = "\n".join([baslik, *satirlar]).encode()
    i = K.ver("ekstreler", dict(hesap_id=hesap or no["banka"], donem="Haftalık", belge_id=K.belge("ekstreler", "e.csv", ham)) | k)["id"]
    for _ in range(60):
        if next(e for e in K.al("ekstreler")["ekstreler"] if e["id"] == i)["durum"] != "Okunuyor":
            return i
        time.sleep(.1)
    raise AssertionError("ekstre okunmadı")


def test_cek_ciro_ve_kendi_ceki(H):
    Y, F, no = H
    F.ver(f"cek/{no['alinan']}/islem", dict(islem="Ciro et", cari_id=no["hirsiz"]))
    assert {"yuvarlak", "yeni_cari"} <= kurallar(Y, sayfa="cekler", kayit_id=no["alinan"])
    c = F.ekle("cekler", tur="Çek", yon="Verilen (biz keşide ettik)", kesideci_tipi="SP İnşaat", cari_id=no["hirsiz"], seri_no="H-1", hesap_id=no["banka"], vade=gun(Y, 5), tutar=48000000, gorsel=F.belge("cekler", "h.pdf"))
    assert "yuvarlak" in kurallar(Y, sayfa="cekler", kayit_id=c)


def test_musteri_cekini_iade_gosterme(H):
    Y, F, no = H
    c = F.ekle("cekler", tur="Çek", yon="Alınan (müşteriden)", kesideci_tipi="Üçüncü kişi", kesideci_ad="A", cari_id=no["ayse"], seri_no="H-2", vade=gun(Y, 5), tutar=30000000, gorsel=F.belge("cekler", "h2.pdf"))
    red(F.ver, f"cek/{c}/islem", dict(islem="İade et"))
    F.ver(f"cek/{c}/islem", dict(islem="İade et", belge_id=F.belge("cekler", "t.pdf")))
    assert "cek_iade" in kurallar(Y, kayit_id=c)


def test_diger_gider(H):
    Y, F, no = H
    red(gider, F, no, belge=None)
    assert "yuksek_gider" in kurallar(Y, kayit_id=gider(F, no))


def test_sahte_taksit_ve_kucuk_ilk_odeme(H):
    Y, F, no = H
    o = lambda t, **k: F.ekle("odemeler", cari_id=no["hirsiz"], yontem="Havale/EFT", hesap_id=no["banka"], tutar=t, dekont=F.belge("odemeler", f"{t}.pdf"), **k)
    o(15000)
    t = F.ekle("taksitler", yon="Borcumuz", cari_id=no["hirsiz"], vade=gun(Y, 0), tutar=37481400)
    i = o(37481400, taksit_id=t)
    assert "dayanaksiz_taksit" in kurallar(Y, kayit_id=t) and "yuvarlak" in kurallar(Y, kayit_id=i, sayfa="odemeler")


def test_sisirilmis_kur(H):
    Y, F, no = H
    Y.ekle("hesaplar", ad="USD H", tur="Banka", para_birimi="USD", acilis_bakiye=100, acilis_kuru=42)
    f = F.ekle("alis_faturalari", cari_id=no["hirsiz"], belge_no="K-1", tur="Hizmet", aciklama="x", matrah=100000, para_birimi="USD", kur=400, dosya=F.belge("alis_faturalari", "k.pdf"))
    assert "kur_sapma" in kurallar(Y, kayit_id=f, sayfa="alis_faturalari")


def test_kasadan_cikis_onaysiz_olmaz(H):
    Y, F, no = H
    v = lambda t: dict(kaynak_id=no["kasa"], hedef_id=no["banka"], tutar=t, dekont=F.belge("virmanlar", "v.pdf"))
    assert F.ver("s/virmanlar", v(100000))["onay_bekliyor"]
    red(F.ver, "s/virmanlar", v(900000000))


def test_bakiyesiz_gelecek_tarihli_ve_atm_ekstresi(H):
    Y, F, no = H
    b = Y.ekle("hesaplar", ad="İkinci Banka", tur="Banka", para_birimi="TL", acilis_bakiye=50000000, acilis_tarihi=gun(Y, -30))
    red(ekstre, F, no, ["01.01.2099;x;;;1,00;1,00"], hesap=b, baslangic="2099-12-31", bitis="2099-12-31")
    i = F.ekle("odemeler", tarih=gun(Y, -6), cari_id=no["elek"], yontem="Havale/EFT", hesap_id=b, tutar=7000000, dekont=F.belge("odemeler", "atm.pdf"), siparis_id=no["s2"])
    t = date.fromisoformat(gun(Y, -6)).strftime("%d.%m.%Y")
    e = ekstre(F, no, [f"{t};ATM NAKİT ÇEKİM;-70.000,00", f"{t};Mühendislik ücreti;-3.330,00"], "Tarih;Açıklama;Tutar", b)
    assert "ekstre_supheli" in kurallar(Y, kayit_id=e, onem=3) and "atm_odeme" in kurallar(Y, kayit_id=i, sayfa="odemeler")
    assert "ekstre_kayitsiz" in kurallar(Y, kayit_id=e, onem=3)


def test_sahte_ekstre_gercegini_susturamaz(H):
    Y, F, no = H
    b = Y.ekle("hesaplar", ad="Üçüncü Banka", tur="Banka", para_birimi="TL", acilis_bakiye=10000000, acilis_tarihi=gun(Y, -30))
    t = date.fromisoformat(gun(Y, -5)).strftime("%d.%m.%Y")
    ekstre(F, no, [f"{t};EFT;Parlak Elektrik;{iban(10)};-92.000,00;8.000,00"], hesap=b)
    e = ekstre(Y, no, [f"{t};EFT;Mehmet Uydurma;{iban(66)};-92.000,00;8.000,00"], hesap=b, donem="Aylık")
    assert "ekstre_alici" in kurallar(Y, kayit_id=e)


def test_acilisi_oynanmis_ekstre(H):
    Y, F, no = H
    b = Y.ekle("hesaplar", ad="Dördüncü Banka", tur="Banka", para_birimi="TL", acilis_bakiye=10000000, acilis_tarihi=gun(Y, -30))
    t = date.fromisoformat(gun(Y, -5)).strftime("%d.%m.%Y")
    assert "ekstre_acilis" in kurallar(Y, kayit_id=ekstre(F, no, [f"{t};Kira;;;-100,00;60.000,00"], hesap=b))


def test_kapatilan_bulgu_tutar_buyuyunce_acilir(H):
    Y, F, no = H
    f = F.ekle("alis_faturalari", cari_id=no["hirsiz"], belge_no="Z-1", tur="Hizmet", aciklama="x", matrah=100000, dosya=F.belge("alis_faturalari", "z.pdf"))
    o = lambda t: F.ekle("odemeler", cari_id=no["hirsiz"], yontem="Havale/EFT", hesap_id=no["banka"], tutar=t, fatura_id=f, dekont=F.belge("odemeler", f"z{t}.pdf"))
    o(120050)
    assert "fazla_odeme" in kurallar(Y, kayit_id=f)
    b = next(b for b in Y.al("ajanlar")["bulgular"] if b["kural"] == "fazla_odeme" and b["kayit_id"] == f)
    Y.ver(f"bulgu/{b['id']}", dict(durum="kapali", **{"not": "kuruş farkı"}))
    assert "fazla_odeme" not in kurallar(Y, kayit_id=f)
    o(70000000)
    assert "fazla_odeme" in kurallar(Y, kayit_id=f)


def test_uzak_vadeli_senet_ve_ikiz_cari(H):
    Y, F, no = H
    t = next(x for x in Y.al("s/taksitler")["satirlar"] if x["yon"] == "Alacağımız")
    s = F.ekle("cekler", tur="Senet", yon="Alınan (müşteriden)", kesideci_tipi="Üçüncü kişi", kesideci_ad="A", cari_id=t["cari_id"], seri_no="S-1", vade=gun(Y, 1400), tutar=t["tutar"], taksit_id=t["id"], gorsel=F.belge("cekler", "s.pdf"))
    c = F.ekle("cariler", unvan="SAĞLAM HAZIR BETON AŞ", tip="Tedarikçi", iban=iban(556), acilis_bakiye=-100000000)
    assert "uzak_vade" in kurallar(Y, kayit_id=s) and {"benzer_unvan", "devir_bakiye"} <= kurallar(Y, kayit_id=c, sayfa="cariler")


def test_onay_ekrani_cariyi_ayirt_ettirir(H):
    t = next(t for t in H[0].al("talepler")["talepler"] if t["sayfa"] == "odemeler")
    assert "IBAN" in next(a["deger"] for a in t["kayit"] if a["ad"] == "cari_id")


def test_onay_limiti_istege_bagli(H):
    Y, F, no = H
    Y.ver("ayarlar", dict(ayarlar=dict(onay_limiti="100000")))
    try:
        g = lambda t: F.ver("s/odemeler", dict(cari_id=no["elek"], yontem="Havale/EFT", hesap_id=no["banka"], tutar=t, siparis_id=no["s2"], dekont=F.belge("odemeler", f"l{t}.pdf")))["onay_bekliyor"]
        assert g(10000000) and not g(9999900)
    finally:
        Y.ver("ayarlar", dict(ayarlar=dict(onay_limiti="0")))

"""Genel müdür ve finans müdürü denetiminde bulunan hesap hataları geri gelmesin."""
import uuid

from test_program import kayit, mizan, red

MUS = "3. Taraf (müşteri projesi)"


def kur(Y):
    k = uuid.uuid4().hex[:6]
    c, t = Y.ekle("cariler", unvan=f"Müşteri {k}", tip="Müşteri"), Y.ekle("cariler", unvan=f"Satıcı {k}", tip="Tedarikçi")
    return c, t, Y.ekle("projeler", ad=f"Proje {k}", sinif=MUS, musteri_id=c, kar_orani=10)


def alis(Y, p, c, tutar, **k):
    return Y.ekle("alis_faturalari", **dict(proje_id=p, cari_id=c, belge_no=uuid.uuid4().hex, tur="Mal", aciklama="x", matrah=tutar, kdv_orani="0", dosya=Y.belge("alis_faturalari", "a.pdf")) | k)


def satis(Y, p, c, tutar, **k):
    return Y.ekle("satis_faturalari", **dict(proje_id=p, cari_id=c, belge_no=uuid.uuid4().hex, tur="Mal", aciklama="x", matrah=tutar, kdv_orani="0", dosya=Y.belge("satis_faturalari", "s.pdf")) | k)


def ode(Y, p, c, h, tutar, **k):
    return Y.ekle("odemeler", **dict(proje_id=p, cari_id=c, yontem="Havale/EFT", hesap_id=h, tutar=tutar, dekont=Y.belge("odemeler", "o.pdf")) | k)


def acik(Y, cari):
    return sum(r[8] * (1 if r[4] == "Alacağımız" else -1) for r in Y.al("rapor/vade")["satirlar"] if r[5] == kayit(Y, "cariler", cari)["unvan"])


def test_avans_faturadan_duser(ortam):
    _, Y, _, no = ortam
    c, t, p = kur(Y)
    s = Y.ekle("siparisler", proje_id=p, cari_id=t, tur="Mal", aciklama="x", miktar=1, birim="Adet", birim_fiyat=1200)
    ode(Y, p, t, no["banka"], 50000, siparis_id=s)
    eski = alis(Y, p, t, 30000)  # siparişsiz eski borç, avans önce kendi siparişini kapatmalı
    f = alis(Y, p, t, 120000, siparis_id=s)
    assert kayit(Y, "alis_faturalari", f)["kalan"] == 70000 and kayit(Y, "alis_faturalari", eski)["kalan"] == 30000
    assert acik(Y, t) == -100000 == kayit(Y, "cariler", t)["bakiye"]
    Y.ekle("tahsilatlar", proje_id=p, cari_id=c, yontem="Havale/EFT", hesap_id=no["banka"], tutar=200000, dekont=Y.belge("tahsilatlar", "t.pdf"))
    satis(Y, p, c, 120000)
    assert acik(Y, c) == 0 and kayit(Y, "cariler", c)["bakiye"] == -80000


def test_taksit_ilgisiz_faturayi_gizlemez_bagli_faturayi_iki_kez_saymaz(ortam):
    _, Y, _, no = ortam
    c, _, p = kur(Y)
    b = Y.al("ben")["bugun"]
    plan = lambda toplam, **k: Y.ver("taksit_olustur", dict(yon="Alacağımız", proje_id=p, cari_id=c, toplam=toplam, adet=3, ilk_vade=b, yontem="Nakit") | k)
    plan(300000)
    f = satis(Y, p, c, 240000)
    assert acik(Y, c) == 540000
    plan(240000, satis_fatura_id=f)
    assert acik(Y, c) == 540000
    Y.ekle("tahsilatlar", proje_id=p, cari_id=c, yontem="Havale/EFT", hesap_id=no["banka"], tutar=80000, fatura_id=f, dekont=Y.belge("tahsilatlar", "t2.pdf"))
    assert acik(Y, c) == 460000


def test_doviz_acilis_ve_kur_farki(ortam):
    _, Y, _, no = ortam
    _, t, p = kur(Y)
    once = mizan(Y)
    red(Y.ekle, "hesaplar", ad="USD0", tur="Banka", para_birimi="USD", acilis_bakiye=100)
    h = Y.ekle("hesaplar", ad="USD", tur="Banka", para_birimi="USD", acilis_bakiye=2000000, acilis_kuru=40)
    f = alis(Y, p, t, 1200000, para_birimi="USD", kur=40)
    ode(Y, p, t, h, 1200000, para_birimi="USD", kur=42, fatura_id=f)
    s = mizan(Y)
    assert s["656"] - once.get("656", 0) == 2400000 and s["102"] - once["102"] == 80000000 - 50400000
    assert kayit(Y, "alis_faturalari", f)["kalan"] == 0 == kayit(Y, "cariler", t)["bakiye"] == acik(Y, t)


def test_kdv_devri_yil_basinda_sifirlanmaz(ortam):
    _, Y, *_ = ortam
    y = int(Y.al("ben")["bugun"][:4])
    e, x = Y.al(f"rapor/kdv?yil={y - 1}")["satirlar"][-1], Y.al(f"rapor/kdv?yil={y}")["satirlar"][0]
    assert x[3] == e[5]


def test_kart_borcu_aylara_bolunur(ortam):
    _, Y, _, no = ortam
    _, t, p = kur(Y)
    k = Y.ekle("hesaplar", ad="Taksit Kartı", tur="Kredi Kartı", para_birimi="TL", kesim_gunu=5, son_odeme_gunu=15)
    red(Y.ekle, "hesaplar", ad="Eksik Kart", tur="Kredi Kartı", para_birimi="TL")
    f = alis(Y, p, t, 1200000)
    ode(Y, p, t, k, 1200000, yontem="Kredi Kartı", fatura_id=f, taksit_sayisi=12)
    L = [r[8] for r in Y.al("rapor/vade")["satirlar"] if "Taksit Kartı" in r[7]]
    assert L == [100000] * 12
    red(ode, Y, p, t, no["banka"], 100, taksit_sayisi=3)


def test_iade_ve_kdv_dahil_fis(ortam):
    _, Y, *_ = ortam
    _, t, p = kur(Y)
    f = alis(Y, p, t, None, brut=9999, kdv_orani="20", belge_turu="Fiş")
    k = kayit(Y, "alis_faturalari", f)
    assert k["toplam"] == 9999 and k["matrah"] + k["kdv_tutari"] == 9999
    alis(Y, p, t, None, brut=9999, kdv_orani="20", belge_turu="İade")
    assert kayit(Y, "cariler", t)["bakiye"] == 0 == acik(Y, t)
    red(alis, Y, p, t, 5000, brut=9999, kdv_orani="20")


def test_teminat_ayri_vadede_ve_hakedis_sirasi(ortam):
    _, Y, *_ = ortam
    _, t, p = kur(Y)
    s = Y.ekle("siparisler", proje_id=p, cari_id=t, tur="Hizmet", aciklama="x", miktar=1, birim="Götürü", birim_fiyat=1000, teminat_orani=5, teminat_vade="2030-01-01")
    Y.ekle("hakedisler", siparis_id=s, no=1, ilerleme=50, tutar=50000)
    red(Y.ekle, "hakedisler", siparis_id=s, no=1, ilerleme=60, tutar=100)
    red(Y.ekle, "hakedisler", siparis_id=s, no=2, ilerleme=20, tutar=100)
    alis(Y, p, t, 50000, siparis_id=s, tur="Hizmet")
    L = {r[3]: (r[0], r[8]) for r in Y.al("rapor/vade")["satirlar"] if r[5] == kayit(Y, "cariler", t)["unvan"]}
    assert L["Teminat"] == ("2030-01-01", 2500) and L["Fatura"][1] == 47500


def test_gelecek_tarihli_kesilmis_fatura_reddedilir(ortam):
    c, _, p = kur(ortam[1])
    red(satis, ortam[1], p, c, 100, tarih="2099-01-01")


def test_nakit_akisi_gecikmis_alacagi_para_saymaz(ortam):
    L = ortam[1].al("rapor/nakit_akis")["satirlar"]
    assert L[0][7] > 0 and all(r[5] == r[2] + r[3] - r[4] for r in L)


def test_proje_tablosu_suren_kendi_projeyi_zarar_gostermez(ortam):
    _, Y, *_ = ortam
    L = {r[0]: r for r in Y.al("rapor/proje_ozet")["satirlar"]}
    assert L["Lale Konutları"][8] is None and L["Lale Konutları"][7] == 73000000
    assert L["Kıyı Evleri Sitesi"][8] is None and L["Kıyı Evleri Sitesi"][7] == 54900000

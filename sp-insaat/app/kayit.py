"""Kayıt ekleme, doğrulama, düzeltme/silme talepleri, onay ve çek hareketleri.

Kural: yönetici dışındaki kimse var olan bir kaydı değiştiremez ya da silemez, yalnızca talep açar.
"""
import json, re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from . import sema
from .veritabani import ayar, ayar_sayi, bugun, damga, kaydet_islem, kucuk, yaz


class Hata(Exception):
    def __init__(self, mesaj, alanlar=None, kod=400):
        super().__init__(mesaj)
        self.mesaj, self.alanlar, self.kod = mesaj, alanlar or {}, kod


def yuvarla(x) -> int:
    return int(Decimal(str(x)).quantize(Decimal(1), ROUND_HALF_UP))


def oran(k, yuzde) -> int:
    return yuvarla(Decimal(k or 0) * Decimal(str(yuzde or 0)) / 100)


def iban_dogru(s):
    s = re.sub(r"\s", "", s or "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s) or (s[:2] == "TR" and not re.fullmatch(r"TR\d{24}", s)):
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def vergi_no_dogru(s):
    if re.fullmatch(r"\d{10}", s):
        t = 0
        for i in range(9):
            x = (int(s[i]) + 9 - i) % 10
            t += 9 if x == 9 else (x * 2 ** (9 - i)) % 9
        return (10 - t % 10) % 10 == int(s[9])
    if re.fullmatch(r"[1-9]\d{10}", s):
        r = list(map(int, s))
        return (sum(r[0:9:2]) * 7 - sum(r[1:8:2])) % 10 == r[9] and sum(r[:10]) % 10 == r[10]
    return False


def _deger(a, v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    t = a["tip"]
    try:
        if t == "para":
            if isinstance(v, bool) or float(v) != int(v):
                raise ValueError
            v = int(v)
            if abs(v) > 10**14:
                raise ValueError
            return v
        if t in ("fiyat", "sayi", "oran"):
            v = float(v)
            if not abs(v) < 10**12 or v < 0 or (t == "oran" and v > 1000):
                raise ValueError
            return round(v, 4)
        if t in ("ref", "dosya"):
            return int(v)
        if t == "tarih":
            g = date.fromisoformat(str(v))
            if not 2000 <= g.year <= 2100:
                raise ValueError
            return g.isoformat()
    except (ValueError, TypeError, OverflowError):
        raise ValueError({"para": "Tutar anlaşılamadı.", "tarih": "Tarih anlaşılamadı. Örnek: 05.01.2027"}.get(t, "Değer anlaşılamadı."))
    v = str(v).strip()
    if len(v) > 2000:
        raise ValueError("Metin çok uzun.")
    if t == "secim" and v not in a["secenek"]:
        raise ValueError("Listeden seçin.")
    return v


def getir(d, sayfa, id, silinen=False):
    r = d.execute(f"SELECT * FROM {sayfa} WHERE id=?" + ("" if silinen else " AND silindi=0"), (id,)).fetchone()
    return dict(r) if r else None


def _kur(r, h):
    pb = r.get("para_birimi") or "TL"
    if pb == "TL":
        r["kur"] = None
        return Decimal(1)
    if not r.get("kur"):
        h["kur"] = "Döviz işlemde kur yazılmalı."
        return Decimal(1)
    return Decimal(str(r["kur"]))


def _fatura_hesapla(r, h):
    k, b, o = _kur(r, h), r.get("brut"), Decimal(r.get("kdv_orani") or 0)
    if b and not r.get("matrah"):
        r["matrah"] = yuvarla(Decimal(b) * 100 / (100 + o))
    m = r.get("matrah") or 0
    if m <= 0:
        h["matrah"] = "Tutar sıfırdan büyük olmalı."
    kdv = oran(m, r.get("kdv_orani"))
    if b and abs(m + kdv - b) > 5:
        h["brut"] = "KDV dahil ve hariç tutar birbirini tutmuyor; yanlış olanı silin."
    elif b:
        kdv = b - m  # kuruş farkı belgedeki toplama göre
    pay, payda = (0, 10) if r.get("tevkifat") in (None, "Yok") else map(int, r["tevkifat"].split("/"))
    tev = yuvarla(Decimal(kdv) * pay / payda)
    r["kdv_tutari"] = kdv
    r["toplam"] = m + kdv - tev - oran(m, r.get("stopaj_orani"))
    r["toplam_tl"] = yuvarla(r["toplam"] * k)


def dogrula(d, sayfa, gelen: dict, eski: dict | None = None):
    """Gelen alanları temizler, sunucu hesaplarını yapar, iş kurallarını uygular."""
    T = sema.SAYFALAR[sayfa]
    r, h = dict(eski or {}), {}
    for a in T["alanlar"]:
        ad = a["ad"]
        if a.get("sanal") or a.get("hesap"):
            continue
        if ad in gelen:
            try:
                r[ad] = _deger(a, gelen[ad])
            except ValueError as e:
                h[ad] = str(e)
                continue
        elif eski is None:
            r[ad] = (bugun() if a.get("vars") == "bugun" else a.get("vars"))
        if a.get("zorunlu") and r.get(ad) is None:
            h[ad] = f"{a['baslik']} boş bırakılamaz."
        v = r.get(ad)
        if v is not None and ad in gelen:
            if a["tip"] == "ref" and (eski is None or eski.get(ad) != v):
                x = getir(d, a["ref"], v)
                if not x:
                    h[ad] = "Listede böyle bir kayıt yok."
                elif x["onay"] != "onayli":
                    h[ad] = "Bu kayıt henüz yönetici onayı almadı."
            if a["tip"] == "dosya" and not d.execute("SELECT 1 FROM belgeler WHERE id=?", (v,)).fetchone():
                h[ad] = "Belge bulunamadı, yeniden yükleyin."
            if a["tip"] == "para" and ad != "acilis_bakiye" and v < 0:
                h[ad] = "Eksi tutar yazılamaz."
    f = KURALLAR.get(sayfa)
    if f and not h:
        f(d, r, h)
    if h:
        raise Hata("Kırmızı işaretli hücreleri düzeltin.", h)
    return r


# --- sayfa kuralları -------------------------------------------------------
def _k_proje(d, r, h):
    if r["sinif"].startswith("3.") and not r.get("musteri_id"):
        h["musteri_id"] = "3. taraf projede müşteri seçilmeli."
    if r.get("durum") == "Tamamlandı" and not r.get("tamamlanma"):
        h["tamamlanma"] = "Tamamlanma tarihini yazın."


def _eposta(r, h):
    if r.get("eposta") and not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", r["eposta"]):
        h["eposta"] = "E-posta adresi hatalı."


def _k_kisi(d, r, h):
    _eposta(r, h)
    if "Evet" in (r.get("bildir_cek"), r.get("bildir_taksit")) and not r.get("eposta"):
        h["eposta"] = "Hatırlatma için e-posta gerekli."


def _iban(r, h):
    if r.get("iban"):
        r["iban"] = re.sub(r"\s", "", r["iban"]).upper()
        if not iban_dogru(r["iban"]):
            h["iban"] = "IBAN hatalı, kontrol edin."


def _k_cari(d, r, h):
    _eposta(r, h)
    _iban(r, h)
    if r.get("vergi_no"):
        r["vergi_no"] = re.sub(r"\s", "", r["vergi_no"])
        if not vergi_no_dogru(r["vergi_no"]):
            h["vergi_no"] = "Vergi no / TCKN hatalı, kontrol edin."
        else:
            x = d.execute("SELECT unvan FROM cariler WHERE vergi_no=? AND silindi=0 AND id<>?", (r["vergi_no"], r.get("id") or 0)).fetchone()
            if x:
                h["vergi_no"] = f"Bu vergi no zaten kayıtlı: {x[0]}"


def _k_hesap(d, r, h):
    _iban(r, h)
    for a in ("kesim_gunu", "son_odeme_gunu"):
        if r.get(a) and not (1 <= r[a] <= 31 and r[a] == int(r[a])):
            h[a] = "1 ile 31 arasında olmalı."
        elif r["tur"] == "Kredi Kartı" and not r.get(a):
            h[a] = "Kart borcunun vadesi için gerekli."
    if r["para_birimi"] != "TL" and r.get("acilis_bakiye") and not r.get("acilis_kuru"):
        h["acilis_kuru"] = "Döviz hesabının açılış kurunu yazın."


def _tutar(r, h):
    _kur(r, h)
    if not r.get("birim_fiyat"):
        h["birim_fiyat"] = "Birim fiyat sıfırdan büyük olmalı."
    r["tutar"] = yuvarla(Decimal(str(r["miktar"])) * Decimal(str(r["birim_fiyat"])) * 100)


def _proje_uyumu(d, r, h, *alanlar):
    for alan_, sayfa in alanlar:
        if r.get(alan_):
            x = getir(d, sayfa, r[alan_], True)
            if x and x.get("proje_id") and r.get("proje_id") and x["proje_id"] != r["proje_id"]:
                h[alan_] = "Seçtiğiniz kayıt başka bir projeye ait."


def _cari_uyumu(d, r, h, *alanlar):
    for alan_, sayfa in alanlar:
        if r.get(alan_):
            x = getir(d, sayfa, r[alan_], True)
            if x and x.get("cari_id") != r.get("cari_id"):
                h[alan_] = "Seçtiğiniz kayıt başka bir cariye ait."


def _k_teklif(d, r, h):
    _tutar(r, h)
    _proje_uyumu(d, r, h, ("kalem_id", "is_kalemleri"))


def _k_siparis(d, r, h):
    _tutar(r, h)
    _proje_uyumu(d, r, h, ("kalem_id", "is_kalemleri"), ("ana_siparis_id", "siparisler"), ("teklif_id", "teklifler"))
    _cari_uyumu(d, r, h, ("ana_siparis_id", "siparisler"), ("teklif_id", "teklifler"))
    if r.get("ana_siparis_id") and r["ana_siparis_id"] == r.get("id"):
        h["ana_siparis_id"] = "Sipariş kendisine bağlanamaz."
    p = getir(d, "projeler", r["proje_id"], True)
    k = r.get("kar_orani")
    if k is None:
        k = 0 if p["kar_modeli"] == "Birebir (kârsız)" else (p["kar_orani"] or 0)
    r["satis_tutar"] = r["tutar"] + oran(r["tutar"], k) if p["sinif"].startswith("3.") else None
    r["durum"] = r.get("durum") or "Açık"


def _k_hakedis(d, r, h):
    s = getir(d, "siparisler", r["siparis_id"], True)
    if r["ilerleme"] > 100:
        h["ilerleme"] = "Yüzde 100'den büyük olamaz."
    r["teminat"] = oran(r["tutar"], s.get("teminat_orani"))
    r["net"] = r["tutar"] - r["teminat"] - (r.get("avans") or 0) - (r.get("diger_kesinti") or 0)
    if r["net"] < 0:
        h["avans"] = "Kesintiler hakediş tutarını aşıyor."
    once = d.execute("SELECT COALESCE(SUM(tutar),0) FROM hakedisler WHERE siparis_id=? AND silindi=0 AND id<>?", (r["siparis_id"], r.get("id") or 0)).fetchone()[0]
    for x in d.execute("SELECT no,ilerleme,tarih FROM hakedisler WHERE siparis_id=? AND silindi=0 AND id<>?", (r["siparis_id"], r.get("id") or 0)):
        if x["no"] == r["no"]:
            h["no"] = "Bu numaralı hakediş zaten girilmiş."
        elif (x["no"] < r["no"]) == (x["ilerleme"] > r["ilerleme"]) and x["ilerleme"] != r["ilerleme"]:
            h["ilerleme"] = f"Kümülatif ilerleme {x['no']:g} numaralı hakedişle (%{x['ilerleme']:g}) uyuşmuyor."
    if once + r["tutar"] > s["tutar"]:
        h["tutar"] = "Hakedişlerin toplamı sözleşme tutarını aşıyor. Önce ek sipariş girilmeli."


def _k_alis(d, r, h):
    _fatura_hesapla(r, h)
    _proje_uyumu(d, r, h, ("siparis_id", "siparisler"))
    _cari_uyumu(d, r, h, ("siparis_id", "siparisler"))
    x = d.execute("""SELECT id FROM alis_faturalari WHERE cari_id=? AND kucuk(belge_no)=? AND tur=? AND kdv_orani=? AND matrah=? AND silindi=0 AND id<>?""",
                  (r["cari_id"], kucuk(r["belge_no"]), r["tur"], r["kdv_orani"], r["matrah"], r.get("id") or 0)).fetchone()
    if x:
        h["belge_no"] = f"Bu belge zaten kayıtlı ({x[0]} numaralı kayıt)."


def _k_satis(d, r, h):
    _fatura_hesapla(r, h)
    _proje_uyumu(d, r, h, ("siparis_id", "siparisler"), ("alis_fatura_id", "alis_faturalari"))
    p = getir(d, "projeler", r["proje_id"], True)
    if r.get("proje_payi"):
        if not p["sinif"].startswith("SP"):
            h["proje_payi"] = "Yalnızca kendi projemizin satışında doldurulur."
        elif r["proje_payi"] + d.execute("SELECT COALESCE(SUM(CASE belge_turu WHEN 'İade' THEN -proje_payi ELSE proje_payi END),0) FROM satis_faturalari WHERE proje_id=? AND silindi=0 AND id<>?", (p["id"], r.get("id") or 0)).fetchone()[0] > 100.001 and r.get("belge_turu") != "İade":
            h["proje_payi"] = "Satışların toplam payı yüzde 100'ü aşıyor."
    if r["durum"] == "Kesildi":
        if r["tarih"] > bugun():
            h["tarih"] = "Kesilmiş faturanın tarihi bugünden ileri olamaz."
        if not r.get("belge_no"):
            h["belge_no"] = "Kesilmiş faturanın numarası yazılmalı."
        if not r.get("dosya"):
            h["dosya"] = "Kesilmiş faturanın dosyası yüklenmeli."
        if r.get("belge_no") and d.execute("SELECT 1 FROM satis_faturalari WHERE kucuk(belge_no)=? AND tur=? AND kdv_orani=? AND matrah=? AND silindi=0 AND id<>?",
                                           (kucuk(r["belge_no"]), r["tur"], r["kdv_orani"], r["matrah"], r.get("id") or 0)).fetchone():
            h["belge_no"] = "Bu fatura zaten kayıtlı."


YONTEM_HESAP = {"Nakit": "Kasa", "Havale/EFT": "Banka", "Kredi Kartı": "Kredi Kartı"}


def _para_hareketi(d, r, h, giris=False):
    k = _kur(r, h)
    if r["tutar"] <= 0:
        h["tutar"] = "Tutar sıfırdan büyük olmalı."
    r["tutar_tl"] = yuvarla(r["tutar"] * k)
    x = getir(d, "hesaplar", r["hesap_id"], True)
    if x["para_birimi"] != (r.get("para_birimi") or "TL"):
        h["para_birimi"] = f"Seçtiğiniz hesap {x['para_birimi']} hesabı."
    y = r.get("yontem")
    if y == "Çek / Senet":
        h["yontem"] = "Çek ve senetler 'Çek ve Senetler' sayfasından girilir."
    elif y:
        beklenen = "Banka" if giris and y == "Kredi Kartı" else YONTEM_HESAP[y]
        if x["tur"] != beklenen:
            h["hesap_id"] = f"{y} için {beklenen} türünde bir hesap seçin."


def _k_odeme(d, r, h):
    _para_hareketi(d, r, h)
    _proje_uyumu(d, r, h, ("siparis_id", "siparisler"), ("fatura_id", "alis_faturalari"))
    _cari_uyumu(d, r, h, ("siparis_id", "siparisler"), ("fatura_id", "alis_faturalari"), ("taksit_id", "taksitler"))
    _taksit_yonu(d, r, h, "Borcumuz")
    n = r.get("taksit_sayisi")
    if n and (n != int(n) or n > 48 or n < 1):
        h["taksit_sayisi"] = "1 ile 48 arasında tam sayı olmalı."
    elif n and n > 1 and r["yontem"] != "Kredi Kartı":
        h["taksit_sayisi"] = "Yalnızca kredi kartı ödemesinde yazılır."


def _taksit_yonu(d, r, h, yon):
    if r.get("taksit_id") and getir(d, "taksitler", r["taksit_id"], True)["yon"] != yon:
        h["taksit_id"] = f"Bu taksit '{yon}' türünde değil."


def _k_tahsilat(d, r, h):
    _para_hareketi(d, r, h, True)
    _proje_uyumu(d, r, h, ("fatura_id", "satis_faturalari"))
    _cari_uyumu(d, r, h, ("fatura_id", "satis_faturalari"), ("taksit_id", "taksitler"))
    _taksit_yonu(d, r, h, "Alacağımız")


def _k_diger(d, r, h):
    _para_hareketi(d, r, h)


def _k_cek(d, r, h):
    if r["tutar"] <= 0:
        h["tutar"] = "Tutar sıfırdan büyük olmalı."
    if r["vade"] < r["keside_tarihi"]:
        h["vade"] = "Vade, veriliş tarihinden önce olamaz."
    verilen = r["yon"].startswith("Verilen")
    if verilen:
        r["kesideci_tipi"] = "SP İnşaat"
        if r["tur"] == "Çek":
            x = r.get("hesap_id") and getir(d, "hesaplar", r["hesap_id"], True)
            if not x or x["tur"] != "Banka":
                h["hesap_id"] = "Çekin bağlı olduğu banka hesabını seçin."
        if r.get("satis_fatura_id"):
            h["satis_fatura_id"] = "Verilen çek satış faturasına bağlanamaz."
    else:
        if r["kesideci_tipi"] == "SP İnşaat":
            h["kesideci_tipi"] = "Alınan çekin keşidecisi biz olamayız."
        if not r.get("kesideci_ad"):
            h["kesideci_ad"] = "Çeki düzenleyenin adını yazın."
        if r["kesideci_tipi"] == "Proje sahibi" and not r.get("proje_id"):
            h["proje_id"] = "Hatırlatma için projeyi seçin."
        if r.get("alis_fatura_id") or r.get("siparis_id"):
            h["alis_fatura_id" if r.get("alis_fatura_id") else "siparis_id"] = "Alınan çekte boş bırakın; ciro ederken seçilir."
    _proje_uyumu(d, r, h, ("siparis_id", "siparisler"), ("alis_fatura_id", "alis_faturalari"), ("satis_fatura_id", "satis_faturalari"))
    _cari_uyumu(d, r, h, ("siparis_id", "siparisler"), ("alis_fatura_id", "alis_faturalari"), ("satis_fatura_id", "satis_faturalari"), ("taksit_id", "taksitler"))
    _taksit_yonu(d, r, h, "Borcumuz" if verilen else "Alacağımız")
    if d.execute("SELECT 1 FROM cekler WHERE kucuk(seri_no)=? AND tur=? AND kucuk(COALESCE(banka,''))=? AND silindi=0 AND id<>?", (kucuk(r["seri_no"]), r["tur"], kucuk(r.get("banka")), r.get("id") or 0)).fetchone():
        h["seri_no"] = "Bu seri numarası zaten kayıtlı."
    r["durum"] = r.get("durum") or ("Verildi" if verilen else "Portföyde")


def _k_virman(d, r, h):
    a, b = getir(d, "hesaplar", r["kaynak_id"], True), getir(d, "hesaplar", r["hedef_id"], True)
    if a["id"] == b["id"]:
        h["hedef_id"] = "İki farklı hesap seçin."
    if r["tutar"] <= 0:
        h["tutar"] = "Tutar sıfırdan büyük olmalı."
    if a["para_birimi"] == b["para_birimi"]:
        if r.get("hedef_tutar") not in (None, r["tutar"]):
            h["hedef_tutar"] = "Aynı para biriminde giren tutar farklı olamaz."
        if a["para_birimi"] != "TL" and not r.get("kur"):
            h["kur"] = "Döviz aktarımında kur yazın."
    elif not r.get("hedef_tutar"):
        h["hedef_tutar"] = "Para birimleri farklı, giren tutarı yazın."
    elif "TL" not in (a["para_birimi"], b["para_birimi"]) and not r.get("kur"):
        h["kur"] = "Çıkan dövizin TL kurunu yazın."


def _k_sayim(d, r, h):
    if getir(d, "hesaplar", r["hesap_id"], True)["tur"] != "Kasa":
        h["hesap_id"] = "Kasa türünde bir hesap seçin."


def _k_taksit(d, r, h):
    if r["tutar"] <= 0:
        h["tutar"] = "Tutar sıfırdan büyük olmalı."
    for a, s, y in (("satis_fatura_id", "satis_faturalari", "Alacağımız"), ("alis_fatura_id", "alis_faturalari", "Borcumuz")):
        if r.get(a) and r["yon"] != y:
            h[a] = f"Bu alan '{y}' taksitlerinde doldurulur."
        _cari_uyumu(d, r, h, (a, s))


KURALLAR = dict(projeler=_k_proje, proje_kisileri=_k_kisi, cariler=_k_cari, hesaplar=_k_hesap, teklifler=_k_teklif, siparisler=_k_siparis, hakedisler=_k_hakedis,
                alis_faturalari=_k_alis, satis_faturalari=_k_satis, odemeler=_k_odeme, tahsilatlar=_k_tahsilat, diger_hareketler=_k_diger, cekler=_k_cek, virmanlar=_k_virman,
                kasa_sayimlari=_k_sayim, taksitler=_k_taksit)

GIDER_TURLERI = {"Banka masrafı", "Faiz gideri", "Maaş", "SGK", "Vergi ödemesi", "Kira", "Diğer gider", "Ortağa ödenen", "Kredi anapara ödemesi"}


def _tl(d, r):
    """Kaydın TL tutarı (virmanda TL tarafı)."""
    if r.get("tutar_tl") is not None:
        return r["tutar_tl"]
    if r.get("kaynak_id"):
        a, b = getir(d, "hesaplar", r["kaynak_id"], True), getir(d, "hesaplar", r["hedef_id"], True)
        return r["tutar"] if a["para_birimi"] == "TL" else r["hedef_tutar"] if b["para_birimi"] == "TL" else yuvarla(r["tutar"] * Decimal(str(r["kur"] or 1)))
    return r["tutar"]


def _limit(d, tutar):
    x = ayar_sayi(d, "onay_limiti") * 100
    return x > 0 and tutar >= x


def _kasa_yeter(d, sayfa, r):
    """Kasadan, içinde olmayan para çıkarılamaz."""
    hid = r.get("kaynak_id") if sayfa == "virmanlar" else r.get("hesap_id")
    if not hid or (sayfa == "diger_hareketler" and r["tur"] not in GIDER_TURLERI):
        return
    h = getir(d, "hesaplar", hid, True)
    if h["tur"] == "Kasa":
        from .muhasebe import hesap_bakiyeleri
        b = hesap_bakiyeleri(d).get(hid, 0)
        if r["tutar"] > b:
            raise Hata(f"{h['ad']} hesabında bu kadar para yok (kayıtlara göre {b / 100:,.2f}). Önce eksik tahsilatı ya da aktarımı girin.", {"tutar": "Kasadaki paradan fazla."})


def onay_nedeni(d, sayfa, r):
    """Yönetici dışı kullanıcının kaydı neden onay beklemeli? None ise beklemez."""
    if sayfa == "odemeler" and r["yontem"] == "Nakit":
        return "Elden (nakit) ödeme"
    if sayfa == "diger_hareketler" and r["tur"] in GIDER_TURLERI and getir(d, "hesaplar", r["hesap_id"], True)["tur"] == "Kasa":
        return "Kasadan nakit çıkış"
    if sayfa == "virmanlar" and getir(d, "hesaplar", r["kaynak_id"], True)["tur"] == "Kasa":
        return "Kasadan nakit çıkış"
    if (sayfa in ("odemeler", "virmanlar") or (sayfa == "diger_hareketler" and r["tur"] in GIDER_TURLERI) or (sayfa == "cekler" and r["yon"].startswith("Verilen"))) and _limit(d, _tl(d, r)):
        return "Onay sınırını aşan para çıkışı"
    if sayfa == "hesaplar":
        return "Yeni kasa / banka / kart hesabı"
    return None


TARIH_ALANI = {"alis_faturalari": "tarih", "satis_faturalari": "tarih", "odemeler": "tarih", "tahsilatlar": "tarih", "cekler": "keside_tarihi", "virmanlar": "tarih",
               "diger_hareketler": "tarih", "kasa_sayimlari": "tarih", "hakedisler": "tarih"}


def _donem(d, k, *tarihler):
    kilit = ayar(d, "kilit_tarihi")
    if k["rol"] != "yonetici" and kilit and any(t and t <= kilit for t in tarihler):
        raise Hata(f"{'.'.join(reversed(kilit.split('-')))} ve öncesi kapatıldı. Bu tarihe kayıt için yöneticiye başvurun.")


def ekle(d, k, sayfa, gelen, ip=None):
    with yaz(d):
        r = dogrula(d, sayfa, gelen)
        if sayfa in TARIH_ALANI:
            _donem(d, k, r[TARIH_ALANI[sayfa]])
            if sayfa != "satis_faturalari" and r[TARIH_ALANI[sayfa]] > bugun():
                raise Hata("Gelecek tarihli kayıt girilemez.", {TARIH_ALANI[sayfa]: "Tarih bugünden ileri olamaz."})
        if k["rol"] != "yonetici":
            if sayfa == "cariler" and r.get("acilis_bakiye"):
                _donem(d, k, r.get("acilis_tarihi") or bugun())
            if sayfa == "diger_hareketler" and r["tur"] in GIDER_TURLERI - {"Banka masrafı", "Faiz gideri"} and not r.get("belge"):
                raise Hata("Bu giderin belgesini yükleyin.", {"belge": "Belge yüklenmeli."})
        if sayfa in ("odemeler", "virmanlar", "diger_hareketler"):
            _kasa_yeter(d, sayfa, r)
        neden = None if k["rol"] == "yonetici" else onay_nedeni(d, sayfa, r)
        kol = [a["ad"] for a in sema.db_alanlari(sayfa)]
        c = d.execute(f"INSERT INTO {sayfa}({','.join(kol)},onay,olusturan,olusturma) VALUES({','.join('?' * (len(kol) + 3))})",
                      [*(r.get(x) for x in kol), "bekliyor" if neden else "onayli", k["id"], damga()])
        id = c.lastrowid
        if sema.SAYFALAR[sayfa].get("onek"):
            d.execute(f"UPDATE {sayfa} SET kod=? WHERE id=?", (f"{sema.SAYFALAR[sayfa]['onek']}-{id:04d}", id))
        if neden:
            d.execute("INSERT INTO talepler(tur,sayfa,kayit_id,neden,isteyen,zaman) VALUES('onay',?,?,?,?,?)", (sayfa, id, neden, k["id"], damga()))
        kaydet_islem(d, k["id"], "ekle", sayfa, id, {x: r.get(x) for x in kol if r.get(x) is not None}, ip)
        if sayfa == "siparisler" and r.get("teklif_id"):
            d.execute("UPDATE teklifler SET durum='Seçildi' WHERE id=?", (r["teklif_id"],))
        return id, neden


def _uygula(d, k, sayfa, id, gelen, ip, islem="duzelt"):
    eski = getir(d, sayfa, id)
    if not eski:
        raise Hata("Kayıt bulunamadı.", kod=404)
    if sayfa == "cekler" and eski["durum"] not in ("Verildi", "Portföyde") and set(gelen) & {"yon", "tutar", "cari_id", "tur"}:
        raise Hata("Bu çek işlem görmüş. Önce son çek hareketini geri alın.")
    r = dogrula(d, sayfa, gelen, eski)
    kol = [a["ad"] for a in sema.db_alanlari(sayfa) if a["ad"] != "kod"]
    fark = {x: [eski.get(x), r.get(x)] for x in kol if eski.get(x) != r.get(x)}
    if fark:
        d.execute(f"UPDATE {sayfa} SET {','.join(x + '=?' for x in fark)} WHERE id=?", [*(v[1] for v in fark.values()), id])
        kaydet_islem(d, k["id"], islem, sayfa, id, fark, ip)
    return fark


def _sil(d, k, sayfa, id, ip):
    eski = getir(d, sayfa, id)
    if not eski:
        raise Hata("Kayıt bulunamadı.", kod=404)
    for s, a in sema.BAGLI.get(sayfa, []):
        n = d.execute(f"SELECT COUNT(*) FROM {s} WHERE {a}=? AND silindi=0", (id,)).fetchone()[0]
        if n:
            raise Hata(f"Silinemez: '{sema.SAYFALAR[s]['baslik']}' sayfasında buna bağlı {n} kayıt var.")
    if sayfa == "cekler" and d.execute("SELECT 1 FROM cek_hareketleri WHERE cek_id=? AND silindi=0", (id,)).fetchone():
        raise Hata("Silinemez: çekin hareketleri var. Önce son hareketi geri alın.")
    if sayfa in ("hesaplar", "cariler", "siparisler", "alis_faturalari"):
        a = {"hesaplar": "hesap_id", "cariler": "cari_id", "siparisler": "siparis_id", "alis_faturalari": "fatura_id"}[sayfa]
        if d.execute(f"SELECT 1 FROM cek_hareketleri WHERE {a}=? AND silindi=0", (id,)).fetchone() or (
                sayfa == "hesaplar" and d.execute("SELECT 1 FROM ekstreler WHERE hesap_id=? AND silindi=0", (id,)).fetchone()):
            raise Hata("Silinemez: buna bağlı çek hareketi ya da ekstre var.")
    d.execute(f"UPDATE {sayfa} SET silindi=1 WHERE id=?", (id,))
    d.execute("UPDATE talepler SET durum='gecersiz' WHERE sayfa=? AND kayit_id=? AND durum='bekliyor'", (sayfa, id))
    kaydet_islem(d, k["id"], "sil", sayfa, id, {x: v for x, v in eski.items() if v is not None}, ip)


def degistir(d, k, sayfa, id, gelen, neden, ip=None):
    """Yönetici ise uygular, değilse düzeltme talebi açar."""
    with yaz(d):
        if k["rol"] == "yonetici":
            _uygula(d, k, sayfa, id, gelen, ip)
            return "uygulandi"
        eski = getir(d, sayfa, id)
        if not eski:
            raise Hata("Kayıt bulunamadı.", kod=404)
        if not (neden or "").strip():
            raise Hata("Düzeltme nedenini yazın.")
        izinli = {a["ad"] for a in sema.SAYFALAR[sayfa]["alanlar"] if not a.get("hesap") and not a.get("sanal")}
        gelen = {x: v for x, v in gelen.items() if x in izinli}
        r = dogrula(d, sayfa, gelen, eski)
        oneri = {x: r.get(x) for x in gelen if r.get(x) != eski.get(x)}
        if not oneri:
            raise Hata("Değişen bir şey yok.")
        _talep(d, k, "duzeltme", sayfa, id, neden, oneri, {x: eski.get(x) for x in oneri}, ip)
        return "talep"


def _talep(d, k, tur, sayfa, id, neden, oneri, eski, ip):
    d.execute("INSERT INTO talepler(tur,sayfa,kayit_id,oneri,eski,neden,isteyen,zaman) VALUES(?,?,?,?,?,?,?,?)",
              (tur, sayfa, id, json.dumps(oneri, ensure_ascii=False), json.dumps(eski, ensure_ascii=False), neden.strip()[:1000], k["id"], damga()))
    kaydet_islem(d, k["id"], "talep_" + tur, sayfa, id, {"neden": neden, "oneri": oneri}, ip)


def sil(d, k, sayfa, id, neden, ip=None):
    with yaz(d):
        if k["rol"] == "yonetici":
            _sil(d, k, sayfa, id, ip)
            return "uygulandi"
        if not getir(d, sayfa, id):
            raise Hata("Kayıt bulunamadı.", kod=404)
        if not (neden or "").strip():
            raise Hata("Silme nedenini yazın.")
        if d.execute("SELECT 1 FROM talepler WHERE tur='silme' AND sayfa=? AND kayit_id=? AND durum='bekliyor'", (sayfa, id)).fetchone():
            raise Hata("Bu kayıt için zaten bekleyen bir silme talebi var.")
        _talep(d, k, "silme", sayfa, id, neden, None, None, ip)
        return "talep"


def tamamla(d, k, sayfa, id, gelen, ip=None):
    """Boş kalan belge/bağlantı alanlarını doldurur. Dolu alanı değiştirmez."""
    with yaz(d):
        eski = getir(d, sayfa, id)
        if not eski:
            raise Hata("Kayıt bulunamadı.", kod=404)
        izin = set(sema.TAMAMLANABILIR.get(sayfa, []))
        if sayfa in TARIH_ALANI and any((sema.alan(sayfa, x) or {}).get("tip") == "ref" for x in gelen):
            _donem(d, k, eski[TARIH_ALANI[sayfa]])
        kesiliyor = sayfa == "satis_faturalari" and eski["durum"] == "Kesilecek" and gelen.get("durum") == "Kesildi"
        if kesiliyor:
            izin |= {"durum", "tarih"}
            _donem(d, k, gelen.get("tarih") or eski["tarih"])
        for x in gelen:
            if x not in izin or (eski.get(x) is not None and not (kesiliyor and x in ("durum", "tarih"))):
                raise Hata("Bu alan dolu. Değiştirmek için düzeltme talebi açılmalı.")
        return _uygula(d, k, sayfa, id, gelen, ip, "tamamla")


def karar(d, k, tid, kabul, notu, ip=None):
    with yaz(d):
        t = d.execute("SELECT * FROM talepler WHERE id=?", (tid,)).fetchone()
        if not t or t["durum"] != "bekliyor":
            raise Hata("Bu talep zaten sonuçlanmış.")
        if t["tur"] == "onay":
            if not getir(d, t["sayfa"], t["kayit_id"]):
                raise Hata("Kayıt bulunamadı.", kod=404)
            d.execute(f"UPDATE {t['sayfa']} SET onay=? WHERE id=?", ("onayli" if kabul else "red", t["kayit_id"]))
        elif kabul and t["tur"] == "duzeltme":
            simdiki, eski = getir(d, t["sayfa"], t["kayit_id"]) or {}, json.loads(t["eski"])
            if any(simdiki.get(x) != v for x, v in eski.items()):
                raise Hata("Kayıt, talepten sonra değişmiş. Talebi reddedip yenisini isteyin.")
            _uygula(d, k, t["sayfa"], t["kayit_id"], json.loads(t["oneri"]), ip)
        elif kabul:
            _sil(d, k, t["sayfa"], t["kayit_id"], ip)
        d.execute("UPDATE talepler SET durum=?, karar_veren=?, karar_zamani=?, karar_notu=? WHERE id=?", ("onaylandi" if kabul else "reddedildi", k["id"], damga(), notu, tid))
        kaydet_islem(d, k["id"], "onayla" if kabul else "reddet", t["sayfa"], t["kayit_id"], {"talep": tid, "tur": t["tur"], "not": notu}, ip)


# --- çek hareketleri ---------------------------------------------------------
CEK_GECIS = {
    ("Portföyde", "Ciro et"): "Ciro edildi", ("Portföyde", "Tahsil edildi"): "Tahsil edildi", ("Portföyde", "Karşılıksız"): "Karşılıksız", ("Portföyde", "İade et"): "İade edildi",
    ("Ciro edildi", "Ödendi (kapandı)"): "Ciro kapandı", ("Ciro edildi", "Karşılıksız"): "Karşılıksız",
    ("Verildi", "Ödendi (kapandı)"): "Ödendi", ("Verildi", "Karşılıksız"): "Karşılıksız", ("Verildi", "İade al"): "İade alındı",
}


def cek_islem(d, k, cek_id, g, ip=None):
    with yaz(d):
        c = getir(d, "cekler", cek_id)
        if not c:
            raise Hata("Çek bulunamadı.", kod=404)
        yeni = CEK_GECIS.get((c["durum"], g.get("islem")))
        if not yeni:
            raise Hata(f"'{c['durum']}' durumundaki çekte bu işlem yapılamaz.")
        h = {}
        try:
            tarih = _deger({"tip": "tarih"}, g.get("tarih") or bugun())
        except ValueError as e:
            raise Hata(str(e))
        if tarih > bugun() or tarih < c["keside_tarihi"]:
            h["tarih"] = "Tarih, veriliş tarihi ile bugün arasında olmalı."
        son = d.execute("SELECT MAX(tarih) FROM cek_hareketleri WHERE cek_id=? AND silindi=0", (cek_id,)).fetchone()[0]
        if son and tarih < son:
            h["tarih"] = "Önceki çek hareketinden eski tarih olamaz."
        _donem(d, k, tarih)
        cari = hesap = sip = fat = None
        if c["onay"] != "onayli":
            raise Hata("Bu çek henüz yönetici onayı almadı.")
        if k["rol"] != "yonetici" and g["islem"] == "Ciro et" and _limit(d, c["tutar"]):
            raise Hata("Bu tutardaki çekin cirosunu yönetici işlemeli.")
        if k["rol"] != "yonetici" and g["islem"] in ("Karşılıksız", "İade et", "İade al") and not g.get("belge_id"):
            h["belge_id"] = "Banka şerhini ya da imzalı teslim tutanağını yükleyin."
        if g["islem"] == "Ciro et":
            cari = g.get("cari_id")
            if not cari or not getir(d, "cariler", cari):
                h["cari_id"] = "Kime ciro edildiğini seçin."
            sip, fat = g.get("siparis_id") or None, g.get("fatura_id") or None
            _cari_uyumu(d, dict(cari_id=cari, siparis_id=sip, fatura_id=fat), h, ("siparis_id", "siparisler"), ("fatura_id", "alis_faturalari"))
        if yeni in ("Tahsil edildi", "Ödendi"):
            hesap = g.get("hesap_id") or c.get("hesap_id")
            x = hesap and getir(d, "hesaplar", hesap)
            if not x or x["onay"] != "onayli" or x["tur"] == "Kredi Kartı" or x["para_birimi"] != "TL" or (yeni == "Ödendi" and x["tur"] != "Banka"):
                h["hesap_id"] = "Kendi çek ve senedimizin ödemesi için TL banka hesabı seçin." if yeni == "Ödendi" else "TL kasa ya da banka hesabı seçin."
            if not g.get("belge_id"):
                h["belge_id"] = "Banka dekontunu ya da makbuzu yükleyin."
        if g.get("belge_id") and not d.execute("SELECT 1 FROM belgeler WHERE id=?", (g["belge_id"],)).fetchone():
            h["belge_id"] = "Belge bulunamadı."
        if h:
            raise Hata("İşaretli alanları doldurun.", h)
        d.execute("INSERT INTO cek_hareketleri(cek_id,tarih,islem,onceki,cari_id,hesap_id,siparis_id,fatura_id,belge_id,aciklama,olusturan,olusturma) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (cek_id, tarih, g["islem"], c["durum"], cari, hesap, sip, fat, g.get("belge_id"), (g.get("aciklama") or "")[:500], k["id"], damga()))
        d.execute("UPDATE cekler SET durum=? WHERE id=?", (yeni, cek_id))
        kaydet_islem(d, k["id"], "cek_islem", "cekler", cek_id, {"islem": g["islem"], "durum": [c["durum"], yeni], "cari": cari, "hesap": hesap, "tarih": tarih}, ip)
        return yeni


def cek_geri_al(d, k, cek_id, ip=None):
    with yaz(d):
        r = d.execute("SELECT * FROM cek_hareketleri WHERE cek_id=? AND silindi=0 ORDER BY id DESC LIMIT 1", (cek_id,)).fetchone()
        if not r:
            raise Hata("Geri alınacak hareket yok.")
        d.execute("UPDATE cek_hareketleri SET silindi=1 WHERE id=?", (r["id"],))
        d.execute("UPDATE cekler SET durum=? WHERE id=?", (r["onceki"], cek_id))
        kaydet_islem(d, k["id"], "cek_geri_al", "cekler", cek_id, {"islem": r["islem"]}, ip)


def siparis_kapat(d, k, sid, ip=None):
    from .muhasebe import siparis_durumu
    with yaz(d):
        s = getir(d, "siparisler", sid)
        if not s or s["durum"] != "Açık":
            raise Hata("Sipariş açık değil.")
        x = siparis_durumu(d).get(sid, {})
        eksik = []
        if not s["sozlesme"] and not (s["ana_siparis_id"] and getir(d, "siparisler", s["ana_siparis_id"], True)["sozlesme"]):
            eksik.append("sözleşme yüklenmemiş")
        if not x.get("faturalanan"):
            eksik.append("fatura ya da fiş girilmemiş")
        if abs(x.get("odenen", 0) - x.get("fatura_toplam", 0)) > 100:  # 1 TL'ye kadar kuruş farkı engel değil
            eksik.append(f"ödenen ({x.get('odenen', 0) / 100:,.2f}) ile fatura toplamı ({x.get('fatura_toplam', 0) / 100:,.2f}) eşit değil")
        if eksik:
            raise Hata("Hesap kapatılamaz: " + ", ".join(eksik) + ".")
        d.execute("UPDATE siparisler SET durum='Hesap Kapandı' WHERE id=?", (sid,))
        kaydet_islem(d, k["id"], "hesap_kapat", "siparisler", sid, x, ip)


def taksit_olustur(d, k, g, ip=None):
    """Toplam tutarı eşit taksitlere böler, kuruş farkını son taksite yazar."""
    try:
        n, toplam, ilk = int(g["adet"]), int(g["toplam"]), date.fromisoformat(g["ilk_vade"])
    except (KeyError, ValueError, TypeError):
        raise Hata("Toplam tutar, taksit sayısı ve ilk vade yazılmalı.")
    if not 1 <= n <= 120 or toplam < n:
        raise Hata("Taksit sayısı 1 ile 120 arasında olmalı.")
    with yaz(d):
        for i in range(n):
            ay = ilk.month - 1 + i
            yil, ay = ilk.year + ay // 12, ay % 12 + 1
            gun = ilk.day
            while True:
                try:
                    v = date(yil, ay, gun)
                    break
                except ValueError:
                    gun -= 1
            t = toplam // n + (toplam % n if i == n - 1 else 0)
            ekle(d, k, "taksitler", dict(yon=g.get("yon"), proje_id=g.get("proje_id"), cari_id=g.get("cari_id"), sira=f"{i + 1}/{n}", vade=v.isoformat(), tutar=t,
                                         yontem=g.get("yontem"), aciklama=g.get("aciklama"), sozlesme=g.get("sozlesme"), satis_fatura_id=g.get("satis_fatura_id"), alis_fatura_id=g.get("alis_fatura_id")), ip)
    return n

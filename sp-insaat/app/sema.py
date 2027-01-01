"""Sayfa (tablo) tanımları. Ekran, doğrulama, veritabanı ve Excel çıktısı bu tek tanımdan türer.

Alan tipleri: metin, uzun, para (kuruş, tam sayı), fiyat (4 haneli ondalık), sayi, oran, tarih,
secim, ref, dosya. hesap=True olan alanları sunucu hesaplar, sanal=True olanlar yalnızca listede görünür.
"""
from __future__ import annotations

SISTEM_ALANLARI = {
    "onay": "TEXT NOT NULL DEFAULT 'onayli'",
    "olusturan": "INTEGER",
    "olusturma": "TEXT",
    "silindi": "INTEGER NOT NULL DEFAULT 0",
}
SQL_TIP = {"para": "INTEGER", "fiyat": "REAL", "sayi": "REAL", "oran": "REAL", "ref": "INTEGER", "dosya": "INTEGER"}


def A(ad, baslik, tip="metin", gen=130, **k):
    return dict(ad=ad, baslik=baslik, tip=tip, gen=gen, **k)


TUR = ["Mal", "Hizmet"]
KDV = ["20", "10", "1", "0"]
TEVKIFAT = ["Yok", "2/10", "3/10", "4/10", "5/10", "7/10", "9/10", "10/10"]
PB = ["TL", "USD", "EUR"]
BIRIM = ["Adet", "m²", "m³", "m", "kg", "Ton", "Torba", "Paket", "Takım", "Saat", "Gün", "Ay", "Daire", "Nokta", "Götürü"]
EH = ["Evet", "Hayır"]


def proje(**k):
    return A("proje_id", "Proje (Şantiye)", "ref", 170, ref="projeler", **k)


def para_kur():
    return [
        A("para_birimi", "Para Birimi", "secim", 90, secenek=PB, vars="TL", ipucu="Döviz ise USD ya da EUR seçin."),
        A("kur", "Kur", "fiyat", 80, ipucu="Yalnızca döviz işlemlerde doldurun. TL için boş bırakın."),
    ]


def fatura_tutar():
    return [
        A("matrah", "KDV Hariç Tutar", "para", 140, ipucu="Örnek: 12.500,50   Excel gibi =1000*12 de yazabilirsiniz. Fişte yalnızca KDV dahil tutar varsa boş bırakın."),
        A("brut", "KDV Dahil Tutar", "para", 140, ipucu="Fişteki genel toplam. Yazarsanız KDV hariç tutar kendiliğinden hesaplanır, kuruşu tutar."),
        A("kdv_orani", "KDV %", "secim", 75, secenek=KDV, vars="20", zorunlu=True),
        A("tevkifat", "KDV Tevkifatı", "secim", 110, secenek=TEVKIFAT, vars="Yok", ipucu="Faturada tevkifat yazıyorsa oranını seçin."),
        A("stopaj_orani", "Stopaj %", "oran", 85, ipucu="Yıllara yaygın inşaat ya da serbest meslek kesintisi varsa."),
        A("kdv_tutari", "KDV Tutarı", "para", 120, hesap=True),
        A("toplam", "Ödenecek Toplam", "para", 140, hesap=True),
        *para_kur(),
        A("toplam_tl", "Toplam (TL)", "para", 140, hesap=True),
    ]


SAYFALAR: dict[str, dict] = {}


def S(ad, baslik, grup, alanlar, **k):
    SAYFALAR[ad] = dict(ad=ad, baslik=baslik, grup=grup, alanlar=alanlar, **k)


S("projeler", "Projeler", "Tanımlar", [
    A("kod", "Proje Kodu", gen=100, hesap=True),
    A("ad", "Proje Adı", gen=220, zorunlu=True, ipucu="Şantiyenin adı."),
    A("sinif", "Proje Kime Ait?", "secim", 190, zorunlu=True, secenek=["SP İnşaat (kendi projemiz)", "3. Taraf (müşteri projesi)"],
      ipucu="Muhasebe buna göre ayrılır: kendi projemizin maliyeti stokta birikir, müşteri projesinde kâr anında hesaplanır."),
    A("musteri_id", "Müşteri (Fatura Kesilecek)", "ref", 200, ref="cariler", ipucu="3. taraf projede zorunlu."),
    A("kar_modeli", "Kâr Modeli", "secim", 170, secenek=["Maliyet + kâr %", "Sabit fiyat", "Birebir (kârsız)"], vars="Maliyet + kâr %"),
    A("kar_orani", "Varsayılan Kâr %", "oran", 110),
    A("sozlesme_bedeli", "Sözleşme Bedeli", "para", 140),
    A("butce", "Toplam Bütçe", "para", 140),
    A("il_ilce", "İl / İlçe", gen=140), A("adres", "Adres", "uzun", 200), A("ada_parsel", "Ada / Parsel", gen=100),
    A("baslangic", "Başlangıç", "tarih", 105), A("bitis_plan", "Planlanan Bitiş", "tarih", 120),
    A("durum", "Durum", "secim", 120, secenek=["Planlama", "Devam ediyor", "Durduruldu", "Tamamlandı"], vars="Devam ediyor"),
    A("tamamlanma", "Tamamlanma Tarihi", "tarih", 130, ipucu="Kendi projemiz bitince doldurulur; biriken maliyet o tarihte kâr/zarara geçer."),
    A("sozlesme", "Ana Sözleşme", "dosya", 120), A("notlar", "Notlar", "uzun", 200),
], etiket="ad", onek="PRJ")

S("proje_kisileri", "Proje Sahipleri", "Tanımlar", [
    proje(zorunlu=True), A("ad", "Adı Soyadı", gen=180, zorunlu=True),
    A("rol", "Görevi", "secim", 150, secenek=["Proje sahibi", "Ortak", "Mimar", "Şantiye şefi", "Muhasebeci", "Diğer"], vars="Proje sahibi"),
    A("telefon", "Telefon", gen=130), A("eposta", "E-posta", gen=200),
    A("bildir_cek", "Çek/Senet Hatırlat", "secim", 140, secenek=EH, vars="Hayır", ipucu="Evet ise, keşidecisi proje sahibi olan çek ve senetlerin vadesi bu kişiye e-posta ile hatırlatılır."),
    A("bildir_taksit", "Taksit Hatırlat", "secim", 130, secenek=EH, vars="Hayır"),
    A("notlar", "Notlar", "uzun", 200),
], etiket="ad")

S("cariler", "Cari Hesap Kartları", "Tanımlar", [
    A("kod", "Cari Kodu", gen=100, hesap=True),
    A("unvan", "Ünvan / Ad Soyad", gen=240, zorunlu=True),
    A("tip", "Cari Tipi", "secim", 130, zorunlu=True, secenek=["Müşteri", "Tedarikçi", "Taşeron", "Nalbur", "Personel", "Ortak", "Diğer"]),
    A("vergi_no", "Vergi No / TCKN", gen=130), A("vergi_dairesi", "Vergi Dairesi", gen=130),
    A("yetkili", "Yetkili Kişi", gen=150), A("telefon", "Telefon", gen=130), A("eposta", "E-posta", gen=190),
    A("il_ilce", "İl / İlçe", gen=130), A("adres", "Adres", "uzun", 200),
    A("banka", "Banka", gen=130), A("iban", "IBAN", gen=250, ipucu="TR ile başlayan 26 hane. Yanlış yazılırsa sistem kabul etmez."),
    A("vade_gun", "Vade (gün)", "sayi", 90), A("risk_limiti", "Risk Limiti", "para", 120),
    A("efatura", "e-Fatura Mükellefi", "secim", 130, secenek=EH),
    A("acilis_tarihi", "Devir Tarihi", "tarih", 110),
    A("acilis_bakiye", "Devir Bakiyesi", "para", 130, ipucu="Artı: bize borçlu. Eksi: biz borçluyuz."),
    A("notlar", "Notlar", "uzun", 200), A("bakiye", "Güncel Bakiye", "para", 140, sanal=True),
], etiket="unvan", onek="CAR")

S("hesaplar", "Kasa / Banka / Kart", "Tanımlar", [
    A("ad", "Hesap Adı", gen=200, zorunlu=True), A("tur", "Türü", "secim", 120, zorunlu=True, secenek=["Kasa", "Banka", "Kredi Kartı"]),
    A("para_birimi", "Para Birimi", "secim", 90, secenek=PB, vars="TL", zorunlu=True),
    A("banka", "Banka", gen=140), A("iban", "IBAN", gen=250), A("kart_son4", "Kart Son 4 Hane", gen=110),
    A("kesim_gunu", "Hesap Kesim Günü", "sayi", 120), A("son_odeme_gunu", "Son Ödeme Günü", "sayi", 120), A("limit_tutar", "Kart Limiti", "para", 120),
    A("acilis_tarihi", "Açılış Tarihi", "tarih", 110), A("acilis_bakiye", "Açılış Bakiyesi", "para", 130, ipucu="Kredi kartında mevcut borç eksi yazılır."),
    A("acilis_kuru", "Açılış Kuru", "fiyat", 100, ipucu="Yalnızca döviz hesabında: açılış günündeki TL kuru."),
    A("bakiye", "Güncel Bakiye", "para", 140, sanal=True),
], etiket="ad")

S("is_kalemleri", "İş Kalemleri (A'dan Z'ye)", "Satın Alma", [
    proje(zorunlu=True), A("asama", "Aşama", gen=170, zorunlu=True), A("kalem", "İş Kalemi", gen=240, zorunlu=True),
    A("tur", "Mal mı Hizmet mi?", "secim", 130, secenek=["Mal", "Hizmet", "Mal + Hizmet"], zorunlu=True),
    A("tedarik", "Kim Alıyor?", "secim", 190, secenek=["Belirlenmedi", "Biz alıyoruz (kârlı)", "Aracıyız (birebir fatura)", "Müşteri kendi alıyor", "Kapsam dışı"], vars="Belirlenmedi", zorunlu=True),
    A("miktar", "Miktar", "sayi", 90), A("birim", "Birim", "secim", 85, secenek=BIRIM), A("butce", "Bütçe", "para", 130),
    A("baslangic", "Başlangıç", "tarih", 105), A("bitis", "Bitiş", "tarih", 105),
    A("durum", "Durum", "secim", 120, secenek=["Başlamadı", "Teklif toplanıyor", "Sipariş verildi", "Devam ediyor", "Bitti"], vars="Başlamadı"),
    A("notlar", "Notlar", "uzun", 200), A("alinan", "Gerçekleşen Alış", "para", 140, sanal=True),
], etiket="kalem")

S("teklifler", "Teklifler", "Satın Alma", [
    proje(zorunlu=True), A("kalem_id", "İş Kalemi", "ref", 200, ref="is_kalemleri", proje_suz=True),
    A("cari_id", "Teklif Veren", "ref", 200, ref="cariler", zorunlu=True), A("tarih", "Teklif Tarihi", "tarih", 105, zorunlu=True, vars="bugun"),
    A("tur", "Mal mı Hizmet mi?", "secim", 130, secenek=TUR, zorunlu=True), A("aciklama", "Malzeme / İş Tanımı", gen=240, zorunlu=True),
    A("miktar", "Miktar", "sayi", 90, zorunlu=True), A("birim", "Birim", "secim", 85, secenek=BIRIM, zorunlu=True),
    A("birim_fiyat", "Birim Fiyat (KDV hariç)", "fiyat", 150, zorunlu=True), A("tutar", "Tutar", "para", 130, hesap=True),
    *para_kur(), A("vade_gun", "Vade (gün)", "sayi", 90), A("gecerlilik", "Geçerlilik", "tarih", 105),
    A("dosya", "Teklif Belgesi", "dosya", 120), A("durum", "Durum", "secim", 120, secenek=["Alındı", "Seçildi", "Elendi"], vars="Alındı"),
    A("secim_nedeni", "Seçim Nedeni", "uzun", 220, ipucu="En ucuz teklif seçilmediyse nedenini yazın."),
], etiket="aciklama")

S("siparisler", "Siparişler / Sözleşmeler", "Satın Alma", [
    A("kod", "Sipariş No", gen=100, hesap=True), proje(zorunlu=True), A("kalem_id", "İş Kalemi", "ref", 200, ref="is_kalemleri", proje_suz=True),
    A("cari_id", "Kimden Alınıyor?", "ref", 200, ref="cariler", zorunlu=True), A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"),
    A("tur", "Mal mı Hizmet mi?", "secim", 130, secenek=TUR, zorunlu=True, ipucu="İşçilik/uygulama ise Hizmet, malzeme ise Mal. İkisi birden ise iki ayrı satır girin."),
    A("aciklama", "Malzeme / İş Tanımı", gen=240, zorunlu=True),
    A("ana_siparis_id", "Bağlı Olduğu Sözleşme", "ref", 180, ref="siparisler", proje_suz=True, ipucu="Ek sipariş ise ana sözleşmenin sipariş numarasını seçin."),
    A("teklif_id", "Kabul Edilen Teklif", "ref", 180, ref="teklifler", proje_suz=True),
    A("miktar", "Miktar", "sayi", 90, zorunlu=True), A("birim", "Birim", "secim", 85, secenek=BIRIM, zorunlu=True),
    A("birim_fiyat", "Birim Fiyat (KDV hariç)", "fiyat", 150, zorunlu=True), A("tutar", "Alış Tutarı", "para", 130, hesap=True),
    *para_kur(), A("kar_orani", "Kâr %", "oran", 80, ipucu="Boş bırakılırsa projenin kâr oranı kullanılır. Birebir ise 0 yazın."),
    A("satis_tutar", "Müşteriye Satış Tutarı", "para", 160, hesap=True),
    A("teminat_orani", "Teminat Kesintisi %", "oran", 130), A("teminat_vade", "Teminat İade Tarihi", "tarih", 140, ipucu="Boşsa teslim tarihinden 12 ay sonrası kabul edilir."), A("termin", "Teslim / Bitiş", "tarih", 110),
    A("sozlesme", "Sözleşme Dosyası", "dosya", 130),
    A("durum", "Durum", "secim", 110, secenek=["Açık", "Hesap Kapandı", "İptal"], hesap=True),
    A("faturalanan", "Gelen Fatura", "para", 130, sanal=True), A("odenen", "Ödenen", "para", 130, sanal=True),
    A("belge_durumu", "Belge Durumu", gen=200, sanal=True),
], etiket="kod", etiket2="aciklama", onek="SIP")

S("hakedisler", "Taşeron Hakedişleri", "Satın Alma", [
    A("siparis_id", "Sözleşme / Sipariş", "ref", 180, ref="siparisler", zorunlu=True), A("no", "Hakediş No", "sayi", 90, zorunlu=True),
    A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"), A("donem", "Dönem", gen=120),
    A("ilerleme", "Kümülatif İlerleme %", "oran", 140, zorunlu=True), A("tutar", "Bu Hakediş Tutarı", "para", 150, zorunlu=True),
    A("teminat", "Teminat Kesintisi", "para", 130, hesap=True), A("avans", "Avans Mahsubu", "para", 130), A("diger_kesinti", "Diğer Kesinti", "para", 120),
    A("net", "Net Ödenecek", "para", 140, hesap=True), A("dosya", "İmzalı Hakediş", "dosya", 120), A("aciklama", "Açıklama", "uzun", 200),
], etiket="no")

S("alis_faturalari", "Alış Faturaları / Fişler", "Finans", [
    A("tarih", "Belge Tarihi", "tarih", 105, zorunlu=True, vars="bugun"), proje(ipucu="Şantiyeye ait değilse boş bırakın; merkez (genel) gideri sayılır."),
    A("cari_id", "Kimden Alındı?", "ref", 200, ref="cariler", zorunlu=True),
    A("siparis_id", "Sipariş / Sözleşme", "ref", 180, ref="siparisler", proje_suz=True),
    A("belge_turu", "Belge Türü", "secim", 130, secenek=["e-Fatura", "e-Arşiv", "Fatura", "Fiş", "Serbest meslek makb.", "Gider pusulası", "İade"], zorunlu=True, vars="e-Fatura"),
    A("belge_no", "Belge No", gen=150, zorunlu=True), A("tur", "Mal mı Hizmet mi?", "secim", 130, secenek=TUR, zorunlu=True),
    A("aciklama", "Açıklama", gen=220, zorunlu=True), A("miktar", "Miktar", "sayi", 90), A("birim", "Birim", "secim", 85, secenek=BIRIM),
    *fatura_tutar(), A("vade", "Son Ödeme (Vade)", "tarih", 125),
    A("yansit", "Müşteriye Yansıtılacak mı?", "secim", 170, secenek=EH, vars="Evet"),
    A("dosya", "Fatura / Fiş Dosyası", "dosya", 140, zorunlu=True),
    A("irsaliye", "İrsaliye / Teslim Belgesi", "dosya", 160), A("teslim_alan", "Şantiyede Teslim Alan", gen=160),
    A("odenen", "Ödenen", "para", 130, sanal=True), A("kalan", "Kalan", "para", 130, sanal=True),
], etiket="belge_no", etiket2="aciklama")

S("satis_faturalari", "Satış Faturaları", "Finans", [
    A("tarih", "Fatura Tarihi", "tarih", 105, zorunlu=True, vars="bugun"), proje(zorunlu=True), A("cari_id", "Müşteri", "ref", 200, ref="cariler", zorunlu=True),
    A("siparis_id", "İlgili Alış Siparişi", "ref", 180, ref="siparisler", proje_suz=True), A("alis_fatura_id", "İlgili Alış Faturası", "ref", 180, ref="alis_faturalari", proje_suz=True),
    A("durum", "Durum", "secim", 110, secenek=["Kesildi", "Kesilecek"], vars="Kesildi", zorunlu=True, ipucu="Kesilecek: hazırlık. Hesaplara ancak Kesildi olunca işlenir."),
    A("belge_turu", "Belge Türü", "secim", 110, secenek=["Fatura", "İade"], vars="Fatura", ipucu="Müşteri malı geri verdiyse İade seçin, tutarı artı yazın."),
    A("belge_no", "Fatura No", gen=150), A("tur", "Mal mı Hizmet mi?", "secim", 130, secenek=TUR, zorunlu=True), A("aciklama", "Açıklama", gen=220, zorunlu=True),
    *fatura_tutar(), A("proje_payi", "Projedeki Payı %", "oran", 130, ipucu="Yalnızca kendi projemizde: satılan dairenin inşaat içindeki payı. Kâr, yalnızca satılan bölümün maliyetiyle hesaplanır."), A("vade", "Tahsilat Vadesi", "tarih", 125), A("dosya", "Fatura Dosyası", "dosya", 130),
    A("odenen", "Tahsil Edilen", "para", 130, sanal=True), A("kalan", "Kalan", "para", 130, sanal=True),
], etiket="belge_no", etiket2="aciklama")

S("odemeler", "Ödemeler (Çıkan Para)", "Finans", [
    A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"), proje(), A("cari_id", "Kime Ödendi?", "ref", 200, ref="cariler", zorunlu=True),
    A("yontem", "Ödeme Şekli", "secim", 130, secenek=["Havale/EFT", "Nakit", "Kredi Kartı", "Çek / Senet"], zorunlu=True, ipucu="Nakit (elden) ödeme yönetici onayına gider. Çek / Senet seçerseniz Çek sayfası açılır."),
    A("hesap_id", "Hangi Hesaptan?", "ref", 180, ref="hesaplar", zorunlu=True),
    A("tutar", "Tutar", "para", 130, zorunlu=True), *para_kur(), A("tutar_tl", "Tutar (TL)", "para", 130, hesap=True),
    A("taksit_sayisi", "Kart Taksit Sayısı", "sayi", 120, ipucu="Karttan taksitle çekildiyse taksit sayısı."),
    A("siparis_id", "Sipariş / Sözleşme", "ref", 180, ref="siparisler", proje_suz=True, ipucu="Faturası henüz gelmediyse (avans) mutlaka siparişi seçin."),
    A("fatura_id", "Hangi Faturanın Ödemesi?", "ref", 190, ref="alis_faturalari", proje_suz=True), A("taksit_id", "Hangi Taksit?", "ref", 150, ref="taksitler"),
    A("dekont", "Dekont / Makbuz", "dosya", 130, zorunlu=True), A("aciklama", "Açıklama", gen=220),
], etiket="aciklama")

S("tahsilatlar", "Tahsilatlar (Gelen Para)", "Finans", [
    A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"), proje(), A("cari_id", "Kimden Alındı?", "ref", 200, ref="cariler", zorunlu=True),
    A("yontem", "Tahsilat Şekli", "secim", 130, secenek=["Havale/EFT", "Nakit", "Kredi Kartı", "Çek / Senet"], zorunlu=True),
    A("hesap_id", "Hangi Hesaba?", "ref", 180, ref="hesaplar", zorunlu=True),
    A("tutar", "Tutar", "para", 130, zorunlu=True), *para_kur(), A("tutar_tl", "Tutar (TL)", "para", 130, hesap=True),
    A("fatura_id", "Hangi Satış Faturası?", "ref", 190, ref="satis_faturalari", proje_suz=True), A("taksit_id", "Hangi Taksit?", "ref", 150, ref="taksitler"),
    A("dekont", "Dekont / Makbuz", "dosya", 130, zorunlu=True), A("aciklama", "Açıklama", gen=220),
], etiket="aciklama")

S("cekler", "Çek ve Senetler", "Finans", [
    A("tur", "Çek mi Senet mi?", "secim", 120, secenek=["Çek", "Senet"], vars="Çek", zorunlu=True),
    A("yon", "Yönü", "secim", 150, secenek=["Verilen (biz keşide ettik)", "Alınan (müşteriden)"], zorunlu=True, ipucu="Kendi çekimizse Verilen. Müşteriden aldığımız ya da ciro edeceğimiz çekse Alınan."),
    A("kesideci_tipi", "Keşideci Kim?", "secim", 150, secenek=["SP İnşaat", "Proje sahibi", "Üçüncü kişi"], zorunlu=True, ipucu="Proje sahibi seçilirse vadesi proje sahibine de e-posta ile hatırlatılır."),
    A("kesideci_ad", "Keşideci Adı", gen=180), proje(), A("cari_id", "Kime Verildi / Kimden Alındı?", "ref", 220, ref="cariler", zorunlu=True),
    A("seri_no", "Seri No", gen=120, zorunlu=True), A("banka", "Banka", gen=130), A("sube", "Şube", gen=110),
    A("hesap_id", "Bizim Banka Hesabımız", "ref", 180, ref="hesaplar", ipucu="Kendi çekimizde, çekin bağlı olduğu hesap."),
    A("keside_tarihi", "Veriliş / Alınış Tarihi", "tarih", 150, zorunlu=True, vars="bugun"), A("vade", "Vade", "tarih", 105, zorunlu=True), A("tutar", "Tutar (TL)", "para", 130, zorunlu=True),
    A("siparis_id", "Sipariş / Sözleşme", "ref", 180, ref="siparisler", proje_suz=True), A("alis_fatura_id", "Alış Faturası", "ref", 170, ref="alis_faturalari", proje_suz=True),
    A("satis_fatura_id", "Satış Faturası", "ref", 170, ref="satis_faturalari", proje_suz=True), A("taksit_id", "Taksit", "ref", 130, ref="taksitler"),
    A("gorsel", "Çek Görüntüsü", "dosya", 120, zorunlu=True), A("durum", "Durum", gen=130, hesap=True), A("aciklama", "Açıklama", gen=200),
], etiket="seri_no")

S("taksitler", "Taksitler", "Finans", [
    A("yon", "Yönü", "secim", 150, secenek=["Alacağımız", "Borcumuz"], zorunlu=True), proje(), A("cari_id", "Cari", "ref", 200, ref="cariler", zorunlu=True),
    A("sira", "Taksit No", gen=90), A("satis_fatura_id", "Satış Faturası", "ref", 170, ref="satis_faturalari", proje_suz=True, ipucu="Taksit kesilmiş bir faturaya aitse seçin; yoksa alacak iki kez sayılır."),
    A("alis_fatura_id", "Alış Faturası", "ref", 170, ref="alis_faturalari", proje_suz=True), A("vade", "Vade", "tarih", 105, zorunlu=True), A("tutar", "Tutar (TL)", "para", 130, zorunlu=True),
    A("yontem", "Ödeme Şekli", "secim", 120, secenek=["Nakit", "Havale/EFT", "Çek / Senet", "Kredi Kartı"], vars="Nakit"), A("aciklama", "Açıklama", gen=220),
    A("sozlesme", "Ödeme Planı Belgesi", "dosya", 140), A("odenen", "Ödenen", "para", 130, sanal=True), A("kalan", "Kalan", "para", 130, sanal=True),
], etiket="sira", etiket2="aciklama")

S("diger_hareketler", "Diğer Gelir / Gider", "Finans", [
    A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"),
    A("tur", "Türü", "secim", 190, zorunlu=True, secenek=["Banka masrafı", "Faiz gideri", "Maaş", "SGK", "Vergi ödemesi", "Kira", "Diğer gider", "Ortağa ödenen", "Kredi anapara ödemesi", "Kredi girişi", "Faiz geliri", "Diğer gelir", "Ortaktan gelen"]),
    A("hesap_id", "Hesap", "ref", 180, ref="hesaplar", zorunlu=True), A("tutar", "Tutar", "para", 130, zorunlu=True), *para_kur(), A("tutar_tl", "Tutar (TL)", "para", 130, hesap=True),
    proje(), A("aciklama", "Açıklama", gen=240, zorunlu=True), A("belge", "Belge", "dosya", 120),
], etiket="aciklama")

S("virmanlar", "Hesaplar Arası Aktarım", "Finans", [
    A("tarih", "Tarih", "tarih", 105, zorunlu=True, vars="bugun"), A("kaynak_id", "Çıkan Hesap", "ref", 190, ref="hesaplar", zorunlu=True), A("hedef_id", "Giren Hesap", "ref", 190, ref="hesaplar", zorunlu=True),
    A("tutar", "Çıkan Tutar", "para", 130, zorunlu=True), A("hedef_tutar", "Giren Tutar (farklıysa)", "para", 160, ipucu="Yalnızca döviz alış satışında doldurun."),
    A("kur", "Kur", "fiyat", 80, ipucu="İki hesap da dövizse TL karşılığı için."),
    A("dekont", "Dekont", "dosya", 120, zorunlu=True), A("aciklama", "Açıklama", gen=220),
], etiket="aciklama")

S("kasa_sayimlari", "Kasa Sayımı", "Denetim", [
    A("tarih", "Sayım Tarihi", "tarih", 110, zorunlu=True, vars="bugun"), A("hesap_id", "Kasa", "ref", 180, ref="hesaplar", zorunlu=True),
    A("sayilan", "Sayılan Para", "para", 130, zorunlu=True, ipucu="Kasadaki parayı sayın ve çıkan tutarı yazın."),
    A("tutanak", "Sayım Tutanağı / Fotoğraf", "dosya", 170, zorunlu=True), A("aciklama", "Açıklama", gen=240),
], etiket="tarih")

BAGLI = {}  # ref edilen sayfa -> [(sayfa, alan)]
for _s, _t in SAYFALAR.items():
    for _a in _t["alanlar"]:
        if _a["tip"] == "ref":
            BAGLI.setdefault(_a["ref"], []).append((_s, _a["ad"]))

# Boşken sonradan doldurulabilen alanlar: eksik belge tamamlamak "düzeltme" sayılmaz.
TAMAMLANABILIR = {
    "siparisler": ["sozlesme"], "teklifler": ["dosya"], "hakedisler": ["dosya"], "satis_faturalari": ["belge_no", "dosya", "vade", "proje_payi"],
    "odemeler": ["fatura_id", "taksit_id"], "tahsilatlar": ["fatura_id", "taksit_id"], "projeler": ["sozlesme"], "taksitler": ["sozlesme", "satis_fatura_id", "alis_fatura_id"],
    "cekler": ["alis_fatura_id", "satis_fatura_id", "taksit_id"], "diger_hareketler": ["belge"], "alis_faturalari": ["siparis_id", "irsaliye", "teslim_alan"],
}

RAPORLAR = {
    "cari_bakiye": ("Cari Bakiyeler", False), "cari_ekstre": ("Cari Hesap Ekstresi", False), "vade": ("Vade Takvimi", False),
    "eksik_belge": ("Eksik Belgeler", False), "teklif_karsilastirma": ("Teklif Karşılaştırma", False),
    "mizan": ("Mizan", True), "kar_zarar": ("Aylık Kâr / Zarar", True), "proje_ozet": ("Proje Kârlılığı", True),
    "siparis_kar": ("Alım Satım Farkı", True), "nakit_akis": ("Nakit Akış Tahmini", True), "yevmiye": ("Yevmiye Dökümü", True),
    "yaslandirma": ("Alacak / Borç Yaşlandırma", True), "kdv": ("Aylık KDV Özeti", True),
}


def alan(sayfa, ad):
    return next((a for a in SAYFALAR[sayfa]["alanlar"] if a["ad"] == ad), None)


def db_alanlari(sayfa):
    return [a for a in SAYFALAR[sayfa]["alanlar"] if not a.get("sanal")]

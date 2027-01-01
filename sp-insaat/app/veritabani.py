"""SQLite bağlantısı, şema yükseltme ve değiştirilemez (hash zincirli) işlem kaydı."""
import contextlib, hashlib, json, os, sqlite3, threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import sema

KOD = Path(__file__).resolve().parent.parent
VERI = Path(os.environ.get("SP_VERI", KOD / "data"))
TSI = timezone(timedelta(hours=3))
_kilit = threading.RLock()

DIGER_TABLOLAR = """
CREATE TABLE IF NOT EXISTS kullanicilar(id INTEGER PRIMARY KEY, kullanici TEXT UNIQUE COLLATE NOCASE, ad TEXT, eposta TEXT, rol TEXT, sifre TEXT, yetkiler TEXT DEFAULT '{}', totp TEXT, aktif INTEGER DEFAULT 1, sifre_degismeli INTEGER DEFAULT 0, olusturma TEXT);
CREATE TABLE IF NOT EXISTS oturumlar(anahtar TEXT PRIMARY KEY, kullanici_id INTEGER, son TEXT, ip TEXT, olusturma TEXT);
CREATE TABLE IF NOT EXISTS denemeler(anahtar TEXT, zaman TEXT);
CREATE TABLE IF NOT EXISTS ayarlar(ad TEXT PRIMARY KEY, deger TEXT);
CREATE TABLE IF NOT EXISTS belgeler(id INTEGER PRIMARY KEY, ad TEXT, uzanti TEXT, sha TEXT, boyut INTEGER, sayfa TEXT, yukleyen INTEGER, zaman TEXT, supheli TEXT);
CREATE TABLE IF NOT EXISTS talepler(id INTEGER PRIMARY KEY, tur TEXT, sayfa TEXT, kayit_id INTEGER, oneri TEXT, eski TEXT, neden TEXT, durum TEXT DEFAULT 'bekliyor', isteyen INTEGER, zaman TEXT, karar_veren INTEGER, karar_zamani TEXT, karar_notu TEXT);
CREATE TABLE IF NOT EXISTS cek_hareketleri(id INTEGER PRIMARY KEY, cek_id INTEGER, tarih TEXT, islem TEXT, onceki TEXT, cari_id INTEGER, hesap_id INTEGER, siparis_id INTEGER, fatura_id INTEGER, belge_id INTEGER, aciklama TEXT, olusturan INTEGER, olusturma TEXT, silindi INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ekstreler(id INTEGER PRIMARY KEY, hesap_id INTEGER, donem TEXT, baslangic TEXT, bitis TEXT, acilis INTEGER, kapanis INTEGER, belge_id INTEGER, durum TEXT, yontem TEXT, uyarilar TEXT DEFAULT '[]', olusturan INTEGER, olusturma TEXT, silindi INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ekstre_satirlari(id INTEGER PRIMARY KEY, ekstre_id INTEGER, hesap_id INTEGER, sira INTEGER, tarih TEXT, aciklama TEXT, karsi_ad TEXT, karsi_iban TEXT, tutar INTEGER, bakiye INTEGER, eslesen TEXT, mukerrer INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS bulgular(id INTEGER PRIMARY KEY, anahtar TEXT UNIQUE, ajan TEXT, kural TEXT, onem INTEGER, baslik TEXT, aciklama TEXT, oneri TEXT, sayfa TEXT, kayit_id INTEGER, tutar INTEGER, kaynak TEXT DEFAULT 'kural', ilk TEXT, son TEXT, durum TEXT DEFAULT 'acik', yonetici_notu TEXT, kapali_tutar INTEGER, goruldu INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ajan_raporlari(id INTEGER PRIMARY KEY, ajan TEXT, baslangic TEXT, bitis TEXT, zaman TEXT, kaynak TEXT, icerik TEXT, goruldu INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS epostalar(id INTEGER PRIMARY KEY, anahtar TEXT UNIQUE, kime TEXT, konu TEXT, govde TEXT, durum TEXT DEFAULT 'bekliyor', hata TEXT, deneme INTEGER DEFAULT 0, zaman TEXT, gonderim TEXT);
CREATE TABLE IF NOT EXISTS islem_kaydi(id INTEGER PRIMARY KEY, zaman TEXT, kullanici_id INTEGER, islem TEXT, sayfa TEXT, kayit_id INTEGER, detay TEXT, ip TEXT, onceki TEXT, ozet TEXT);
CREATE TRIGGER IF NOT EXISTS islem_kaydi_degismez BEFORE UPDATE ON islem_kaydi BEGIN SELECT RAISE(ABORT,'işlem kaydı değiştirilemez'); END;
CREATE TRIGGER IF NOT EXISTS islem_kaydi_silinmez BEFORE DELETE ON islem_kaydi BEGIN SELECT RAISE(ABORT,'işlem kaydı silinemez'); END;
CREATE INDEX IF NOT EXISTS ix_satir_hesap ON ekstre_satirlari(hesap_id, tarih);
"""

AYAR_VARSAYILAN = {
    "sirket_adi": "SP İnşaat", "hatirlatma_gunleri": "7,3,1,0", "kilit_tarihi": "", "ai_model": "gemini-4-carbon",
    "smtp_sunucu": "", "smtp_port": "587", "smtp_kullanici": "", "smtp_gonderen": "", "disari_eposta": "Evet",
    "rapor_gunu": "0", "rapor_saati": "8", "onay_limiti": "0",
    # Denetim eşikleri (tutarlar TL). Yalnızca yönetici görür ve değiştirir.
    "esik_fiyat_sapma": "20", "esik_geriye_donuk_gun": "7", "esik_bolme_tutar": "30000", "esik_yeni_cari_gun": "15", "esik_yeni_cari_tutar": "50000",
    "esik_belge_gun": "7", "esik_eslesme_gun": "3", "esik_yansitma_gun": "15", "esik_yuvarlak_tutar": "50000", "esik_nakit_sinir": "30000", "esik_ekstre_gun": "10",
}


def simdi() -> datetime:
    return datetime.now(TSI)


def bugun() -> str:
    return simdi().date().isoformat()


def damga() -> str:
    return simdi().strftime("%Y-%m-%d %H:%M:%S")


def yol() -> Path:
    return VERI / "spinsaat.db"


def baglan() -> sqlite3.Connection:
    d = sqlite3.connect(yol(), timeout=30, check_same_thread=False, isolation_level=None)
    d.row_factory = sqlite3.Row
    d.execute("PRAGMA journal_mode=WAL")
    d.execute("PRAGMA synchronous=FULL")
    d.create_function("kucuk", 1, kucuk, deterministic=True)
    return d


@contextlib.contextmanager
def baglanti():
    d = baglan()
    try:
        yield d
    finally:
        d.close()


@contextlib.contextmanager
def yaz(d):
    """Tek yazıcılı, ya hep ya hiç işlem. İç içe çağrıda dıştaki işleme katılır."""
    if d.in_transaction:
        yield d
        return
    with _kilit:
        d.execute("BEGIN IMMEDIATE")
        try:
            yield d
        except BaseException:
            d.execute("ROLLBACK")
            raise
        d.execute("COMMIT")


def kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def kur():
    VERI.mkdir(parents=True, exist_ok=True)
    for k in ("belgeler", "yedekler"):
        (VERI / k).mkdir(exist_ok=True)
    with baglanti() as d:
        d.executescript(DIGER_TABLOLAR)
        for ad in sema.SAYFALAR:
            d.execute(f"CREATE TABLE IF NOT EXISTS {ad}(id INTEGER PRIMARY KEY AUTOINCREMENT)")
            var = {r["name"] for r in d.execute(f"PRAGMA table_info({ad})")}
            for a in sema.db_alanlari(ad):
                if a["ad"] not in var:
                    d.execute(f"ALTER TABLE {ad} ADD COLUMN {a['ad']} {sema.SQL_TIP.get(a['tip'], 'TEXT')}")
            for k, t in sema.SISTEM_ALANLARI.items():
                if k not in var:
                    d.execute(f"ALTER TABLE {ad} ADD COLUMN {k} {t}")
        for k, v in AYAR_VARSAYILAN.items():
            d.execute("INSERT OR IGNORE INTO ayarlar VALUES(?,?)", (k, v))
        # 1.0.0 başka bir yapay zekâ servisi kullanıyordu: eski model adı ve anahtar temizlenir.
        d.execute("UPDATE ayarlar SET deger=? WHERE ad='ai_model' AND deger NOT LIKE 'gemini%'", (AYAR_VARSAYILAN["ai_model"],))
        if "anthropic_anahtar" in gizli_oku():
            gizli_yaz(anthropic_anahtar=None)
        # Sunucu kapanırken yarım kalan okuma sonsuza dek "okunuyor" görünmesin.
        d.execute("UPDATE ekstreler SET durum='Hata', uyarilar=? WHERE durum='Okunuyor'", (json.dumps(["Sunucu yeniden başladı, lütfen tekrar okutun."], ensure_ascii=False),))


def ayar(d, ad):
    r = d.execute("SELECT deger FROM ayarlar WHERE ad=?", (ad,)).fetchone()
    return r[0] if r else AYAR_VARSAYILAN.get(ad, "")


def ayar_sayi(d, ad):
    try:
        return float(str(ayar(d, ad)).replace(",", "."))
    except ValueError:
        return float(AYAR_VARSAYILAN[ad])


def gizli_oku() -> dict:
    p = VERI / "gizli.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def gizli_yaz(**k):
    g = {a: v for a, v in (gizli_oku() | k).items() if v is not None}
    p = VERI / "gizli.json"
    t = p.with_suffix(".tmp")
    fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(g, f)
    os.replace(t, p)


def _ozet(onceki, s):
    return hashlib.sha256("|".join([onceki or "", *(str(s[k]) for k in ("zaman", "kullanici_id", "islem", "sayfa", "kayit_id", "detay", "ip"))]).encode()).hexdigest()


def kaydet_islem(d, kullanici_id, islem, sayfa=None, kayit_id=None, detay=None, ip=None):
    son = d.execute("SELECT ozet FROM islem_kaydi ORDER BY id DESC LIMIT 1").fetchone()
    s = dict(zaman=damga(), kullanici_id=kullanici_id, islem=islem, sayfa=sayfa, kayit_id=kayit_id,
             detay=json.dumps(detay, ensure_ascii=False, sort_keys=True) if detay is not None else None, ip=ip)
    onceki = son[0] if son else ""
    d.execute("INSERT INTO islem_kaydi(zaman,kullanici_id,islem,sayfa,kayit_id,detay,ip,onceki,ozet) VALUES(?,?,?,?,?,?,?,?,?)", (*s.values(), onceki, _ozet(onceki, s)))


def zincir_kontrol(d):
    """İşlem kaydı dosya üzerinden kurcalandıysa ilk bozuk kaydın numarasını döndürür."""
    onceki = ""
    for r in d.execute("SELECT * FROM islem_kaydi ORDER BY id"):
        if r["onceki"] != onceki or r["ozet"] != _ozet(onceki, r):
            return r["id"]
        onceki = r["ozet"]
    return None


def yedekle(ad=None) -> Path:
    h = VERI / "yedekler" / (ad or f"gunluk-{bugun()}.db")
    with baglanti() as k:
        b = sqlite3.connect(h)
        try:
            k.backup(b)
        finally:
            b.close()
    gunluk = sorted((VERI / "yedekler").glob("gunluk-*.db"))
    for p in gunluk[:-45]:
        p.unlink()
    return h

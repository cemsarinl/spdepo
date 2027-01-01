"""Şifre, oturum, iki adımlı doğrulama ve sayfa yetkileri."""
import base64, hashlib, hmac, json, secrets, struct, time
from datetime import timedelta

from . import sema
from .veritabani import damga, simdi, TSI
from datetime import datetime

ROLLER = {"yonetici": "Yönetici", "finans": "Finans Müdürü", "satinalma": "Satın Alma / Şantiye", "izleyici": "Sadece Görüntüleme"}
SEVIYE = {"yok": 0, "gor": 1, "gir": 2}
OTURUM_SAAT = 12
OZEL = ["ekstreler"]


def sifrele(s: str) -> str:
    tuz = secrets.token_bytes(16)
    return tuz.hex() + "$" + hashlib.scrypt(s.encode(), salt=tuz, n=2**15, r=8, p=1, maxmem=2**26).hex()


def sifre_dogru(s: str, kayitli: str) -> bool:
    try:
        tuz, oz = kayitli.split("$")
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(hashlib.scrypt(s.encode(), salt=bytes.fromhex(tuz), n=2**15, r=8, p=1, maxmem=2**26).hex(), oz)


SAHTE = sifrele(secrets.token_hex(8))  # olmayan kullanıcıda da aynı süre harcansın


def sifre_uygun(s):
    return None if len(s or "") >= 10 else "Şifre en az 10 karakter olmalı."


def totp_yeni():
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_dogru(gizli, kod, an=None):
    kod = (kod or "").replace(" ", "")
    for k in (-1, 0, 1):
        oz = hmac.new(base64.b32decode(gizli), struct.pack(">Q", int((an or time.time()) // 30) + k), "sha1").digest()
        o = oz[-1] & 15
        if hmac.compare_digest(f"{(struct.unpack('>I', oz[o:o+4])[0] & 0x7fffffff) % 10**6:06d}", kod):
            return True
    return False


def _oz(a):
    return hashlib.sha256(a.encode()).hexdigest()


def oturum_ac(d, kid, ip):
    a = secrets.token_urlsafe(32)
    d.execute("INSERT INTO oturumlar VALUES(?,?,?,?,?)", (_oz(a), kid, damga(), ip, damga()))
    return a


def oturum_kullanicisi(d, a):
    if not a:
        return None
    r = d.execute("SELECT k.*, o.son FROM oturumlar o JOIN kullanicilar k ON k.id=o.kullanici_id WHERE o.anahtar=? AND k.aktif=1", (_oz(a),)).fetchone()
    if not r:
        return None
    son = datetime.strptime(r["son"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TSI)
    if simdi() - son > timedelta(hours=OTURUM_SAAT):
        d.execute("DELETE FROM oturumlar WHERE anahtar=?", (_oz(a),))
        return None
    if simdi() - son > timedelta(minutes=5):
        d.execute("UPDATE oturumlar SET son=? WHERE anahtar=?", (damga(), _oz(a)))
    return dict(r)


def oturum_kapat(d, a):
    d.execute("DELETE FROM oturumlar WHERE anahtar=?", (_oz(a or ""),))


def cok_deneme(d, anahtar, sinir=8, dakika=15):
    e = (simdi() - timedelta(minutes=dakika)).strftime("%Y-%m-%d %H:%M:%S")
    d.execute("DELETE FROM denemeler WHERE zaman<?", (e,))
    return d.execute("SELECT COUNT(*) FROM denemeler WHERE anahtar=?", (anahtar,)).fetchone()[0] >= sinir


def rol_yetkisi(rol, sayfa):
    if rol == "yonetici":
        return "gir"
    if rol == "finans":
        return "gir"
    if rol == "satinalma":
        grup = sema.SAYFALAR.get(sayfa, {}).get("grup")
        return "gir" if grup == "Satın Alma" else "gor" if sayfa in ("projeler", "cariler", "proje_kisileri") else "yok"
    return "gor" if sayfa in sema.SAYFALAR else "yok"


def yetki(k, sayfa) -> int:
    if k["rol"] == "yonetici":
        return 2
    if sayfa.startswith("rapor:"):
        ad = sayfa[6:]
        if ad not in sema.RAPORLAR:
            return 0
        vars_ = "yok" if sema.RAPORLAR[ad][1] or k["rol"] == "satinalma" else "gor"
    else:
        vars_ = rol_yetkisi(k["rol"], sayfa)
    return SEVIYE.get(json.loads(k["yetkiler"] or "{}").get(sayfa, vars_), 0)

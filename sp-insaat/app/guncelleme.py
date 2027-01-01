"""Uzaktan güncelleme: yönetici ekranından yüklenen paketi doğrular, kurar ve sunucuyu yeni sürümle başlatır.

Açılmayan sürümde baslat.py eski sürüme ve güncelleme öncesi veritabanına kendiliğinden döner.
"""
import hashlib, io, json, os, re, shutil, subprocess, sys, threading, time, zipfile
from pathlib import Path

from .kayit import Hata
from .veritabani import KOD, VERI, damga, yedekle

KOK = Path(os.environ.get("SP_KOK", KOD))
YENIDEN = 42


def surum():
    return (KOD / "SURUM").read_text().strip()


def _no(s):
    return tuple(map(int, s.split(".")))


def incele(ham: bytes):
    """Paketi açmadan doğrular. Dönen: (bilgi, {yol: içerik})"""
    try:
        z = zipfile.ZipFile(io.BytesIO(ham))
        if sum(i.file_size for i in z.infolist()) > 200 * 2**20:
            raise Hata("Paket çok büyük.")
        bilgi = json.loads(z.read("paket.json"))
        dosya = {}
        for i in z.infolist():
            if i.is_dir() or i.filename == "paket.json":
                continue
            p = Path(i.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in i.filename or ":" in i.filename or p.parts[0] in ("data", "surumler", ".venv"):
                raise Hata("Pakette izin verilmeyen dosya yolu var.")
            dosya[i.filename] = z.read(i)
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise Hata("Bu dosya bir SP Denetim güncelleme paketi değil.")
    if not isinstance(bilgi, dict) or bilgi.get("program") != "sp-denetim" or not re.fullmatch(r"\d+\.\d+\.\d+", str(bilgi.get("surum"))):
        raise Hata("Bu dosya bir SP Denetim güncelleme paketi değil.")
    if {k: hashlib.sha256(v).hexdigest() for k, v in dosya.items()} != bilgi.get("dosyalar"):
        raise Hata("Paket bozulmuş: dosya özetleri tutmuyor. Yeniden indirin.")
    if not {"SURUM", "requirements.txt", "app/main.py", "web/index.html"} <= set(dosya) or dosya["SURUM"].decode().strip() != bilgi["surum"]:
        raise Hata("Paket eksik.")
    if _no(bilgi["surum"]) <= _no(surum()):
        raise Hata(f"Paketteki sürüm ({bilgi['surum']}) kurulu sürümden ({surum()}) yeni değil.")
    return bilgi, dosya


def kur(ham):
    if os.environ.get("SP_BASLATICI") != "1":
        raise Hata("Güncelleme için program baslat.py ile çalıştırılmalı.")
    bilgi, dosya = incele(ham)
    s = bilgi["surum"]
    hedef = KOK / "surumler" / s
    if hedef.exists():
        shutil.rmtree(hedef)
    for ad, ic in dosya.items():
        p = hedef / ad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(ic)
    if dosya["requirements.txt"] != (KOD / "requirements.txt").read_bytes():
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(hedef / "requirements.txt")], capture_output=True, text=True, timeout=900)
        if r.returncode:
            shutil.rmtree(hedef)
            raise Hata("Gerekli bileşenler kurulamadı, güncelleme yapılmadı: " + r.stderr[-300:])
    y = yedekle(f"guncelleme-oncesi-{surum()}-{damga().replace(':', '').replace(' ', '-')}.db")
    durum = VERI / "surum.json"
    eski = json.loads(durum.read_text("utf-8")) if durum.exists() else {"aktif": None}
    durum.write_text(json.dumps({"aktif": s, "onceki": eski.get("aktif"), "deneme": True, "yedek": y.name, "zaman": damga()}), "utf-8")
    return bilgi


def yeniden_baslat(sn=1.5):
    def f():
        time.sleep(sn)
        os._exit(YENIDEN)
    threading.Thread(target=f, daemon=True).start()

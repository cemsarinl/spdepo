"""Uzaktan güncelleme: başarılı kurulum, bozuk sürümde kendiliğinden geri dönüş, sahte paketin reddi."""
import hashlib, io, json, shutil, zipfile

import pytest
from conftest import KOK, Istemci, Sunucu
from ornek_veri import SIFRE, ApiHata


def paket(surum, **degisen):
    L = {p.relative_to(KOK).as_posix(): p.read_bytes() for a in ("requirements.txt", "app/*.py", "web/*") for p in KOK.glob(a) if p.is_file()} | {"SURUM": surum.encode()} | degisen
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("paket.json", json.dumps({"program": "sp-denetim", "surum": surum, "aciklama": "deneme", "dosyalar": {k: hashlib.sha256(v).hexdigest() for k, v in L.items()}}))
        for k, v in L.items():
            z.writestr(k, v)
    return b.getvalue()


def test_guncelle_ve_geri_don(tmp_path):
    kod = tmp_path / "program"
    shutil.copytree(KOK, kod, ignore=shutil.ignore_patterns("data", "surumler", "paketler", "__pycache__", "tests"))
    s = Sunucu(kod, tmp_path / "veri")
    try:
        ilk = s.surum()
        y = Istemci(s.adres)
        y.ver("kurulum", dict(kod=(s.veri / "KURULUM_KODU.txt").read_text(), kullanici="patron", ad="Patron", sifre=SIFRE))
        cari = y.ekle("cariler", unvan="Kalıcı Firma", tip="Diğer")
        kur = lambda ham, sifre=SIFRE: y.istek("POST", "/api/guncelleme/kur", form={"dosya": ("p.zip", ham), "sifre": sifre, "kod": ""})
        with pytest.raises(ApiHata, match="yeni değil"):
            kur(paket(ilk))
        with pytest.raises(ApiHata, match="ifre"):
            kur(paket("9.0.1"), "yanlış")
        oynanmis = paket("9.0.1").replace(b"deneme", b"deneme", 1)[:-40] + b"0" * 40
        with pytest.raises(ApiHata):
            kur(oynanmis)
        kur(paket("9.0.1"))
        s.bekle(lambda v: v == "9.0.1")
        assert [c["id"] for c in y.al("s/cariler")["satirlar"]] == [cari]
        # Açılmayan sürüm: eski sürüme ve veriye kendiliğinden döner
        kur(paket("9.0.2", **{"app/main.py": b"raise SystemExit('bozuk')"}))
        import time
        t = time.time()
        while json.loads((s.veri / "surum.json").read_text()).get("basarisiz") != "9.0.2" and time.time() - t < 60:
            time.sleep(.3)
        s.bekle(lambda v: v == "9.0.1")
        assert [c["unvan"] for c in y.al("s/cariler")["satirlar"]] == ["Kalıcı Firma"]
    finally:
        s.kapat()

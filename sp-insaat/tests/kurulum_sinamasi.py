"""KURULMUŞ Windows sunucusunu sınar (pytest değil; GitHub iş akışı çalıştırır, yönetici hakkı ister).

  python tests/kurulum_sinamasi.py ilk     kurulumdan hemen sonra: hesap aç, kayıt gir, güncelle, bozuk sürümden dön, servisi yeniden başlat
  python tests/kurulum_sinamasi.py tekrar  üstüne yeniden kurulumdan sonra: veri duruyor mu
"""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "araclar")]
from ornek_veri import SIFRE, ApiHata, Istemci
from test_guncelleme import KOK, paket

ADRES, VERI = "http://127.0.0.1:8600", Path(os.environ["ProgramData"]) / "SP Denetim"


def surum():
    try:
        with urllib.request.urlopen(ADRES + "/saglik", timeout=3) as r:
            return json.load(r)["surum"]
    except OSError:
        return None


def bekle(s, sn=180):
    t = time.time()
    while surum() != s:
        assert time.time() - t < sn, f"{s} beklenirken {surum()}"
        time.sleep(1)
    print(f"  {s} açık ({time.time() - t:.0f} sn)", flush=True)


def giris():
    y = Istemci(ADRES)
    y.ver("giris", dict(kullanici="patron", sifre=SIFRE))
    return y


def ilk():
    bekle((KOK / "SURUM").read_text().strip())
    y = Istemci(ADRES)
    y.ver("kurulum", dict(kod=(VERI / "KURULUM_KODU.txt").read_text(), kullanici="patron", ad="Patron", sifre=SIFRE))
    y = giris()
    y.ekle("cariler", unvan="Kalıcı Firma", tip="Diğer")
    print("adresler:", y.al("ayarlar")["adresler"])
    assert y.al("ayarlar")["adresler"], "ağ adresi gösterilmiyor"
    kur = lambda ham: y.istek("POST", "/api/guncelleme/kur", form={"dosya": ("p.zip", ham), "sifre": SIFRE, "kod": ""})
    print("yeni bileşen isteyen güncelleme")
    kur(paket("9.0.1", **{"requirements.txt": (KOK / "requirements.txt").read_bytes() + b"\nhumanize\n", "app/zamanlayici.py": b"import humanize\n" + (KOK / "app/zamanlayici.py").read_bytes()}))
    bekle("9.0.1")
    y = giris()
    print("açılmayan güncelleme")
    kur(paket("9.0.2", **{"app/main.py": b"raise SystemExit('bozuk')"}))
    t = time.time()
    while json.loads((VERI / "surum.json").read_text()).get("basarisiz") != "9.0.2":
        assert time.time() - t < 120, "geri dönmedi"
        time.sleep(.5)
    bekle("9.0.1")
    print("servis yeniden başlatma")
    subprocess.run(["sc.exe", "stop", "SPDenetim"], check=True)
    t = time.time()
    while "STOPPED" not in subprocess.run(["sc.exe", "query", "SPDenetim"], capture_output=True, text=True).stdout:
        assert time.time() - t < 60, "servis durmadı"
        time.sleep(1)
    assert surum() is None, "servis durdu ama program çalışıyor"
    subprocess.run(["sc.exe", "start", "SPDenetim"], check=True)
    bekle("9.0.1")
    tekrar()


def tekrar():
    bekle("9.0.1")
    assert [c["unvan"] for c in giris().al("s/cariler")["satirlar"]] == ["Kalıcı Firma"]
    print("veri duruyor")


{"ilk": ilk, "tekrar": tekrar}[sys.argv[1]]()

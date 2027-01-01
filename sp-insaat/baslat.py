#!/usr/bin/env python3
"""SP Denetim başlatıcısı: programı açar, kapanırsa yeniden başlatır, başarısız güncellemeyi geri alır.

Kullanım: python baslat.py      Ayarlar (ortam değişkeni): SP_ADRES (127.0.0.1), SP_PORT (8600), SP_VERI (./data)
"""
import json, os, shutil, signal, subprocess, sys, time, urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = Path(os.environ.get("SP_VERI", KOK / "data")).resolve()
ADRES, PORT = os.environ.get("SP_ADRES", "127.0.0.1"), os.environ.get("SP_PORT", "8600")
DURUM = VERI / "surum.json"
surec = None


def oku():
    try:
        return json.loads(DURUM.read_text("utf-8"))
    except (OSError, ValueError):
        return {"aktif": None}


def yaz(x):
    DURUM.write_text(json.dumps(x), "utf-8")


def dizin(s):
    return KOK / "surumler" / s if s else KOK


def no(k):
    return tuple(map(int, (k / "SURUM").read_text().strip().split(".")))


def saglikli(sn):
    ev = "127.0.0.1" if ADRES == "0.0.0.0" else ADRES
    bitis = time.time() + sn
    while time.time() < bitis and surec.poll() is None:
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://{ev}:{PORT}/saglik", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(1)
    return False


def geri_al(x):
    print(f"Sürüm {x['aktif']} açılamadı, önceki sürüme dönülüyor.", flush=True)
    surec.poll() is None and surec.kill()
    surec.wait()
    for s in ("-wal", "-shm"):
        (VERI / f"spinsaat.db{s}").unlink(missing_ok=True)
    shutil.copy2(VERI / "yedekler" / x["yedek"], VERI / "spinsaat.db")
    yaz({"aktif": x.get("onceki"), "basarisiz": x["aktif"]})


def kapat(*_):
    if surec and surec.poll() is None:
        surec.terminate()
        try:
            surec.wait(20)
        except subprocess.TimeoutExpired:
            surec.kill()
    sys.exit(0)


def main():
    global surec
    for c in (sys.stdout, sys.stderr):  # Türkçe harfler İngilizce Windows'ta da yazılabilsin
        c and c.reconfigure(encoding="utf-8", errors="replace")
    VERI.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, kapat)
    signal.signal(signal.SIGINT, kapat)
    ortam = dict(os.environ, SP_VERI=str(VERI), SP_KOK=str(KOK), SP_BASLATICI="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    bekle = 1
    while True:
        x, t = oku(), time.time()
        if x.get("aktif") and (not (dizin(x["aktif"]) / "SURUM").exists() or no(KOK) > no(dizin(x["aktif"]))):
            x = {"aktif": None}  # kurulum dosyasıyla daha yeni bir sürüm kuruldu, içerden yüklenen eski paket bırakılır
            yaz(x)
        surec = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", ADRES, "--port", PORT, "--log-level", "warning"], cwd=dizin(x.get("aktif")), env=ortam)
        if x.get("deneme"):
            if not saglikli(90):
                geri_al(x)
                continue
            x.pop("deneme")
            yaz(x)
        print(f"SP Denetim çalışıyor: http://{ADRES}:{PORT}", flush=True)
        kod = surec.wait()
        if kod == 42:
            bekle = 1
            continue
        bekle = 1 if time.time() - t > 300 else min(bekle * 2, 60)
        print(f"Program kapandı (kod {kod}), {bekle} sn sonra yeniden açılacak.", flush=True)
        time.sleep(bekle)


if __name__ == "__main__":
    main()

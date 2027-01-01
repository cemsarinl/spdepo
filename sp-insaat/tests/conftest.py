import os, signal, socket, subprocess, sys, time, urllib.request
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(KOK), str(KOK / "araclar")]
from ornek_veri import Istemci, doldur  # noqa: E402


class Sunucu:
    def __init__(self, kod, veri, **ek):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.adres, self.veri = f"http://127.0.0.1:{self.port}", veri
        ortam = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"} | dict(SP_VERI=str(veri), SP_PORT=str(self.port), SP_ZAMANLAYICI="0", **ek)
        self.p = subprocess.Popen([sys.executable, str(kod / "baslat.py")], cwd=kod, env=ortam, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.bekle()

    def surum(self):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.adres + "/saglik", timeout=2) as r:
                import json
                return json.load(r)["surum"]
        except OSError:
            return None

    def bekle(self, kosul=lambda s: s, sn=40):
        t = time.time()
        while time.time() - t < sn:
            s = self.surum()
            if s and kosul(s):
                return s
            time.sleep(.3)
        raise AssertionError("sunucu beklenen duruma gelmedi")

    def kapat(self):
        self.p.send_signal(signal.SIGTERM)
        self.p.wait(30)


@pytest.fixture(scope="session")
def ortam(tmp_path_factory):
    s = Sunucu(KOK, tmp_path_factory.mktemp("veri"))
    try:
        Y, F, no = doldur(s.adres, s.veri)
        yield s, Y, F, no
    finally:
        s.kapat()

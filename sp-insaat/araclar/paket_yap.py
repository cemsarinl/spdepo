#!/usr/bin/env python3
"""Güncelleme paketi üretir: python araclar/paket_yap.py "Bu sürümde ne değişti" """
import hashlib, json, sys, zipfile
from pathlib import Path

K = Path(__file__).resolve().parent.parent
s = (K / "SURUM").read_text().strip()
L = {p.relative_to(K).as_posix(): p.read_bytes() for a in ("SURUM", "requirements.txt", "app/*.py", "web/*") for p in sorted(K.glob(a)) if p.is_file()}
(K / "paketler").mkdir(exist_ok=True)
h = K / "paketler" / f"sp-denetim-{s}.zip"
with zipfile.ZipFile(h, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("paket.json", json.dumps({"program": "sp-denetim", "surum": s, "aciklama": " ".join(sys.argv[1:]), "dosyalar": {k: hashlib.sha256(v).hexdigest() for k, v in L.items()}}, ensure_ascii=False))
    for k, v in L.items():
        z.writestr(k, v)
print(h)

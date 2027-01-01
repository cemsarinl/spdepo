"""Sunucu açıkken arka planda: gece yedeği, saatlik denetim, günlük hatırlatma, haftalık ajan raporu."""
import logging, threading, time
from datetime import timedelta

from . import ajanlar, bildirim, denetim
from .veritabani import ayar, baglanti, bugun, simdi, yedekle

log = logging.getLogger("spinsaat")


def _bir_kez(d, ad, deger):
    if ayar(d, "_son_" + ad) == deger:
        return False
    d.execute("INSERT OR REPLACE INTO ayarlar VALUES(?,?)", ("_son_" + ad, deger))
    return True


def tur():
    with baglanti() as d:
        if not d.execute("SELECT 1 FROM kullanicilar").fetchone():
            return
        s = simdi()
        isler = [("yedek", bugun(), yedekle)] if s.hour >= 1 else []
        isler.append(("denetim", s.strftime("%Y-%m-%d %H"), lambda: denetim.calistir(d)))
        if s.hour >= 8:
            isler.append(("hatirlatma", bugun(), lambda: bildirim.hazirla(d)))
        pzt = s.date() - timedelta(days=(s.weekday() - int(ayar(d, "rapor_gunu") or 0)) % 7)
        if s.date() > pzt or s.hour >= int(ayar(d, "rapor_saati") or 8):
            isler.append(("ajan", pzt.isoformat(), ajanlar.arkada_uret))
        for ad, deger, f in isler:
            if _bir_kez(d, ad, deger):
                try:
                    f()
                except Exception:
                    log.exception("zamanlanmış iş: %s", ad)
        try:
            bildirim.gonder(d)
        except Exception:
            log.exception("e-posta")


def baslat():
    def dongu():
        time.sleep(15)
        while True:
            try:
                tur()
            except Exception:
                log.exception("zamanlayıcı")
            time.sleep(60)
    threading.Thread(target=dongu, daemon=True, name="zamanlayici").start()

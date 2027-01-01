"""Vade hatırlatmaları ve e-posta kuyruğu."""
import smtplib, ssl
from datetime import date
from email.message import EmailMessage

from . import muhasebe as M
from .denetim import tl
from .veritabani import ayar, bugun, damga, gizli_oku, yaz


def gunler(d):
    return sorted({int(x) for x in ayar(d, "hatirlatma_gunleri").split(",") if x.strip().isdigit()}, reverse=True) or [7, 3, 1, 0]


def yaklasan(d, azami=None):
    g, b = azami if azami is not None else max(gunler(d)), date.fromisoformat(bugun())
    return [dict(v, gun=(date.fromisoformat(v["vade"]) - b).days) for v in M.vadeler(d) if (date.fromisoformat(v["vade"]) - b).days <= g]


def _ne_zaman(g):
    return f"{-g} gün GECİKTİ" if g < 0 else "BUGÜN" if g == 0 else f"{g} gün kaldı"


def kuyruga(d, anahtar, kime, konu, govde):
    d.execute("INSERT OR IGNORE INTO epostalar(anahtar,kime,konu,govde,zaman) VALUES(?,?,?,?,?)", (anahtar, kime, konu, govde, damga()))


def hazirla(d):
    """Günde bir kez: ekip için özet, proje sahibi için yalnızca kendisini ilgilendiren çek ve taksit."""
    L, G, sirket = yaklasan(d), gunler(d), ayar(d, "sirket_adi")
    with yaz(d):
        if L:
            govde = "Vadesi gelen ve yaklaşan işlemler:\n\n" + "\n".join(f"- {M.tr_tarih(v['vade'])} ({_ne_zaman(v['gun'])})  {tl(v['kalan'])}  {'ALACAK' if v['yon'] > 0 else 'ÖDEME' if v['yon'] < 0 else 'CİRO TAKİP'}  {v['cari']}  {v['aciklama']}" for v in L)
            for k in d.execute("SELECT * FROM kullanicilar WHERE aktif=1 AND eposta IS NOT NULL AND eposta<>'' AND rol IN ('yonetici','finans')").fetchall():
                kuyruga(d, f"ozet:{bugun()}:{k['id']}", k["eposta"], f"{sirket}: {len(L)} vade hatırlatması", govde)
        if ayar(d, "disari_eposta") != "Evet":
            return
        kisiler = [dict(r) for r in d.execute("SELECT k.*, p.musteri_id, p.ad AS proje FROM proje_kisileri k JOIN projeler p ON p.id=k.proje_id WHERE k.silindi=0 AND k.eposta IS NOT NULL")]
        for v in L:
            esik = next((g for g in reversed(G) if v["gun"] <= g), None) if v["gun"] >= 0 else -1
            for k in kisiler:
                if k["proje_id"] != v["proje_id"]:
                    continue
                cek = v["tur"] in ("Çek", "Senet") and v.get("kesideci_tipi") == "Proje sahibi" and k["bildir_cek"] == "Evet"
                taksit = v["tur"] == "Taksit" and v["yon"] > 0 and k["bildir_taksit"] == "Evet" and v["cari_id"] == k["musteri_id"]
                if cek or taksit:
                    ne = f"{v['tur'].lower()} ödemesi"
                    kuyruga(d, f"kisi:{k['id']}:{v['sayfa']}:{v['id']}:{esik}", k["eposta"], f"{k['proje']}: {M.tr_tarih(v['vade'])} vadeli {ne}",
                            f"Sayın {k['ad']},\n\n{k['proje']} projesi kapsamında düzenlediğiniz {ne} için hatırlatmadır:\n\nVade: {M.tr_tarih(v['vade'])} ({_ne_zaman(v['gun'])})\nTutar: {tl(v['kalan'])}\n{v['aciklama'].split(' (')[0]}\n\nÖdemeyi yaptıysanız bu iletiyi dikkate almayınız.\n\nSaygılarımızla,\n{sirket}")


def gonder(d, yalniz=None):
    s = ayar(d, "smtp_sunucu")
    if not s:
        return "E-posta sunucusu tanımlı değil."
    L = d.execute("SELECT * FROM epostalar WHERE durum IN ('bekliyor','hata') AND deneme<5" + (" AND id=?" if yalniz else "") + " ORDER BY id LIMIT 50", (yalniz,) if yalniz else ()).fetchall()
    if not L:
        return None
    hata = None
    try:
        port, ctx = int(ayar(d, "smtp_port") or 587), ssl.create_default_context()
        with (smtplib.SMTP_SSL(s, port, timeout=30, context=ctx) if port == 465 else smtplib.SMTP(s, port, timeout=30)) as m:
            if port != 465:
                m.starttls(context=ctx)
            if ayar(d, "smtp_kullanici"):
                m.login(ayar(d, "smtp_kullanici"), gizli_oku().get("smtp_sifre", ""))
            for r in L:
                e = EmailMessage()
                e["From"], e["To"], e["Subject"] = ayar(d, "smtp_gonderen") or ayar(d, "smtp_kullanici"), r["kime"], r["konu"]
                e.set_content(r["govde"])
                try:
                    m.send_message(e)
                    d.execute("UPDATE epostalar SET durum='gonderildi',gonderim=?,hata=NULL WHERE id=?", (damga(), r["id"]))
                except smtplib.SMTPException as x:
                    hata = str(x)[:300]
                    d.execute("UPDATE epostalar SET durum='hata',deneme=deneme+1,hata=? WHERE id=?", (hata, r["id"]))
    except (OSError, smtplib.SMTPException) as x:
        hata = f"E-posta sunucusuna bağlanılamadı: {x}"[:300]
        for r in L:
            d.execute("UPDATE epostalar SET durum='hata',hata=? WHERE id=?", (hata, r["id"]))
    return hata

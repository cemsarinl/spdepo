"""Kayıtlardan anlık türetilen muhasebe: yevmiye, mizan, cari, kâr/zarar, vade ve nakit akışı.

Ayrı bir defter tutulmaz; her rapor onaylı kayıtlardan hesaplanır, bu yüzden hiçbir zaman kayıtlarla çelişmez.
Bu bir yönetim muhasebesidir, mali müşavirin yasal defterinin yerine geçmez.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from .kayit import GIDER_TURLERI, oran, yuvarla
from .veritabani import bugun

HESAP = {
    "100": "Kasa", "101": "Alınan Çekler", "102": "Bankalar", "103": "Verilen Çekler (-)", "120": "Alıcılar", "121": "Alacak Senetleri", "131": "Ortaklardan Alacaklar",
    "151": "Yarı Mamuller (Süren Kendi İnşaatımız)", "152": "Mamuller (Biten, Satılmamış Kendi İnşaatımız)", "159": "Verilen Sipariş Avansları", "191": "İndirilecek KDV", "193": "Peşin Ödenen Vergiler", "300": "Banka Kredileri", "309": "Kredi Kartı Borçları", "320": "Satıcılar", "321": "Borç Senetleri",
    "331": "Ortaklara Borçlar", "340": "Alınan Sipariş Avansları", "360": "Ödenecek Vergi ve Fonlar", "380": "Gelecek Aylara Ait Gelirler", "391": "Hesaplanan KDV", "500": "Açılış / Devir Karşılığı",
    "600": "Yurt İçi Satışlar", "620": "Satılan Mamul (İnşaat) Maliyeti", "621": "Satılan Ticari Mal Maliyeti", "622": "Satılan Hizmet Maliyeti", "642": "Faiz Gelirleri",
    "646": "Kambiyo Kârları", "649": "Diğer Gelirler", "656": "Kambiyo Zararları", "770": "Genel Yönetim Giderleri", "780": "Finansman Giderleri",
}
DIGER_HESAP = {"Banka masrafı": "780", "Faiz gideri": "780", "Maaş": "770", "SGK": "770", "Vergi ödemesi": "360", "Kira": "770", "Diğer gider": "770", "Ortağa ödenen": "131", "Kredi anapara ödemesi": "300", "Kredi girişi": "300",
               "Faiz geliri": "642", "Diğer gelir": "649", "Ortaktan gelen": "331"}
PROJE_GIDERI = {"Maaş", "SGK", "Kira", "Diğer gider"}  # kendi projemize yazılırsa inşaat maliyetidir
HESAP_TURU = {"Kasa": "100", "Banka": "102", "Kredi Kartı": "309"}
GECERLI = "silindi=0 AND onay='onayli'"


def satirlar(d, sayfa, kosul="", p=()):
    L = [dict(r) for r in d.execute(f"SELECT * FROM {sayfa} WHERE {GECERLI} {kosul}", p)]
    if sayfa in ("alis_faturalari", "satis_faturalari"):
        for r in L:
            if r["belge_turu"] == "İade":  # iade faturası her hesapta eksi çalışır
                for a in ("matrah", "kdv_tutari", "toplam", "toplam_tl"):
                    r[a] = -r[a]
    return L


def ay_ekle(g, n):
    ay = g.month - 1 + n
    return gun_sabitle(g.year + ay // 12, ay % 12 + 1, g.day)


def gun_sabitle(yil, ay, gun):
    """31'i olmayan ayda ayın son günü."""
    while True:
        try:
            return date(yil, ay, int(gun))
        except ValueError:
            gun -= 1


def siradaki(g, gun):
    """g ya da sonrasında, ayın verilen gününe denk gelen ilk tarih."""
    x = gun_sabitle(g.year, g.month, gun)
    return x if x >= g else gun_sabitle(ay_ekle(g.replace(day=1), 1).year, ay_ekle(g.replace(day=1), 1).month, gun)


def son_kur(d, pb):
    """Kayıtlarda geçen en yeni kur; döviz bakiyesini TL göstermek için kullanılır, mizana yazılmaz."""
    if pb in (None, "TL"):
        return 1
    en = ("", None)
    for t in ("alis_faturalari", "satis_faturalari", "odemeler", "tahsilatlar", "diger_hareketler"):
        r = d.execute(f"SELECT tarih,kur FROM {t} WHERE {GECERLI} AND para_birimi=? AND kur>0 ORDER BY tarih DESC,id DESC LIMIT 1", (pb,)).fetchone()
        if r and r[0] > en[0]:
            en = (r[0], r[1])
    r = d.execute(f"SELECT acilis_kuru FROM hesaplar WHERE {GECERLI} AND para_birimi=? AND acilis_kuru>0 ORDER BY id DESC LIMIT 1", (pb,)).fetchone()
    return en[1] or (r and r[0]) or 0


def _tl(r, tutar):
    return yuvarla(Decimal(tutar) * Decimal(str(r.get("kur") or 1)))


def yevmiye(d, bit=None):
    """[{tarih, hesap, cari_id, proje_id, hesap_id, borc, alacak, sayfa, kayit_id, aciklama}]"""
    Y = []

    def yaz(r, tarih, sayfa, acik, *bacaklar, proje=None):
        if bit and tarih > bit:
            return
        for hesap, tutar, cari, hid in bacaklar:  # tutar > 0 borç, < 0 alacak
            if tutar:
                Y.append(dict(tarih=tarih, hesap=hesap, cari_id=cari, proje_id=proje if proje is not None else r.get("proje_id"), hesap_id=hid, borc=max(tutar, 0), alacak=max(-tutar, 0), sayfa=sayfa, kayit_id=r["id"], aciklama=acik))

    P = {r["id"]: r for r in satirlar(d, "projeler")}
    H = {r["id"]: r for r in satirlar(d, "hesaplar")}
    C = {r["id"]: r for r in satirlar(d, "cariler")}
    for h in H.values():
        if h["acilis_bakiye"]:
            b = yuvarla(Decimal(h["acilis_bakiye"]) * Decimal(str(h["acilis_kuru"] or 1)))
            yaz(h, h["acilis_tarihi"] or h["olusturma"][:10], "hesaplar", f"Açılış: {h['ad']}", (HESAP_TURU[h["tur"]], b, None, h["id"]), ("500", -b, None, None))
    for c in C.values():
        if c["acilis_bakiye"]:
            b = c["acilis_bakiye"]
            yaz(c, c["acilis_tarihi"] or c["olusturma"][:10], "cariler", "Devir bakiyesi", ("120" if b > 0 else "320", b, c["id"], None), ("500", -b, None, None))

    def kendi_bitmemis(p, tarih):
        return p and p["sinif"].startswith("SP") and not (p["durum"] == "Tamamlandı" and p["tamamlanma"] and tarih >= p["tamamlanma"])

    birikim, paylar = defaultdict(lambda: [0, 0]), []
    kendi = lambda p: p and p["sinif"].startswith("SP")

    def maliyet(p, tarih, m):
        if not bit or tarih <= bit:
            birikim[p["id"]][0] += m
        return "151" if kendi_bitmemis(p, tarih) else "152"
    for r in satirlar(d, "alis_faturalari"):
        p = P.get(r["proje_id"])
        m, kdv, top = _tl(r, r["matrah"]), _tl(r, r["kdv_tutari"]), r["toplam_tl"]
        if not p:
            g = "770"
        elif kendi(p):
            g = maliyet(p, r["tarih"], m)
        else:
            g = "621" if r["tur"] == "Mal" else "622"
        yaz(r, r["tarih"], "alis_faturalari", f"{r['belge_turu']} {r['belge_no']}: {r['aciklama']}", (g, m, None, None), ("191", kdv, None, None), ("320", -top, r["cari_id"], None), ("360", top - m - kdv, None, None))
    for r in satirlar(d, "satis_faturalari", "AND durum='Kesildi'"):
        p = P.get(r["proje_id"])
        m, kdv, top = _tl(r, r["matrah"]), _tl(r, r["kdv_tutari"]), r["toplam_tl"]
        st = _tl(r, oran(r["matrah"], r["stopaj_orani"]))
        g = "380" if kendi_bitmemis(p, r["tarih"]) else "600"
        if g == "380":
            if not bit or r["tarih"] <= bit:
                birikim[p["id"]][1] += m
        if kendi(p) and r["proje_payi"]:
            paylar.append((r, p))
        yaz(r, r["tarih"], "satis_faturalari", f"Fatura {r['belge_no']}: {r['aciklama']}", ("120", top, r["cari_id"], None), ("193", st, None, None), (g, -m, None, None), ("391", -(top + st - m), None, None))
    DG = satirlar(d, "diger_hareketler")
    for r in DG:
        r["_hesap"] = maliyet(P[r["proje_id"]], r["tarih"], r["tutar_tl"]) if r["tur"] in PROJE_GIDERI and kendi(P.get(r["proje_id"])) else DIGER_HESAP[r["tur"]]
    for pid, (mal, gel) in birikim.items():
        p = P[pid]
        if p["durum"] == "Tamamlandı" and p["tamamlanma"]:
            once = sum(y["borc"] - y["alacak"] for y in Y if y["hesap"] == "151" and y["proje_id"] == pid) + sum(r["tutar_tl"] for r in DG if r["_hesap"] == "151" and r["proje_id"] == pid and (not bit or r["tarih"] <= bit))
            yaz(p, p["tamamlanma"], "projeler", f"Proje tamamlandı: {p['ad']}", ("152", once, None, None), ("151", -once, None, None), ("380", gel, None, None), ("600", -gel, None, None), proje=pid)
    for r, p in paylar:  # yalnızca satılan bölümün maliyeti gidere yazılır
        if p["durum"] == "Tamamlandı" and p["tamamlanma"]:
            m = oran(birikim[p["id"]][0], r["proje_payi"]) * (-1 if r["matrah"] < 0 else 1)
            yaz(r, max(r["tarih"], p["tamamlanma"]), "satis_faturalari", f"Satılan bölümün maliyeti: {r['aciklama']}", ("620", m, None, None), ("152", -m, None, None))
    FA, FS = ({r["id"]: r for r in satirlar(d, t)} for t in ("alis_faturalari", "satis_faturalari"))
    for r in satirlar(d, "odemeler"):
        k = kur_farki(r, FA.get(r["fatura_id"]))
        yaz(r, r["tarih"], "odemeler", "Kur farkı (ödeme)", ("656" if k > 0 else "646", k, None, None), ("320", -k, r["cari_id"], None))
    for r in satirlar(d, "tahsilatlar"):
        k = kur_farki(r, FS.get(r["fatura_id"]))
        yaz(r, r["tarih"], "tahsilatlar", "Kur farkı (tahsilat)", ("120", k, r["cari_id"], None), ("646" if k > 0 else "656", -k, None, None))
    for r in satirlar(d, "odemeler"):
        yaz(r, r["tarih"], "odemeler", f"Ödeme ({r['yontem']}) {r['aciklama'] or ''}".strip(), ("320", r["tutar_tl"], r["cari_id"], None), (HESAP_TURU[H[r["hesap_id"]]["tur"]], -r["tutar_tl"], None, r["hesap_id"]))
    for r in satirlar(d, "tahsilatlar"):
        yaz(r, r["tarih"], "tahsilatlar", f"Tahsilat ({r['yontem']}) {r['aciklama'] or ''}".strip(), (HESAP_TURU[H[r["hesap_id"]]["tur"]], r["tutar_tl"], None, r["hesap_id"]), ("120", -r["tutar_tl"], r["cari_id"], None))
    for r in DG:
        t = r["tutar_tl"] * (1 if r["tur"] in GIDER_TURLERI else -1)
        yaz(r, r["tarih"], "diger_hareketler", f"{r['tur']}: {r['aciklama']}", (r["_hesap"], t, None, None), (HESAP_TURU[H[r["hesap_id"]]["tur"]], -t, None, r["hesap_id"]))
    for r in satirlar(d, "virmanlar"):
        a, b = H[r["kaynak_id"]], H[r["hedef_id"]]
        t = r["tutar"] if a["para_birimi"] == "TL" else r["hedef_tutar"] if b["para_birimi"] == "TL" else _tl(r, r["tutar"])
        yaz(r, r["tarih"], "virmanlar", f"Aktarım: {a['ad']} → {b['ad']}", (HESAP_TURU[b["tur"]], t, None, b["id"]), (HESAP_TURU[a["tur"]], -t, None, a["id"]))
    hareket, SI = defaultdict(list), {r["id"]: r for r in satirlar(d, "siparisler")}
    for r in d.execute("SELECT * FROM cek_hareketleri WHERE silindi=0 ORDER BY id"):
        hareket[r["cek_id"]].append(dict(r))
    for c in satirlar(d, "cekler"):
        t, ver, ad = c["tutar"], c["yon"].startswith("Verilen"), f"{c['tur']} {c['seri_no']} (vade {tr_tarih(c['vade'])})"
        cek = ("103" if c["tur"] == "Çek" else "321") if ver else ("101" if c["tur"] == "Çek" else "121")
        if ver:
            yaz(c, c["keside_tarihi"], "cekler", f"Verilen {ad}", ("320", t, c["cari_id"], None), (cek, -t, None, None))
        else:
            yaz(c, c["keside_tarihi"], "cekler", f"Alınan {ad}", (cek, t, None, None), ("120", -t, c["cari_id"], None))
        ciro = None
        for h in hareket[c["id"]]:
            ac = f"{ad}: {h['islem']}"
            if h["islem"] == "Ciro et":
                ciro = h["cari_id"]
                # Borç, cironun kapattığı faturanın projesinde azalır.
                hp = (FA.get(h["fatura_id"]) or SI.get(h["siparis_id"]) or c)["proje_id"]
                yaz(c, h["tarih"], "cekler", ac, ("320", t, ciro, None), proje=hp)
                yaz(c, h["tarih"], "cekler", ac, (cek, -t, None, None))
            elif h["islem"] == "Tahsil edildi":
                yaz(c, h["tarih"], "cekler", ac, (HESAP_TURU[H[h["hesap_id"]]["tur"]], t, None, h["hesap_id"]), (cek, -t, None, None))
            elif h["islem"] == "Ödendi (kapandı)" and ver:
                yaz(c, h["tarih"], "cekler", ac, (cek, t, None, None), ("102", -t, None, h["hesap_id"]))
            elif h["islem"] in ("Karşılıksız", "İade et", "İade al"):
                if ver:
                    yaz(c, h["tarih"], "cekler", ac, (cek, t, None, None), ("320", -t, c["cari_id"], None))
                elif ciro:
                    yaz(c, h["tarih"], "cekler", ac, ("120", t, c["cari_id"], None), ("320", -t, ciro, None))
                else:
                    yaz(c, h["tarih"], "cekler", ac, ("120", t, c["cari_id"], None), (cek, -t, None, None))
    Y.sort(key=lambda y: y["tarih"])
    return Y


def kur_farki(r, f):
    """Aynı dövizle kapatılan faturada ödeme kuru ile fatura kuru arasındaki TL fark."""
    if not f or (r.get("para_birimi") or "TL") == "TL" or r["para_birimi"] != f["para_birimi"]:
        return 0
    return r["tutar_tl"] - _tl(f, r["tutar"])


def tr_tarih(t):
    return ".".join(reversed(t.split("-"))) if t else ""


def hesap_hareketleri(d, H=None):
    """Kasa/banka/kart bazında, hesabın kendi para biriminde hareketler: {hesap_id: [(tarih, tutar, anahtar, cari_id)]}"""
    G = defaultdict(list)
    for r in satirlar(d, "odemeler"):
        n = int(r["taksit_sayisi"] or 1) if r["yontem"] == "Kredi Kartı" else 1
        for i in range(n):
            t = r["tutar"] // n + (r["tutar"] % n if i == n - 1 else 0)
            g = ay_ekle(date.fromisoformat(r["tarih"]), i)
            G[r["hesap_id"]].append((g.isoformat(), -t, f"odemeler:{r['id']}" + (f":{i + 1}" if n > 1 else ""), r["cari_id"]))
    for r in satirlar(d, "tahsilatlar"):
        G[r["hesap_id"]].append((r["tarih"], r["tutar"], f"tahsilatlar:{r['id']}", r["cari_id"]))
    for r in satirlar(d, "diger_hareketler"):
        G[r["hesap_id"]].append((r["tarih"], r["tutar"] * (-1 if r["tur"] in GIDER_TURLERI else 1), f"diger_hareketler:{r['id']}", None))
    for r in satirlar(d, "virmanlar"):
        G[r["kaynak_id"]].append((r["tarih"], -r["tutar"], f"virmanlar:{r['id']}:cikan", None))
        G[r["hedef_id"]].append((r["tarih"], r["hedef_tutar"] or r["tutar"], f"virmanlar:{r['id']}:giren", None))
    for r in d.execute("""SELECT h.*, c.tutar, c.yon, c.cari_id AS cek_cari FROM cek_hareketleri h JOIN cekler c ON c.id=h.cek_id
                          WHERE h.silindi=0 AND c.silindi=0 AND c.onay='onayli' AND h.hesap_id IS NOT NULL"""):
        G[r["hesap_id"]].append((r["tarih"], r["tutar"] * (1 if r["yon"].startswith("Alınan") else -1), f"cek_hareketleri:{r['id']}", r["cek_cari"]))
    return G


def hesap_bakiyeleri(d, bit=None):
    G = hesap_hareketleri(d)
    s = {}
    for h in satirlar(d, "hesaplar"):
        b = h["acilis_bakiye"] or 0
        for t, tutar, a, _ in G[h["id"]]:
            # Kartta taksitli alışverişin tamamı borçtur, bu yüzden gelecek taksitler de sayılır.
            if not bit or t <= bit or (h["tur"] == "Kredi Kartı" and a.count(":") == 2 and a.startswith("odemeler")):
                b += tutar
        s[h["id"]] = b
    return s


def cari_bakiyeleri(Y):
    s = defaultdict(int)
    for y in Y:
        if y["cari_id"]:
            s[y["cari_id"]] += y["borc"] - y["alacak"]
    return s


def _dagit(F, acik, havuz):
    """Belirli bir faturaya bağlanmamış parayı önce aynı siparişin, sonra aynı carinin en eski açık faturasına sayar.
    F: [(anahtar, cari, siparis, tarih, toplam)]. Dönen: (fatura başına kapanan, cari başına artan = avans)"""
    kal, kap = {}, defaultdict(int, acik)
    for a, ci, _, _, top in F:
        kal[a] = top - acik.get(a, 0)
        if kal[a] < 0:  # fazla ödenen kısım carinin diğer faturalarına geçer
            havuz.append((ci, None, -kal[a]))
            kap[a] += kal[a]
            kal[a] = 0
    F, avans, genel = sorted(F, key=lambda f: f[3] or ""), defaultdict(int), defaultdict(int)

    def say(L, t):
        for f in L:
            x = min(t, kal[f[0]])
            kal[f[0]] -= x
            kap[f[0]] += x
            t -= x
        return t
    for ci, si, t in sorted(havuz, key=lambda h: h[1] is None):
        genel[ci] += say([f for f in F if f[2] == si and f[1] == ci], t) if si else t
    for ci, t in genel.items():
        if t := say([f for f in F if f[1] == ci], t):
            avans[ci] += t
    return kap, avans


def _kapatan(d):
    """Fatura/taksit/sipariş bazında ödenen tutarlar (TL). alis/satis: kayda elle bağlanan, *_k: bağsız para da dağıtılmış hâli."""
    alis, satis, taksit, sip = (defaultdict(int) for _ in range(4))
    FA, FS = {r["id"]: r for r in satirlar(d, "alis_faturalari")}, {r["id"]: r for r in satirlar(d, "satis_faturalari", "AND durum='Kesildi'")}
    ts = {r["id"]: r for r in satirlar(d, "taksitler")}
    ha, hs = [], []

    def isle(r, yon, ci, fid, sid, tid, tutar):
        t, F = ts.get(tid), FA if yon < 0 else FS
        if t:
            taksit[tid] += tutar
            fid = fid or t["alis_fatura_id" if yon < 0 else "satis_fatura_id"]
        f = F.get(fid)
        kapanan = tutar - kur_farki(r, f) if f else tutar
        if yon < 0 and (s := sid or (f and f["siparis_id"])):
            sip[s] += kapanan
        if f:
            (alis if yon < 0 else satis)[fid] += kapanan
        elif not t:  # faturasız taksit planının ödemesi başka faturayı kapatmaz
            (ha if yon < 0 else hs).append((ci, sid, tutar))
    for r in satirlar(d, "odemeler"):
        isle(r, -1, r["cari_id"], r["fatura_id"], r["siparis_id"], r["taksit_id"], r["tutar_tl"])
    for r in satirlar(d, "tahsilatlar"):
        isle(r, 1, r["cari_id"], r["fatura_id"], None, r["taksit_id"], r["tutar_tl"])
    for c in satirlar(d, "cekler", "AND durum NOT IN ('Karşılıksız','İade edildi','İade alındı')"):
        if c["yon"].startswith("Verilen"):
            isle({}, -1, c["cari_id"], c["alis_fatura_id"], c["siparis_id"], c["taksit_id"], c["tutar"])
            continue
        isle({}, 1, c["cari_id"], c["satis_fatura_id"], None, c["taksit_id"], c["tutar"])
        if c["durum"] in ("Ciro edildi", "Ciro kapandı"):
            h = d.execute("SELECT cari_id,siparis_id,fatura_id FROM cek_hareketleri WHERE cek_id=? AND islem='Ciro et' AND silindi=0 ORDER BY id DESC LIMIT 1", (c["id"],)).fetchone()
            if h:
                isle({}, -1, h["cari_id"], h["fatura_id"], h["siparis_id"], None, c["tutar"])
    for F, h in ((FA, ha), (FS, hs)):
        h += [(f["cari_id"], f["siparis_id"] if F is FA else None, -f["toplam_tl"]) for f in F.values() if f["toplam_tl"] < 0]
    liste = lambda F, y: [(f["id"], f["cari_id"], f["siparis_id"], f["tarih"], f["toplam_tl"]) for f in F.values() if f["toplam_tl"] > 0] + [
        (f"devir{c['id']}", c["id"], None, c["acilis_tarihi"] or "", abs(c["acilis_bakiye"])) for c in satirlar(d, "cariler") if (c["acilis_bakiye"] or 0) * y > 0]
    (ak, av), (sk, aa) = _dagit(liste(FA, -1), alis, ha), _dagit(liste(FS, 1), satis, hs)
    return dict(alis=alis, satis=satis, taksit=taksit, siparis=sip, alis_k=ak, satis_k=sk, avans_verilen=av, avans_alinan=aa)


def siparis_durumu(d, K=None):
    K = K or _kapatan(d)
    s = defaultdict(lambda: dict(faturalanan=0, fatura_toplam=0, odenen=0, satis=0))
    for r in satirlar(d, "alis_faturalari"):
        if r["siparis_id"]:
            s[r["siparis_id"]]["faturalanan"] += _tl(r, r["matrah"])
            s[r["siparis_id"]]["fatura_toplam"] += r["toplam_tl"]
    for r in satirlar(d, "satis_faturalari", "AND durum='Kesildi'"):
        if r["siparis_id"]:
            s[r["siparis_id"]]["satis"] += _tl(r, r["matrah"])
    for k, v in K["siparis"].items():
        s[k]["odenen"] = v
    return s


def sanal_alanlar(d, sayfa, L):
    """Liste ekranındaki hesaplanan sütunları ekler."""
    if sayfa == "cariler":
        B = cari_bakiyeleri(yevmiye(d, bugun()))
        for r in L:
            r["bakiye"] = B.get(r["id"], 0)
    elif sayfa == "hesaplar":
        B = hesap_bakiyeleri(d, bugun())
        for r in L:
            r["bakiye"] = B.get(r["id"], 0)
    elif sayfa in ("alis_faturalari", "satis_faturalari", "taksitler"):
        K = _kapatan(d)[{"alis_faturalari": "alis_k", "satis_faturalari": "satis_k", "taksitler": "taksit"}[sayfa]]
        for r in L:
            r["odenen"] = K.get(r["id"], 0)
            r["kalan"] = (r["tutar"] if sayfa == "taksitler" else r["toplam_tl"]) - r["odenen"]
            if r.get("belge_turu") == "İade" or r.get("durum") == "Kesilecek":
                r["odenen"] = r["kalan"] = 0
    elif sayfa == "siparisler":
        S = siparis_durumu(d)
        soz = {r["id"]: r["sozlesme"] for r in satirlar(d, "siparisler")}
        for r in L:
            x = S.get(r["id"], {})
            r["faturalanan"], r["odenen"] = x.get("faturalanan", 0), x.get("odenen", 0)
            e = []
            if not r["sozlesme"] and not soz.get(r["ana_siparis_id"]):
                e.append("Sözleşme yok")
            if r["odenen"] > x.get("fatura_toplam", 0):
                e.append("Fatura bekleniyor")
            r["belge_durumu"] = ", ".join(e) or "Tamam"
    elif sayfa == "is_kalemleri":
        K = defaultdict(int)
        kal = {s["id"]: s["kalem_id"] for s in satirlar(d, "siparisler")}
        for q in satirlar(d, "alis_faturalari"):
            K[kal.get(q["siparis_id"])] += _tl(q, q["matrah"])
        for r in L:
            r["alinan"] = K.get(r["id"], 0)
    return L


# --- raporlar: {"sutunlar": [(başlık, tip, genişlik)], "satirlar": [[...]], "toplam": [...]} -------------
def _adlar(d, sayfa, alan):
    return {r[0]: r[1] for r in d.execute(f"SELECT id,{alan} FROM {sayfa}")}


def _toplam(L, sutun):
    return ["TOPLAM" if i == 0 else sum(r[i] or 0 for r in L) if i in sutun else None for i in range(len(L[0]))] if L else None


def mizan(d, bas, bit, proje=None):
    T, C = defaultdict(lambda: [0, 0, 0, 0]), defaultdict(int)
    for y in yevmiye(d, bit):
        if proje and y["proje_id"] != proje:
            continue
        t = T[y["hesap"]]
        i = 0 if bas and y["tarih"] < bas else 2
        t[i] += y["borc"]
        t[i + 1] += y["alacak"]
        if y["cari_id"] and not proje:
            C[(y["hesap"], y["cari_id"])] += y["borc"] - y["alacak"]
    # Ters bakiyeli cari avanstır; alıcı ve satıcı toplamlarını gizlice küçültmesin.
    al, ve = sum(-b for (h, _), b in C.items() if h == "120" and b < 0), sum(b for (h, _), b in C.items() if h == "320" and b > 0)
    for h, k, i, x in (("120", "340", 2, al), ("159", "320", 2, ve)):
        if x:
            T[h][i] += x
            T[k][i + 1] += x
    L = []
    for h in sorted(T):
        db, da, b, a = T[h]
        bak = db + b - da - a
        L.append([h, HESAP[h], db - da, b, a, max(bak, 0), max(-bak, 0)])
    return dict(sutunlar=[("Hesap", "metin", 70), ("Hesap Adı", "metin", 260), ("Dönem Başı Bakiye", "para", 150), ("Dönem Borç", "para", 150), ("Dönem Alacak", "para", 150), ("Borç Bakiyesi", "para", 150), ("Alacak Bakiyesi", "para", 150)],
                satirlar=L, toplam=_toplam(L, {2, 3, 4, 5, 6}))


def kar_zarar_aylik(d, yil, proje=None):
    M = {m: dict(gelir=0, maliyet=0, gider=0, diger=0) for m in range(1, 13)}
    for y in yevmiye(d, f"{yil}-12-31"):
        if y["tarih"][:4] != str(yil) or (proje and y["proje_id"] != proje):
            continue
        m, n = M[int(y["tarih"][5:7])], y["alacak"] - y["borc"]
        h = y["hesap"]
        if h == "600":
            m["gelir"] += n
        elif h in ("620", "621", "622"):
            m["maliyet"] -= n
        elif h in ("770", "780", "656"):
            m["gider"] -= n
        elif h in ("642", "646", "649"):
            m["diger"] += n
    return M


AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


def kar_zarar(d, yil, proje=None):
    L = []
    for m, x in kar_zarar_aylik(d, yil, proje).items():
        b = x["gelir"] - x["maliyet"]
        L.append([AYLAR[m - 1], x["gelir"], x["maliyet"], b, x["gider"], x["diger"], b - x["gider"] + x["diger"]])
    return dict(sutunlar=[("Ay", "metin", 110)] + [(a, "para", 150) for a in ("Satışlar", "Satışların Maliyeti", "Brüt Kâr", "Genel Giderler", "Diğer Gelir", "Net Kâr / Zarar")], satirlar=L, toplam=_toplam(L, set(range(1, 7))))


def proje_ozet(d):
    alis, satis, tah, ode, port, bek, bagsiz, pay = (defaultdict(int) for _ in range(8))
    S, SP, FA = siparis_durumu(d), {s["id"]: s for s in satirlar(d, "siparisler")}, {f["id"]: f for f in satirlar(d, "alis_faturalari")}
    SF = satirlar(d, "satis_faturalari", "AND durum='Kesildi'")
    faturali = {r["alis_fatura_id"] for r in SF}
    for r in FA.values():
        m = _tl(r, r["matrah"])
        alis[r["proje_id"]] += m
        if r["siparis_id"] and not S[r["siparis_id"]]["satis"] and r["id"] not in faturali:
            bek[r["proje_id"]] += m
    for r in satirlar(d, "diger_hareketler", "AND proje_id IS NOT NULL"):
        if r["tur"] in PROJE_GIDERI:
            alis[r["proje_id"]] += r["tutar_tl"]
    for r in SF:
        m = _tl(r, r["matrah"])
        satis[r["proje_id"]] += m
        pay[r["proje_id"]] += (r["proje_payi"] or 0) * (-1 if m < 0 else 1)
        if not r["siparis_id"] and not r["alis_fatura_id"]:
            bagsiz[r["proje_id"]] += m
    for r in satirlar(d, "tahsilatlar"):
        tah[r["proje_id"]] += r["tutar_tl"]
    for r in satirlar(d, "odemeler"):
        ode[r["proje_id"]] += r["tutar_tl"]
    for c in satirlar(d, "cekler", "AND durum NOT IN ('Karşılıksız','İade edildi','İade alındı')"):
        if c["yon"].startswith("Verilen"):
            ode[c["proje_id"]] += c["tutar"]
            continue
        (port if c["durum"] == "Portföyde" else tah)[c["proje_id"]] += c["tutar"]
        if c["durum"].startswith("Ciro"):
            h = d.execute("SELECT siparis_id,fatura_id FROM cek_hareketleri WHERE cek_id=? AND islem='Ciro et' AND silindi=0 ORDER BY id DESC LIMIT 1", (c["id"],)).fetchone()
            hedef = (SP.get(h["siparis_id"]) or FA.get(h["fatura_id"]) or c) if h else c
            ode[hedef["proje_id"]] += c["tutar"]
    L = []
    for p in satirlar(d, "projeler"):
        i = p["id"]
        a, s, kendi = alis[i], satis[i], p["sinif"].startswith("SP")
        # Siparişe bağlanmadan kesilen satış, bekleyen alışların karşılığı sayılır; aksi hâlde kâr şişer.
        b = (a - oran(a, pay[i]) if p["durum"] == "Tamamlandı" else a) if kendi else max(0, bek[i] - bagsiz[i])
        mal = a - b
        k = None if (kendi and p["durum"] != "Tamamlandı") or not (s or mal) else s - mal
        L.append([p["ad"], "Kendi" if kendi else "Müşteri", p["durum"], p["butce"] or 0, a, round(100 * a / p["butce"], 1) if p["butce"] else None, s, b, k, round(100 * k / mal, 1) if k is not None and mal and s else None, tah[i], port[i], ode[i]])
    return dict(sutunlar=[("Proje", "metin", 200), ("Sınıf", "metin", 90), ("Durum", "metin", 110), ("Bütçe", "para", 140), ("Maliyet (KDV hariç)", "para", 150), ("Bütçe Kullanımı %", "oran", 130), ("Satış (KDV hariç)", "para", 140), ("Stokta / Faturalanmayı Bekleyen", "para", 210), ("Kâr (faturalanan işten)", "para", 170), ("Kâr %", "oran", 80), ("Tahsil Edilen", "para", 140), ("Portföyde Çek", "para", 130), ("Ödenen", "para", 140)],
                satirlar=L, toplam=_toplam(L, {3, 4, 6, 7, 8, 10, 11, 12}))


def siparis_kar(d, proje=None):
    S, c, p = siparis_durumu(d), _adlar(d, "cariler", "unvan"), _adlar(d, "projeler", "ad")
    L = []
    for r in satirlar(d, "siparisler", "AND durum<>'İptal'"):
        if proje and r["proje_id"] != proje:
            continue
        x = S.get(r["id"]) or dict(faturalanan=0, satis=0)
        k = x["satis"] - x["faturalanan"] if x["satis"] else None
        L.append([r["kod"], p.get(r["proje_id"]), c.get(r["cari_id"]), r["tur"], r["aciklama"], _tl(r, r["tutar"]), x["faturalanan"], x["satis"], k, round(100 * k / x["faturalanan"], 1) if k is not None and x["faturalanan"] else None])
    return dict(sutunlar=[("Sipariş", "metin", 90), ("Proje", "metin", 160), ("Tedarikçi", "metin", 190), ("Tür", "metin", 70), ("İş / Malzeme", "metin", 220), ("Sipariş Tutarı", "para", 130), ("Alış Faturası", "para", 130), ("Satış Faturası", "para", 130), ("Fark (Kâr)", "para", 130), ("Kâr %", "oran", 80)], satirlar=L, toplam=_toplam(L, {5, 6, 7, 8}))


def cari_bakiye(d):
    Y = yevmiye(d, bugun())
    B = cari_bakiyeleri(Y)
    bo, al = defaultdict(int), defaultdict(int)
    for y in Y:
        if y["cari_id"]:
            bo[y["cari_id"]] += y["borc"]
            al[y["cari_id"]] += y["alacak"]
    L = [[c["kod"], c["unvan"], c["tip"], bo[c["id"]], al[c["id"]], max(B.get(c["id"], 0), 0), max(-B.get(c["id"], 0), 0)] for c in satirlar(d, "cariler") if bo[c["id"]] or al[c["id"]]]
    return dict(sutunlar=[("Kod", "metin", 90), ("Ünvan", "metin", 260), ("Tip", "metin", 100), ("Borç", "para", 140), ("Alacak", "para", 140), ("Bize Borcu", "para", 140), ("Bizim Borcumuz", "para", 140)], satirlar=L, toplam=_toplam(L, {3, 4, 5, 6}))


def cari_ekstre(d, cari, bas=None, bit=None):
    L, b, devir = [], 0, 0
    for y in yevmiye(d, bit or None):
        if y["cari_id"] != cari:
            continue
        b += y["borc"] - y["alacak"]
        if bas and y["tarih"] < bas:
            devir = b
            continue
        L.append([y["tarih"], y["aciklama"], y["borc"], y["alacak"], b])
    if bas and devir:
        L.insert(0, [bas, "Önceki dönemden devir", max(devir, 0), max(-devir, 0), devir])
    t = _toplam(L, {2, 3})
    if t:
        t[4] = b
    return dict(sutunlar=[("Tarih", "tarih", 105), ("Açıklama", "metin", 420), ("Borç", "para", 140), ("Alacak", "para", 140), ("Bakiye (+ bize borçlu)", "para", 170)], satirlar=L, toplam=t)


def vadeler(d):
    """Kapanmamış tüm vadeli kalemler. yon: +1 bize gelecek, -1 bizden çıkacak."""
    K, L, c = _kapatan(d), [], _adlar(d, "cariler", "unvan")

    def ek(tur, yon, r, sayfa, vade, kalan, acik, **k):
        if vade and kalan > 0:
            L.append(dict(tur=tur, yon=yon, sayfa=sayfa, id=r["id"], vade=vade, kalan=kalan, cari_id=r["cari_id"], cari=c.get(r["cari_id"], ""), proje_id=r.get("proje_id"), aciklama=acik, **k))
    plan, TK = defaultdict(int), [r for r in satirlar(d, "taksitler")]  # faturaya bağlı taksit varsa vadeyi taksit belirler
    fazla = defaultdict(int, {("a", f): v for f, v in K["alis_k"].items()} | {("s", f): v for f, v in K["satis_k"].items()})
    bag = lambda r: ("a", r["alis_fatura_id"]) if r["yon"] == "Borcumuz" else ("s", r["satis_fatura_id"])
    for r in TK:  # taksidi seçilerek gelen para faturaya da yazıldı, ikinci kez düşülmesin
        if bag(r)[1]:
            fazla[bag(r)] -= K["taksit"].get(r["id"], 0)
    for r in sorted(TK, key=lambda r: r["vade"]):
        k = max(r["tutar"] - K["taksit"].get(r["id"], 0), 0)
        f = bag(r)
        if f[1]:  # taksit seçilmeden gelen para en eski taksitten düşülür
            x = min(k, max(fazla.get(f, 0), 0))
            fazla[f] = fazla.get(f, 0) - x
            k -= x
            plan[f] += k
        ek("Taksit", 1 if r["yon"] == "Alacağımız" else -1, r, "taksitler", r["vade"], k, f"Taksit {r['sira'] or ''} {r['aciklama'] or ''}".strip())
    for c_ in satirlar(d, "cekler", "AND durum IN ('Portföyde','Verildi','Ciro edildi')"):
        yon = {"Portföyde": 1, "Verildi": -1, "Ciro edildi": 0}[c_["durum"]]
        ek(c_["tur"], yon, c_, "cekler", c_["vade"], c_["tutar"], f"{c_['tur']} {c_['seri_no']} {c_['banka'] or ''} ({c_['durum']})", kesideci_tipi=c_["kesideci_tipi"], kesideci_ad=c_["kesideci_ad"])
    tem, tutulan = defaultdict(int), defaultdict(int)
    for r in satirlar(d, "hakedisler"):
        tem[r["siparis_id"]] += r["teminat"] or 0
    for sayfa, yon, k in (("alis_faturalari", -1, "alis_k"), ("satis_faturalari", 1, "satis_k")):
        for r in sorted(satirlar(d, sayfa, "AND durum='Kesildi'" if sayfa[0] == "s" else ""), key=lambda r: r["tarih"], reverse=True):
            kal = r["toplam_tl"] - K[k].get(r["id"], 0) - plan[(sayfa[0], r["id"])]
            if yon < 0 and kal > 0 and (x := min(kal, tem.get(r["siparis_id"], 0))):
                kal -= x
                tem[r["siparis_id"]] -= x
                tutulan[r["siparis_id"]] += x
            ek("Fatura", yon, r, sayfa, r["vade"] or r["tarih"], kal, f"Fatura {r['belge_no']}: {r['aciklama']}")
    for r in satirlar(d, "siparisler"):  # hakedişten kesilen teminat iş bitince ödenir, faturanın vadesinde değil
        if t := tutulan.get(r["id"]):
            ek("Teminat", -1, r, "siparisler", r["teminat_vade"] or ay_ekle(date.fromisoformat(r["termin"] or r["tarih"]), 12).isoformat(), t, f"{r['kod']} teminat kesintisi")
    for r in satirlar(d, "cariler", "AND acilis_bakiye<>0"):
        y = 1 if r["acilis_bakiye"] > 0 else -1
        ek("Devir", y, dict(r, cari_id=r["id"]), "cariler", r["acilis_tarihi"] or r["olusturma"][:10], abs(r["acilis_bakiye"]) - K["satis_k" if y > 0 else "alis_k"].get(f"devir{r['id']}", 0), "Devir bakiyesi")
    for h, vd, t in kart_borclari(d):
        ek("Kredi kartı", -1, dict(h, cari_id=None), "hesaplar", vd, t, f"{h['ad']} ekstresi")
    L.sort(key=lambda x: x["vade"])
    return L


def kart_borclari(d):
    """Kart borcunu kesim gününe göre ekstrelere böler. Yapılan ödemeler en eski harcamadan düşülür. [(hesap, son ödeme, TL)]"""
    G, L = hesap_hareketleri(d), []
    for h in satirlar(d, "hesaplar", "AND tur='Kredi Kartı'"):
        har = [(h["acilis_tarihi"] or h["olusturma"][:10], h["acilis_bakiye"] or 0)] + [(x[0], x[1]) for x in G[h["id"]]]
        odenen, son, k = sum(t for _, t in har if t > 0), defaultdict(int), Decimal(str(son_kur(d, h["para_birimi"])))
        for t, tutar in sorted(har):
            if tutar < 0:
                x = min(odenen, -tutar)
                odenen -= x
                g = date.fromisoformat(t)
                kesim = siradaki(g, h["kesim_gunu"]) if h["kesim_gunu"] else g
                son[(siradaki(kesim + timedelta(days=1), h["son_odeme_gunu"]) if h["son_odeme_gunu"] else kesim).isoformat()] += -tutar - x
        L += [(h, v, yuvarla(t * k)) for v, t in sorted(son.items()) if t]
    return L


def avanslar(d):
    K = _kapatan(d)
    return sum(K["avans_alinan"].values()), sum(K["avans_verilen"].values())


def vade(d, proje=None):
    p, b, L = _adlar(d, "projeler", "ad"), date.fromisoformat(bugun()), []
    for v in vadeler(d):
        if proje and v["proje_id"] != proje:
            continue
        g = (date.fromisoformat(v["vade"]) - b).days
        L.append([v["vade"], "GECİKTİ" if g < 0 else "BUGÜN" if g == 0 else "Bu hafta" if g <= 7 else "", g, v["tur"], {1: "Alacağımız", -1: "Borcumuz", 0: "Ciro (takip)"}[v["yon"]], v["cari"], p.get(v["proje_id"], ""), v["aciklama"], v["kalan"]])
    return dict(sutunlar=[("Vade", "tarih", 105), ("Durum", "metin", 90), ("Kalan Gün", "sayi", 90), ("Tür", "metin", 90), ("Yön", "metin", 110), ("Cari", "metin", 210), ("Proje", "metin", 160), ("Açıklama", "metin", 320), ("Kalan Tutar (TL)", "para", 150)], satirlar=L)


def tahmini_giderler(d, son):
    """Geçen ayın maaş, SGK ve kirası tekrar eder; KDV ve tevkifat izleyen ayın 28'inde ödenir varsayımı. [(tarih, tutar)]"""
    b, L = date.fromisoformat(bugun()), []
    ay = b.replace(day=1)
    DG = satirlar(d, "diger_hareketler")
    ayi = lambda g: g.isoformat()[:7]
    bu_ay = {r["tur"] for r in DG if r["tarih"][:7] == ayi(ay)}
    for r in DG:
        if r["tur"] in ("Maaş", "SGK", "Kira") and r["tarih"][:7] == ayi(ay_ekle(ay, -1)):
            for i in range(1, 6):
                g = ay_ekle(date.fromisoformat(r["tarih"]), i)
                if b <= g <= son and not (i == 1 and r["tur"] in bu_ay):
                    L.append((g, r["tutar_tl"]))
    for m in (ay_ekle(ay, -1), ay):
        s, g = kdv(d, m.year)["satirlar"][m.month - 1], ay_ekle(m, 1).replace(day=28)
        t = s[4] + s[6] - sum(r["tutar_tl"] for r in DG if r["tur"] == "Vergi ödemesi" and r["tarih"][:7] == ayi(g))
        if t > 0 and b <= g <= son:
            L.append((g, t))
    return L


def nakit_akis(d, hafta=13):
    B, H = hesap_bakiyeleri(d, bugun()), {h["id"]: h for h in satirlar(d, "hesaplar")}
    bak = sum(yuvarla(b * Decimal(str(son_kur(d, H[i]["para_birimi"])))) for i, b in B.items() if H[i]["tur"] != "Kredi Kartı")
    b0 = date.fromisoformat(bugun())
    gir, cik, tah, gec = [0] * hafta, [0] * hafta, [0] * hafta, 0
    for v in vadeler(d):
        g = (date.fromisoformat(v["vade"]) - b0).days
        if v["yon"] > 0 and g < 0:
            gec += v["kalan"]  # gecikmiş alacağın bu hafta geleceği varsayılmaz
        elif v["yon"] and max(g, 0) // 7 < hafta:
            (gir if v["yon"] > 0 else cik)[max(g, 0) // 7] += v["kalan"]
    for g, t in tahmini_giderler(d, b0 + timedelta(days=7 * hafta - 1)):
        tah[(g - b0).days // 7] += t
    L = []
    for i in range(hafta):
        bas = bak
        bak += gir[i] - cik[i] - tah[i]
        L.append([(b0 + timedelta(days=7 * i)).isoformat(), (b0 + timedelta(days=7 * i + 6)).isoformat(), bas, gir[i], cik[i] + tah[i], bak, tah[i], gec if i == 0 else None])
    return dict(sutunlar=[("Hafta Başı", "tarih", 105), ("Hafta Sonu", "tarih", 105)] + [(a, "para", w) for a, w in (("Dönem Başı Para", 150), ("Beklenen Giriş", 150), ("Beklenen Çıkış", 150), ("Dönem Sonu Para", 150), ("Çıkışın Tahmini Kısmı (maaş, kira, vergi)", 290), ("Sayılmayan Gecikmiş Alacak", 210))], satirlar=L)


def yaslandirma(d):
    b, T = date.fromisoformat(bugun()), defaultdict(lambda: [0] * 5)
    for v in vadeler(d):
        if v["yon"] and v["cari_id"]:
            g = (b - date.fromisoformat(v["vade"])).days
            T[(v["cari"], v["yon"])][0 if g <= 0 else 1 if g <= 30 else 2 if g <= 60 else 3 if g <= 90 else 4] += v["kalan"]
    L = [[c, "Alacağımız" if y > 0 else "Borcumuz", *x, sum(x)] for (c, y), x in sorted(T.items(), key=lambda q: -sum(q[1]))]
    return dict(sutunlar=[("Cari", "metin", 240), ("Yön", "metin", 110)] + [(a, "para", 130) for a in ("Vadesi Gelmemiş", "1-30 Gün", "31-60 Gün", "61-90 Gün", "90+ Gün", "Toplam")], satirlar=L)


def kdv(d, yil):
    M = defaultdict(lambda: [0, 0, 0])
    for y in yevmiye(d, f"{yil}-12-31"):
        if y["hesap"] in ("191", "391"):
            M[y["tarih"][:7]][0 if y["hesap"] == "391" else 1] += y["alacak"] - y["borc"] if y["hesap"] == "391" else y["borc"] - y["alacak"]
    for r in satirlar(d, "alis_faturalari"):
        if r["tarih"][:4] <= str(yil) and r["tevkifat"] not in (None, "Yok"):
            a, b = map(int, r["tevkifat"].split("/"))
            M[r["tarih"][:7]][2] += _tl(r, yuvarla(Decimal(r["kdv_tutari"]) * a / b))
    L, dev = [], 0
    for yl in range(min((int(a[:4]) for a in M), default=yil), yil + 1):  # devir önceki yıllardan gelir
        for m in range(1, 13):
            h, i, t = M[f"{yl}-{m:02d}"]
            n = h - i - dev
            if yl == yil:
                L.append([AYLAR[m - 1], h, i, dev, max(n, 0), max(-n, 0), t])
            dev = max(-n, 0)
    return dict(sutunlar=[("Ay", "metin", 110)] + [(a, "para", 150) for a in ("Hesaplanan KDV", "İndirilecek KDV", "Önceki Aydan Devir", "Ödenecek KDV", "Sonraki Aya Devir", "Tevkifat (2 No'lu)")], satirlar=L)


def eksik_belge(d, proje=None):
    K, S, c, p, L = _kapatan(d), siparis_durumu(d), _adlar(d, "cariler", "unvan"), _adlar(d, "projeler", "ad"), []

    def ek(r, sayfa, no, ne, tutar, tarih):
        if not proje or r.get("proje_id") == proje:
            L.append([tarih, sayfa, no, p.get(r.get("proje_id"), ""), c.get(r.get("cari_id"), ""), ne, tutar])
    SP = {s["id"]: s for s in satirlar(d, "siparisler")}
    for s in SP.values():
        if s["durum"] == "İptal":
            continue
        if not s["sozlesme"] and not (SP.get(s["ana_siparis_id"]) or {}).get("sozlesme"):
            ek(s, "Sipariş", s["kod"], "Sözleşme yüklenmemiş", s["tutar"], s["tarih"])
        x = S.get(s["id"], {})
        f = x.get("odenen", 0) - x.get("fatura_toplam", 0)
        if f > 0:
            ek(s, "Sipariş", s["kod"], "Ödendi ama faturası / fişi gelmedi", f, s["tarih"])
    PR = {x["id"]: x for x in satirlar(d, "projeler")}
    for r in satirlar(d, "satis_faturalari", "AND durum='Kesildi' AND COALESCE(proje_payi,0)=0"):
        if PR.get(r["proje_id"], {}).get("sinif", "").startswith("SP"):
            ek(r, "Satış faturası", r["belge_no"], "Satılan bölümün projedeki payı yazılmamış, maliyeti kâra yansımıyor", r["toplam_tl"], r["tarih"])
    for r in satirlar(d, "odemeler", "AND fatura_id IS NULL AND siparis_id IS NULL AND taksit_id IS NULL"):
        ek(r, "Ödeme", str(r["id"]), "Ödemenin faturası ya da siparişi bağlanmamış", r["tutar_tl"], r["tarih"])
    for r in satirlar(d, "satis_faturalari", "AND durum='Kesilecek'"):
        ek(r, "Satış faturası", str(r["id"]), "Kesilmeyi bekliyor", r["toplam_tl"], r["tarih"])
    for r in satirlar(d, "diger_hareketler", "AND belge IS NULL"):
        ek(r, "Diğer gider", str(r["id"]), "Belge yüklenmemiş", r["tutar_tl"], r["tarih"])
    L.sort()
    return dict(sutunlar=[("Tarih", "tarih", 105), ("Kayıt", "metin", 120), ("No", "metin", 90), ("Proje", "metin", 170), ("Cari", "metin", 210), ("Eksik Olan", "metin", 320), ("Tutar", "para", 140)], satirlar=L)


def teklif_karsilastirma(d, proje=None):
    G, c, p = defaultdict(list), _adlar(d, "cariler", "unvan"), _adlar(d, "projeler", "ad")
    k = _adlar(d, "is_kalemleri", "kalem")
    for t in satirlar(d, "teklifler"):
        if not proje or t["proje_id"] == proje:
            G[(t["proje_id"], t["kalem_id"] or t["aciklama"].lower(), t["tur"], t["birim"])].append(t)
    L = []
    for (pid, kal, tur, _), T in G.items():
        f = {t["id"]: t["birim_fiyat"] * (t["kur"] or 1) for t in T}
        en = min(f.values())
        for t in sorted(T, key=lambda t: f[t["id"]]):
            L.append([p.get(pid), k.get(kal, t["aciklama"]), tur, c.get(t["cari_id"]), f"{t['miktar']:g} {t['birim']}", round(f[t["id"]], 4), _tl(t, t["tutar"]), round(100 * (f[t["id"]] / en - 1), 1), t["vade_gun"], "★ EN UYGUN" if f[t["id"]] == en else "", t["durum"]])
    return dict(sutunlar=[("Proje", "metin", 160), ("İş Kalemi", "metin", 200), ("Tür", "metin", 70), ("Teklif Veren", "metin", 200), ("Miktar", "metin", 90), ("Birim Fiyat (TL)", "fiyat", 120), ("Tutar (TL)", "para", 130), ("En Ucuza Göre Fark %", "oran", 150), ("Vade (gün)", "sayi", 90), ("Sonuç", "metin", 120), ("Durum", "metin", 90)], satirlar=L)


def yevmiye_raporu(d, bas, bit, proje=None):
    c, p = _adlar(d, "cariler", "unvan"), _adlar(d, "projeler", "ad")
    L = [[y["tarih"], y["hesap"], HESAP[y["hesap"]], c.get(y["cari_id"], ""), p.get(y["proje_id"], ""), y["aciklama"], y["borc"], y["alacak"]] for y in yevmiye(d, bit) if (not bas or y["tarih"] >= bas) and (not proje or y["proje_id"] == proje)]
    return dict(sutunlar=[("Tarih", "tarih", 105), ("Hesap", "metin", 70), ("Hesap Adı", "metin", 220), ("Cari", "metin", 200), ("Proje", "metin", 150), ("Açıklama", "metin", 320), ("Borç", "para", 130), ("Alacak", "para", 130)], satirlar=L, toplam=_toplam(L, {6, 7}))


def rapor(d, ad, q):
    def i(x):
        try:
            return int(q.get(x) or 0) or None
        except ValueError:
            return None
    pr, yil, bas, bit = i("proje"), i("yil") or int(bugun()[:4]), q.get("bas") or None, q.get("bit") or None
    return {"mizan": lambda: mizan(d, bas, bit or bugun(), pr), "kar_zarar": lambda: kar_zarar(d, yil, pr), "proje_ozet": lambda: proje_ozet(d), "siparis_kar": lambda: siparis_kar(d, pr),
            "cari_bakiye": lambda: cari_bakiye(d), "cari_ekstre": lambda: cari_ekstre(d, i("cari"), bas, bit), "vade": lambda: vade(d, pr), "nakit_akis": lambda: nakit_akis(d), "yaslandirma": lambda: yaslandirma(d),
            "kdv": lambda: kdv(d, yil), "eksik_belge": lambda: eksik_belge(d, pr), "teklif_karsilastirma": lambda: teklif_karsilastirma(d, pr), "yevmiye": lambda: yevmiye_raporu(d, bas, bit, pr)}[ad]()

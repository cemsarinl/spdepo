"""HTTP uçları. Yetki kontrolü her uçta sunucuda yapılır, ekrandaki gizleme yalnızca kolaylıktır."""
import hashlib, io, json, os, re, secrets, socket, tempfile, threading, zipfile
from contextlib import asynccontextmanager
from urllib.parse import quote, urlsplit

from fastapi import Body, Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask

from . import ajanlar, bildirim, denetim, ekstre, guncelleme, guvenlik as G, kayit, muhasebe as M, sema, veritabani as V, yapayzeka, zamanlayici
from .kayit import Hata
from .sablon import IS_KALEMLERI

CEREZ = "sp_oturum"
WEB = V.KOD / "web"
UZANTI = {"pdf", "jpg", "jpeg", "png", "webp", "heic", "xlsx", "xls", "csv", "docx", "doc", "xml", "zip", "udf"}
IMZA = {"pdf": b"%PDF", "png": b"\x89PNG", "jpg": b"\xff\xd8", "jpeg": b"\xff\xd8", "webp": b"RIFF", "xlsx": b"PK", "docx": b"PK", "zip": b"PK"}


@asynccontextmanager
async def omur(_):
    V.kur()
    with V.baglanti() as d:
        if not d.execute("SELECT 1 FROM kullanicilar").fetchone():
            p = V.VERI / "KURULUM_KODU.txt"
            if not p.exists():
                p.write_text(secrets.token_hex(4).upper())
                os.chmod(p, 0o600)
            print(f"İlk kurulum kodu: {p.read_text()}  (dosya: {p})", flush=True)
    if os.environ.get("SP_ZAMANLAYICI", "1") == "1":
        zamanlayici.baslat()
    yield


app = FastAPI(lifespan=omur, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(Hata)
async def _hata(_, e):
    return JSONResponse({"hata": e.mesaj, "alanlar": e.alanlar}, e.kod)


@app.middleware("http")
async def koruma(r: Request, sonraki):
    if r.method not in ("GET", "HEAD"):
        o = r.headers.get("origin")
        if (o and urlsplit(o).netloc != r.headers.get("host")) or r.headers.get("x-sp") != "1":
            return JSONResponse({"hata": "İstek reddedildi."}, 403)
        try:
            if int(r.headers.get("content-length") or 0) > 60 * 2**20:
                return JSONResponse({"hata": "Dosya çok büyük (en çok 50 MB)."}, 413)
        except ValueError:
            return JSONResponse({"hata": "İstek reddedildi."}, 400)
    y = await sonraki(r)
    y.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    y.headers["X-Content-Type-Options"] = "nosniff"
    y.headers["Referrer-Policy"] = "same-origin"
    y.headers.setdefault("Cache-Control", "no-store" if r.url.path.startswith("/api") else "no-cache")
    return y


def vt():
    with V.baglanti() as d:
        yield d


def ip(r: Request):
    return r.client.host if r.client else None


def kullanici(r: Request, d=Depends(vt)):
    k = G.oturum_kullanicisi(d, r.cookies.get(CEREZ))
    if not k:
        raise Hata("Oturum açın.", kod=401)
    if k["sifre_degismeli"] and r.url.path not in ("/api/ben", "/api/sifre", "/api/cikis"):
        raise Hata("Önce yeni bir şifre belirleyin.", kod=403)
    return k


def yonetici(k=Depends(kullanici)):
    if k["rol"] != "yonetici":
        raise Hata("Bu işlem yalnızca yöneticiye açık.", kod=403)
    return k


def gerek(k, sayfa, seviye=1):
    if sayfa not in sema.SAYFALAR and sayfa not in G.OZEL and not sayfa.startswith("rapor:"):
        raise Hata("Sayfa bulunamadı.", kod=404)
    if G.yetki(k, sayfa) < seviye:
        raise Hata("Bu sayfa için yetkiniz yok.", kod=403)


def sifre_sor(d, k, g, r):
    """Kritik işlemlerde şifreyi (varsa doğrulama kodunu) yeniden ister."""
    a = f"tekrar:{k['id']}"
    if G.cok_deneme(d, a):
        raise Hata("Çok fazla deneme. 15 dakika sonra tekrar deneyin.", kod=429)
    if not G.sifre_dogru(g.get("sifre") or "", k["sifre"]) or (k["totp"] and not G.totp_dogru(k["totp"], g.get("kod"))):
        d.execute("INSERT INTO denemeler VALUES(?,?)", (a, V.damga()))
        V.kaydet_islem(d, k["id"], "sifre_hatali", detay={"yer": r.url.path}, ip=ip(r))
        raise Hata("Şifre ya da doğrulama kodu hatalı.")


# --- oturum -------------------------------------------------------------------
@app.get("/saglik")
def saglik(d=Depends(vt)):
    d.execute("SELECT COUNT(*) FROM kullanicilar").fetchone()
    return {"durum": "iyi", "surum": guncelleme.surum()}


@app.get("/api/kurulum")
def kurulum_gerek(d=Depends(vt)):
    return {"gerekli": not d.execute("SELECT 1 FROM kullanicilar").fetchone()}


def _cerez(y, r, a):
    y.set_cookie(CEREZ, a, httponly=True, samesite="strict", secure=r.url.scheme == "https", max_age=86400, path="/")


@app.post("/api/kurulum")
def kurulum(r: Request, g: dict = Body(), d=Depends(vt)):
    p = V.VERI / "KURULUM_KODU.txt"
    if G.cok_deneme(d, "kurulum"):
        raise Hata("Çok fazla deneme. 15 dakika sonra tekrar deneyin.", kod=429)
    with V.yaz(d):
        if d.execute("SELECT 1 FROM kullanicilar").fetchone() or not p.exists():
            raise Hata("Kurulum zaten yapılmış.")
        kod_dogru = secrets.compare_digest(str(g.get("kod", "")).strip().upper().encode(), p.read_text().strip().encode())
        if kod_dogru:
            _kullanici_alanlari(g, True)
            c = d.execute("INSERT INTO kullanicilar(kullanici,ad,eposta,rol,sifre,olusturma) VALUES(?,?,?,'yonetici',?,?)", (g["kullanici"].strip(), g["ad"].strip(), g.get("eposta"), G.sifrele(g["sifre"]), V.damga()))
            V.kaydet_islem(d, c.lastrowid, "kurulum", ip=ip(r))
            a = G.oturum_ac(d, c.lastrowid, ip(r))
        else:
            d.execute("INSERT INTO denemeler VALUES('kurulum',?)", (V.damga(),))
    if not kod_dogru:
        raise Hata("Kurulum kodu hatalı.")
    p.unlink()
    y = JSONResponse({"tamam": True})
    _cerez(y, r, a)
    return y


@app.post("/api/giris")
def giris(r: Request, g: dict = Body(), d=Depends(vt)):
    ad = str(g.get("kullanici", "")).strip()
    a1, a2 = f"ip:{ip(r)}", f"ad:{V.kucuk(ad)}"
    if G.cok_deneme(d, a1, 20) or G.cok_deneme(d, a2):
        raise Hata("Çok fazla hatalı deneme. 15 dakika sonra tekrar deneyin.", kod=429)
    k = d.execute("SELECT * FROM kullanicilar WHERE kullanici=? AND aktif=1", (ad,)).fetchone()
    tamam = G.sifre_dogru(str(g.get("sifre", "")), k["sifre"] if k else G.SAHTE) and k
    if tamam and k["totp"]:
        if not g.get("kod"):
            return {"kod_gerekli": True}
        tamam = G.totp_dogru(k["totp"], g["kod"])
    with V.yaz(d):
        if not tamam:
            d.executemany("INSERT INTO denemeler VALUES(?,?)", [(a1, V.damga()), (a2, V.damga())])
            V.kaydet_islem(d, k["id"] if k else None, "giris_hatali", detay={"kullanici": ad[:60]}, ip=ip(r))
        else:
            d.execute("DELETE FROM denemeler WHERE anahtar=?", (a2,))
            V.kaydet_islem(d, k["id"], "giris", ip=ip(r))
            a = G.oturum_ac(d, k["id"], ip(r))
    if not tamam:
        raise Hata("Kullanıcı adı, şifre ya da kod hatalı.")
    y = JSONResponse({"tamam": True})
    _cerez(y, r, a)
    return y


@app.post("/api/cikis")
def cikis(r: Request, d=Depends(vt)):
    G.oturum_kapat(d, r.cookies.get(CEREZ))
    y = JSONResponse({"tamam": True})
    y.delete_cookie(CEREZ, path="/")
    return y


@app.post("/api/sifre")
def sifre_degistir(r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    sifre_sor(d, k, g, r)
    if h := G.sifre_uygun(g.get("yeni")):
        raise Hata(h)
    if g["yeni"] == g["sifre"]:
        raise Hata("Yeni şifre eskisiyle aynı olamaz.")
    with V.yaz(d):
        d.execute("UPDATE kullanicilar SET sifre=?,sifre_degismeli=0 WHERE id=?", (G.sifrele(g["yeni"]), k["id"]))
        d.execute("DELETE FROM oturumlar WHERE kullanici_id=? AND anahtar<>?", (k["id"], G._oz(r.cookies.get(CEREZ))))
        V.kaydet_islem(d, k["id"], "sifre_degisti", ip=ip(r))
    return {"tamam": True}


@app.post("/api/iki_adim")
def iki_adim(r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    if g.get("adim") == "hazirla":
        s = G.totp_yeni()
        return {"gizli": s, "adres": f"otpauth://totp/SP%20Denetim:{quote(k['kullanici'])}?secret={s}&issuer=SP%20Denetim"}
    sifre_sor(d, k, dict(g, kod=g.get("eski_kod")), r)
    gizli = None if g.get("adim") == "kapat" else g.get("gizli")
    if gizli is not None and (not re.fullmatch(r"[A-Z2-7]{32}", gizli) or not G.totp_dogru(gizli, g.get("kod"))):
        raise Hata("Telefondaki 6 haneli kod uyuşmuyor.")
    with V.yaz(d):
        d.execute("UPDATE kullanicilar SET totp=? WHERE id=?", (gizli, k["id"]))
        V.kaydet_islem(d, k["id"], "iki_adim_" + ("acildi" if gizli else "kapandi"), ip=ip(r))
    return {"tamam": True}


@app.get("/api/ben")
def ben(k=Depends(kullanici), d=Depends(vt)):
    sy = {s: G.yetki(k, s) for s in [*sema.SAYFALAR, *G.OZEL]}
    return dict(id=k["id"], ad=k["ad"], rol=k["rol"], rol_adi=G.ROLLER[k["rol"]], sifre_degismeli=bool(k["sifre_degismeli"]), iki_adim=bool(k["totp"]), surum=guncelleme.surum(), sirket=V.ayar(d, "sirket_adi"), bugun=V.bugun(),
                sayfalar={s: dict(t, yetki=sy[s]) for s, t in sema.SAYFALAR.items() if sy[s]}, ekstre=sy["ekstreler"], tamamlanabilir=sema.TAMAMLANABILIR, cek_gecis=[[a, b] for a, b in kayit.CEK_GECIS],
                raporlar={a: b for a, (b, _) in sema.RAPORLAR.items() if G.yetki(k, "rapor:" + a)})


@app.get("/api/durum")
def durum(k=Depends(kullanici), d=Depends(vt)):
    """30 saniyede bir sorulur: başkası kayıt girdiyse ekran kendini tazeler."""
    y = dict(degisim=d.execute("SELECT COALESCE(MAX(id),0) FROM islem_kaydi").fetchone()[0], okunan=d.execute("SELECT COUNT(*) FROM ekstreler WHERE durum='Okunuyor' AND silindi=0").fetchone()[0])
    if k["rol"] in ("yonetici", "finans"):
        L = [v for v in bildirim.yaklasan(d)]
        y["vade"] = dict(sayi=len(L), gecikti=sum(1 for v in L if v["gun"] < 0), bugun=sum(1 for v in L if v["gun"] == 0), liste=L[:12])
    if k["rol"] == "yonetici":
        y["talep"] = d.execute("SELECT COUNT(*) FROM talepler WHERE durum='bekliyor'").fetchone()[0]
        y["bulgu"] = dict(acil=d.execute("SELECT COUNT(*) FROM bulgular WHERE durum='acik' AND onem=3").fetchone()[0], yeni=d.execute("SELECT COUNT(*) FROM bulgular WHERE durum='acik' AND goruldu=0").fetchone()[0])
        y["rapor"] = d.execute("SELECT COUNT(*) FROM ajan_raporlari WHERE goruldu=0").fetchone()[0]
    else:
        y["taleplerim"] = d.execute("SELECT COUNT(*) FROM talepler WHERE durum='bekliyor' AND isteyen=?", (k["id"],)).fetchone()[0]
    return y


# --- kayıtlar -------------------------------------------------------------------
@app.get("/api/s/{sayfa}")
def liste(sayfa: str, proje: int | None = None, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa)
    T = sema.SAYFALAR[sayfa]
    kos, p = "silindi=0", []
    if proje and any(a["ad"] == "proje_id" for a in T["alanlar"]):
        kos, p = kos + " AND proje_id=?", [proje]
    L = [dict(r) for r in d.execute(f"SELECT * FROM (SELECT * FROM {sayfa} WHERE {kos} ORDER BY id DESC LIMIT 5000) ORDER BY id", p)]
    M.sanal_alanlar(d, sayfa, L)
    bek = {r[0] for r in d.execute("SELECT kayit_id FROM talepler WHERE sayfa=? AND durum='bekliyor' AND tur<>'onay'", (sayfa,))}
    ku = {r[0]: r[1] for r in d.execute("SELECT id,ad FROM kullanicilar")}
    for r in L:
        r["giren"] = ku.get(r["olusturan"], "")
        r["talep_var"] = r["id"] in bek
    return {"satirlar": L}


@app.get("/api/secenekler")
def secenekler(k=Depends(kullanici), d=Depends(vt)):
    """Açılır listeler için kısa kayıt adları."""
    y = {}
    for s in sema.BAGLI:
        if not G.yetki(k, s):
            continue
        T = sema.SAYFALAR[s]
        kol = {a["ad"] for a in T["alanlar"]}
        ek = [x for x in ("proje_id", "cari_id", "tutar", "toplam", "tur", "yon", "para_birimi", "kar_orani", "musteri_id", "belge_no", "sinif", "vade", "tip", "birim", "birim_fiyat") if x in kol]
        e2 = T.get("etiket2")
        y[s] = [dict(id=r["id"], ad=" · ".join(str(x) for x in (r[T["etiket"]], r[e2] if e2 else None) if x), onay=r["onay"], **{x: r[x] for x in ek}) for r in d.execute(f"SELECT * FROM {s} WHERE silindi=0 ORDER BY id DESC LIMIT 5000")]
    return y


@app.post("/api/s/{sayfa}")
def ekle(sayfa: str, r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa, 2)
    id, neden = kayit.ekle(d, k, sayfa, g, ip(r))
    return {"id": id, "onay_bekliyor": neden}


@app.put("/api/s/{sayfa}/{id}")
def degistir(sayfa: str, id: int, r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa, 2)
    return {"sonuc": kayit.degistir(d, k, sayfa, id, g.get("alanlar") or {}, g.get("neden"), ip(r))}


@app.post("/api/s/{sayfa}/{id}/sil")
def sil(sayfa: str, id: int, r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa, 2)
    return {"sonuc": kayit.sil(d, k, sayfa, id, g.get("neden"), ip(r))}


@app.post("/api/s/{sayfa}/{id}/tamamla")
def tamamla(sayfa: str, id: int, r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa, 2)
    kayit.tamamla(d, k, sayfa, id, g, ip(r))
    return {"tamam": True}


@app.get("/api/s/{sayfa}/{id}/gecmis")
def gecmis(sayfa: str, id: int, k=Depends(kullanici), d=Depends(vt)):
    # Ekstre denetim notları ve bulgular bu yoldan sızmasın: yalnızca veri sayfalarının geçmişi açıktır.
    if sayfa not in sema.SAYFALAR:
        raise Hata("Böyle bir sayfa yok.", kod=404)
    gerek(k, sayfa)
    L = [dict(zaman=r["zaman"], kim=r["ad"], islem=r["islem"], detay=json.loads(r["detay"] or "null")) for r in d.execute("SELECT i.*,k.ad FROM islem_kaydi i LEFT JOIN kullanicilar k ON k.id=i.kullanici_id WHERE sayfa=? AND kayit_id=? ORDER BY i.id", (sayfa, id))]
    return {"gecmis": L, "basliklar": {a["ad"]: a["baslik"] for a in sema.SAYFALAR[sayfa]["alanlar"]} if sayfa in sema.SAYFALAR else {}}


@app.post("/api/cek/{id}/islem")
def cek_islem(id: int, r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "cekler", 2)
    return {"durum": kayit.cek_islem(d, k, id, g, ip(r))}


@app.post("/api/cek/{id}/geri_al")
def cek_geri(id: int, r: Request, k=Depends(yonetici), d=Depends(vt)):
    kayit.cek_geri_al(d, k, id, ip(r))
    return {"tamam": True}


@app.post("/api/siparis/{id}/kapat")
def siparis_kapat(id: int, r: Request, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "siparisler", 2)
    kayit.siparis_kapat(d, k, id, ip(r))
    return {"tamam": True}


@app.post("/api/siparis/{id}/durum")
def siparis_durum(id: int, r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    if g.get("durum") not in ("Açık", "İptal"):
        raise Hata("Geçersiz durum.")
    with V.yaz(d):
        d.execute("UPDATE siparisler SET durum=? WHERE id=?", (g["durum"], id))
        V.kaydet_islem(d, k["id"], "siparis_durum", "siparisler", id, {"durum": g["durum"]}, ip(r))
    return {"tamam": True}


@app.post("/api/taksit_olustur")
def taksit(r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "taksitler", 2)
    return {"adet": kayit.taksit_olustur(d, k, g, ip(r))}


@app.post("/api/sablon/{proje}")
def sablon(proje: int, r: Request, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "is_kalemleri", 2)
    with V.yaz(d):
        var = {(x[0], x[1]) for x in d.execute("SELECT asama,kalem FROM is_kalemleri WHERE proje_id=? AND silindi=0", (proje,))}
        n = 0
        for a, kl, b, t in IS_KALEMLERI:
            if (a, kl) not in var:
                kayit.ekle(d, k, "is_kalemleri", dict(proje_id=proje, asama=a, kalem=kl, birim=b, tur=t), ip(r))
                n += 1
    return {"adet": n}


# --- belgeler -------------------------------------------------------------------
@app.post("/api/belge")
def belge_yukle(r: Request, dosya: UploadFile = File(), sayfa: str = Form(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, sayfa, 2)
    ham = dosya.file.read(50 * 2**20 + 1)
    ad = re.sub(r"[\x00-\x1f/\\]", "_", dosya.filename or "belge")[-150:]
    uz = ad.rsplit(".", 1)[-1].lower() if "." in ad else ""
    if uz not in UZANTI:
        raise Hata("Bu dosya türü yüklenemez. PDF, fotoğraf, Excel ya da Word dosyası seçin.")
    if not ham or len(ham) > 50 * 2**20:
        raise Hata("Dosya boş ya da çok büyük (en çok 50 MB).")
    if uz in IMZA and not ham.lstrip()[:8].startswith(IMZA[uz]):
        raise Hata("Dosyanın içeriği uzantısıyla uyuşmuyor, bozuk olabilir.")
    sha = hashlib.sha256(ham).hexdigest()
    p = V.VERI / "belgeler" / sha[:2] / f"{sha}.{uz}"
    if not p.exists():
        p.parent.mkdir(exist_ok=True)
        fd, t = tempfile.mkstemp(dir=p.parent)
        with os.fdopen(fd, "wb") as f:
            f.write(ham)
        os.replace(t, p)
    with V.yaz(d):
        c = d.execute("INSERT INTO belgeler(ad,uzanti,sha,boyut,sayfa,yukleyen,zaman,supheli) VALUES(?,?,?,?,?,?,?,?)", (ad, uz, sha, len(ham), sayfa, k["id"], V.damga(), ekstre.belge_supheli(ham, uz)))
        V.kaydet_islem(d, k["id"], "belge", sayfa, c.lastrowid, {"ad": ad, "sha": sha}, ip(r))
    return {"id": c.lastrowid, "ad": ad}


@app.get("/api/belge/{id}")
def belge(id: int, k=Depends(kullanici), d=Depends(vt)):
    b = d.execute("SELECT * FROM belgeler WHERE id=?", (id,)).fetchone()
    if not b:
        raise Hata("Belge bulunamadı.", kod=404)
    if k["rol"] != "yonetici":
        gerek(k, b["sayfa"])
    p = V.VERI / "belgeler" / b["sha"][:2] / f"{b['sha']}.{b['uzanti']}"
    if not p.exists():
        raise Hata("Belge dosyası sunucuda bulunamadı.", kod=404)
    mt = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(b["uzanti"])
    h = {"Content-Security-Policy": "default-src 'none'; img-src 'self'; object-src 'self'; style-src 'unsafe-inline'"}
    return FileResponse(p, media_type=mt or "application/octet-stream", filename=b["ad"], content_disposition_type="inline" if mt else "attachment", headers=h)


# --- onay kutusu ------------------------------------------------------------------
@app.get("/api/talepler")
def talepler(k=Depends(kullanici), d=Depends(vt)):
    kos, p = ("1=1", ()) if k["rol"] == "yonetici" else ("t.isteyen=?", (k["id"],))
    L, ad = [], {}
    for s in sema.BAGLI:
        ad[s] = {r[0]: r[1] for r in d.execute(f"SELECT id,{sema.SAYFALAR[s]['etiket']} FROM {s}")}

    C = {r["id"]: r for r in d.execute("SELECT c.*,k.ad AS acan FROM cariler c LEFT JOIN kullanicilar k ON k.id=c.olusturan")}

    def kart(i):  # aynı adlı iki cari kartı karışmasın
        c = C.get(i)
        return c and f"{c['unvan']} [{c['kod']}, IBAN {c['iban'] or 'yok'}, {M.tr_tarih(c['olusturma'][:10])} {c['acan'] or ''} açtı]"

    def okunur(sayfa, x):
        y = []
        for a in sema.SAYFALAR[sayfa]["alanlar"]:
            v = x.get(a["ad"])
            if v is not None and not a.get("sanal"):
                y.append(dict(ad=a["ad"], baslik=a["baslik"], tip=a["tip"], deger=(kart(v) if a["ref"] == "cariler" and k["rol"] == "yonetici" else ad[a["ref"]].get(v)) if a["tip"] == "ref" else v))
        return y
    for t in d.execute(f"SELECT t.*,k.ad AS kim,y.ad AS karar FROM talepler t LEFT JOIN kullanicilar k ON k.id=t.isteyen LEFT JOIN kullanicilar y ON y.id=t.karar_veren WHERE {kos} ORDER BY (t.durum='bekliyor') DESC, t.id DESC LIMIT 300", p).fetchall():
        r = kayit.getir(d, t["sayfa"], t["kayit_id"], True) or {}
        L.append(dict(id=t["id"], tur=t["tur"], sayfa=t["sayfa"], sayfa_adi=sema.SAYFALAR[t["sayfa"]]["baslik"], kayit_id=t["kayit_id"], neden=t["neden"], durum=t["durum"], kim=t["kim"], zaman=t["zaman"], karar=t["karar"], karar_notu=t["karar_notu"],
                      kayit=okunur(t["sayfa"], r), eski=okunur(t["sayfa"], json.loads(t["eski"] or "{}") or {}), oneri=okunur(t["sayfa"], json.loads(t["oneri"] or "{}") or {})))
    return {"talepler": L}


@app.post("/api/talepler/{id}")
def talep_karar(id: int, r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    if not isinstance(g.get("kabul"), bool):
        raise Hata("Karar belirtilmemiş.")
    kayit.karar(d, k, id, g["kabul"], g.get("not"), ip(r))
    return {"tamam": True}


# --- raporlar ------------------------------------------------------------------------
@app.get("/api/rapor/{ad}")
def rapor(ad: str, r: Request, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "rapor:" + ad)
    return dict(M.rapor(d, ad, r.query_params), baslik=sema.RAPORLAR[ad][0])


def _xlsx(baslik, sutunlar, satirlar, toplam=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from datetime import date
    wb = Workbook()
    w = wb.active
    w.title = re.sub(r"[\[\]:*?/\\]", "-", baslik)[:31]
    w.append([s[0] for s in sutunlar])
    for c in w[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="125B87")
    bic = {"para": "#,##0.00", "fiyat": "#,##0.00##", "oran": "0.0#", "sayi": "0.###", "tarih": "DD.MM.YYYY"}

    def yaz(L):
        s = []
        for (_, t, *_x), v in zip(sutunlar, L):
            if t == "para" and isinstance(v, (int, float)):
                v = v / 100
            elif t == "tarih" and re.fullmatch(r"\d{4}-\d\d-\d\d", str(v or "")):
                v = date.fromisoformat(v)
            elif isinstance(v, str) and v[:1] in "=+-@\t\r":
                v = "'" + v  # formül enjeksiyonuna karşı
            s.append(v)
        w.append(s)
        for c, (_, t, *_x) in zip(w[w.max_row], sutunlar):
            if t in bic:
                c.number_format = bic[t]
    for L in satirlar:
        yaz(L)
    if toplam:
        yaz(toplam)
        for c in w[w.max_row]:
            c.font = Font(bold=True)
    for i, s in enumerate(sutunlar, 1):
        w.column_dimensions[get_column_letter(i)].width = max((s[2] if len(s) > 2 else 120) / 7, 9)
    w.freeze_panes = "A2"
    w.auto_filter.ref = w.dimensions
    b = io.BytesIO()
    wb.save(b)
    return Response(b.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(baslik)}.xlsx"})


@app.get("/api/excel/{tur}/{ad}")
def excel(tur: str, ad: str, r: Request, k=Depends(kullanici), d=Depends(vt)):
    if tur == "rapor":
        gerek(k, "rapor:" + ad)
        x = M.rapor(d, ad, r.query_params)
        bas, st, sa, to = sema.RAPORLAR[ad][0], x["sutunlar"], x["satirlar"], x.get("toplam")
    else:
        gerek(k, ad)
        if ad not in sema.SAYFALAR:
            raise Hata("Sayfa bulunamadı.", kod=404)
        T = sema.SAYFALAR[ad]
        pr = r.query_params.get("proje")
        L = liste(ad, int(pr) if pr and pr.isdigit() else None, k, d)["satirlar"]
        et = {a["ref"]: {q[0]: q[1] for q in d.execute(f"SELECT id,{sema.SAYFALAR[a['ref']]['etiket']} FROM {a['ref']}")} for a in T["alanlar"] if a["tip"] == "ref"}
        bel = {q[0]: q[1] for q in d.execute("SELECT id,ad FROM belgeler")}
        bas, to = T["baslik"], None
        st = [("No", "sayi", 60)] + [(a["baslik"], "metin" if a["tip"] in ("ref", "dosya") else a["tip"], a["gen"]) for a in T["alanlar"]] + [("Giren", "metin", 120), ("Giriş Zamanı", "metin", 140)]
        sa = [[x["id"], *(et[a["ref"]].get(x.get(a["ad"])) if a["tip"] == "ref" else bel.get(x.get(a["ad"])) if a["tip"] == "dosya" else x.get(a["ad"]) for a in T["alanlar"]), x["giren"], x["olusturma"]] for x in L]
    V.kaydet_islem(d, k["id"], "excel", ad, ip=ip(r))
    return _xlsx(bas, st, sa, to)


# --- ekstreler ------------------------------------------------------------------------
@app.get("/api/ekstreler")
def ekstreler(k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "ekstreler")
    L = [dict(r, uyarilar=json.loads(r["uyarilar"])) for r in d.execute("""SELECT e.*,h.ad AS hesap,k.ad AS giren,(SELECT COUNT(*) FROM ekstre_satirlari s WHERE s.ekstre_id=e.id) AS satir,
        (SELECT COUNT(*) FROM ekstre_satirlari s WHERE s.ekstre_id=e.id AND s.eslesen IS NULL AND s.mukerrer=0) AS acik FROM ekstreler e JOIN hesaplar h ON h.id=e.hesap_id LEFT JOIN kullanicilar k ON k.id=e.olusturan WHERE e.silindi=0 ORDER BY e.id DESC LIMIT 500""")]
    if k["rol"] != "yonetici":  # şüphe notları yalnızca yöneticiye görünür
        for e in L:
            e["uyarilar"] = [u for u in e["uyarilar"] if e["durum"] == "Hata" or not u.startswith(("ŞÜPHE", "TUTARSIZ"))]
            e["durum"] = "Okundu" if e["durum"] == "Kontrol gerekli" else e["durum"]
    return {"ekstreler": L, "ai": yapayzeka.var_mi()}


@app.post("/api/ekstreler")
def ekstre_yukle(r: Request, g: dict = Body(), k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "ekstreler", 2)
    id = ekstre.yukle(d, k, g.get("hesap_id"), g.get("donem"), g.get("baslangic"), g.get("bitis"), g.get("belge_id"), ip(r))
    threading.Thread(target=ekstre.isle, args=(id, k["id"]), daemon=True).start()
    return {"id": id}


@app.get("/api/ekstreler/{id}")
def ekstre_satirlar(id: int, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "ekstreler")
    return {"satirlar": [dict(r) for r in d.execute("SELECT s.* FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id WHERE ekstre_id=? AND e.silindi=0 ORDER BY sira", (id,))]}


@app.post("/api/ekstreler/{id}/yeniden")
def ekstre_yeniden(id: int, k=Depends(kullanici), d=Depends(vt)):
    gerek(k, "ekstreler", 2)
    if not d.execute("UPDATE ekstreler SET durum='Okunuyor' WHERE id=? AND durum='Hata' AND silindi=0", (id,)).rowcount:
        raise Hata("Yalnızca okunamayan ekstre yeniden okutulabilir.")
    threading.Thread(target=ekstre.isle, args=(id, k["id"]), daemon=True).start()
    return {"tamam": True}


@app.post("/api/ekstreler/{id}/sil")
def ekstre_sil(id: int, r: Request, k=Depends(yonetici), d=Depends(vt)):
    with V.yaz(d):
        d.execute("UPDATE ekstreler SET silindi=1 WHERE id=?", (id,))
        V.kaydet_islem(d, k["id"], "sil", "ekstreler", id, ip=ip(r))
    # Silinenin "mükerrer" saydırdığı satırlar yeniden geçerli olsun.
    for e in d.execute("SELECT id,hesap_id FROM ekstreler WHERE silindi=0 AND hesap_id=(SELECT hesap_id FROM ekstreler WHERE id=?) ORDER BY id", (id,)).fetchall():
        with V.yaz(d):
            for s in d.execute("SELECT id,tarih,tutar FROM ekstre_satirlari WHERE ekstre_id=? AND mukerrer=1", (e["id"],)).fetchall():
                q = "SELECT COUNT(*) FROM ekstre_satirlari s JOIN ekstreler e ON e.id=s.ekstre_id WHERE e.silindi=0 AND s.hesap_id=? AND s.tarih=? AND s.tutar=? AND s.mukerrer=0 AND s.ekstre_id<>?"
                if not d.execute(q, (e["hesap_id"], s["tarih"], s["tutar"], e["id"])).fetchone()[0]:
                    d.execute("UPDATE ekstre_satirlari SET mukerrer=0 WHERE id=?", (s["id"],))
    ekstre.eslestir(d)
    return {"tamam": True}


# --- yönetici -------------------------------------------------------------------------
def onaysiz_cikislar(d, gun=7):
    """Yönetici onayı olmadan son günlerde işlenen para çıkışları."""
    L = []
    for r in denetim.cikislar(d):
        if r["rol"] != "yonetici" and denetim.gun(r["giris"], V.bugun()) <= gun and not d.execute("SELECT 1 FROM talepler WHERE tur='onay' AND durum='onaylandi' AND sayfa=? AND kayit_id=?", (r["sayfa"], r["id"])).fetchone():
            L.append({x: r[x] for x in ("sayfa", "id", "tarih", "ne", "kime", "tutar_tl", "giren")})
    return sorted(L, key=lambda r: -r["tutar_tl"])[:30]


@app.get("/api/pano")
def pano(k=Depends(yonetici), d=Depends(vt)):
    b = V.bugun()
    yil, bu_ay = int(b[:4]), int(b[5:7])
    iki = {(y, i): m for y in (yil - 1, yil) for i, m in M.kar_zarar_aylik(d, y).items()}
    son12 = [q for q in iki if (yil - 1, bu_ay) < q <= (yil, bu_ay)]
    V_, B = M.vadeler(d), M.hesap_bakiyeleri(d, b)
    Hs = M.satirlar(d, "hesaplar")
    tl = {h["id"]: kayit.yuvarla(B[h["id"]] * M.son_kur(d, h["para_birimi"])) for h in Hs}
    H = [dict(ad=h["ad"], tur=h["tur"], pb=h["para_birimi"], bakiye=B[h["id"]], tl=tl[h["id"]]) for h in Hs]
    avans_al, avans_ver = M.avanslar(d)
    dilim = lambda yon, a, z: sum(v["kalan"] for v in V_ if v["yon"] == yon and a <= (__import__("datetime").date.fromisoformat(v["vade"]) - __import__("datetime").date.fromisoformat(b)).days <= z)
    ay = iki[(yil, bu_ay)]
    net = lambda m: m["gelir"] - m["maliyet"] - m["gider"] + m["diger"]
    mz = M.mizan(d, None, b)
    return dict(hesaplar=H, para=sum(h["tl"] for h in H if h["tur"] != "Kredi Kartı"), kart=sum(h["tl"] for h in H if h["tur"] == "Kredi Kartı"), avans_alinan=avans_al, avans_verilen=avans_ver, onaysiz=onaysiz_cikislar(d),
                alacak=sum(v["kalan"] for v in V_ if v["yon"] > 0), borc=sum(v["kalan"] for v in V_ if v["yon"] < 0), geciken_alacak=dilim(1, -9999, -1), geciken_borc=dilim(-1, -9999, -1), hafta_giris=dilim(1, 0, 6), hafta_cikis=dilim(-1, 0, 6),
                ay=dict(ay, net=net(ay)), yil_net=sum(net(m) for (y, _), m in iki.items() if y == yil), yil=yil, yil12_net=sum(net(iki[q]) for q in son12),
                aylar=[dict(ay=M.AYLAR[i - 1][:3], tam=f"{M.AYLAR[i - 1]} {y}", **iki[y, i], net=net(iki[y, i])) for y, i in son12],
                nakit=M.nakit_akis(d)["satirlar"], projeler=M.proje_ozet(d)["satirlar"], vade=[dict(v) for v in V_ if v["yon"]][:15], mizan_dengeli=(mz["toplam"] or [0] * 7)[3] == (mz["toplam"] or [0] * 7)[4])


@app.get("/api/ajanlar")
def ajan_ekrani(k=Depends(yonetici), d=Depends(vt)):
    bul = [dict(r) for r in d.execute("SELECT * FROM bulgular WHERE durum='acik' OR (durum<>'acik' AND son>=date('now','-30 day')) ORDER BY (durum='acik') DESC, onem DESC, goruldu, id DESC LIMIT 600")]
    rap = [dict(r, icerik=json.loads(r["icerik"])) for r in d.execute("SELECT * FROM ajan_raporlari ORDER BY id DESC LIMIT 60")]
    for r in bul:
        r["sayfa_adi"] = denetim.M_BASLIK.get(r["sayfa"], {"ekstreler": "Ekstreler", "belgeler": "Belgeler", "talepler": "Talepler"}.get(r["sayfa"], ""))
    d.execute("UPDATE bulgular SET goruldu=1 WHERE goruldu=0")
    d.execute("UPDATE ajan_raporlari SET goruldu=1 WHERE goruldu=0")
    return {"ajanlar": {a: x[0] for a, x in ajanlar.AJANLAR.items()}, "bulgular": bul, "raporlar": rap, "ai": yapayzeka.var_mi(), "calisiyor": ajanlar._calisiyor["durum"]}


@app.post("/api/ajanlar/calistir")
def ajan_calistir(k=Depends(yonetici)):
    threading.Thread(target=ajanlar.arkada_uret, daemon=True).start()
    return {"tamam": True}


@app.post("/api/ajanlar/tara")
def ajan_tara(k=Depends(yonetici), d=Depends(vt)):
    return {"adet": denetim.calistir(d)}


@app.post("/api/bulgu/{id}")
def bulgu(id: int, r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    if g.get("durum") not in ("acik", "kapali"):
        raise Hata("Geçersiz durum.")
    with V.yaz(d):
        d.execute("UPDATE bulgular SET durum=?,yonetici_notu=?,son=?,kapali_tutar=tutar WHERE id=?", (g["durum"], g.get("not"), V.damga(), id))
        V.kaydet_islem(d, k["id"], "bulgu_" + g["durum"], "bulgular", id, {"not": g.get("not")}, ip(r))
    return {"tamam": True}


@app.get("/api/islem_kaydi")
def islem_kaydi(kim: int | None = None, k=Depends(yonetici), d=Depends(vt)):
    return {"kayitlar": [dict(r) for r in d.execute("SELECT i.id,i.zaman,i.islem,i.sayfa,i.kayit_id,i.detay,i.ip,k.ad AS kim FROM islem_kaydi i LEFT JOIN kullanicilar k ON k.id=i.kullanici_id WHERE ? IS NULL OR i.kullanici_id=? ORDER BY i.id DESC LIMIT 1000", (kim, kim))], "bozuk": V.zincir_kontrol(d)}


def _kullanici_alanlari(g, yeni):
    if yeni and not re.fullmatch(r"[\w.\-]{3,40}", str(g.get("kullanici", "")).strip()):
        raise Hata("Kullanıcı adı en az 3 harf olmalı, boşluk içermemeli.")
    if not str(g.get("ad") or "").strip():
        raise Hata("Ad soyad yazın.")
    if (yeni or g.get("sifre")) and (h := G.sifre_uygun(g.get("sifre"))):
        raise Hata(h)


@app.get("/api/kullanicilar")
def kullanicilar(k=Depends(yonetici), d=Depends(vt)):
    L = [dict(id=r["id"], kullanici=r["kullanici"], ad=r["ad"], eposta=r["eposta"], rol=r["rol"], aktif=r["aktif"], iki_adim=bool(r["totp"]), yetkiler=json.loads(r["yetkiler"] or "{}")) for r in d.execute("SELECT * FROM kullanicilar")]
    sayfalar = [dict(ad=s, baslik=t["baslik"], vars={r: G.rol_yetkisi(r, s) for r in G.ROLLER}) for s, t in sema.SAYFALAR.items()] + [dict(ad="ekstreler", baslik="Banka / Kart Ekstreleri", vars={r: G.rol_yetkisi(r, "ekstreler") for r in G.ROLLER})]
    sayfalar += [dict(ad="rapor:" + a, baslik="Rapor: " + b, rapor=True, vars={r: "gor" if r == "yonetici" or not (ozel or r == "satinalma") else "yok" for r in G.ROLLER}) for a, (b, ozel) in sema.RAPORLAR.items()]
    return {"kullanicilar": L, "roller": G.ROLLER, "sayfalar": sayfalar}


@app.post("/api/kullanicilar")
def kullanici_kaydet(r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    id = g.get("id")
    _kullanici_alanlari(g, not id)
    if g.get("rol") not in G.ROLLER:
        raise Hata("Rol seçin.")
    y = {s: v for s, v in (g.get("yetkiler") or {}).items() if (s in sema.SAYFALAR or s in G.OZEL or s.startswith("rapor:")) and v in G.SEVIYE}
    sifre_sor(d, k, dict(sifre=g.get("yonetici_sifre"), kod=g.get("yonetici_kod")), r)
    with V.yaz(d):
        if id:
            if id == k["id"] and (g["rol"] != "yonetici" or not g.get("aktif", 1)):
                raise Hata("Kendi yöneticiliğinizi kaldıramazsınız.")
            d.execute("UPDATE kullanicilar SET ad=?,eposta=?,rol=?,aktif=?,yetkiler=? WHERE id=?", (g["ad"].strip(), g.get("eposta"), g["rol"], int(bool(g.get("aktif", 1))), json.dumps(y), id))
            if g.get("sifre"):
                d.execute("UPDATE kullanicilar SET sifre=?,sifre_degismeli=? WHERE id=?", (G.sifrele(g["sifre"]), int(id != k["id"]), id))
            if g.get("iki_adim_sifirla"):
                d.execute("UPDATE kullanicilar SET totp=NULL WHERE id=?", (id,))
            if id != k["id"]:
                d.execute("DELETE FROM oturumlar WHERE kullanici_id=?", (id,))
        else:
            if d.execute("SELECT 1 FROM kullanicilar WHERE kullanici=?", (g["kullanici"].strip(),)).fetchone():
                raise Hata("Bu kullanıcı adı zaten var.")
            id = d.execute("INSERT INTO kullanicilar(kullanici,ad,eposta,rol,sifre,yetkiler,sifre_degismeli,olusturma) VALUES(?,?,?,?,?,?,1,?)", (g["kullanici"].strip(), g["ad"].strip(), g.get("eposta"), g["rol"], G.sifrele(g["sifre"]), json.dumps(y), V.damga())).lastrowid
        V.kaydet_islem(d, k["id"], "kullanici", "kullanicilar", id, {"rol": g["rol"], "aktif": g.get("aktif", 1), "yetkiler": y, "sifre_verildi": bool(g.get("sifre"))}, ip(r))
    return {"id": id}


def adresler():
    """Bu sunucuya ağdaki diğer bilgisayarlardan ulaşılan adresler."""
    ev, kapi = os.environ.get("SP_ADRES", "127.0.0.1"), os.environ.get("SP_PORT", "8600")
    if ev != "0.0.0.0":
        return [] if ev in ("127.0.0.1", "localhost") else [f"http://{ev}:{kapi}"]
    try:
        L = {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        L = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # paket gönderilmez, yalnızca çıkış adresi öğrenilir
            L.add(s.getsockname()[0])
        except OSError:
            pass
    return [f"http://{a}:{kapi}" for a in sorted(L) if not a.startswith(("127.", "169.254."))]


@app.post("/api/ai_dene")
def ai_dene(k=Depends(yonetici), d=Depends(vt)):
    try:
        yapayzeka.yapili_cevap(d, "Kısa bağlantı denemesi.", "durum alanına tamam yaz.", {"type": "object", "properties": {"durum": {"type": "string"}}, "required": ["durum"]}, "low", 2000)
    except yapayzeka.AiHata as e:
        raise Hata(str(e))
    return {"model": V.ayar(d, "ai_model")}


@app.get("/api/ayarlar")
def ayarlar(k=Depends(yonetici), d=Depends(vt)):
    gz = V.gizli_oku()
    ep = [dict(r) for r in d.execute("SELECT id,kime,konu,durum,hata,zaman,gonderim FROM epostalar ORDER BY id DESC LIMIT 100")]
    return {"ayarlar": {a: V.ayar(d, a) for a in V.AYAR_VARSAYILAN}, "smtp_sifre_var": bool(gz.get("smtp_sifre")), "ai_var": yapayzeka.var_mi(), "adresler": adresler(), "epostalar": ep, "yedekler": sorted((p.name for p in (V.VERI / "yedekler").glob("*.db")), reverse=True)[:60]}


@app.post("/api/ayarlar")
def ayar_kaydet(r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    x = {a: str(v).strip() for a, v in (g.get("ayarlar") or {}).items() if a in V.AYAR_VARSAYILAN}
    for a, v in x.items():
        if a.startswith("esik_") or a == "onay_limiti":
            try:
                if float(v.replace(",", ".")) < 0:
                    raise ValueError
            except ValueError:
                raise Hata("Eşikler ve onay sınırı sayı olmalı.")
    if x.get("kilit_tarihi") and not ekstre.tarih_coz(x["kilit_tarihi"]):
        raise Hata("Dönem kapanış tarihi anlaşılamadı.")
    gz = {a: g[a].strip() for a in ("smtp_sifre", "gemini_anahtar") if g.get(a)}
    with V.yaz(d):
        fark = {a: [V.ayar(d, a), v] for a, v in x.items() if V.ayar(d, a) != v}
        for a, (_, v) in fark.items():
            d.execute("INSERT OR REPLACE INTO ayarlar VALUES(?,?)", (a, v))
        V.kaydet_islem(d, k["id"], "ayar", detay={**fark, **{a: "yenilendi" for a in gz}}, ip=ip(r))
    if gz:
        V.gizli_yaz(**gz)
    return {"tamam": True}


@app.post("/api/eposta_dene")
def eposta_dene(k=Depends(yonetici), d=Depends(vt)):
    if not k["eposta"]:
        raise Hata("Önce kendi kullanıcı kartınıza e-posta adresi yazın.")
    bildirim.kuyruga(d, f"deneme:{secrets.token_hex(4)}", k["eposta"], "SP Denetim deneme iletisi", "E-posta ayarları çalışıyor.")
    if h := bildirim.gonder(d, d.execute("SELECT MAX(id) FROM epostalar").fetchone()[0]):
        raise Hata(h)
    return {"tamam": True}


@app.post("/api/yedek")
def yedek_indir(r: Request, g: dict = Body(), k=Depends(yonetici), d=Depends(vt)):
    """Veritabanı + belgeler, tek zip. Şifreler ve API anahtarları dahil edilmez."""
    sifre_sor(d, k, g, r)
    p = V.yedekle(f"indirilen-{V.damga().replace(':', '').replace(' ', '-')}.db")
    fd, t = tempfile.mkstemp(suffix=".zip", dir=V.VERI)
    with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w", zipfile.ZIP_STORED) as z:
        z.write(p, "spinsaat.db")
        for b in (V.VERI / "belgeler").rglob("*"):
            if b.is_file():
                z.write(b, b.relative_to(V.VERI).as_posix())
    p.unlink()
    V.kaydet_islem(d, k["id"], "yedek_indir", ip=ip(r))
    return FileResponse(t, filename=f"sp-denetim-yedek-{V.bugun()}.zip", background=BackgroundTask(os.unlink, t))


@app.post("/api/guncelleme/incele")
def guncelleme_incele(dosya: UploadFile = File(), k=Depends(yonetici)):
    b, L = guncelleme.incele(dosya.file.read())
    return {"surum": b["surum"], "aciklama": b.get("aciklama"), "dosya": len(L), "kurulu": guncelleme.surum()}


@app.post("/api/guncelleme/kur")
def guncelleme_kur(r: Request, dosya: UploadFile = File(), sifre: str = Form(), kod: str = Form(""), k=Depends(yonetici), d=Depends(vt)):
    sifre_sor(d, k, dict(sifre=sifre, kod=kod), r)
    ham = dosya.file.read()
    b, _ = guncelleme.incele(ham)
    V.kaydet_islem(d, k["id"], "guncelleme", detay={"surum": b["surum"], "sha": hashlib.sha256(ham).hexdigest()}, ip=ip(r))
    guncelleme.kur(ham)
    guncelleme.yeniden_baslat()
    return {"surum": b["surum"]}


@app.get("/{yol:path}")
def web(yol: str):
    if yol.startswith("api/"):
        raise Hata("Bulunamadı.", kod=404)
    p = (WEB / (yol or "index.html")).resolve()
    return FileResponse(p if p.is_file() and p.is_relative_to(WEB.resolve()) else WEB / "index.html")

"""Çalışan sunucuya gerçek HTTP istekleriyle: yetki, onay, muhasebe, çek, ekstre, denetim."""
import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from ornek_veri import SIFRE, ApiHata, Istemci


def red(f, *a, **k):
    with pytest.raises(ApiHata) as e:
        f(*a, **k)
    return e.value


def mizan(Y):
    r = Y.al("rapor/mizan")
    t = r["toplam"]
    assert t[3] == t[4] and t[5] == t[6], "mizan dengede değil"
    x = {s[0]: s[5] - s[6] for s in r["satirlar"]}
    # Avanslar mizanda ayrı gösterilir; cari hareketi sınamak için ait oldukları hesaba katılır.
    for h, k in (("120", "340"), ("320", "159")):
        x[h] = x.get(h, 0) + x.pop(k, 0)
    return x


def kayit(Y, sayfa, id):
    return next(r for r in Y.al("s/" + sayfa)["satirlar"] if r["id"] == id)


@pytest.mark.parametrize("yol", ["pano", "ajanlar", "islem_kaydi", "kullanicilar", "ayarlar", "rapor/mizan", "rapor/kar_zarar", "excel/rapor/mizan", "s/ekstreler/1/gecmis", "s/bulgular/1/gecmis"])
def test_finans_yonetici_ekranlarini_goremez(ortam, yol):
    assert red(ortam[2].al, yol).kod in (403, 404)


@pytest.mark.parametrize("yol", ["ajanlar/tara", "bulgu/1", "ayarlar", "kullanicilar", "yedek", "talepler/1", "cek/1/geri_al", "ekstreler/1/sil", "siparis/1/durum"])
def test_finans_yonetici_islemi_yapamaz(ortam, yol):
    assert red(ortam[2].ver, yol).kod == 403


def test_oturumsuz_ve_baska_siteden_istek(ortam):
    s = ortam[0]
    assert red(Istemci(s.adres).al, "s/cariler").kod == 401
    assert red(ortam[2].istek, "POST", "/api/s/cariler", {}, baslik={"Origin": "http://kotu.example"}).kod == 403
    assert red(ortam[2].istek, "POST", "/api/s/cariler", {}, baslik={"X-SP": "0"}).kod == 403


def test_elden_odeme_onaysiz_islenmez(ortam):
    _, Y, F, no = ortam
    once = mizan(Y)["100"]
    i = F.ekle("odemeler", proje_id=no["villa"], cari_id=no["elek"], yontem="Nakit", hesap_id=no["kasa"], tutar=100000, dekont=F.belge("odemeler", "elden.pdf"))
    assert kayit(F, "odemeler", i)["onay"] == "bekliyor" and mizan(Y)["100"] == once
    t = next(t for t in Y.al("talepler")["talepler"] if t["sayfa"] == "odemeler" and t["kayit_id"] == i)
    red(F.ver, f"talepler/{t['id']}", dict(kabul=True))
    Y.ver(f"talepler/{t['id']}", dict(kabul=True))
    assert mizan(Y)["100"] == once - 100000


def test_finans_duzeltemez_silemez(ortam):
    _, Y, F, no = ortam
    i = F.ekle("cariler", unvan="Düzelt Ltd", tip="Diğer")
    assert F.istek("PUT", f"/api/s/cariler/{i}", dict(alanlar={"unvan": "X"}, neden="yazım"))["sonuc"] == "talep"
    assert F.ver(f"s/cariler/{i}/sil", dict(neden="gereksiz"))["sonuc"] == "talep"
    assert kayit(Y, "cariler", i)["unvan"] == "Düzelt Ltd"
    red(F.istek, "PUT", f"/api/s/cariler/{i}", dict(alanlar={"unvan": "Y"}, neden=""))
    for t in Y.al("talepler")["talepler"]:
        if t["sayfa"] == "cariler" and t["kayit_id"] == i and t["tur"] == "duzeltme":
            Y.ver(f"talepler/{t['id']}", dict(kabul=True))
    assert kayit(Y, "cariler", i)["unvan"] == "X"


def test_tevkifatli_fatura(ortam):
    _, Y, _, no = ortam
    once = mizan(Y)
    i = Y.ekle("alis_faturalari", proje_id=no["villa"], cari_id=no["elek"], belge_no="TEV-1", tur="Hizmet", aciklama="işçilik", matrah=1000000, kdv_orani="20", tevkifat="9/10", dosya=Y.belge("alis_faturalari", "tev.pdf"))
    k = kayit(Y, "alis_faturalari", i)
    assert (k["kdv_tutari"], k["toplam"]) == (200000, 1020000)
    s = mizan(Y)
    fark = {h: s.get(h, 0) - once.get(h, 0) for h in set(s) | set(once) if s.get(h, 0) != once.get(h, 0)}
    assert fark == {"622": 1000000, "191": 200000, "320": -1020000, "360": -180000}


def test_cek_ciro_ve_geri_alma(ortam):
    _, Y, F, no = ortam
    once = mizan(Y)
    red(F.ver, f"cek/{no['alinan']}/islem", dict(islem="Tahsil edildi", hesap_id=no["banka"]))  # dekont yok
    F.ver(f"cek/{no['alinan']}/islem", dict(islem="Ciro et", cari_id=no["elek"]))
    s = mizan(Y)
    assert s["101"] == once["101"] - 25000000 and s["320"] == once["320"] + 25000000
    red(F.ver, f"cek/{no['alinan']}/islem", dict(islem="Ciro et", cari_id=no["elek"]))
    Y.ver(f"cek/{no['alinan']}/geri_al")
    assert mizan(Y) == once


def test_kendi_projesinde_yalniz_satilan_bolum_maliyete_gecer(ortam):
    _, Y, _, no = ortam
    once = mizan(Y)
    assert once["151"] > 0 and not once.get("620")
    b = Y.al("ben")["bugun"]
    p = f"/api/s/projeler/{no['kendi']}"
    f = Y.ekle("satis_faturalari", proje_id=no["kendi"], cari_id=no["ayse"], belge_no="DAIRE-1", tur="Mal", aciklama="1 numaralı daire", matrah=50000000, proje_payi=25, dosya=Y.belge("satis_faturalari", "d.pdf"))
    assert mizan(Y)["380"] == -50000000 and not mizan(Y).get("600", 0) != once.get("600", 0)
    Y.istek("PUT", p, dict(alanlar=dict(durum="Tamamlandı", tamamlanma=b)))
    s = mizan(Y)
    assert s["620"] == once["151"] // 4 and s["152"] == once["151"] - s["620"] and s["151"] == 0
    red(Y.ekle, "satis_faturalari", proje_id=no["kendi"], cari_id=no["ayse"], belge_no="DAIRE-2", tur="Mal", aciklama="fazla pay", matrah=100, proje_payi=80, dosya=Y.belge("satis_faturalari", "d2.pdf"))
    Y.istek("PUT", p, dict(alanlar=dict(durum="Devam ediyor", tamamlanma=None)))
    Y.ver(f"s/satis_faturalari/{f}/sil")
    assert {k: v for k, v in mizan(Y).items() if v} == {k: v for k, v in once.items() if v}


def test_hesap_kapatma_belge_ister(ortam):
    _, Y, F, no = ortam
    assert "fatura" in str(red(F.ver, f"siparis/{no['s4']}/kapat").g)
    F.ver(f"siparis/{no['s1']}/kapat")
    assert kayit(Y, "siparisler", no["s1"])["durum"] == "Hesap Kapandı"


def test_ekstre_ve_hile_bulgulari(ortam):
    _, Y, _, no = ortam
    L = Y.al("ekstreler/1")["satirlar"]
    assert len(L) == 9 and sum(1 for s in L if not s["eslesen"]) == 2 and all(s["karsi_iban"] for s in L if s["karsi_ad"])
    b = {x["kural"] for x in Y.al("ajanlar")["bulgular"]}
    assert {"kasa_farki", "ekstre_kayitsiz", "alici_iban", "ortak_iban", "yeni_cari", "bolunmus", "ucuz_teklif", "yansitilmadi", "fatura_gelmedi"} <= b


def test_rapor_ve_excel_ciktilari(ortam):
    _, Y, _, no = ortam
    b = Y.al("ben")
    for r in b["raporlar"]:
        x = Y.al(f"rapor/{r}?cari={no['ayse']}")
        assert all(len(s) == len(x["sutunlar"]) for s in x["satirlar"])
        assert Y.al(f"excel/rapor/{r}?cari={no['ayse']}", ham=True)[:2] == b"PK"
    for s in b["sayfalar"]:
        assert Y.al(f"excel/sayfa/{s}", ham=True)[:2] == b"PK"


def test_islem_kaydi_kurcalanamaz(ortam):
    import sqlite3
    s, Y, *_ = ortam
    assert Y.al("islem_kaydi")["bozuk"] is None
    with sqlite3.connect(s.veri / "spinsaat.db") as d, pytest.raises(sqlite3.DatabaseError):
        d.execute("UPDATE islem_kaydi SET detay='x' WHERE id=1")


@pytest.fixture
def gemini(monkeypatch, tmp_path):
    """Sahte Gemini servisi: SDK'nın gerçekten gönderdiği isteği yakalar. gemini(kod, olaylar) -> yakalanan istek"""
    gelen, yanit = {}, {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            gelen.update(json.loads(self.rfile.read(int(self.headers["content-length"]))), yol=self.path)
            self.send_response(yanit["kod"])
            self.send_header("content-type", "text/event-stream" if yanit["kod"] == 200 else "application/json")
            self.end_headers()
            self.wfile.write(yanit["govde"].encode())

        log_message = lambda *a: None

    h = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=h.serve_forever, daemon=True).start()
    for k, v in dict(GEMINI_API_KEY="deneme", GOOGLE_GEMINI_BASE_URL=f"http://127.0.0.1:{h.server_port}", NO_PROXY="127.0.0.1").items():
        monkeypatch.setenv(k, v)
    from app import veritabani
    monkeypatch.setattr(veritabani, "VERI", tmp_path)
    veritabani.kur()

    def kur(kod, govde):
        yanit.update(kod=kod, govde=govde if isinstance(govde, str) else "".join(f"event: {o['event_type']}\ndata: {json.dumps(o)}\n\n" for o in govde))
        return gelen
    yield kur
    h.shutdown()


def _akis(metin, durum="completed"):
    return [{"event_type": "interaction.created", "interaction": {"id": "i", "status": "in_progress"}},
            {"event_type": "step.start", "index": 0, "step": {"type": "model_output", "content": []}},
            *({"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": p}} for p in (metin[:7], metin[7:])),
            {"event_type": "step.stop", "index": 0}, {"event_type": "interaction.completed", "interaction": {"id": "i", "status": durum}}]


def test_gemini_pdf_ekstre_okur(gemini, tmp_path):
    from app import ekstre, veritabani
    c = dict(donem_baslangic="2026-12-01", donem_bitis="2026-12-31", acilis_bakiye=100, kapanis_bakiye=50.5, iban=None, para_birimi="TL", kart_son4=None, okunamayan_bolum=None, belge_suphesi=None,
             satirlar=[dict(tarih="2026-12-05", aciklama="EFT", karsi_ad="A", karsi_iban=None, tutar=-49.5, bakiye=50.5)])
    g = gemini(200, _akis(json.dumps(c)))
    p = tmp_path / "e.pdf"
    p.write_bytes(b"%PDF-1.4 deneme")
    with veritabani.baglanti() as d:
        r = ekstre.ai_ile(d, p, "pdf", "Banka")
    assert r["satirlar"][0]["tutar"] == -4950 and r["kapanis"] == 5050
    assert g["model"] == "gemini-4-carbon" and g["store"] is False and g["yol"].split("?")[0].endswith("/interactions")
    assert g["response_format"]["schema"] == ekstre.SEMA and g["generation_config"]["thinking_level"] == "medium"
    b = g["input"][0]["content"][0] if "content" in g["input"][0] else g["input"][0]
    assert b["type"] == "document" and b["mime_type"] == "application/pdf" and b["data"]


@pytest.mark.parametrize("kod,govde,beklenen", [
    (400, json.dumps({"error": {"code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT"}}), "geçersiz"),
    (404, json.dumps({"error": {"code": 404, "message": "yok"}}), "model"),
    (200, _akis('{"ozet": "ta', "incomplete"), "tamamlamadı"),
    (200, _akis('{"ozet": "ta'), "okunamadı"),
    (200, _akis("{}"), "eksik"),
    (200, [{"event_type": "error", "error": {"message": "dolu"}}], "dolu"),
])
def test_gemini_hatalari_anlasilir(gemini, kod, govde, beklenen):
    from app import veritabani, yapayzeka
    gemini(kod, govde)
    with veritabani.baglanti() as d, pytest.raises(yapayzeka.AiHata, match=beklenen):
        yapayzeka.yapili_cevap(d, "s", "i", {"type": "object", "properties": {"ozet": {"type": "string"}}, "required": ["ozet"]})


def test_eski_claude_ayari_temizlenir(monkeypatch, tmp_path):
    from app import veritabani as V
    monkeypatch.setattr(V, "VERI", tmp_path)
    V.kur()
    V.gizli_yaz(anthropic_anahtar="x", smtp_sifre="s")
    with V.baglanti() as d:
        d.execute("INSERT OR REPLACE INTO ayarlar VALUES('ai_model','claude-opus-5-6')")
        d.commit()
    V.kur()
    with V.baglanti() as d:
        assert V.ayar(d, "ai_model") == "gemini-4-carbon" and V.gizli_oku() == {"smtp_sifre": "s"}

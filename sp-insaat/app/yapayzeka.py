"""Google Gemini bağlantısı. Anahtar yoksa program çalışmaya devam eder, yalnızca yapay zekâ adımları kapalı kalır."""
import json, os

from .veritabani import ayar, gizli_oku


class AiHata(Exception):
    pass


def anahtar():
    return os.environ.get("GEMINI_API_KEY") or gizli_oku().get("gemini_anahtar")


def var_mi():
    return bool(anahtar())


def _hata(e):
    """SDK hatasını kullanıcının anlayacağı cümleye çevirir."""
    kod = getattr(e, "status_code", None) or getattr(e, "code", None)
    ham = f"{e} {getattr(e, 'body', '')}"
    if kod in (401, 403) or "API_KEY_INVALID" in ham or "API key not valid" in ham:
        return "Gemini anahtarı geçersiz ya da bu modele yetkisi yok."
    if kod == 404:
        return "Gemini modeli bulunamadı. Yönetici > Ayarlar ekranındaki model adını kontrol edin."
    if kod == 429:
        return "Gemini kullanım sınırı ya da bakiyesi doldu, biraz sonra tekrar deneyin."
    if kod:
        return f"Gemini servisi hata verdi ({kod})."
    return "Gemini servisine bağlanılamadı, internet bağlantısını kontrol edin."


def yapili_cevap(d, sistem, icerik, sema, efor="medium", azami=64000) -> dict:
    """Tek istek, şemaya uygun JSON cevap. store=False: istek ve cevap Gemini oturum geçmişinde saklanmaz."""
    a = anahtar()
    if not a:
        raise AiHata("Gemini anahtarı girilmemiş (Yönetici > Ayarlar).")
    from google import genai
    metin, durum = [], None
    try:
        with genai.Client(api_key=a) as c:
            for o in c.interactions.create(
                model=ayar(d, "ai_model"), store=False, stream=True, timeout=900, system_instruction=sistem, input=icerik,
                generation_config={"thinking_level": efor, "max_output_tokens": azami},
                response_format={"type": "text", "mime_type": "application/json", "schema": sema},
            ):
                if o.event_type == "step.delta" and o.delta.type == "text":
                    metin.append(o.delta.text)
                elif o.event_type == "interaction.completed":
                    durum = o.interaction.status
                elif o.event_type == "error":
                    raise AiHata(f"Gemini cevabı yarıda kesti: {(o.error and o.error.message or 'neden bildirilmedi')[:200]}")
    except AiHata:
        raise
    except Exception as e:  # SDK'nın hata sınıfları herkese açık değil
        raise AiHata(_hata(e)) from e
    if durum != "completed":
        raise AiHata(f"Gemini cevabı tamamlamadı ({durum or 'bağlantı koptu'}).")
    try:
        c = json.loads("".join(metin))
    except ValueError:
        raise AiHata("Gemini cevabı okunamadı.")
    if not isinstance(c, dict) or (x := [k for k in sema.get("required", []) if k not in c]):
        raise AiHata("Gemini eksik cevap verdi.")
    return c

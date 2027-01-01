"""Claude API bağlantısı. Anahtar yoksa program çalışmaya devam eder, yalnızca yapay zekâ adımları kapalı kalır."""
import json, os

from .veritabani import ayar, gizli_oku


class AiHata(Exception):
    pass


def anahtar():
    return os.environ.get("ANTHROPIC_API_KEY") or gizli_oku().get("anthropic_anahtar")


def var_mi():
    return bool(anahtar())


def yapili_cevap(d, sistem, icerik, sema, efor="medium", azami=64000) -> dict:
    """Tek istek, şemaya uygun JSON cevap."""
    import anthropic
    a = anahtar()
    if not a:
        raise AiHata("Yapay zekâ anahtarı girilmemiş (Yönetici > Ayarlar).")
    try:
        with anthropic.Anthropic(api_key=a, timeout=900).beta.messages.stream(
            model=ayar(d, "ai_model"), max_tokens=azami, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system=sistem, messages=[{"role": "user", "content": icerik}],
            output_config={"effort": efor, "format": {"type": "json_schema", "schema": sema}},
        ) as s:
            m = s.get_final_message()
    except anthropic.AuthenticationError:
        raise AiHata("Yapay zekâ anahtarı geçersiz.")
    except anthropic.RateLimitError:
        raise AiHata("Yapay zekâ kullanım sınırı doldu, biraz sonra tekrar deneyin.")
    except anthropic.APIStatusError as e:
        raise AiHata(f"Yapay zekâ servisi hata verdi ({e.status_code}).")
    except anthropic.APIConnectionError:
        raise AiHata("Yapay zekâ servisine bağlanılamadı, internet bağlantısını kontrol edin.")
    if m.stop_reason != "end_turn":
        raise AiHata(f"Yapay zekâ kullanılabilir bir cevap vermedi ({m.stop_reason}).")
    try:
        return json.loads(next(b.text for b in reversed(m.content) if b.type == "text"))
    except (StopIteration, ValueError):
        raise AiHata("Yapay zekâ cevabı okunamadı.")

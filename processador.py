import html
import json
import os
import re
import time
import urllib.error
import urllib.request

from dotenv import load_dotenv
from prompts.prompt_noticia import PROMPT_NOTICIA

load_dotenv()


def _limpar(texto):
    """Tira tags HTML e entidades (&nbsp;, &amp;...) do resumo que vem do feed RSS."""
    texto = html.unescape(re.sub(r"<[^>]+>", " ", str(texto or "")))
    return re.sub(r"\s+", " ", texto).strip()


def _primeira_frase(texto, limite=200):
    if len(texto) <= limite:
        return texto
    corte = texto[:limite]
    ponto = max(corte.rfind(". "), corte.rfind("! "), corte.rfind("? "))
    if ponto > 60:
        return corte[:ponto + 1]
    return corte.rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _sem_ia(noticia):
    """Sem chave de IA: usa só o que a fonte publicou, sem reescrever nem inventar nada."""
    resumo = _limpar(noticia.get("summary_raw", ""))[:900]
    return {
        "_sem_ia": True,
        "title": _limpar(noticia["title"]),
        "category": noticia["category"],
        "date": noticia.get("published_at", ""),
        "source": noticia["source"],
        "source_url": noticia["source_url"],
        "summary": _primeira_frase(resumo),
        "what_happened": resumo,
        "context": "",
        "why_it_matters": "",
        "impact_people": "",
        "impact_companies": "",
        "glossary": [],
        "verification_status": "fonte coletada; revisão editorial recomendada",
        "image_url": "",
        "image_credit": "",
    }


def _com_gemini(noticia, api_key):
    """Chama a API da Gemini (plano gratuito do Google AI Studio). Usa só a biblioteca padrão."""
    modelo = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
    corpo = json.dumps({
        "systemInstruction": {"parts": [{"text": PROMPT_NOTICIA}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(noticia, ensure_ascii=False)}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }).encode("utf-8")

    ultimo_erro = None
    for tentativa in range(4):
        req = urllib.request.Request(
            url, data=corpo,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                dados = json.loads(resp.read().decode("utf-8"))
            texto = dados["candidates"][0]["content"]["parts"][0]["text"]
            time.sleep(float(os.getenv("GEMINI_PAUSA", "4")))  # respeita o limite por minuto do plano gratuito
            return json.loads(texto)
        except urllib.error.HTTPError as exc:
            ultimo_erro = exc
            if exc.code in (429, 500, 503):      # limite ou instabilidade: espera e tenta de novo
                time.sleep(10 * (tentativa + 1))
                continue
            raise
    raise ultimo_erro


def _com_openai(noticia, api_key):
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": PROMPT_NOTICIA},
            {"role": "user", "content": json.dumps(noticia, ensure_ascii=False)},
        ],
    )
    return json.loads(response.choices[0].message.content)


def processar_noticia(noticia):
    gemini_key = os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")
    if not gemini_key and not openai_key:
        return _sem_ia(noticia)

    try:
        result = _com_gemini(noticia, gemini_key) if gemini_key else _com_openai(noticia, openai_key)

        # Dados de origem são preservados pelo sistema.
        result["source"] = noticia["source"]
        result["source_url"] = noticia["source_url"]
        result["date"] = noticia.get("published_at", "")
        result["category"] = noticia["category"]
        return result

    except Exception as exc:
        print(f"[AVISO] IA indisponível; usando conteúdo da fonte: {exc}")
        return _sem_ia(noticia)

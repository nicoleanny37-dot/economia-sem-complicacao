import re
from urllib.parse import urlparse

from fontes import FONTES_RSS, DOMINIOS_EXTRAS

DOMINIOS_PERMITIDOS = {urlparse(f["url"]).netloc.lower().replace("www.", "") for f in FONTES_RSS} | DOMINIOS_EXTRAS

CAMPOS_MATERIA = ["title", "summary", "what_happened"]
CAMPOS_TEXTO = ["title", "summary", "what_happened", "context", "why_it_matters", "impact_people", "impact_companies"]

ERROS_COMUNS = {
    r"\bafim de\b": "use 'a fim de'",
    r"\bhouveram\b": "use 'houve'",
    r"\ba nível de\b": "use 'em nível de'",
    r"\bporisso\b": "use 'por isso'",
    r"\bderrepente\b": "use 'de repente'",
    r"\bimpecilho\b": "use 'empecilho'",
    r"\bmenas\b": "use 'menos'",
}


def _dominio_ok(url: str) -> bool:
    host = urlparse(url).netloc.lower().replace("www.", "")
    return any(host == d or host.endswith("." + d) for d in DOMINIOS_PERMITIDOS)


def validar_noticia(noticia):
    """Checagem da notícia que chegou da fonte (mesma interface de antes)."""
    problemas = []

    if not noticia.get("title"):
        problemas.append("sem título")
    if not noticia.get("source"):
        problemas.append("sem fonte")
    if not noticia.get("source_url"):
        problemas.append("sem URL")

    if noticia.get("source_url"):
        parsed = urlparse(noticia["source_url"])
        if parsed.scheme not in {"http", "https"}:
            problemas.append("URL inválida")
        elif not _dominio_ok(noticia["source_url"]):
            problemas.append("fonte fora da lista de domínios permitidos")

    return {"valida": not problemas, "problemas": problemas}


# ---------- checagem da matéria escrita pela IA ----------

def _numeros(texto: str):
    """Números só com dígitos (5,73% vira '573'). Ignora anos (2020 a 2035) e números de 1 ou 2 dígitos soltos."""
    saida = set()
    for n in re.findall(r"\d+(?:[.,]\d+)*", texto):
        d = re.sub(r"\D", "", n)
        if not d:
            continue
        if len(d) == 4 and 2020 <= int(d) <= 2035:
            continue
        if n == d and len(d) <= 2:
            continue
        saida.add(d)
    return saida


def _texto_da_fonte(noticia: dict) -> str:
    return " ".join(str(v) for v in noticia.values() if isinstance(v, (str, int, float)))


def _texto_da_materia(materia: dict) -> str:
    partes = []
    for c in CAMPOS_TEXTO:
        v = materia.get(c)
        if v:
            partes.append(str(v))
    for termo in materia.get("glossary") or []:
        if isinstance(termo, dict):
            partes.append(" ".join(str(x) for x in termo.values()))
        else:
            partes.append(str(termo))
    return " ".join(partes)


def checar_portugues(texto: str):
    problemas = []
    if re.search(r"[ \t]{2,}", texto):
        problemas.append("espaço duplo")
    if re.search(r"\s[,.;:!?]", texto):
        problemas.append("espaço antes de pontuação")
    if re.search(r"(?<=[a-záéíóúâêôãõç])[,;:](?=[A-Za-zÁÉÍÓÚÂÊÔÃÕÇ])", texto):
        problemas.append("falta espaço depois da pontuação")
    if re.search(r"\b(\w{3,})\s+\1\b", texto, flags=re.I):
        problemas.append("palavra repetida em sequência")
    for padrao, dica in ERROS_COMUNS.items():
        if re.search(padrao, texto, flags=re.I):
            problemas.append(dica)
    return problemas


def validar_materia(noticia: dict, materia):
    """Confere a matéria escrita pela IA. Devolve {"valida": bool, "problemas": [...]}."""
    problemas = []
    if not isinstance(materia, dict):
        return {"valida": False, "problemas": ["a IA não devolveu uma matéria"]}

    for c in CAMPOS_MATERIA:
        if not str(materia.get(c, "")).strip():
            problemas.append(f"campo vazio: {c}")

    # Modo sem IA: o texto é o da própria fonte (sem nada inventado), então só confere o essencial.
    if materia.get("_sem_ia"):
        if len(str(materia.get("title", ""))) > 160:
            problemas.append("título longo demais")
        return {"valida": not problemas, "problemas": problemas}

    if str(materia.get("verification_status", "")).strip().lower() in {"revisar", "revisão", "revisao", "review"}:
        problemas.append("a própria IA marcou para revisão")
    if len(str(materia.get("title", ""))) > 130:
        problemas.append("título longo demais")

    # Anti-invenção: todo número da matéria precisa existir na fonte.
    inventados = _numeros(_texto_da_materia(materia)) - _numeros(_texto_da_fonte(noticia))
    if inventados:
        problemas.append(f"números que não estão na fonte: {sorted(inventados)}")

    for c in CAMPOS_TEXTO:
        for p in checar_portugues(str(materia.get(c, ""))):
            problemas.append(f"{c}: {p}")

    return {"valida": not problemas, "problemas": problemas}

"""publicador_site.py — escreve o dados.json que o index.html lê (NOVO).

O publicador.py que você já tem continua gravando os seus arquivos (dados/noticias.json e
dados/indicadores.json). Este módulo cuida só do formato do site: um dados.json com as
notícias separadas por seção ("editorias") e o histórico de Selic e IPCA para os gráficos.
"""
import hashlib
import json
import logging
import os
import tempfile
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

log = logging.getLogger("publicador_site")
MANTER_HORAS = 72
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _data(materia: dict) -> datetime:
    for chave in ("published", "published_at", "date", "data", "publicado", "pubDate"):
        v = materia.get(chave)
        if not v:
            continue
        try:
            d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            try:
                d = parsedate_to_datetime(str(v))
            except (TypeError, ValueError):
                continue
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _paragrafos(*campos):
    return "\n\n".join(str(c).strip() for c in campos if c and str(c).strip())


def converter(materia: dict) -> dict:
    """Converte a matéria do robô para o formato de cartão do site."""
    afeta = _paragrafos(materia.get("impact_people"))
    if materia.get("impact_companies"):
        afeta = (afeta + " " if afeta else "") + "Para as empresas: " + str(materia["impact_companies"]).strip()
    texto = _paragrafos(materia.get("what_happened"), materia.get("context"), materia.get("why_it_matters"))
    subtitulo = str(materia.get("summary", "")).strip()
    if subtitulo and texto.startswith(subtitulo.rstrip("…")):
        subtitulo = ""   # sem IA o resumo é o começo do texto: não repete na tela
    item = {
        "id": str(materia.get("id") or hashlib.sha1(str(materia.get("source_url", materia.get("title", ""))).encode()).hexdigest()[:12]),
        "categoria": str(materia.get("categoria") or materia.get("category") or "ECONOMIA").upper()[:30],
        "titulo": str(materia.get("title", "")).strip(),
        "subtitulo": subtitulo,
        "texto": texto,
        "afeta": afeta,
        "fonte_nome": str(materia.get("source", "")).strip(),
        "fonte_url": str(materia.get("source_url", "")).strip(),
        "data_publicacao": _data(materia).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "glossario": materia.get("glossary") or [],
    }
    img = materia.get("image_url") or materia.get("imagem_url")
    if img:
        item["imagem_url"] = img
        item["imagem_credito"] = materia.get("image_credit") or materia.get("imagem_credito") or ""
    return item


def historico_bcb():
    """Histórico oficial para os gráficos (API aberta do Banco Central). Devolve {} se falhar."""
    try:
        import requests
    except ImportError:
        return {}
    base = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{}/dados"
    saida = {}
    try:  # IPCA acumulado em 12 meses: últimos 6 meses
        r = requests.get(base.format(13522), params={"formato": "json", "ultimos": 6}, timeout=25)
        r.raise_for_status()
        saida["ipca"] = [{"data": f"{MESES[int(l['data'][3:5]) - 1]}/{l['data'][8:10]}", "valor": l["valor"]} for l in r.json()]
    except Exception as erro:  # noqa: BLE001
        log.warning("IPCA (BCB) indisponível: %s", erro)
    try:  # Selic meta: só os dias em que a taxa mudou
        r = requests.get(base.format(432), params={"formato": "json", "ultimos": 450}, timeout=25)
        r.raise_for_status()
        pontos, anterior = [], None
        for l in r.json():
            if l["valor"] != anterior:
                pontos.append({"data": l["data"][3:5] + "/" + l["data"][8:10], "valor": l["valor"]})
                anterior = l["valor"]
        saida["selic"] = pontos[-7:]
    except Exception as erro:  # noqa: BLE001
        log.warning("Selic (BCB) indisponível: %s", erro)
    return saida


def _carregar(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _mesclar_painel(antigo, painel):
    """Junta o painel novo com o anterior. O que falhou agora mantém o último valor bom, marcado como desatualizado."""
    saida = {"painel_atualizado_em_utc": painel.get("gerado_em"), "status_fontes": painel.get("status", {})}
    for chave in ("indicadores", "graficos", "moedas"):
        novo = painel.get(chave) or {}
        velho = antigo.get(chave) or {}
        junto = dict(novo)
        for k, v in velho.items():
            if k not in novo and isinstance(v, dict):
                junto[k] = {**v, "desatualizado": True}
        saida[chave] = junto
    return saida


def publicar_site(materias, indicadores=None, caminho=None, painel=None):
    """materias: lista de matérias já aprovadas, cada uma com a chave 'editoria'."""
    caminho = caminho or os.getenv("DADOS_JSON", "dados.json")
    antigo = _carregar(caminho)
    agora = datetime.now(timezone.utc)
    limite = agora - timedelta(hours=MANTER_HORAS)

    chaves = ["hoje", "brasil", "mundo", "mundo_brasil", "geopolitica", "bolsas", "cambio", "onu"]
    novas = {k: [] for k in chaves}
    # "hoje" resume as 4 mais importantes de todas as seções (as matérias já chegam em ordem de importância)
    for m in materias[:4]:
        novas["hoje"].append(converter(m))
    for m in materias:
        ed = m.get("editoria")
        if ed in novas and ed != "hoje":
            novas[ed].append(converter(m))

    editorias = {}
    for k in chaves:
        if novas[k]:
            editorias[k] = novas[k]
            continue
        # sem notícia nova: mantém as anteriores por até 72 h; depois o site volta às notícias fixas
        editorias[k] = []
        for n in antigo.get("editorias", {}).get(k, []):
            try:
                if datetime.fromisoformat(n["data_publicacao"]).replace(tzinfo=timezone.utc) >= limite:
                    editorias[k].append(n)
            except (KeyError, ValueError):
                pass

    hist = indicadores.get("historico") if isinstance(indicadores, dict) else None
    hist = hist if isinstance(hist, dict) else historico_bcb()
    dados = {
        "atualizado_em_utc": agora.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "editorias": editorias,
        "historico": {**antigo.get("historico", {}), **{k: v for k, v in (hist or {}).items() if v}},
    }

    if painel:
        dados.update(_mesclar_painel(antigo, painel))

    # trava de segurança: nunca publica notícia sem título, texto ou fonte
    for k, lista in editorias.items():
        for n in lista:
            faltando = [c for c in ("id", "titulo", "texto", "fonte_nome", "fonte_url") if not n.get(c)]
            if faltando:
                raise ValueError(f"dados.json não publicado: notícia de '{k}' sem {faltando}")

    pasta = os.path.dirname(os.path.abspath(caminho))
    fd, tmp = tempfile.mkstemp(dir=pasta, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, caminho)
    log.info("dados.json publicado: %s", {k: len(v) for k, v in editorias.items()})
    return dados

"""importancia.py: escolhe as notícias mais importantes das últimas 24 horas.

Sem IA e sem custo. A nota de cada notícia soma:
- assuntos centrais da economia no título e no resumo (juros, inflação, PIB, câmbio, bolsa, contas públicas...);
- quantas fontes diferentes cobriram o mesmo fato (quanto mais veículos, mais relevante);
- fonte oficial (Banco Central, IBGE, governo, ONU);
- quão recente é (mais novo, mais nota);
- desconto para assuntos que não são de economia.
"""
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

JANELA_HORAS = int(os.getenv("JANELA_HORAS", "24"))

PESO_ALTO = [
    "selic", "copom", "ipca", "inflacao", "pib", "meta fiscal", "arcabouco fiscal", "divida publica", "juros",
    "banco central", "fed ", "federal reserve", "dolar", "ibovespa", "petroleo", "opep", "tarifa", "recessao",
    "desemprego", "reforma tributaria", "orcamento", "tesouro", "deficit", "superavit",
]
PESO_MEDIO = [
    "cambio", "bolsa", "acoes", "b3", "salario minimo", "imposto", "receita federal", "exportac", "importac",
    "balanca comercial", "commodit", "ouro", "china", "estados unidos", "banco central europeu", "bce",
    "guerra", "sancoes", "onu", "fao", "fmi", "banco mundial", "ocde", "cop3", "pix", "credito", "ibge", "igp",
    "producao industrial", "varejo", "emprego", "renda",
]
PESO_BAIXO = ["mercado", "economia", "empresa", "consumo", "bancos", "investimento", "preco"]
RUIDO = [
    "futebol", "novela", "bbb", "celebridade", "horoscopo", "fofoca", "mega-sena", "loteria", "previsao do tempo",
    "jogo do bicho", "famosos", "reality", "campeonato", "copa do brasil", "libertadores",
]
FONTES_OFICIAIS = ["banco central", "ibge", "agencia brasil", "onu", "gov"]
STOP = set("para como mais sobre apos entre contra desde ainda pelo pela pelos pelas seus suas deve podem sera foram esta este essa esse "
           "dizem diz tem tera que com uma uns dos das nos nas por sem sob ate".split())


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn")


def _tokens(titulo):
    palavras = re.findall(r"[a-z0-9]+", _sem_acento(titulo))
    return {p[:6] for p in palavras if len(p) >= 4 and p not in STOP}


def data_da_noticia(noticia):
    """Data de publicação (com fuso). Sem data válida, assume 'agora'."""
    bruto = noticia.get("published_at") or noticia.get("published") or noticia.get("date") or ""
    for tentativa in (
        lambda v: datetime.fromisoformat(v.replace("Z", "+00:00")),
        parsedate_to_datetime,
    ):
        try:
            d = tentativa(str(bruto))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
    return datetime.now(timezone.utc)


def _cobertura(noticia, todas):
    """Quantas outras fontes publicaram o mesmo assunto (título parecido)."""
    meus = _tokens(noticia.get("title"))
    if len(meus) < 3:
        return 0
    fontes = set()
    for outra in todas:
        if outra is noticia or outra.get("source") == noticia.get("source"):
            continue
        comuns = meus & _tokens(outra.get("title"))
        if len(comuns) >= 3 and len(comuns) / max(1, len(meus | _tokens(outra.get("title")))) >= 0.3:
            fontes.add(outra.get("source"))
    return len(fontes)


def pontuar(noticia, todas, agora=None):
    agora = agora or datetime.now(timezone.utc)
    titulo = _sem_acento(noticia.get("title")) + " "
    resumo = _sem_acento(noticia.get("summary_raw"))[:600]
    nota = 0.0
    for lista, peso in ((PESO_ALTO, 5), (PESO_MEDIO, 3), (PESO_BAIXO, 1)):
        for palavra in lista:
            if palavra in titulo:
                nota += peso * 2          # no título vale em dobro
            elif palavra in resumo:
                nota += peso
    nota += min(_cobertura(noticia, todas), 3) * 4
    fonte = _sem_acento(noticia.get("source"))
    if any(f in fonte for f in FONTES_OFICIAIS):
        nota += 3
    horas = max(0.0, (agora - data_da_noticia(noticia)).total_seconds() / 3600)
    nota += max(0.0, 3 * (1 - horas / max(1, JANELA_HORAS)))
    if any(r in titulo or r in resumo for r in RUIDO):
        nota -= 15
    return round(nota, 2)


JANELA_MAXIMA_HORAS = int(os.getenv("JANELA_MAXIMA_HORAS", "168"))   # 7 dias: só usada para seção sem notícia nova


def selecionar(noticias, todas=None, agora=None):
    """Devolve as notícias dos últimos 7 dias, as das últimas 24 h primeiro.

    Dentro de cada grupo, da mais importante para a menos importante. Cada notícia leva '_recente'
    (True se tem até 24 h). As antigas só servem para completar uma seção que não teve notícia nova.
    'todas' são as notícias antes de tirar as repetidas: servem para medir quantas fontes cobriram cada fato.
    """
    agora = agora or datetime.now(timezone.utc)
    todas = todas if todas is not None else noticias
    limite_recente = agora - timedelta(hours=JANELA_HORAS)
    limite_max = agora - timedelta(hours=JANELA_MAXIMA_HORAS)

    escolhidas = []
    for n in noticias:
        d = data_da_noticia(n)
        if d < limite_max:
            continue
        n["_recente"] = d >= limite_recente
        n["_importancia"] = pontuar(n, todas, agora)
        if n["_importancia"] > 0:          # descarta o que não é economia
            escolhidas.append(n)
    return sorted(escolhidas, key=lambda n: (n["_recente"], n["_importancia"]), reverse=True)

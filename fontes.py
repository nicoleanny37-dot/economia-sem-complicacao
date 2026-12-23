# Fontes RSS. Valide periodicamente a disponibilidade e os termos de uso.
#
# Cada fonte tem: nome, url, categoria (como já era) e editoria (NOVO).
# A "editoria" diz em qual seção do site a notícia pode aparecer. Valores aceitos:
# hoje, brasil, mundo, mundo_brasil, geopolitica, bolsas, cambio, onu.
FONTES_RSS = [
    {
        "nome": "Banco Central do Brasil",
        "url": "https://www.bcb.gov.br/api/feed/noticias",
        "categoria": "Brasil",
        "editoria": "brasil",
    },
    {
        "nome": "Agência Brasil",
        "url": "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml",
        "categoria": "Brasil",
        "editoria": "brasil",
    },
    {
        "nome": "Investing.com Brasil",
        "url": "https://br.investing.com/rss/news.rss",
        "categoria": "Mercados",
        "editoria": "bolsas",
    },
    # --- fontes novas para as outras seções do site ---
    {
        "nome": "Agência Brasil",
        "url": "https://agenciabrasil.ebc.com.br/rss/internacional/feed.xml",
        "categoria": "Mundo",
        "editoria": "mundo",
    },
    {
        "nome": "Agência Brasil",
        "url": "https://agenciabrasil.ebc.com.br/rss/politica/feed.xml",
        "categoria": "Política",
        "editoria": "mundo_brasil",
    },
    {
        "nome": "g1 Economia",
        "url": "https://g1.globo.com/rss/g1/economia/",
        "categoria": "Brasil",
        "editoria": "hoje",
    },
    {
        "nome": "ONU News",
        "url": "https://news.un.org/feed/subscribe/pt/news/all/rss.xml",
        "categoria": "ONU",
        "editoria": "onu",
    },
]

# Quantas notícias, no máximo, cada seção recebe por atualização (controla o custo da IA).
EDITORIAS_MAX = {
    "hoje": 4, "brasil": 3, "mundo": 3, "mundo_brasil": 3,
    "geopolitica": 3, "bolsas": 3, "cambio": 3, "onu": 4,
}

# Palavras que ajudam a decidir a seção de cada notícia (no título e no resumo).
PALAVRAS_EDITORIA = {
    "brasil": ["ibge", "banco central", "copom", "selic", "ipca", "pib", "desemprego", "tesouro", "receita federal", "fiscal"],
    "mundo": ["fed", "estados unidos", "eua", "china", "europa", "banco central europeu", "tarifa", "comércio exterior"],
    "mundo_brasil": ["congresso", "senado", "câmara dos deputados", "ministro da fazenda", "reforma tributária", "orçamento", "stf", "lula"],
    "geopolitica": ["guerra", "irã", "israel", "rússia", "ucrânia", "otan", "mercosul", "sanção", "oriente médio"],
    "bolsas": ["ibovespa", "bolsa", "b3", "ações", "dividendos", "nasdaq", "dow jones", "petrobras", "vale"],
    "cambio": ["dólar", "câmbio", "moeda", "euro", "ptax"],
}

# Link de notícia só é aceito se vier de um destes domínios (os dos feeds acima + oficiais).
DOMINIOS_EXTRAS = {
    "bcb.gov.br", "ibge.gov.br", "gov.br", "agenciagov.ebc.com.br", "unctad.org", "fao.org",
    "unfccc.int", "un.org", "brasil.un.org", "news.un.org",
}


def _texto(noticia: dict) -> str:
    """Junta todos os textos da notícia (menos links) numa string só, em minúsculas."""
    return " ".join(
        str(v) for k, v in noticia.items()
        if isinstance(v, str) and not k.lower().endswith("url") and not v.startswith("http")
    ).lower()


def classificar_editoria(noticia: dict) -> str:
    """Escolhe a seção do site para a notícia. Não depende de campos extras do coletor."""
    fonte = str(noticia.get("source", "")).lower()
    if "onu" in fonte or noticia.get("editoria") == "onu":
        return "onu"
    base = _texto(noticia)
    pontos = {e: sum(p in base for p in palavras) for e, palavras in PALAVRAS_EDITORIA.items()}
    if noticia.get("editoria") in EDITORIAS_MAX:
        # Nenhum feed é só de câmbio ou de geopolítica: o assunto da própria notícia decide essas duas seções.
        if pontos.get("cambio", 0) >= 2:
            return "cambio"
        if pontos.get("geopolitica", 0) >= 1:
            return "geopolitica"
        return noticia["editoria"]
    melhor, qtd = max(pontos.items(), key=lambda x: x[1])
    if qtd > 0:
        return melhor
    return {"mercados": "bolsas", "mundo": "mundo", "política": "mundo_brasil"}.get(str(noticia.get("category") or noticia.get("categoria") or "").lower(), "brasil")

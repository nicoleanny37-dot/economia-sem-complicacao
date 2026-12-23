"""deduplicacao.py: tira da lista as notícias repetidas (mesmo link ou título muito parecido)."""
import re
import unicodedata

STOP = set("para como mais sobre apos entre contra desde ainda pelo pela pelos pelas seus suas deve podem sera foram esta este essa esse "
           "dizem diz tem tera que com uma uns dos das nos nas por sem sob ate".split())


def _sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn")


def _tokens(titulo):
    palavras = re.findall(r"[a-z0-9]+", _sem_acento(titulo))
    return {p[:6] for p in palavras if len(p) >= 4 and p not in STOP}


def _link(noticia):
    return str(noticia.get("link") or noticia.get("url") or noticia.get("source_url") or "").split("?")[0].rstrip("/").lower()


def remover_duplicadas(noticias, limite=0.5):
    """Mantém a primeira de cada grupo. Duplicada = mesmo link, ou títulos com 50% ou mais das palavras iguais."""
    mantidas, links, tokens = [], set(), []
    for n in noticias:
        link = _link(n)
        meus = _tokens(n.get("title"))
        if link and link in links:
            continue
        repetida = False
        for outros in tokens:
            uniao = meus | outros
            if len(meus) >= 3 and uniao and len(meus & outros) / len(uniao) >= limite:
                repetida = True
                break
        if repetida:
            continue
        if link:
            links.add(link)
        tokens.append(meus)
        mantidas.append(n)
    return mantidas

import logging
import os

from noticias import coletar_noticias
from deduplicacao import remover_duplicadas
from validador import validar_noticia, validar_materia
from processador import processar_noticia
from indicadores import coletar_indicadores
from imagens import anexar_imagem
try:
    from publicador import publicar
except ImportError:  # publicador.py foi renomeado para publicador_site.py
    publicar = None
from publicador_site import publicar_site
from fontes import classificar_editoria, EDITORIAS_MAX

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("robo")

MAX_TOTAL = int(os.getenv("MAX_NOTICIAS", "30"))   # teto geral, para controlar o custo da IA
CHAVES_DA_FONTE = ("source", "source_url", "published", "published_at", "date", "categoria", "category")


def main():
    noticias = remover_duplicadas(coletar_noticias())

    processadas = []
    contagem = {}
    for noticia in noticias:
        if len(processadas) >= MAX_TOTAL:
            break

        resultado = validar_noticia(noticia)
        if not resultado["valida"]:
            log.info("Notícia recusada (%s): %s", noticia.get("title", "")[:60], "; ".join(resultado["problemas"]))
            continue

        editoria = classificar_editoria(noticia)
        if contagem.get(editoria, 0) >= EDITORIAS_MAX[editoria]:
            continue

        materia = processar_noticia(noticia)
        conferencia = validar_materia(noticia, materia)
        if not conferencia["valida"]:
            log.info("Matéria recusada (%s): %s", noticia.get("title", "")[:60], "; ".join(conferencia["problemas"]))
            continue

        # garante que dados da fonte (nome, link, data) acompanhem a matéria até o site
        meta = {k: noticia[k] for k in CHAVES_DA_FONTE if k in noticia}
        materia = {**meta, **materia, "editoria": editoria}
        processadas.append(anexar_imagem(materia))
        contagem[editoria] = contagem.get(editoria, 0) + 1

    indicadores = coletar_indicadores()
    if publicar:
        publicar(processadas, indicadores)      # o seu formato (dados/noticias.json etc.)
    publicar_site(processadas, indicadores)     # o formato do index.html (dados.json)
    print(f"Atualização concluída: {len(processadas)} notícias. Por seção: {contagem}")


if __name__ == "__main__":
    main()

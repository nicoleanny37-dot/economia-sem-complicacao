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
from fontes_oficiais import coletar_painel
from importancia import selecionar

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("robo")

MINIMO_POR_SECAO = int(os.getenv("MINIMO_POR_SECAO", "2"))
MAX_TOTAL = int(os.getenv("MAX_NOTICIAS", "30"))   # teto geral, para controlar o custo da IA
CHAVES_DA_FONTE = ("source", "source_url", "published", "published_at", "date", "categoria", "category")


def main():
    brutas = coletar_noticias()
    # só as das últimas 24 h, da mais importante para a menos importante
    noticias = selecionar(remover_duplicadas(brutas), brutas)
    for n in noticias[:10]:
        log.info("Importância %5.1f | %s | %s", n.get("_importancia", 0), n.get("source", ""), n.get("title", "")[:80])

    processadas = []
    contagem = {}
    for noticia in noticias:
        if len(processadas) >= MAX_TOTAL:
            break

        recente = noticia.pop("_recente", True)
        noticia.pop("_importancia", None)      # notas internas: não vão para a IA nem para a conferência de números
        resultado = validar_noticia(noticia)
        if not resultado["valida"]:
            log.info("Notícia recusada (%s): %s", noticia.get("title", "")[:60], "; ".join(resultado["problemas"]))
            continue

        editoria = classificar_editoria(noticia)
        if contagem.get(editoria, 0) >= EDITORIAS_MAX[editoria]:
            continue
        # notícia com mais de 24 h só entra para a seção não ficar sem nada (mínimo de 2 por seção)
        if not recente and contagem.get(editoria, 0) >= MINIMO_POR_SECAO:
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

    try:
        painel = coletar_painel()               # indicadores e gráficos, direto de fontes oficiais
    except Exception as erro:  # noqa: BLE001
        log.error("Painel automático falhou por completo: %s", erro)
        painel = None
    if painel:
        for chave, estado in painel["status"].items():
            if estado != "ok":
                log.warning("Fonte com problema [%s]: %s", chave, estado)
        ok = sum(1 for v in painel["status"].values() if v == "ok")
        print(f"Painel automático: {ok} de {len(painel['status'])} fontes responderam.")

    publicar_site(processadas, indicadores, painel=painel)   # o formato do index.html (dados.json)
    print(f"Atualização concluída: {len(processadas)} notícias. Por seção: {contagem}")


if __name__ == "__main__":
    main()

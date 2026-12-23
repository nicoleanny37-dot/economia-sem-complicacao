"""fontes_oficiais.py: coleta automática, em fontes oficiais e gratuitas, dos números do painel do site.

Cada número vem direto da fonte e é formatado por código. Nada passa por IA e nada é estimado.
Se uma fonte falhar, o item fica marcado como erro em "status" e o site mantém o último valor bom,
sempre com a data dele (veja publicador_site.py).

Fontes:
- Banco Central, SGS (api.bcb.gov.br): inflação, Selic, CDI, dívida, desemprego, Ibovespa
- Banco Central, PTAX (olinda.bcb.gov.br): dólar e euro
- Banco Central, Focus (olinda.bcb.gov.br): expectativas de mercado
- IBGE, SIDRA (apisidra.ibge.gov.br): PIB trimestral
- FRED, Federal Reserve de St. Louis (fred.stlouisfed.org): S&P 500, Nasdaq, Dow Jones, petróleo WTI, juros do Fed
- Eurostat: inflação da zona do euro
"""
import csv
import io
import json
import logging
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

log = logging.getLogger("fontes_oficiais")

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
TETO_META_INFLACAO = 4.5  # teto da meta de inflação (3% com margem de 1,5 ponto)

# Moedas com cotação oficial (PTAX) do Banco Central, em reais.
MOEDAS = [
    ("USD", "Dólar americano", "🇺🇸"),
    ("EUR", "Euro", "🇪🇺"),
    ("GBP", "Libra esterlina", "🇬🇧"),
    ("JPY", "Iene japonês", "🇯🇵"),
    ("CHF", "Franco suíço", "🇨🇭"),
]


# ---------------------------------------------------------------- rede

def _get(url: str, tentativas: int = 3, timeout: int = 30) -> str:
    """Baixa uma URL como texto, tentando de novo em caso de falha passageira."""
    ultimo = None
    for n in range(1, tentativas + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "EconomiaSemComplicacao/1.0", "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8-sig")
        except Exception as erro:  # noqa: BLE001
            ultimo = erro
            if n < tentativas:
                time.sleep(2 * n)
    raise RuntimeError(f"falha ao acessar {url.split('?')[0]}: {ultimo}")


# ---------------------------------------------------------------- formatação (pt-BR)

def fb(v: float, d: int = 2) -> str:
    """Número no padrão brasileiro: 1.234,56. Negativo com sinal de menos tipográfico."""
    texto = f"{abs(v):,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    negativo = v < 0 and round(abs(v), d) != 0
    return ("−" if negativo else "") + texto


def pct(v: float, d: int = 2) -> str:
    return fb(v, d) + "%"


def pct_sinal(v: float, d: int = 2) -> str:
    return ("+" if v > 0 and round(v, d) != 0 else "") + pct(v, d)


def dm(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}"


def data_br(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def mes_ano(d: date) -> str:
    return f"{MESES[d.month - 1]}/{d.year % 100:02d}"


def _virgula(v: float, d: int = 2) -> str:
    return fb(v, d)


# ---------------------------------------------------------------- leitura das fontes

def sgs(codigo: int, ultimos: int):
    """Série do SGS do Banco Central: lista de (data, valor), da mais antiga para a mais nova."""
    url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados/ultimos/{ultimos}?formato=json"
    linhas = json.loads(_get(url))
    saida = []
    for l in linhas:
        try:
            saida.append((datetime.strptime(l["data"], "%d/%m/%Y").date(), float(str(l["valor"]).replace(",", "."))))
        except (KeyError, ValueError):
            continue
    if not saida:
        raise ValueError(f"série SGS {codigo} sem dados")
    return saida


def fred(serie: str, dias: int = 45):
    """Série diária do FRED (CSV público, sem chave): lista de (data, valor)."""
    inicio = (date.today() - timedelta(days=dias)).isoformat()
    texto = _get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={serie}&cosd={inicio}")
    linhas = list(csv.reader(io.StringIO(texto)))
    saida = []
    for r in linhas[1:]:
        if len(r) < 2 or r[1].strip() in ("", "."):
            continue
        try:
            saida.append((datetime.strptime(r[0], "%Y-%m-%d").date(), float(r[1])))
        except ValueError:
            continue
    if not saida:
        raise ValueError(f"série FRED {serie} sem dados")
    return saida


def ptax(moeda: str, dias: int = 20):
    """Cotação de fechamento (último boletim de cada dia) da PTAX: lista de (data, venda)."""
    fim = date.today()
    ini = fim - timedelta(days=dias)
    f = lambda d: d.strftime("%m-%d-%Y")  # noqa: E731
    url = (
        "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
        "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
        f"?@moeda='{moeda}'&@dataInicial='{f(ini)}'&@dataFinalCotacao='{f(fim)}'"
        "&$top=500&$format=json&$select=cotacaoVenda,dataHoraCotacao"
    )
    itens = json.loads(_get(url)).get("value", [])
    por_dia = {}
    for i in itens:
        quando = str(i["dataHoraCotacao"])
        dia = datetime.strptime(quando[:10], "%Y-%m-%d").date()
        if dia not in por_dia or quando > por_dia[dia][0]:
            por_dia[dia] = (quando, float(i["cotacaoVenda"]))
    if not por_dia:
        raise ValueError(f"PTAX {moeda} sem cotações")
    return [(d, por_dia[d][1]) for d in sorted(por_dia)]


def focus(indicador: str, ano: int):
    """Mediana mais recente do Boletim Focus (expectativas anuais): (data, valor)."""
    filtro = f"Indicador eq '{indicador}' and DataReferencia eq '{ano}' and baseCalculo eq 0"
    url = (
        "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
        f"?$top=1&$filter={urllib.parse.quote(filtro, safe=chr(39))}&$orderby=Data%20desc"
        "&$format=json&$select=Indicador,Data,DataReferencia,Mediana"
    )
    itens = json.loads(_get(url)).get("value", [])
    if not itens:
        raise ValueError(f"Focus sem dados para {indicador} {ano}")
    return datetime.strptime(itens[0]["Data"][:10], "%Y-%m-%d").date(), float(itens[0]["Mediana"])


def sidra_pib(variavel: int, trechos_do_nome, quantos: int = 5):
    """PIB trimestral (IBGE, tabela 5932). Confere o nome da variável antes de aceitar o número."""
    url = (
        f"https://apisidra.ibge.gov.br/values/t/5932/n1/all/v/{variavel}/p/last%20{quantos}"
        f"/c11255/90707/d/v{variavel}%201"
    )
    linhas = json.loads(_get(url))[1:]
    if not linhas:
        raise ValueError("SIDRA sem linhas do PIB")
    nomes = " ".join(str(v) for k, v in linhas[0].items() if k.startswith("D") and k.endswith("N")).lower()
    if "pib" not in nomes or not all(t in nomes for t in trechos_do_nome):
        raise ValueError(f"variável do SIDRA diferente da esperada: {nomes[:140]}")
    saida = []
    for l in linhas:
        codigo = str(l["D3C"])  # AAAAQQ, por exemplo 202603
        ano, tri = int(codigo[:4]), int(codigo[4:6])
        saida.append((ano, tri, float(l["V"])))
    return sorted(saida)


def eurostat_inflacao():
    """Inflação em 12 meses da zona do euro (IPCH, Eurostat): lista de ('AAAA-MM', valor)."""
    inicio = f"{date.today().year - 1}-01"
    url = (
        "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_manr"
        f"?format=JSON&lang=EN&geo=EA&coicop=CP00&unit=RCH_A&sinceTimePeriod={inicio}"
    )
    j = json.loads(_get(url))
    indice_tempo = j["dimension"]["time"]["category"]["index"]
    valores = j["value"]
    saida = []
    for periodo, pos in indice_tempo.items():
        v = valores.get(str(pos))
        if v is not None:
            saida.append((periodo, float(v)))
    if not saida:
        raise ValueError("Eurostat sem dados")
    return sorted(saida)


# ---------------------------------------------------------------- cálculos

def acumular(percentuais):
    """Junta variações mensais em uma só (juros compostos): [1, 1] -> 2,01."""
    produto = 1.0
    for p in percentuais:
        produto *= 1 + p / 100
    return (produto - 1) * 100


def _fresco(d: date, max_dias: int, nome: str):
    if (date.today() - d).days > max_dias:
        raise ValueError(f"{nome}: último dado é de {data_br(d)} (desatualizado na fonte)")


def _var_dia(serie):
    (_, a), (_, b) = serie[-2], serie[-1]
    return (b / a - 1) * 100


def _var_semana(serie):
    ultimo_dia, ultimo = serie[-1]
    alvo = ultimo_dia - timedelta(days=7)
    base = [v for d, v in serie if d <= alvo]
    return (ultimo / base[-1] - 1) * 100 if base else None


def _tri(ano: int, tri: int) -> str:
    return f"{tri}T{ano % 100:02d}"


def _fim_do_tri(ano: int, tri: int) -> date:
    return date(ano, tri * 3, 28)


# ---------------------------------------------------------------- painel

def _ind(v, s, ref, fonte, k=None):
    item = {"v": v, "s": s, "ref": ref.isoformat(), "fonte": fonte}
    if k:
        item["k"] = k
    return item


def coletar_painel():
    """Devolve {"indicadores": {...}, "graficos": {...}, "status": {...}, "gerado_em": ...}."""
    ind, graf, status, moedas = {}, {}, {}, {}
    ctx = {}  # valores que um item usa do outro (ex.: juro real precisa da Selic e do IPCA)
    cache_ptax = {}

    def ptax_uma_vez(moeda):
        if moeda not in cache_ptax:
            cache_ptax[moeda] = ptax(moeda)
        return cache_ptax[moeda]
    hoje = date.today()
    ano = hoje.year

    def tentar(chave, fn):
        try:
            fn()
            status[chave] = "ok"
        except Exception as erro:  # noqa: BLE001
            status[chave] = f"erro: {erro}"
            log.warning("fonte %s falhou: %s", chave, erro)

    # ---- inflação -------------------------------------------------------------
    def inflacao():
        ipca = sgs(433, 14)
        ipca12 = sgs(13522, 8)
        _fresco(ipca[-1][0], 80, "IPCA")
        d, v = ipca[-1]
        ctx["ipca12"] = ipca12[-1][1]
        ind["ipca_mes"] = _ind(pct(v), f"{mes_ano(d)} · {mes_ano(ipca[-2][0])}: {pct(ipca[-2][1])}", d, "IBGE / Banco Central")
        d12, v12 = ipca12[-1]
        ind["ipca_12m"] = _ind(pct(v12), f"{mes_ano(d12)} · teto da meta: {fb(TETO_META_INFLACAO, 1)}%", d12, "IBGE / Banco Central")
        do_ano = [x for x in ipca if x[0].year == d.year]
        ind["ipca_ano"] = _ind(pct(acumular([x[1] for x in do_ano])), f"jan–{MESES[d.month - 1]}/{d.year % 100:02d}", d, "IBGE / Banco Central")
        # gráfico: IPCA do mês e em 12 meses, seis últimos meses
        seis = ipca[-6:]
        mapa12 = {(x[0].year, x[0].month): x[1] for x in sgs(13522, 8)}
        graf["g-ipca"] = {
            "labels": [MESES[x[0].month - 1].capitalize() for x in seis],
            "datasets": [
                {"label": "IPCA do mês (%)", "data": [x[1] for x in seis]},
                {"label": "IPCA em 12 meses (%)", "data": [mapa12.get((x[0].year, x[0].month)) for x in seis]},
                {"label": f"Teto da meta ({fb(TETO_META_INFLACAO, 1)}%)", "data": [TETO_META_INFLACAO] * len(seis)},
            ],
            "hoje": (
                f"Em {MESES[d.month - 1]}/{d.year}, o IPCA foi de {pct(v)} no mês e de {pct(v12)} em 12 meses, "
                + ("acima" if v12 > TETO_META_INFLACAO else "dentro")
                + f" do teto da meta ({fb(TETO_META_INFLACAO, 1)}%)."
            ),
            "fonte": "IBGE (via Banco Central, SGS)", "ref": d.isoformat(),
        }

    tentar("inflacao", inflacao)

    def inpc():
        s = sgs(188, 12)
        _fresco(s[-1][0], 80, "INPC")
        v = acumular([x[1] for x in s])
        ind["inpc_12m"] = _ind(pct(v), f"até {mes_ano(s[-1][0])}", s[-1][0], "IBGE / Banco Central")
        ctx["inpc12"] = (s[-1][0], v)

    tentar("inpc", inpc)

    def igpm():
        s = sgs(189, 12)
        _fresco(s[-1][0], 80, "IGP-M")
        d, v = s[-1]
        ind["igpm_mes"] = _ind(pct(v), f"{mes_ano(d)} · anterior: {pct(s[-2][1])}", d, "FGV / Banco Central")
        v12 = acumular([x[1] for x in s])
        ind["igpm_12m"] = _ind(pct(v12), f"até {mes_ano(d)}", d, "FGV / Banco Central")
        ctx["igpm12"] = (d, v12)

    tentar("igpm", igpm)

    def infl_grafico():
        if not all(k in ctx for k in ("ipca12", "inpc12", "igpm12")):
            raise ValueError("faltam dados de IPCA, INPC ou IGP-M")
        ipca_d = ind["ipca_12m"]["ref"]
        graf["g-infl"] = {
            "labels": [f"IPCA ({MESES[int(ipca_d[5:7]) - 1]})", f"INPC ({MESES[ctx['inpc12'][0].month - 1]})", f"IGP-M ({MESES[ctx['igpm12'][0].month - 1]})"],
            "datasets": [{"label": "Inflação em 12 meses (%)", "data": [ctx["ipca12"], ctx["inpc12"][1], ctx["igpm12"][1]]}],
            "hoje": f"Em 12 meses, o IPCA está em {pct(ctx['ipca12'])}, o INPC em {pct(ctx['inpc12'][1])} e o IGP-M em {pct(ctx['igpm12'][1])}.",
            "fonte": "IBGE e FGV (via Banco Central, SGS)", "ref": ipca_d,
        }

    tentar("grafico_inflacao", infl_grafico)

    # ---- juros e câmbio -----------------------------------------------------------
    def selic():
        s = sgs(432, 450)
        _fresco(s[-1][0], 10, "Selic")
        d, v = s[-1]
        desde = d
        for dia, val in reversed(s):
            if val != v:
                break
            desde = dia
        ctx["selic"] = v
        ind["selic"] = _ind(pct(v), f"meta vigente desde {dm(desde)}/{desde.year % 100:02d}", d, "Banco Central")

    tentar("selic", selic)

    def cdi():
        d, v = sgs(4389, 5)[-1]
        _fresco(d, 10, "CDI")
        ind["cdi"] = _ind(pct(v), f"ao ano · {dm(d)}", d, "B3 / Banco Central")

    tentar("cdi", cdi)

    def juro_real():
        if "selic" not in ctx or "ipca12" not in ctx:
            raise ValueError("faltam Selic ou IPCA")
        r = ((1 + ctx["selic"] / 100) / (1 + ctx["ipca12"] / 100) - 1) * 100
        ind["juro_real"] = _ind(pct(r), f"Selic {pct(ctx['selic'])} e IPCA {pct(ctx['ipca12'])}", hoje, "cálculo do jornal")

    tentar("juro_real", juro_real)

    def dolar():
        s = ptax_uma_vez("USD")
        _fresco(s[-1][0], 10, "dólar PTAX")
        d, v = s[-1]
        ind["dolar"] = _ind("R$ " + fb(v, 3), f"PTAX de {dm(d)} · {pct_sinal(_var_dia(s))} no dia", d, "Banco Central (PTAX)")

    tentar("dolar", dolar)

    def euro():
        s = ptax_uma_vez("EUR")
        _fresco(s[-1][0], 10, "euro PTAX")
        d, v = s[-1]
        ind["euro"] = _ind("R$ " + fb(v, 3), f"PTAX de {dm(d)} · {pct_sinal(_var_dia(s))} no dia", d, "Banco Central (PTAX)")

    tentar("euro", euro)

    def fed():
        alta, baixa = fred("DFEDTARU", 60), fred("DFEDTARL", 60)
        _fresco(alta[-1][0], 12, "juros do Fed")
        ind["fed"] = _ind(f"{fb(baixa[-1][1])}%–{fb(alta[-1][1])}%", f"faixa da meta · {dm(alta[-1][0])}", alta[-1][0], "Federal Reserve (FRED)")

    tentar("fed", fed)

    def zona_euro():
        s = eurostat_inflacao()
        periodo, v = s[-1]
        ano_p, mes_p = int(periodo[:4]), int(periodo[5:7])
        ind["zona_euro"] = _ind(pct(v, 1), f"{MESES[mes_p - 1]}/{ano_p % 100:02d} · em 12 meses", date(ano_p, mes_p, 1), "Eurostat")

    tentar("zona_euro", zona_euro)

    def wti():
        s = fred("DCOILWTICO", 30)
        _fresco(s[-1][0], 10, "petróleo WTI")
        d, v = s[-1]
        ind["wti"] = _ind("US$ " + fb(v), f"barril · {dm(d)} · {pct_sinal(_var_dia(s))} no dia", d, "EIA (via FRED)")

    tentar("wti", wti)

    def moeda(codigo, nome, bandeira):
        def f():
            s = ptax_uma_vez(codigo)
            _fresco(s[-1][0], 10, f"PTAX {codigo}")
            d, v = s[-1]
            moedas[codigo] = {
                "nome": nome, "bandeira": bandeira, "venda": v, "ref": d.isoformat(),
                "var_dia": round(_var_dia(s), 2) if len(s) > 1 else None,
            }
        return f

    for cod, nome, bandeira in MOEDAS:
        tentar(f"moeda_{cod}", moeda(cod, nome, bandeira))

    # ---- atividade e trabalho -----------------------------------------------------
    def pib():
        qq = sidra_pib(6564, ["imediatamente anterior"], 5)
        aa = sidra_pib(6561, ["mesmo trimestre"], 5)
        ac = sidra_pib(6562, ["acumulad"], 5)
        a, t, v = qq[-1]
        ind["pib_tri"] = _ind(pct(v, 1), f"vs {t - 1 if t > 1 else 4}º tri · dado do {t}º tri/{a % 100:02d}", _fim_do_tri(a, t), "IBGE", k=f"PIB · {t}º TRIMESTRE")
        a2, t2, v2 = aa[-1]
        ind["pib_ano_anterior"] = _ind(pct(v2, 1), f"vs {t2}º tri/{(a2 - 1) % 100:02d}", _fim_do_tri(a2, t2), "IBGE", k=f"PIB · VS {t2}º TRI/{(a2 - 1) % 100:02d}")
        a3, t3, v3 = ac[-1]
        ind["pib_acum_ano"] = _ind(pct(v3, 1), f"até o {t3}º tri/{a3 % 100:02d}", _fim_do_tri(a3, t3), "IBGE", k=f"PIB · ACUMULADO {a3}")
        queda = v < 0
        graf["g-pib"] = {
            "labels": [_tri(x[0], x[1]) for x in qq],
            "datasets": [{"label": "PIB vs trimestre anterior (%)", "data": [x[2] for x in qq]}],
            "hoje": f"No {t}º trimestre de {a}, o PIB {'caiu' if queda else 'cresceu'} {pct(abs(v), 1)} em relação ao trimestre anterior.",
            "fonte": "IBGE (SIDRA)", "ref": _fim_do_tri(a, t).isoformat(),
        }

    tentar("pib", pib)

    def desemprego():
        s = sgs(24369, 5)
        _fresco(s[-1][0], 100, "desemprego")
        d, v = s[-1]
        ant = s[-2][1]
        ind["desemprego"] = _ind(pct(v, 1), f"trimestre até {mes_ano(d)} · anterior: {pct(ant, 1)}", d, "IBGE (PNAD Contínua)")
        graf["g-desemp"] = {
            "labels": [f"{MESES[(x[0].month - 3) % 12].capitalize()}–{MESES[x[0].month - 1].capitalize()}" for x in s],
            "datasets": [{"label": "Taxa de desemprego (%)", "data": [x[1] for x in s]}],
            "hoje": f"No trimestre até {MESES[d.month - 1]}/{d.year}, a taxa de desemprego ficou em {pct(v, 1)}; no trimestre anterior, era {pct(ant, 1)}.",
            "fonte": "IBGE (PNAD Contínua, via Banco Central)", "ref": d.isoformat(),
        }

    tentar("desemprego", desemprego)

    # ---- contas públicas -----------------------------------------------------------
    def divida():
        bruta, liquida = sgs(13762, 3), sgs(4513, 3)
        _fresco(bruta[-1][0], 100, "dívida bruta")
        d, v = bruta[-1]
        ind["div_bruta"] = _ind(pct(v, 1) + " do PIB", f"{mes_ano(d)} · anterior: {pct(bruta[-2][1], 1)}", d, "Banco Central")
        dl, vl = liquida[-1]
        ind["div_liq"] = _ind(pct(vl, 1) + " do PIB", f"{mes_ano(dl)} · anterior: {pct(liquida[-2][1], 1)}", dl, "Banco Central")
        graf["g-divida"] = {
            "labels": [mes_ano(x[0]).capitalize() for x in bruta[-2:]],
            "datasets": [
                {"label": "Dívida bruta (% do PIB)", "data": [x[1] for x in bruta[-2:]]},
                {"label": "Dívida líquida (% do PIB)", "data": [x[1] for x in liquida[-2:]]},
            ],
            "hoje": f"Em {MESES[d.month - 1]}/{d.year}, a dívida bruta do governo geral era de {pct(v, 1)} do PIB, e a líquida do setor público, de {pct(vl, 1)}.",
            "fonte": "Banco Central (SGS)", "ref": d.isoformat(),
        }

    tentar("divida", divida)

    # ---- mercados ---------------------------------------------------------------------
    def indice_us(chave, serie, nome):
        def f():
            s = fred(serie, 30)
            _fresco(s[-1][0], 10, nome)
            d, v = s[-1]
            sem = _var_semana(s)
            texto = f"{pct_sinal(_var_dia(s))} no dia" + (f" · {pct_sinal(sem)} na semana" if sem is not None else "")
            ind[chave] = _ind(fb(v, 0) + " pts", f"{texto} · {dm(d)}", d, "FRED / bolsas dos EUA")
            ctx[chave] = (d, _var_dia(s), sem)
        return f

    tentar("sp500", indice_us("sp500", "SP500", "S&P 500"))
    tentar("nasdaq", indice_us("nasdaq", "NASDAQCOM", "Nasdaq"))
    tentar("dow", indice_us("dow", "DJIA", "Dow Jones"))

    def ibov():
        s = sgs(7, 15)
        _fresco(s[-1][0], 10, "Ibovespa")
        d, v = s[-1]
        if not 20000 < v < 400000:
            raise ValueError(f"Ibovespa com valor fora do esperado: {v}")
        sem = _var_semana(s)
        texto = f"{pct_sinal(_var_dia(s))} no dia" + (f" · {pct_sinal(sem)} na semana" if sem is not None else "")
        ind["ibov"] = _ind(fb(v, 0) + " pts", f"{texto} · {dm(d)}", d, "B3 / Banco Central")
        ctx["ibov"] = (d, _var_dia(s), sem)

    tentar("ibov", ibov)

    def bolsas():
        itens = [("Ibovespa", "ibov"), ("S&P 500", "sp500"), ("Nasdaq", "nasdaq"), ("Dow Jones", "dow")]
        itens = [(n, k) for n, k in itens if k in ctx]
        if len(itens) < 2:
            raise ValueError("poucos índices disponíveis")
        d = max(ctx[k][0] for _, k in itens)
        graf["g-bolsas"] = {
            "labels": [n for n, _ in itens],
            "datasets": [
                {"label": f"No dia ({dm(d)})", "data": [round(ctx[k][1], 2) for _, k in itens]},
                {"label": "Na semana", "data": [round(ctx[k][2], 2) if ctx[k][2] is not None else None for _, k in itens]},
            ],
            "hoje": "No último pregão, " + "; ".join(f"{n} {pct_sinal(ctx[k][1])}" for n, k in itens) + ".",
            "fonte": "B3 (via Banco Central) e FRED", "ref": d.isoformat(),
        }

    tentar("grafico_bolsas", bolsas)

    # ---- Focus ---------------------------------------------------------------------------
    def focus_painel():
        itens = [
            ("focus_ipca_a", "IPCA", ano, "IPCA", pct, f"IPCA {ano}"),
            ("focus_ipca_b", "IPCA", ano + 1, "IPCA", pct, f"IPCA {ano + 1}"),
            ("focus_pib_a", "PIB Total", ano, "PIB", lambda v: pct(v, 1), f"PIB {ano}"),
            ("focus_pib_b", "PIB Total", ano + 1, "PIB", lambda v: pct(v, 1), f"PIB {ano + 1}"),
            ("focus_selic", "Selic", ano, "Selic", pct, f"SELIC FIM DE {ano}"),
            ("focus_cambio", "Câmbio", ano, "Câmbio", lambda v: "R$ " + fb(v), f"DÓLAR FIM DE {ano}"),
        ]
        dados = {}
        for chave, indicador, a, _, fmt, rotulo in itens:
            try:
                d, v = focus(indicador, a)
                ind[chave] = _ind(fmt(v), f"Focus de {dm(d)}/{d.year % 100:02d}", d, "Banco Central (Focus)", k=rotulo)
                dados[chave] = (d, v)
                status[chave] = "ok"
            except Exception as erro:  # noqa: BLE001
                status[chave] = f"erro: {erro}"
        if all(k in dados for k in ("focus_ipca_a", "focus_ipca_b", "focus_pib_a", "focus_pib_b")):
            d = max(x[0] for x in dados.values())
            graf["g-focus"] = {
                "labels": ["IPCA", "PIB"],
                "datasets": [
                    {"label": str(ano), "data": [dados["focus_ipca_a"][1], dados["focus_pib_a"][1]]},
                    {"label": str(ano + 1), "data": [dados["focus_ipca_b"][1], dados["focus_pib_b"][1]]},
                ],
                "hoje": (
                    f"O mercado espera IPCA de {pct(dados['focus_ipca_a'][1])} em {ano} e de {pct(dados['focus_ipca_b'][1])} em {ano + 1}; "
                    f"para o PIB, {pct(dados['focus_pib_a'][1], 1)} e {pct(dados['focus_pib_b'][1], 1)}."
                ),
                "fonte": "Banco Central (Boletim Focus)", "ref": d.isoformat(),
            }
            status["grafico_focus"] = "ok"
        else:
            status["grafico_focus"] = "erro: faltam dados do Focus"

    focus_painel()

    ok = sum(1 for v in status.values() if v == "ok")
    log.info("painel: %s de %s fontes responderam", ok, len(status))
    return {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "indicadores": ind,
        "graficos": graf,
        "moedas": moedas,
        "status": status,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    painel = coletar_painel()
    print(json.dumps(painel["status"], ensure_ascii=False, indent=2))
    falhas = [k for k, v in painel["status"].items() if v != "ok"]
    print(f"\n{len(painel['status']) - len(falhas)} fontes OK, {len(falhas)} com erro.")

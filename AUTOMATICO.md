# O que é automático no jornal

O robô (`atualizar_dados.py`) roda a cada 2 horas no GitHub Actions. Traz as notícias das últimas 24 horas, das mais importantes para as menos. Se uma seção ficar sem notícia nova, completa com as mais recentes dos últimos 7 dias (mínimo de 2 por seção). Depois grava o `dados.json`. O `index.html` lê esse arquivo e troca sozinho os números e as notícias.

## Automático (fontes oficiais e gratuitas)

| O que | Fonte |
|---|---|
| IPCA (mês, 12 meses, no ano), INPC, IGP-M, CDI, Selic, desemprego, dívida bruta e líquida, Ibovespa | Banco Central (SGS) |
| Dólar, euro, libra, iene e franco suíço em reais (PTAX), com o conversor de moedas | Banco Central |
| Expectativas do Focus (IPCA, PIB, Selic, câmbio) | Banco Central |
| PIB trimestral (3 indicadores) | IBGE (SIDRA) |
| S&P 500, Nasdaq, Dow Jones, petróleo WTI, juros do Fed | FRED (Federal Reserve de St. Louis) |
| Inflação da zona do euro | Eurostat |
| Juro real | Cálculo do jornal (Selic e IPCA) |
| Gráficos: inflação, PIB, desemprego, bolsas, dívida, Focus e comparação de inflação | Os mesmos dados acima |
| Notícias de todas as seções e "notícias rápidas" | Feeds RSS de `fontes.py` |

## Ainda manual (sem fonte oficial simples)

Índice FAO, alimentação em 12 meses, taxa de investimento, pessoas desocupadas, renda média real, resultado primário (2), juros nominais, balança comercial (2), exportações para os EUA e o gráfico da balança. Esses cartões mostram o aviso "Dado manual, sem coleta automática ainda".

## Como saber se uma fonte falhou

- Aba **Actions** > última execução > passo "Coletar notícias e indicadores": as linhas `Fonte com problema [...]` dizem qual fonte falhou e por quê.
- No `dados.json`, o campo `status_fontes` traz `ok` ou o erro de cada fonte.
- Quando uma fonte cai, o site mantém o último valor bom e escreve a data dele, com o aviso "fonte fora do ar agora". Nunca mostra um número inventado.

## Texto das notícias

- Sem chave de IA: o robô usa o resumo que a própria fonte publicou, sem reescrever. Nada é inventado.
- Com chave (opcional): cadastre `GEMINI_API_KEY` (gratuita no Google AI Studio) em Settings > Secrets and variables > Actions. O robô passa a reescrever em linguagem simples e continua conferindo números e fontes.

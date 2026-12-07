# Economia Sem Complicação

Jornal econômico automatizado, em linguagem simples, com notícias, indicadores, gráficos e análises.

## Fluxo

Fontes → coleta → deduplicação → validação da notícia → **classificação por seção** → processamento (IA) → **conferência da matéria** → imagem/crédito → JSON → site

Os passos em negrito são novos. O robô grava dois conjuntos de arquivos:

| Arquivo gerado | Quem usa |
|---|---|
| `dados/noticias.json` e `dados/indicadores.json` | O formato original do projeto (mantido) |
| `dados.json` | O `index.html`, com as notícias separadas por seção |

## O site

O `index.html` é um arquivo único e traz:

- **Notícias do dia:** destaque, notícias secundárias, cartões e atualizações rápidas. A categoria aparece dentro de cada notícia.
- **Indicadores:** 41 indicadores em 6 grupos, cada um com "O que é?".
- **Gráficos:** 8 gráficos, cada um com "Como ler" e "O que mostra hoje".
- **Seções por tema:** Notícias Econômicas, Brasil, Mundo, Câmbio, Mundo + Brasil, Bolsas, Geopolítica e ONU.
- **Análises e educação**, **Seu dia**, **Simulador**, **Economês** e **Resumo do dia**.

## Execução local

```bash
python -m pip install -r requirements.txt
python atualizar_dados.py
```

Sem chave de IA, o projeto funciona em modo seguro: coleta e estrutura as notícias sem inventar texto.

Para usar IA, configure `OPENAI_API_KEY` e, opcionalmente, `OPENAI_MODEL`.
Variável opcional: `MAX_NOTICIAS` (padrão 30), o teto de notícias por execução.

## Seções (editorias)

`hoje`, `brasil`, `mundo`, `mundo_brasil`, `geopolitica`, `bolsas`, `cambio` e `onu`.

A seção de cada fonte é definida em `fontes.py`. Quando o robô publica notícias de uma seção, elas **substituem** as notícias fixas daquela seção no site. Se uma seção ficar sem notícia nova, o robô mantém as anteriores por até 72 horas; depois o site volta a mostrar as notícias fixas, que têm data.

## Automação

O arquivo `.github/workflows/atualizar.yml` executa o pipeline uma vez por dia pelo GitHub Actions (sugestão: `cron: "0 11 * * *"`, 8h em Brasília) e grava `dados.json` e `dados/` no repositório.

O horário do GitHub Actions é uma programação, não uma garantia: pode haver atraso.

## Princípio editorial

O bot não deve inventar fatos, números, fontes, declarações ou impactos. Informação sem confirmação fica marcada para revisão.

Na prática:

- Todo número da matéria precisa aparecer na fonte. Se não aparecer, a matéria é recusada.
- Só entram links de domínios da lista permitida (`fontes.py`).
- A matéria é recusada se tiver campos vazios, erro comum de português ou se a própria IA marcar `revisar`.
- A linguagem é de jornalista explicativo: frases curtas, siglas explicadas, sem sensacionalismo e sem recomendação de investimento.

## O que é automático e o que ainda é manual

- **Automático:** notícias por seção (`dados.json`) e o histórico de Selic e IPCA dos gráficos de juros e inflação, quando a API do Banco Central responde.
- **Manual por enquanto:** os valores do painel de Indicadores, os 8 gráficos do portal, a tabela do Focus e a agenda da semana, que estão escritos no `index.html` com data. Eles precisam ser revisados a cada atualização, ou ligados ao robô numa próxima etapa.

## Imagens

Use imagens próprias ou de fontes que autorizem o uso. O módulo `imagens.py` não baixa imagens aleatórias.

# Integração

## O que mudou nesta versão
O robô continua com a mesma estrutura (`noticias` → `deduplicacao` → `validador` → `processador` → `imagens` → `publicador`).
Foram acrescentadas três coisas:

1. **Seções do site.** Cada notícia agora é classificada em uma seção (`hoje`, `brasil`, `mundo`, `mundo_brasil`, `geopolitica`, `bolsas`, `cambio`, `onu`). A regra está em `fontes.py` (`classificar_editoria`).
2. **Conferência da matéria escrita pela IA.** `validar_materia` (em `validador.py`) recusa a matéria que traga número fora da fonte, campos vazios, erro comum de português ou que a própria IA tenha marcado como `revisar`.
3. **`publicador_site.py` (arquivo novo).** Grava o `dados.json` no formato que o `index.html` lê. O `publicador.py` antigo segue gravando os seus arquivos, sem alteração.

## Qual arquivo o site lê
O `index.html` atual lê **`./dados.json`** (na mesma pasta do `index.html`), no formato:

```
{ "atualizado_em_utc": "...", "editorias": { "brasil": [ {...}, ... ], "onu": [ ... ] }, "historico": { "selic": [...], "ipca": [...] } }
```

O texto antigo deste arquivo falava em `script.js` lendo `dados/noticias.json`. O repositório não tem `script.js`; se algum outro site ainda usa esses arquivos, eles continuam sendo gerados.

## Como cada seção do site é atualizada
Quando o robô publica notícias de uma seção, elas **substituem** as notícias fixas daquela seção. Se uma seção ficar sem notícia nova, o robô mantém as anteriores por até 72 horas; depois o site volta a mostrar as notícias fixas, que têm data.

## GitHub Actions (1 vez por dia)
No `.github/workflows/atualizar.yml`, deixe o agendamento assim (8h de Brasília) e inclua o `dados.json` no commit:

```yaml
on:
  schedule:
    - cron: "0 11 * * *"
  workflow_dispatch:
```

```yaml
      - run: |
          git add dados.json dados/
          git diff --cached --quiet || git commit -m "Atualiza notícias"
          git push
```

## Secrets
Configure `OPENAI_API_KEY` em Settings → Secrets and variables → Actions. Opcionalmente, crie a variável `OPENAI_MODEL`.
Variável opcional: `MAX_NOTICIAS` (padrão 30), o teto de notícias por execução.

## Imagens
Use imagens próprias ou de fontes/provedores que autorizem o uso. O módulo `imagens.py` não baixa imagens aleatórias.

## Importante
O agendamento do GitHub Actions pode sofrer atraso. O horário é uma programação, não uma garantia de execução exatamente no minuto.
Confira periodicamente se os feeds de `fontes.py` continuam no ar e se os termos de uso de cada fonte permitem o uso.

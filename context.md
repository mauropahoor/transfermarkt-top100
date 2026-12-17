# Contexto do Projeto — Transfermarkt Top 100 por Temporada

## 1. Objetivo
Construir um pipeline reprodutível de coleta, tratamento e consolidação de dados do **Transfermarkt** para obter o recorte dos **Top 100 jogadores mais valorizados por temporada**, reunindo atributos cadastrais, vínculo de clube, valor de mercado histórico e métricas de rendimento esportivo.

---

## 2. Escopo e Modelo de Dados Alvo

### Granularidade
- **1 registro por `(season, player_id)`**, limitado aos **100 maiores valores de mercado** de cada temporada.

### Campos Principais
| Grupo | Campo | Tipo | Observações / Regra de Normalização |
| :--- | :--- | :--- | :--- |
| **Identificação** | `season` | `str` | Formato padronizado (ex.: `2024/25` ou ano inicial `2024`). |
| | `rank` | `int` | Posição no ranking Top 100 da temporada (`1..100`). |
| | `player_id` | `str` / `int` | ID único do jogador no Transfermarkt (chave estável). |
| | `player_name` | `str` | Nome completo/exibição normalizado. |
| | `position` | `str` | Posição principal (e grupo: GK, DEF, MID, FWD). |
| **Demografia** | `birth_date` | `date` | Data de nascimento (base para cálculo histórico confiável). |
| | `age_in_season` | `int` / `float` | **Idade na data de corte da temporada** (não a idade atual do perfil). |
| | `nationality` | `str` | Nacionalidade principal (opcional: `secondary_nationality`). |
| **Vínculo** | `club_id` | `str` / `int` | ID do clube no Transfermarkt. |
| | `club_name` | `str` | Clube do jogador na data de corte da temporada. |
| | `competition` | `str` | Liga principal do clube na temporada. |
| **Valor de Mercado** | `market_value_eur` | `int` | Valor convertido para inteiro em Euros (ex.: `€180.00m` → `180000000`). |
| | `valuation_date` | `date` | Data exata da avaliação usada para o ranking da temporada. |
| **Rendimento (2017/18+)** | `matches_played` | `int` | Partidas disputadas na temporada *(nulo no recorte 2010/11–2016/17)*. |
| | `minutes_played` | `int` | Minutos em campo na temporada. |
| | `goals` | `int` | Gols marcados na temporada. |
| | `assists` | `int` | Assistências na temporada. |
| | `yellow_cards` | `int` | Cartões amarelos. |
| | `red_cards` | `int` | Cartões vermelhos / segundo amarelo. |
| | `goals_conceded` | `int` | Gols sofridos (goleiros / em campo para defensores). |
| | `clean_sheets` | `int` | Jogos sem sofrer gol. |
| | `performance_score` | `float` | Índice composto de desempenho (`0.0` a `1.0`) ponderado por posição *(apenas `2017/18–atual`)*. |
| | `dataset_tier` | `str` | Flag do recorte: `valuation_only` (`2010/11–2016/17`) ou `full_performance` (`2017/18–atual`). |
| **Auditoria** | `source_url` | `str` | URL ou fonte de origem do dado. |
| | `extracted_at` | `datetime` | Timestamp UTC da extração. |

---

## 3. Recorte Temporal e Regras de Negócio (Definidas)

### Divisão em Dois Recortes (Sem Sobreposição)
- **Recorte 1 — Somente Valorização (`2010/11` até `2016/17` | `valuation_only`):**
  - Extrai exclusivamente o **Top 100 jogadores mais valorizados por temporada** (idade na data de corte, nacionalidade, posição, clube, liga e valor de mercado).
  - **Não** calcula o índice composto de desempenho (`performance_score = null`).
- **Recorte 2 — Valorização + Desempenho Consistente (`2017/18` até atual | `full_performance`):**
  - Extrai o **Top 100 jogadores mais valorizados por temporada** enriquecido com métricas consistentes de desempenho e o **`performance_score` (`0` a `1`)** ponderado por posição.

### Regra de Valor de Mercado (Definida)
- **Critério:** **Última avaliação vigente até `30/06`** do ano de encerramento de cada temporada.
  - Exemplo: para a temporada `2017/18`, considera-se o registro mais recente do jogador com `valuation_date <= 2018-06-30` (dentro de uma janela de vigência da temporada, p.ex. `>= 2017-07-01`, para evitar carregar valores antigos de atletas aposentados/sem atualização).
- **Idade e Clube:** calculados com referência na data de corte (`30/06` / `valuation_date` vigente).

> **Impacto arquitetural da divisão:**
> - **`2010/11–2011/12`:** scraper leve focado apenas em elenco/valor de mercado histórico no Transfermarkt (muito mais enxuto por não precisar coletar rendimento!).
> - **`2012/13–2016/17`:** extraído em segundos via `transfermarkt-datasets` (`player_valuations` + `players` + `clubs`).
> - **`2017/18–atual`:** base de valorização via `transfermarkt-datasets` + scraper para a temporada vigente, enriquecida com a camada de desempenho.

### Fonte de Dados (Definida — 100% Transfermarkt)
- **Abordagem:** **100% Transfermarkt** (chave única `player_id`, zero cruzamento/matching entre sites externos).
  - **`2012/13` até último snapshot:** ingestão via `dcaribou/transfermarkt-datasets` (`player_valuations`, `players`, `clubs`, `appearances`, `games`, `competitions`).
  - **`2010/11` e `2011/12` (`valuation_only`):** scraper leve direto no Transfermarkt apenas para valor de mercado e vínculo em `30/06` (sem necessidade de raspar rendimento).
  - **Temporada vigente (pós-snapshot):** scraper direto no Transfermarkt no mesmo schema para manter o recorte atualizado até o momento atual.

### Detalhes Finais a Confirmar na Execução
1. **Escopo das competições no rendimento (`2017/18+`):** todas as competições oficiais por clube na temporada *(padrão recomendado)* ou apenas liga nacional?
2. **Formato de entrega:** `Parquet` + `CSV` prontos para análise *(padrão)* ou também carga em banco/dashboard?

---

## 4. Métrica Composta de Desempenho (`performance_score`: `0` a `1`, apenas `2017/18–atual`)

### Atributos Utilizados (100% Transfermarkt)
Todos os indicadores derivam exclusivamente das tabelas do Transfermarkt (`appearances`, `games`, `competitions`, `players`), sem dependência de fontes externas:
- **Produção ofensiva:** gols por 90 min (`goals_per90`), assistências por 90 min (`assists_per90`).
- **Volume & confiança:** minutos jogados (`minutes_played`), partidas (`matches_played`) e taxa de titularidade (`starts / appearances`).
- **Impacto coletivo & contexto:** pontos por jogo com o atleta em campo (`ppg`) e peso do nível competitivo (`competition_tier_weight`, diferenciando Champions League, Top 5 ligas e demais competições).
- **Solidez defensiva em campo:** gols sofridos por 90 min (`goals_conceded_per90`, invertido) e taxa de jogos sem sofrer gol (`clean_sheet_rate`) — nativos para goleiros e **derivados para defensores/volantes via junção `appearances × games`**.
- **Disciplina:** cartões amarelos e vermelhos por 90 min (penalidade).

### Metodologia do Score `[0, 1]`
1. **Macro-posições:** agrupar posições do Transfermarkt em `GK`, `DEF`, `MID` e `FWD`.
2. **Taxas `/90` + fator de volume:** combinar taxas por 90 minutos com volume real de minutos/titularidade (evita distorções por baixa minutagem).
3. **Universo de referência para normalização:** calibrar média e desvio-padrão sobre **todos os jogadores daquela macro-posição com ≥ 900 min na temporada nas principais ligas**, nunca apenas dentro do Top 100.
4. **Transformação para `[0, 1]`:** calcular o Z-score de cada métrica dentro da macro-posição (invertendo o sinal de métricas negativas) e projetar via **CDF Normal ($\Phi(z)$)**, combinando com os pesos posicionais:
   $$\text{performance\_score} = \sum_{i} w_i \cdot \Phi(z_i)$$
5. **Auditabilidade:** armazenar todas as métricas brutas e os sub-scores normalizados no dataset final (`curated`), permitindo recalibrar pesos sem re-extrair dados.

### Matriz Inicial de Pesos por Posição (100% Transfermarkt)
| Macro-Posição | Composição Sugerida dos Pesos (Soma = 100%) |
| :--- | :--- |
| **`FWD` (Atacantes / Pontas)** | Gols/90 (**35%**) · Assistências/90 (**20%**) · Minutos & Titularidade (**20%**) · PPG & Nível da Competição (**20%**) · Disciplina (**5%**) |
| **`MID` (Meias / Volantes)** | Assistências/90 (**25%**) · Gols/90 (**15%**) · Minutos & Titularidade (**25%**) · PPG & Nível da Competição (**25%**) · Disciplina (**10%**) |
| **`DEF` (Zagueiros / Laterais)** | Solidez defensiva em campo — Gols sofridos/90 inv. + Clean sheets % (**30%**) · Minutos & Titularidade (**25%**) · PPG & Nível da Competição (**25%**) · G+A/90 (**10%**) · Disciplina (**10%**) |
| **`GK` (Goleiros)** | Gols sofridos/90 inv. (**35%**) · Taxa de Clean Sheets (**30%**) · Minutos & Titularidade (**20%**) · PPG & Nível da Competição (**15%**) |

---

## 5. Desafio Técnico Específico do Transfermarkt
O Transfermarkt **não oferece uma página estática única** que retorne diretamente *"Top 100 mais valorizados da temporada X + rendimento consolidado daquela temporada"*.

- A listagem global (`/spieler-statistik/wertvollstespieler/marktwertetop`) atende bem ao **retrato atual** (paginado de 25 em 25 jogadores).
- Para **temporadas históricas**, o dado fica distribuído entre:
  1. Elencos de ligas/clubes por temporada (`saison_id`);
  2. Histórico individual de valor de mercado (`/ceapi/marketValueDevelopment/graph/{player_id}`);
  3. Página de rendimento individual por temporada (`/leistungsdaten/spieler/{player_id}/saison/{ano}`).

### Estratégias Possíveis
| Estratégia | Como funciona | Quando escolher |
| :--- | :--- | :--- |
| **Rota A — Híbrida (Recomendada para séries históricas)** | Usa datasets abertos já estruturados do Transfermarkt (ex.: `dcaribou/transfermarkt-datasets`) para identificar e ranquear o histórico de `player_valuations` + `appearances`, e aplica scraping direto apenas para a temporada atual ou enriquecimento pontual. | Quando o objetivo inclui várias temporadas passadas e queremos velocidade, confiabilidade e baixo volume de requisições. |
| **Rota B — Scraping Direto em Camadas** | Coleta catálogos de jogadores/clubes das principais ligas por temporada, extrai a curva histórica de valor de mercado, ranqueia o Top 100 da temporada e então busca o rendimento detalhado apenas desses 100 jogadores. | Quando o recorte é curto (1–3 temporadas) ou há exigência de 100% de extração direta sem dependência de datasets de terceiros. |

> **Observação de eficiência na Rota B:** Em vez de raspar rendimento de milhares de jogadores, primeiro identifica-se o Top 100 por valor de mercado e só então dispara-se a coleta de rendimento para os 100 selecionados (reduz drasticamente o número de requests e o risco de bloqueio).

---

## 6. Stack Recomendada

A stack abaixo prioriza **simplicidade, baixa manutenção, alta velocidade de parsing e resiliência contra bloqueios**, usando **Python** (já presente no ambiente local).

| Camada | Ferramenta Recomendada | Alternativa | Justificativa |
| :--- | :--- | :--- | :--- |
| **Linguagem & Ambiente** | **Python 3.12 / 3.13** gerenciado via **`uv`** | `venv` + `pip` | `uv` resolve dependências rapidamente e permite fixar uma versão com wheels maduros (evitando atritos com Python 3.14 em libs compiladas). |
| **Coleta HTTP** | **`curl_cffi`** (ou `httpx`) | `Playwright` (fallback) | `curl_cffi` imita fingerprint TLS de navegadores reais com baixo consumo de recursos; `Playwright` entra apenas se alguma rota exigir JS/desafio anti-bot. |
| **Parsing HTML** | **`selectolax`** (ou `lxml` + `BeautifulSoup4`) | `parsel` | Parsing CSS/XPath muito rápido e previsível para tabelas do Transfermarkt. |
| **Resiliência** | **`tenacity`** + rate limiter com jitter | Retry manual | Retries com backoff exponencial em erros `429`/`5xx` e pausas aleatórias (`1.5s–3.5s`) para evitar bloqueio de IP. |
| **Validação & Tipagem** | **`Pydantic v2`** | `dataclasses` | Garante conversão segura de strings (`€80.00m`, `1.850'`, datas) e falha explícita caso o HTML mude. |
| **Transformação & Análise** | **`Polars`** + **`DuckDB`** | `Pandas` + `SQLite` | Excelente performance para juntar tabelas históricas, ranquear Top 100 com SQL (`ROW_NUMBER() OVER (PARTITION BY season...)`) e ler/escrever Parquet nativamente. |
| **Armazenamento** | **Camada local em disco (volume `/data`)**: `raw/` (cache) → `processed/` (`Parquet`) → `curated/` (`Parquet` + `CSV`) | `SQLite` / `PostgreSQL` | Cache em `raw/` evita re-raspar o site; `Parquet` preserva tipos e permite leituras em milissegundos via DuckDB. |
| **API (Serving Layer)** | **`FastAPI`** + **`Uvicorn`** + **`DuckDB`** (`:ro`) | — | Consome `/data/curated/` em modo somente leitura, expõe endpoints REST + Swagger (`/docs`) e permite simulação de pesos ao vivo. |
| **Visualização (Frontend Web)** | **`Angular 19`** + **`Tailwind CSS v4`** + **`Apache ECharts`** + **`KaTeX`** + **`Nginx`** | — | SPA servido via Nginx na porta `4200` com proxy reverso `/api/* → http://api:8000/*` (zero CORS, URLs compartilháveis e sem acesso direto a `/data`). |
| **Containerização** | **3 containers independentes** orquestrados via **`Docker Compose`** | `uv` local | Fixa `python:3.12-slim` (blinda contra Python 3.14), isola dependências por serviço e garante montagem `:ro` na API. |
| **Qualidade & Testes** | **`pytest`** + **`ruff`** | — | Testes unitários de parsers (fixtures offline), cálculo de score e endpoints FastAPI (`TestClient`). |

---

## 7. Arquitetura de Serviços (3 Containers + Docker Compose)

```text
[1. Serviço: pipeline (Docker - profile: etl, escrita em /data)]
   Transfermarkt / Dataset Base -> raw/ -> processed/ -> /data/curated/top100_by_season.parquet
                                                                 │
                                                      volume compartilhado (:ro)
                                                                 ▼
[2. Serviço: api (Docker - FastAPI + DuckDB, porta 8000)]
   Lê /data/curated/ em modo somente leitura e expõe endpoints REST + /docs + /health
                                                                 │
                                                HTTP interno (http://api:8000)
                                                                 ▼
[3. Serviço: web (Docker multi-stage Node 22 -> Nginx Alpine, porta 4200)]
   SPA Angular + ECharts + KaTeX · Proxy reverso /api/* -> http://api:8000/* (não acessa /data/)
```

### Estrutura de Diretórios Definida (Serviços Isolados)
```text
TransfermktSrap/
├── context.md
├── IMPLEMENTATION.md
├── ANGULAR_PLAN.md
├── docker-compose.yml
├── .env.example
├── .gitignore
├── data/                              # Contrato de dados: pipeline (rw) -> api (ro)
│   ├── raw/                           # tm_dataset/ + cache HTML/JSON (gitignored)
│   ├── processed/                     # Tabelas intermediárias em Parquet
│   └── curated/                       # top100_by_season.parquet, .csv e metadata.json
└── services/
    ├── pipeline/                      # Serviço 1: ETL 100% Transfermarkt
    │   ├── Dockerfile
    │   ├── pyproject.toml
    │   ├── src/tm_pipeline/           # config, cli, ingestion, transform, scoring, quality
    │   └── tests/
    ├── api/                           # Serviço 2: FastAPI + DuckDB (:ro)
    │   ├── Dockerfile
    │   ├── pyproject.toml
    │   ├── src/tm_api/                # config, main, db, schemas, routes/
    │   └── tests/
    └── web/                           # Serviço 3: Angular 19 + Tailwind v4 + ECharts + Nginx
        ├── Dockerfile                 # Multi-stage: Node 22 build -> Nginx 1.27 Alpine
        ├── nginx.conf                 # SPA fallback + proxy /api/ -> http://api:8000/
        ├── package.json
        └── src/app/                   # core/, shared/, features/{top100,evolution,player,audit}
```

---

## 8. Cuidados Críticos e Armadilhas Comuns
- **Idade histórica vs. idade atual:** O HTML de listagens ou perfis costuma exibir a idade *hoje*. Sempre calcule `age_in_season` a partir de `birth_date` e `valuation_date` (ou data de referência da temporada).
- **Transferências no meio da temporada:** Um jogador pode atuar por 2 clubes na mesma temporada. Definir claramente se o campo `club_name` reflete o clube na `valuation_date` e se o rendimento soma ambos os clubes na temporada.
- **Dupla nacionalidade:** Transfermarkt lista até duas bandeiras; padronizar se armazenamos apenas a primeira (`nationality`) ou ambas.
- **Goleiros vs. jogadores de linha:** Goleiros têm colunas específicas no rendimento (`goals_conceded`, `clean_sheets`) que precisam ser tratadas no parser para evitar deslocamento de colunas.
- **Política de requisições:** Sempre persistir respostas em `data/raw/` (cache), manter concorrência baixa (1–2 workers com jitter) e usar testes offline com fixtures para desenvolver parsers sem sobrecarregar o site.

---

## 9. Roteiro de Execução (Passo a Passo)
> O detalhamento técnico completo de cada etapa (arquivos, contratos de código, comandos Docker e critérios de aceitação Gate G1–G8) está centralizado em [IMPLEMENTATION.md](file:///home/mauro/Documents/TransfermktSrap/IMPLEMENTATION.md), que funciona como guia operacional aliado a este `context.md`.

1. **Fase 1 — Setup do Projeto & Docker:** criar estrutura isolada `services/{pipeline,api,dashboard}` (cada um com `Dockerfile`, `pyproject.toml`, código e testes próprios), `docker-compose.yml` e `.gitignore`.
2. **Fase 2 — Ingestão Base (`2012/13+`):** baixar e inspecionar `transfermarkt-datasets` em `data/raw/tm_dataset/`, mapeando data máxima do snapshot e cobertura real.
3. **Fase 3 — Ranking Top 100 em `30/06` (Base Histórica):** implementar pipeline DuckDB + Polars aplicando corte `30/06`, `age_in_season` e `dataset_tier` (`valuation_only` vs. `full_performance`).
4. **Fase 4 — Scraper Direto para Lacunas (`2010/11`, `2011/12` e Temporada Atual):** cliente HTTP (`curl_cffi` + `tenacity` + cache em `data/raw/html/`) + parsers (`selectolax` + `Pydantic`) + testes offline com fixtures.
5. **Fase 5 — Engenharia de Features & `performance_score` (`2017/18–atual`):** derivar métricas `/90`, titularidade, `PPG`, peso competitivo e solidez defensiva (`appearances × games`), normalizar sobre o universo de referência (≥ 900 min) via $\Phi(z)$ e auditar resultados.
6. **Fase 6 — Validação & Exportação (`Gold`):** checagens automáticas e geração de `data/curated/top100_by_season.parquet` e `.csv`.
7. **Fase 7 — Serviço `api` (FastAPI):** construir endpoints de consulta, filtros, histórico de jogador e simulador de pesos lendo `data/curated/` em modo `:ro` + testes com `TestClient`.
8. **Fase 8 — Serviço `dashboard` (Streamlit + Plotly):** construir interface consumindo exclusivamente a API (`http://api:8000`) e validar o stack completo subindo via `docker compose up`.

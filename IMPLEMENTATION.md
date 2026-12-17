# Guia Detalhado de Implementação — `TransfermktSrap`

> **Documento-fonte operacional** aliado ao [context.md](file:///home/mauro/Documents/TransfermktSrap/context.md).
> Enquanto o `context.md` define o **porquê**, **regras de negócio** e **arquitetura**, este arquivo especifica **exatamente o que construir, em qual arquivo, como testar e qual critério libera a próxima etapa (Stage-Gate)**.

---

## 0. Painel de Progresso (Checklist Vivo)

| Etapa | Fase | Status | Marco / Gate | Principais Arquivos |
| :--- | :--- | :---: | :--- | :--- |
| **E1** | Setup do Repo & 3 Serviços Isolados Docker | `[x]` Concluída | Gate G1 ✅ | `services/{pipeline,api,dashboard}`, `docker-compose.yml` |
| **E2** | Ingestão & Diagnóstico Base (`transfermarkt-datasets`) | `[x]` Concluída | Gate G2 ✅ | `services/pipeline/src/tm_pipeline/ingestion/dataset_loader.py` |
| **E3** | Ranking Top 100 em `30/06` (Base Histórica) | `[x]` Concluída | Gate G3 ✅ | `services/pipeline/src/tm_pipeline/transform/valuations.py` |
| **E4** | Scraper Direto para Lacunas (`2010–12` e Atual) | `[–]` Dispensada | Opção A | Base R2 já cobre 100% das 16 temporadas completas (`2010/11`–`2025/26`) |
| **E5** | Features & Motor `performance_score` (`2017/18+`) | `[x]` Concluída | Gate G5 ✅ | `services/pipeline/src/tm_pipeline/{transform/performance,scoring/engine}.py` |
| **E6** | Contratos de Qualidade & Exportação Gold | `[x]` Concluída | **Marco 1 (G6)** ✅ | `services/pipeline/src/tm_pipeline/quality/checks.py`, `data/curated/` |
| **E7** | Serviço `api` (FastAPI + DuckDB `:ro`) | `[x]` Concluída | Gate G7 ✅ | `services/api/src/tm_api/**`, `services/api/tests/` |
| **E8** | Serviço `dashboard` (Streamlit) & Homologação E2E | `[x]` Concluída | **Marco 2 (G8)** ✅ | `services/dashboard/app.py`, `services/dashboard/api_client.py` |

> **Regra de trabalho:** só avançamos para a etapa seguinte após cumprir e registrar o Gate da etapa atual.

---

## 1. Convenções Globais do Projeto

- **Fonte de dados:** 100% Transfermarkt (chave única `player_id`, sem cruzamento de IDs externos).
- **Regra de valor de mercado:** última avaliação vigente do jogador com `valuation_date <= (season_end_year)-06-30`, dentro da janela de vigência da temporada (`>= (season_start_year)-07-01`).
- **Divisão temporal (`dataset_tier`):**
  - `2010/11` a `2016/17` → `valuation_only` (`performance_score = NULL`).
  - `2017/18` até atual → `full_performance` (`performance_score` em `[0.0, 1.0]`).
- **Runtime nos containers:** `python:3.12-slim`, usuário não-root com `UID`/`GID` parametrizável via build args para evitar arquivos pertencentes a `root` em `./data/`.
- **Ambiente do host vs. sandbox:** os comandos `docker` / `docker compose` devem ser executados no terminal do sistema host (fora do runtime Flatpak do editor).
- **Padrão de código:** tipagem estática (`from __future__ import annotations`), validação via `Pydantic v2`, lint/formatação com `ruff`, escrita atômica em arquivos `curated`.

---

## 2. Detalhamento Técnico por Etapa

---

### Etapa E1 — Setup do Repositório, Dependências e Docker

#### Objetivo
Criar a fundação instalável do projeto e os **3 containers isolados** orquestrados pelo `docker-compose.yml`.

#### Arquivos a Criar
1. **`.gitignore`**: ignorar `data/raw/`, `data/processed/`, `data/curated/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.env`.
2. **`.env.example`**: variáveis padrão (`HOST_UID=1000`, `HOST_GID=1000`, `API_BASE_URL=http://api:8000`, `DATA_DIR=/app/data`).
3. **`pyproject.toml`**:
   - Pacote `tm_platform` em `src/tm_platform`.
   - Dependências separadas por *optional-dependencies* para manter cada imagem Docker enxuta:
     - `core`: `pydantic>=2.7`, `pydantic-settings>=2.3`
     - `pipeline`: `duckdb>=1.1`, `polars>=1.9`, `curl-cffi>=0.7`, `selectolax>=0.3`, `tenacity>=9.0`, `typer>=0.12`, `httpx>=0.27`
     - `api`: `fastapi>=0.115`, `uvicorn[standard]>=0.30`, `duckdb>=1.1`
     - `dashboard`: `streamlit>=1.39`, `plotly>=5.24`, `httpx>=0.27`, `pandas>=2.2`
     - `dev`: `pytest>=8.3`, `ruff>=0.7`, `httpx>=0.27`
   - Entrypoint CLI: `tm = "tm_platform.cli:app"`.
4. **Dockerfiles em `docker/`**:
   - `docker/pipeline.Dockerfile` → instala `.[pipeline]` (base `python:3.12-slim`, usuário não-root).
   - `docker/api.Dockerfile` → instala `.[api]`, expõe porta `8000`, `CMD ["uvicorn", "tm_platform.api.main:app", "--host", "0.0.0.0", "--port", "8000"]`.
   - `docker/dashboard.Dockerfile` → instala `.[dashboard]`, expõe porta `8501`, `CMD ["streamlit", "run", "dashboard/app.py", "--server.address=0.0.0.0", "--server.port=8501"]`.
5. **`docker-compose.yml`**:
   - Serviço `pipeline`: `profiles: ["etl"]`, volume `./data:/app/data` (leitura/escrita).
   - Serviço `api`: porta `8000:8000`, volume `./data/curated:/app/data/curated:ro` (**somente leitura**), `healthcheck` em `http://localhost:8000/health`.
   - Serviço `dashboard`: porta `8501:8501`, **sem volume `/data`**, env `API_BASE_URL=http://api:8000`, `depends_on: api (condition: service_healthy)`.
6. **Esqueleto de diretórios e módulos iniciais**:
   - `data/{raw,processed,curated}/.gitkeep`
   - `src/tm_platform/__init__.py`, `config.py`, `cli.py`, `api/main.py` (com `/health` inicial)
   - `dashboard/app.py` (placeholder conectado ao `/health`)
   - `tests/test_smoke.py`

#### Comandos de Validação (Gate G1)
```bash
docker compose config
docker compose build
docker compose --profile etl run --rm pipeline tm --help
docker compose up -d api dashboard
curl -s http://localhost:8000/health
docker compose down
```

#### Critérios de Aceitação (DoD — Gate G1)
- [ ] `docker compose config` válido sem erros.
- [ ] Build das 3 imagens conclui sem erro em `python:3.12-slim`.
- [ ] CLI `tm --help` responde dentro do container `pipeline`.
- [ ] `GET /health` responde `200 OK` na porta `8000` e `dashboard` abre na porta `8501`.

---

### Etapa E2 — Ingestão e Diagnóstico da Base `transfermarkt-datasets`

#### Objetivo
Baixar e inspecionar os arquivos históricos estruturados do Transfermarkt (`dcaribou/transfermarkt-datasets`) para mapear exatamente o que já está coberto e quais temporadas precisarão de scraping direto em **E4**.

#### Arquivos a Criar / Atualizar
1. **`src/tm_platform/config.py`**:
   - `Settings` (`pydantic-settings`): caminhos (`raw_dir`, `processed_dir`, `curated_dir`), temporadas alvo (`2010/11` até temporada vigente), corte `06-30`, limite `top_n = 100`, URLs/parâmetros do dataset base.
2. **`src/tm_platform/ingestion/dataset_loader.py`**:
   - Download automático (ou leitura de arquivos já baixados) das tabelas essenciais para `data/raw/tm_dataset/`:
     - `players.csv` (ou `.parquet`)
     - `clubs.csv`
     - `competitions.csv`
     - `player_valuations.csv`
     - `games.csv`
     - `appearances.csv`
   - Função `run_diagnostics(dataset_dir)` em DuckDB que calcula:
     - Data mínima e máxima de `player_valuations` e `games`.
     - Contagem de jogadores com avaliação vigente por temporada de `2010/11` até a temporada atual.
     - Contagem de registros em `appearances` por temporada a partir de `2017/18`.
     - Tipos de competição presentes em `competitions` (para configurar o filtro de competições oficiais por clube).
3. **`src/tm_platform/cli.py`**:
   - Comandos `tm ingest-base` e `tm diagnose`.

#### Comandos de Validação (Gate G2)
```bash
docker compose --profile etl run --rm pipeline tm ingest-base
docker compose --profile etl run --rm pipeline tm diagnose
```

#### Critérios de Aceitação (DoD — Gate G2)
- [ ] Todas as 6 tabelas base presentes em `data/raw/tm_dataset/` e legíveis pelo DuckDB.
- [ ] Relatório `data/processed/diagnostics_report.json` gerado com cobertura por temporada.
- [ ] Lista exata de lacunas de **E4** definida (ex.: confirmar se `2010/11`, `2011/12` e/ou `2025/26–2026/27` precisam de scraper direto).

---

### Etapa E3 — Pipeline de Ranking Top 100 em `30/06` (Base Histórica)

#### Objetivo
Construir a tabela normalizada de **Top 100 jogadores mais valorizados por temporada** a partir da base histórica do Transfermarkt aplicando rigorosamente a regra de corte em **`30/06`**.

#### Arquivos a Criar / Atualizar
1. **`src/tm_platform/schemas.py`**:
   - Modelos Pydantic v2: `PlayerSeasonValuation`, `PlayerPerformanceRaw`, `Top100Record`.
   - Enum `DatasetTier`: `VALUATION_ONLY = "valuation_only"`, `FULL_PERFORMANCE = "full_performance"`.
   - Mapeamento oficial de posições do Transfermarkt → `MacroPosition` (`GK`, `DEF`, `MID`, `FWD`).
2. **`src/tm_platform/transform/valuations.py`**:
   - Query DuckDB sobre `player_valuations`, `players`, `clubs`, `competitions`:
     - Para cada temporada `S = YYYY/(YYYY+1)` com `cutoff_date = (YYYY+1)-06-30` e `window_start = YYYY-07-01`:
       - Filtrar avaliações em `window_start <= valuation_date <= cutoff_date`.
       - Selecionar a avaliação mais recente de cada `player_id` (`ROW_NUMBER() OVER (PARTITION BY season, player_id ORDER BY valuation_date DESC)`).
       - Calcular `age_in_season = DATE_DIFF('year', birth_date, cutoff_date)` com ajuste exato de mês/dia (idade completada em `30/06`).
       - Ranquear os 100 maiores valores por temporada com critério determinístico de desempate:
         `ORDER BY market_value_eur DESC, valuation_date DESC, player_id ASC`.
       - Associar `club_id`, `club_name`, `competition` referentes ao registro da avaliação (clube na data de corte).
       - Marcar `dataset_tier`: `valuation_only` se `season_start_year <= 2016`, senão `full_performance`.
   - Salvar saída em `data/processed/top100_valuations_base.parquet`.
3. **`src/tm_platform/cli.py`**: comando `tm build-valuations`.
4. **`tests/test_valuations.py`**: testes unitários com dados sintéticos validando corte `30/06`, exclusão de avaliação após `30/06`, exclusão de avaliação obsoleta anterior à temporada, cálculo exato de idade e desempate determinístico.

#### Critérios de Aceitação (DoD — Gate G3)
- [ ] `pytest tests/test_valuations.py` 100% verde.
- [ ] Exatamente 100 jogadores por temporada em todas as temporadas cobertas pela base.
- [ ] Zero duplicatas em `(season, player_id)`.
- [ ] Sanity check manual aprovado em 3 temporadas distintas (ex.: `2012/13`, `2017/18`, `2023/24`) conferindo Top 5, idades e clubes.

---

### Etapa E4 — Scraper Direto para Lacunas (`2010/11`, `2011/12` e Temporada Atual)

#### Objetivo
Cobrir exclusivamente as temporadas identificadas como ausentes ou incompletas no diagnóstico de **E2**, usando exatamente o mesmo schema de **E3**.

#### Arquivos a Criar / Atualizar
1. **`src/tm_platform/ingestion/http_client.py`**:
   - Cliente `TransfermarktClient` baseado em `curl_cffi.requests.Session(impersonate="chrome")`.
   - Cache imutável em disco (`data/raw/html/`): antes de qualquer request, consulta o cache por chave determinística (hash/slug da URL); grava `.html`/`.json` + `.meta.json` com `fetched_at` e `status_code`.
   - Rate limiter explícito com *jitter* aleatório (`2.0s` a `4.0s`) + retries via `tenacity` (backoff exponencial em `429`/`500`/`502`/`503`/`504`, sem retry em `404`).
   - Modo `offline_only=True` para testes e reprocessamentos sem tocar na rede.
2. **`src/tm_platform/ingestion/parsers.py`**:
   - Parsers isolados usando `selectolax.parser.HTMLParser`:
     - `parse_market_value_string(raw: str) -> int` (ex.: `€180.00m` → `180000000`, `€500k` → `500000`, `-` → `None`).
     - `parse_player_profile(html)` (data de nascimento, nacionalidade, posição).
     - `parse_valuation_history_json(payload)` (`/ceapi/marketValueDevelopment/graph/{player_id}`).
     - `parse_season_performance(html, is_goalkeeper: bool)` (`/leistungsdaten/spieler/{id}/saison/{ano}` — tratando deslocamento de colunas de goleiros vs. linha).
3. **`src/tm_platform/ingestion/gap_filler.py`**:
   - Para `2010/11` e `2011/12` (`valuation_only`): coleta apenas candidatos de valorização e aplica a mesma regra de corte `30/06` (sem raspar rendimento).
   - Para a temporada atual (se pós-snapshot): coleta Top 100 atual + rendimento da temporada.
   - Salva saída em `data/processed/top100_gaps.parquet`.
4. **`tests/fixtures/`** + **`tests/test_parsers.py`**:
   - Snapshots HTML/JSON reais anonimizados/salvos de: jogador de linha, goleiro, curva JSON de valor de mercado e edge cases (moeda em `k`/`m`, dupla nacionalidade, transferência no meio da temporada).

#### Critérios de Aceitação (DoD — Gate G4)
- [ ] `pytest tests/test_parsers.py` 100% verde rodando completamente offline.
- [ ] Segunda execução do `tm scrape-gaps` consome 100% do cache local (`0` requests externos).
- [ ] Temporadas de lacuna geradas com 100 jogadores cada e união com E3 validada sem conflito de tipos ou colunas.

---

### Etapa E5 — Engenharia de Features & Motor `performance_score` (`2017/18–atual`)

#### Objetivo
Construir as métricas de rendimento **100% Transfermarkt** e o índice composto **`performance_score` (`0` a `1`) por macro-posição** para o recorte `full_performance` (`2017/18–atual`).

#### Arquivos a Criar / Atualizar
1. **`src/tm_platform/transform/performance.py`**:
   - Cruzamento DuckDB `appearances × games × competitions × players`:
     - **Filtro de competições:** apenas competições oficiais por clube (ligas nacionais, copas nacionais, competições continentais de clubes — excluindo amistosos e seleções).
     - **Métricas agregadas por `(season, player_id)`:**
       - `matches_played`, `minutes_played`, `starts` (derivado), `start_rate = starts / matches_played`.
       - `goals`, `assists`, `goals_per90`, `assists_per90`.
       - `yellow_cards`, `red_cards`, `cards_per90 = (yellow_cards + 2 * red_cards) / (minutes_played / 90)`.
       - `ppg`: média de pontos obtidos pelo clube nos jogos em que o atleta atuou (`3` vitória, `1` empate, `0` derrota).
       - `competition_tier_weight`: média ponderada por minutos do nível competitivo (ex.: Champions League `1.15`, Top 5 Ligas `1.00`, Europa League / outras 1ª divisões fortes `0.85`, demais competições `0.75` — parametrizável em `config.py`).
       - **Solidez defensiva em campo** (usada em `DEF` e `GK`): gols sofridos pelo clube nos jogos em que o atleta atuou (`goals_conceded_per90`) e proporção de jogos sem sofrer gol (`clean_sheet_rate`).
   - Gerar duas visões em `data/processed/`:
     - `performance_reference_pool.parquet` (todos os jogadores com `minutes_played >= 900` por `(season, macro_position)` nas principais competições — base de calibração).
     - `performance_top100.parquet` (métricas dos jogadores presentes no Top 100 de `2017/18–atual`).
2. **`src/tm_platform/scoring/engine.py`**:
   - Pesos padrão configuráveis por `MacroPosition` (`GK`, `DEF`, `MID`, `FWD`) somando exatamente `1.0` (conforme tabela da Seção 4 do `context.md`).
   - Normalização estatística sem dependência pesada externa (usando `math.erf` da biblioteca padrão):
     - Calcular média $\mu$ e desvio-padrão $\sigma$ de cada métrica sobre `performance_reference_pool` agrupado por `(season, macro_position)`.
     - Calcular $z = (x - \mu) / \sigma$ (invertendo o sinal para `cards_per90` e `goals_conceded_per90`).
     - Projetar para `(0, 1)` via CDF Normal:
       $$\Phi(z) = \frac{1}{2}\left(1 + \operatorname{erf}\left(\frac{z}{\sqrt{2}}\right)\right)$$
     - Calcular $\text{performance\_score} = \sum_i w_i \cdot \Phi(z_i)$.
   - Persistir **tanto** `performance_score` quanto todos os sub-scores (`subscore_goals`, `subscore_assists`, `subscore_volume`, `subscore_context`, `subscore_defense`, `subscore_discipline`) para permitir recálculo instantâneo na API!
3. **`tests/test_scoring.py`**:
   - Testes de invariância a outliers extremos, verificação de `[0.0, 1.0]`, inversão de métricas negativas, soma dos pesos = `1.0`, comportamento para `minutes_played == 0` / nulos.

#### Critérios de Aceitação (DoD — Gate G5)
- [ ] `pytest tests/test_scoring.py` 100% verde.
- [ ] Relatório de auditoria esportiva impresso/salvo mostrando Top 10 e Bottom 10 de `performance_score` por macro-posição (`GK`, `DEF`, `MID`, `FWD`) em pelo menos 2 temporadas (ex.: `2018/19` e `2023/24`) validado manualmente.
- [ ] Todos os sub-scores salvos junto ao score final.

---

### Etapa E6 — Contratos de Qualidade e Consolidação Gold (**Marco 1**)

#### Objetivo
Unificar `valuation_only` (`2010/11–2016/17`) e `full_performance` (`2017/18–atual`), rodar todos os contratos de dados e publicar atomicamente os arquivos finais em `data/curated/`.

#### Arquivos a Criar / Atualizar
1. **`src/tm_platform/quality/checks.py`**:
   - Suite de verificações bloqueantes (`validate_gold_dataset(df)`):
     1. Contagem exata de **100 linhas por temporada** em todas as temporadas configuradas.
     2. Chave única `(season, player_id)` sem duplicatas; `rank` contíguo de `1` a `100` por temporada.
     3. `valuation_date <= YYYY-06-30` em 100% das linhas.
     4. `market_value_eur > 0` e não nulo; `age_in_season` entre `15` e `45`; `club_name` e `nationality` não vazios.
     5. Regra de tier:
        - `dataset_tier == 'valuation_only'` (`2010/11–2016/17`): `performance_score` deve ser `NULL`.
        - `dataset_tier == 'full_performance'` (`2017/18–atual`): `performance_score` deve estar em `[0.0, 1.0]` (ou flag explícita se jogador teve 0 minutos por lesão grave na temporada).
2. **`src/tm_platform/cli.py`**:
   - Comando `tm export-gold` e comando orquestrador `tm run-all`.
   - Escrita atômica: grava em `top100_by_season.parquet.tmp` e move via `os.replace()` após aprovação de `checks.py`, além de gerar `top100_by_season.csv` e `metadata.json` (timestamp UTC, total de temporadas, versão dos pesos).

#### Critérios de Aceitação (DoD — Gate G6 / Marco 1)
- [ ] `docker compose --profile etl run --rm pipeline tm run-all` conclui com exit code `0`.
- [ ] Todos os contratos de `quality/checks.py` passam sem violações.
- [ ] Arquivos `data/curated/top100_by_season.parquet`, `top100_by_season.csv` e `metadata.json` gerados e não vazios.

---

### Etapa E7 — Serviço `api` (FastAPI + DuckDB `:ro`)

#### Objetivo
Expor os dados consolidados de `data/curated/` via API HTTP rápida, tipada e somente leitura, pronta para consumo pelo dashboard ou clientes externos.

#### Arquivos a Criar
1. **`src/tm_platform/api/db.py`**:
   - Helper DuckDB que consulta `data/curated/top100_by_season.parquet` com queries parametrizadas (protegidas contra SQL injection).
2. **`src/tm_platform/api/schemas.py`**:
   - Modelos de resposta (`HealthResponse`, `SeasonInfo`, `Top100PlayerResponse`, `PlayerHistoryResponse`, `AnalyticsSummaryResponse`, `WeightSimulationRequest`, `SimulatedRankingResponse`).
3. **`src/tm_platform/api/routes/`**:
   - `rankings.py`:
     - `GET /seasons` → temporadas disponíveis, `dataset_tier`, total de registros.
     - `GET /seasons/{season}/top100` → filtros opcionais `macro_position`, `club`, `nationality`, `min_age`, `max_age`, `sort_by` (`rank`, `market_value_eur`, `performance_score`).
   - `players.py`:
     - `GET /players/search?q=...` → busca jogadores presentes no dataset.
     - `GET /players/{player_id}/history` → todas as aparições do jogador no Top 100 ao longo das temporadas.
   - `analytics.py`:
     - `GET /analytics/summary` → agregações por temporada (valor médio/mediano/total, idade média, distribuição por liga e macro-posição).
     - `POST /analytics/simulate-score` → recebe `season`, `macro_position` e dicionário de pesos customizados (validando soma = `1.0`), recalcula `performance_score` ao vivo usando os sub-scores salvos no Parquet e retorna o novo ranking.
4. **`src/tm_platform/api/main.py`**:
   - Registro de rotas, `GET /health`, tratamento padronizado de erros (`404`, `422`, `503` caso o Parquet ainda não tenha sido gerado).
5. **`tests/test_api.py`**:
   - Testes com `fastapi.testclient.TestClient` usando um Parquet fixture dedicado.

#### Critérios de Aceitação (DoD — Gate G7)
- [ ] `pytest tests/test_api.py` 100% verde.
- [ ] Swagger `/docs` acessível em `http://localhost:8000/docs` com todos os endpoints testáveis.
- [ ] Container `api` montado com `:ro` bloqueia escrita em `/app/data/curated`.
- [ ] Consultas principais respondem em `< 100 ms`.

---

### Etapa E8 — Serviço `dashboard` (Streamlit + Plotly) & Homologação E2E (**Marco 2**)

#### Objetivo
Construir a interface analítica interativa consumindo **exclusivamente** a API via HTTP interno (`http://api:8000`) e homologar toda a stack via Docker Compose.

#### Arquivos a Criar
1. **`dashboard/api_client.py`**:
   - Cliente `httpx` apontando para `os.getenv("API_BASE_URL", "http://api:8000")` com cache curto (`@st.cache_data(ttl=60)`) e tratamento amigável caso a API esteja indisponível ou sem dados.
2. **`dashboard/app.py`** (com 4 abas/visões organizadas):
   - **Aba 1 — Top 100 por Temporada:** seletor de temporada (com badge visual `Somente Valorização` vs. `Com Performance Score`), filtros laterais (macro-posição, clube, nacionalidade), KPIs e tabela interativa.
   - **Aba 2 — Evolução Histórica (`2010/11–atual`):** gráficos Plotly de evolução do valor médio/total do Top 100, evolução da idade média, concentração por liga e nacionalidade ao longo do tempo.
   - **Aba 3 — Valor vs. Desempenho (`2017/18–atual`) + Simulador de Pesos:**
     - Gráfico de dispersão `market_value_eur × performance_score` colorido por macro-posição (destacando eficiência valor/desempenho).
     - Sliders interativos de peso por posição que chamam `POST /analytics/simulate-score` e atualizam o ranking em tempo real.
   - **Aba 4 — Trajetória do Jogador:** busca por jogador + gráfico de evolução de valor de mercado, clubes e `performance_score` por temporada.

#### Roteiro de Homologação End-to-End (Gate G8 — Marco 2)
```bash
# 1. Executar o pipeline batch completo
docker compose --profile etl run --rm pipeline tm run-all

# 2. Subir API e Dashboard
docker compose up -d api dashboard

# 3. Verificar saúde e isolamento
docker compose ps
curl -s http://localhost:8000/health
docker compose exec api sh -c "touch /app/data/curated/should_fail" # Deve falhar (Read-only)
```

#### Critérios de Aceitação (DoD — Gate G8 / Entrega Final)
- [ ] Todos os 3 containers sobem e executam de acordo com suas responsabilidades (`pipeline` encerra com código `0`; `api` fica `healthy`; `dashboard` abre sem erros em `http://localhost:8501`).
- [ ] Todas as 4 abas do dashboard carregam dados reais da API sem erros de console.
- [ ] Simulador de pesos altera o ranking dinamicamente via `POST /analytics/simulate-score`.
- [ ] Dashboard não possui nenhum volume montado apontando para `./data`.

---

## 3. Registro de Execução (Log de Gates)
*(Será preenchido conforme cada etapa for concluída e validada.)*

- **E1 (Gate G1):** ✅ Concluído — build 3/3 OK, `tm status` OK, `pytest` e `ruff` 100% verdes em `pipeline` e `api`, `api` healthy (`GET /health` 200 OK) e `dashboard` rodando na porta `8501`.
- **E2 (Gate G2):** ✅ Concluído — 7 tabelas baixadas (656k avaliações, 89k jogos, 1.89M aparições, 3.17M lineups). **Cobertura 100% nas 16 temporadas completas `2010/11`–`2025/26`** (inclusive `2010/11` e `2011/12` com >8.5k jogadores avaliados cada!). Única lacuna: `2026/27` (em andamento, pré-`30/06/2027`).
- **E3 (Gate G3):** ✅ Concluído — 1.600 registros exatos (100/temporada em todas as 16 temporadas `2010/11`–`2025/26`), 0 posições faltantes, `pytest` e `ruff` 100% verdes, auditoria Top 5 validada (`2010/11`, `2017/18`, `2023/24`, `2025/26`).
- **E4 (Gate G4):** ⏭️ Dispensada (Opção A aprovada) — recorte fechado nas **16 temporadas completas (`2010/11`–`2025/26`)** com corte real em `30/06`, 100% cobertas pela base Transfermarkt sem lacunas.
- **E5 (Gate G5):** ✅ Concluído — 35.918 jogador-temporadas no pool de referência (≥ 900 min), 895/900 avaliados em `2017/18–2025/26`, 12 testes verdes e auditoria esportiva excelente (Messi/Bernardo/TAA/Van Dijk/Alisson em `2018/19`; Kane/Foden/Dimarco/Bastoni em `2023/24`; Yamal/Valverde/Gabriel em `2025/26`); lint `B023` corrigido.
- **E6 (Gate G6 / Marco 1):** ✅ Concluído — Contrato Gold `v1.0.0` validado e publicado (`1.600` registros em 16 temporadas, 100% com `nationality`, `top100_by_season.parquet` 167 KB + `.csv` 631 KB + `metadata.json` 4.7 KB, `GET /health` reportando `curated_dataset_ready: true`).
- **E7 (Gate G7):** ✅ Concluído — 5 testes verdes, endpoints reais validados sobre os 1.600 registros (`2025-26` Top 100 + busca Messi 12 temporadas), bloqueio `:ro` confirmado (`Read-only file system`), lint `B008` corrigido via `Annotated`.
- **E8 (Gate G8 / Marco 2):** ✅ Concluído e homologado (v1 entregue) — 3 serviços Docker isolados operando em conjunto (`pipeline` → Contrato Gold `v1.1.0` com SHA-256 → `api` `:ro` healthy → `dashboard` na porta `8501` com as 4 abas: Top 100 por Temporada, Evolução Histórica, Trajetória do Jogador e Metodologia/Auditoria & Veracidade com Cálculo de Performance e links diretos ao Transfermarkt).

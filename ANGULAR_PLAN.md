# Plano do Frontend em Angular (v2) — `TransfermktSrap`

> **Documento de planejamento da v2**, alinhado ao [context.md](file:///home/mauro/Documents/TransfermktSrap/context.md) e ao [IMPLEMENTATION.md](file:///home/mauro/Documents/TransfermktSrap/IMPLEMENTATION.md).
> O objetivo é criar um **serviço frontend isolado em Angular (`services/web/`)** consumindo **exatamente a mesma API FastAPI (`services/api/`)** já homologada na v1, sem alterar o contrato de dados Gold nem o pipeline ETL.

---

## 1. Visão Arquitetural & Rede no Docker

Diferente do Streamlit (que roda Python no servidor), o **Angular executa no navegador do usuário**. Para evitar problemas de CORS e não fixar `localhost:8000` no código compilado, o container `web` usa um **build multi-stage (`Node 24 → Nginx Alpine`)** onde o próprio Nginx:
1. Serve o bundle estático do Angular com fallback SPA (`try_files $uri /index.html`);
2. Faz **proxy reverso** de `/api/*` para `http://api:8000/*` pela rede interna do Docker Compose.

```mermaid
flowchart LR
    Browser["Navegador (http://localhost:4200)"]
    Nginx["services/web (Nginx Alpine :80 -> :4200)"]
    API["services/api (FastAPI + DuckDB :8000)"]
    Gold["/data/curated (:ro) — Parquet + metadata.json"]

    Browser -->|"GET /top100, /evolucao, /jogadores/28003, /auditoria"| Nginx
    Browser -->|"GET /api/seasons, /api/analytics/audit..."| Nginx
    Nginx -->|"proxy_pass http://api:8000/"| API
    API -->|"Leitura DuckDB (:ro)"| Gold
```

### Benefícios imediatos dessa arquitetura
- **Zero CORS em produção** (frontend e `/api` ficam sob a mesma origem).
- **Zero alteração** necessária em `services/pipeline/` ou `services/api/`.
- **URLs compartilháveis para a pesquisa** (ex.: `/top100/2025-26?pos=FWD`, `/jogadores/28003`, `/auditoria`).
- **Isolamento total:** `services/web/` não monta `./data` e não compartilha código Python com os demais serviços.

---

## 2. Stack Técnica Angular (v2)

| Camada | Escolha Recomendada | Justificativa |
| :--- | :--- | :--- |
| **Framework** | **Angular 20+ (Standalone + Signals + `@if`/`@for`)** | Arquitetura moderna sem `NgModules`, estado reativo limpo com `signal`/`computed`, rotas *lazy-loaded* e `strict: true`. |
| **Runtime Docker** | **Multi-stage: `node:24-alpine` (build) → `nginx:1.27-alpine` (serve)** | Imagem final levíssima (~40–50 MB), rápida de subir e pronta para deploy. |
| **Estilização** | **Tailwind CSS** *(ou Angular Material — confirmar)* | Permite visual editorial/acadêmico limpo, responsivo e leve para tabelas densas e prints de pesquisa. |
| **Gráficos** | **Apache ECharts (`echarts`)** | Excelente performance em SPAs Angular, tooltips ricos, suporte nativo a eixo categórico com `markLine` vertical em `"2017/18"` e gráficos de eixo duplo. |
| **Fórmulas Matemáticas** | **KaTeX (`katex`)** | Renderização tipográfica rápida de $\Phi(z)$ e Empirical Bayes na aba de Metodologia & Auditoria. |
| **HTTP & Tipagem** | **`HttpClient` (`provideHttpClient()`) + Interfaces TS** | Contratos TypeScript espelhando 1-para-1 `services/api/src/tm_api/schemas.py`. |
| **Qualidade** | **Testes unitários (`ng test` headless) + `ESLint` + `ng build`** | Validação automatizada executável dentro do próprio container de build/dev. |

---

## 3. Estrutura de Diretórios (`services/web/`)

```text
services/web/
├── Dockerfile                    # Multi-stage: Node 24 build -> Nginx Alpine
├── nginx.conf                    # Fallback SPA + proxy /api/ -> http://api:8000/
├── .dockerignore
├── package.json
├── angular.json
├── tsconfig.json                 # strict: true
└── src/
    ├── index.html
    ├── main.ts
    ├── styles.css                # Tailwind + KaTeX CSS + design tokens
    └── app/
        ├── app.config.ts         # provideRouter, provideHttpClient, withComponentInputBinding
        ├── app.routes.ts         # Rotas lazy-loaded com títulos de página
        ├── core/
        │   ├── models/           # api.models.ts (Health, Season, Top100Player, PlayerHistory, AuditReport)
        │   ├── services/         # tm-api.service.ts (HttpClient + cache em memória via shareReplay)
        │   └── utils/            # formatters.ts (EUR, datas) + tm-links.ts (Valor TM / Stats TM)
        ├── shared/
        │   ├── layout/           # app-shell (header/nav + status da API + versão do contrato)
        │   └── components/       # kpi-card, position-badge, score-bar, echart-box, katex-block
        └── features/
            ├── top100/           # /top100 e /top100/:seasonSlug
            ├── evolution/        # /evolucao
            ├── player/           # /jogadores e /jogadores/:playerId
            └── audit/            # /auditoria (Metodologia, SHA-256, Contratos, Cálculo de Performance)
```

---

## 4. Mapa de Rotas e Funcionalidades (Paridade + Melhorias sobre v1)

| Rota | Tela | Funcionalidades Principais |
| :--- | :--- | :--- |
| `/top100` e `/top100/:seasonSlug` | **Top 100 por Temporada** | Seletor de temporada (`2010/11–2025/26`), badge `valuation_only` vs `full_performance`, filtros sincronizados na URL (`pos`, `nat`, `club`, `age`, `sort`), 4 KPIs, tabela interativa com barra de progresso em `performance_score`, links diretos `Valor TM` / `Stats TM` e gráfico ECharts Top 15. |
| `/evolucao` | **Evolução Histórica** | Gráfico ECharts de inflação do valor (Top 1, Média, Mediana + linha vertical `2017/18`), evolução da idade média em `30/06`, Top 15 nacionalidades, Top 15 clubes e gráfico donut de distribuição por macro-posição. |
| `/jogadores` e `/jogadores/:playerId` | **Trajetória do Jogador** | Busca com *debounce* (300ms) chamando `/api/players/search`, URL compartilhável por `player_id`, 4 KPIs, gráfico ECharts de eixo duplo (`Valor €M` em barras + `Performance Score` em linha) e tabela histórica com links diretos ao Transfermarkt. |
| `/auditoria` | **Metodologia, Auditoria & Veracidade** | 1) Proveniência + hashes **SHA-256** com botão copiar; 2) Painel dos 6 contratos de qualidade + tabela dos 5 atletas sem minutos (com links TM) + tabela dos 2 overrides de nacionalidade; 3) Equações em **KaTeX** + tabelas de pesos (posição e competição); 4) **📐 Cálculo de Performance** (seletor de temporada/jogador, botões TM, métricas brutas, aviso de *shrinkage* `< 900 min`, decomposição `Peso × Sub-score = Contribuição` + gráfico ECharts). |

---

## 5. Roteiro de Etapas e Stage-Gates (F1 a F6)

| Etapa | Escopo | Critério de Aceitação (Gate) |
| :--- | :--- | :--- |
| **F1** | Setup Angular 19.2 + Tailwind v4 + ECharts + KaTeX + `Dockerfile` multi-stage + `nginx.conf` + remoção do Streamlit + `AppShell` conectado ao `/api/health`. | **Gate FG1 ✅ Concluído:** build multi-stage + proxy `/api/health` + SPA fallback homologados em `http://localhost:4200`. |
| **F2** | Camada `core/` (modelos TS espelhando `tm_api`, `TmApiService` com cache, formatadores e gerador de links TM) + componentes `shared/` + refatoração editorial autoral. | **Gate FG2 ✅ Concluído:** 6 testes Vitest + `tsc --noEmit` + `ng build` verdes no Dockerfile. |
| **F3** | Feature **Top 100 por Temporada** (`/top100/:seasonSlug`) com layout editorial assimétrico, filtros sincronizados na URL, links TM e ECharts Top 15. | **Gate FG3 ✅ Concluído:** tela Top 100, filtros na URL, links `Valor ↗`/`Stats ↗` e ECharts Top 15 aprovados em `http://localhost:4200`. |
| **F4** | Feature **Evolução Histórica** (`/evolucao`) com 5 gráficos ECharts (inflação com linha `2017/18`, idade média, posições, Top 15 nacionalidades e clubes) + quadro anual clicável. | **Gate FG4 ✅ Concluído:** 5 gráficos ECharts e quadro anual validados em `http://localhost:4200/evolucao`. |
| **F5** | Feature **Trajetória do Jogador** (`/jogadores/:playerId`) com busca debounced, atalhos, copiar link do dossiê, gráfico eixo duplo e tabela histórica com links TM. | **Gate FG5 ✅ Concluído:** busca, URL compartilhável, gráfico eixo duplo e links TM validados em `http://localhost:4200/jogadores`. |
| **F6** | Feature **Metodologia, Auditoria & Veracidade** (`/auditoria` + **Cálculo de Performance** + KaTeX + SHA-256 copiável) + Homologação E2E (**Marco 3**). | **Gate FG6 (Marco 3) ✅ Concluído e homologado (v2 entregue):** hashes SHA-256 copiáveis, 6 contratos, equações KaTeX, Cálculo de Performance exato, 7 testes Vitest + `tsc` + `ng build` verdes e stack 3-serviços validada em `http://localhost:4200`. |

---

## 6. Decisões Fechadas (v2)
1. **Convivência com Streamlit:** **Opção C aprovada** — `services/dashboard/` removido; stack mantida enxuta com exatamente 3 serviços (`pipeline`, `api`, `web` em Angular na porta `4200`).
2. **Identidade visual / Tema:** **Claro Editorial/Acadêmico** (alto contraste, ideal para pesquisa e artigos).
3. **Biblioteca de estilização:** **Tailwind CSS v4** via `.postcssrc.json` + **Apache ECharts** + **KaTeX**.

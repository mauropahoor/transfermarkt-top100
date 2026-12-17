# Mercado & Rendimento — Top 100 Jogadores Mais Valorizados (Transfermarkt, 2010/11–2025/26)

Plataforma analítica de pesquisa sobre os **100 jogadores mais valorizados do futebol mundial por temporada** (`2010/11` a `2025/26`, corte anual em **30/06**), construída com **100% de dados oficiais do Transfermarkt** (`transfermarkt-datasets`).

## Recortes do Estudo

- **`2010/11` – `2016/17` (`valuation_only`)**: ranking Top 100, valor de mercado vigente até `30/06`, idade, nacionalidade, clube e liga (`performance_score = null`).
- **`2017/18` – `2025/26` (`full_performance`)**: inclui estatísticas oficiais de clube e **Performance Score (`0` a `1`)** calibrado por macro-posição (`GK`, `DEF`, `MID`, `FWD`) via Z-score, *Empirical Bayes shrinkage* (`< 900 min`) e CDF Normal $\Phi(z)$ sobre o pool de referência de `35.918` jogador-temporadas.

## Arquitetura (3 serviços Docker isolados)

| Serviço | Diretório | Stack | Porta | Papel |
|---|---|---|---|---|
| `pipeline` (`profile: etl`) | `services/pipeline/` | Python 3.12 · DuckDB · Polars · Typer · Pydantic | — | Ingestão, ranking 30/06, motor de score e publicação Gold (`v1.1.0`) em `data/curated/` |
| `api` | `services/api/` | FastAPI · DuckDB (`:ro`) | `8000` | API REST somente-leitura, Swagger `/docs` e trilha de auditoria `/analytics/audit` |
| `web` | `services/web/` | Angular 19.2 · Tailwind CSS v4 · Apache ECharts · KaTeX · Nginx | `4200` | Interface editorial (modo claro/escuro), proxy reverso `/api/*` → `api:8000` |

## Como executar localmente com Docker

```bash
# 1. Configurar UID/GID do host
printf "HOST_UID=%s\nHOST_GID=%s\n" "$(id -u)" "$(id -g)" > .env

# 2. Buildar os 3 serviços
docker compose --profile etl build pipeline api web

# 3. Rodar o pipeline completo (baixa base e gera data/curated/)
docker compose --profile etl run --rm pipeline tm run-all

# 4. Subir API e Frontend Angular
docker compose up -d api web
```

- Frontend Angular: `http://localhost:4200`
- Documentação interativa da API (Swagger): `http://localhost:8000/docs`

## Branches do repositório

- **`main`**: projeto completo (Pipeline ETL + API FastAPI + Frontend Angular + Docker Compose + documentação técnica).
- **`gh-pages-static`**: versão exclusivamente estática do frontend Angular (com snapshot JSON pré-gerado via `scripts/export_static_snapshot.py` e workflow GitHub Actions pronto para publicação gratuita no **GitHub Pages**).

## Documentação interna

- [context.md](context.md) — Especificação conceitual, regras metodológicas e decisões do projeto.
- [IMPLEMENTATION.md](IMPLEMENTATION.md) — Plano de implementação por etapas (`E1`–`E8`) e gates de qualidade.
- [ANGULAR_PLAN.md](ANGULAR_PLAN.md) — Arquitetura e etapas do frontend Angular (`F1`–`F6`).

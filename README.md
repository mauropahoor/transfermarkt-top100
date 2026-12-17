# Mercado & Rendimento — Versão Estática (GitHub Pages)

Esta branch (`gh-pages-static`) contém exclusivamente o **frontend Angular 19.2 em modo estático** (zero backend), preparado para publicação gratuita no **GitHub Pages**.

Os dados são servidos a partir do snapshot JSON pré-gerado em `public/data/` (derivado diretamente do contrato Gold `v1.1.0` com `1.600` registros de `2010/11` a `2025/26`), com filtros, ordenação e busca executados em memória no navegador.

> Para o projeto completo com Pipeline ETL (DuckDB + Polars), API REST FastAPI e Docker Compose, consulte a branch **`main`**.

## Publicação automática no GitHub Pages

O workflow [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) executa automaticamente a cada push nesta branch:

1. `npm test` (Vitest)
2. `npm run typecheck` (`tsc --noEmit`)
3. `npm run build` (`ng build --configuration production --base-href ./`)
4. Deploy automático para o GitHub Pages via `actions/deploy-pages@v4`.

No repositório do GitHub, basta ativar uma única vez:
**Settings → Pages → Build and deployment → Source: `GitHub Actions`**.

## Como testar localmente

```bash
npm install
npm test
npm run typecheck
npm start
```

Ou gerar o bundle estático de produção:

```bash
npm run build
# Saída pronta para qualquer servidor estático em: dist/tm-web/browser/
```

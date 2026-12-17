# Stage 1: Testes, Typecheck e Build de producao Angular (Node 22 LTS)
FROM node:22-alpine AS builder

WORKDIR /app

# Camada de dependencias em cache (rebuild rapido quando apenas src/ mudar)
COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . ./
RUN npm test && npm run typecheck && npm run build

# Stage 2: Servidor estatico + Proxy Reverso Nginx (~45 MB)
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist/tm-web/browser /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]

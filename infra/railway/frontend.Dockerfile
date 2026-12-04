FROM node:24-alpine AS build
ARG VITE_STYLE_V2=0
ARG VITE_ACCOUNT_AUTH=0
ENV VITE_STYLE_V2=$VITE_STYLE_V2
ENV VITE_ACCOUNT_AUTH=$VITE_ACCOUNT_AUTH
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig*.json frontend/vite.config.* ./
COPY frontend/src ./src
RUN npm run build

FROM nginx:1.28-alpine
RUN apk add --no-cache openssl
COPY --from=build /app/dist /usr/share/nginx/html
COPY infra/railway/frontend.conf.template /etc/nginx/railway.conf.template
COPY infra/railway/frontend-start.sh /usr/local/bin/railway-frontend
RUN chmod 755 /usr/local/bin/railway-frontend
ENTRYPOINT ["/usr/local/bin/railway-frontend"]

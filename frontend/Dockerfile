FROM node:24-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build
FROM nginx:1.28-alpine
RUN apk add --no-cache openssl
COPY production /etc/nginx/site
COPY site-entrypoint.sh /usr/local/bin/site-entrypoint.sh
RUN chmod 755 /usr/local/bin/site-entrypoint.sh
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 3000

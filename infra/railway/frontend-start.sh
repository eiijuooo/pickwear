#!/bin/sh
set -eu
umask 077
: "${SITE_PASSWORD:?Railway-only site password required}"
: "${GATEWAY_HOST:=api-gateway.railway.internal}"
: "${GATEWAY_PORT:=8000}"
: "${PORT:=3000}"
case "$GATEWAY_HOST" in *[!a-zA-Z0-9.-]*) exit 1;; esac
case "$GATEWAY_PORT:$PORT" in *[!0-9:]*) exit 1;; esac
test -n "$GATEWAY_PORT" && test -n "$PORT"
# Use the platform resolver, not Docker's hard-coded 127.0.0.11.
RESOLVERS=$(awk '$1=="nameserver" { if ($2 ~ /:/) printf "[%s] ",$2; else printf "%s ",$2 }' /etc/resolv.conf)
test -n "$RESOLVERS"
printf 'viewer:' > /tmp/site.htpasswd
printf '%s\n' "$SITE_PASSWORD" | openssl passwd -6 -stdin >> /tmp/site.htpasswd
chown root:nginx /tmp/site.htpasswd
chmod 640 /tmp/site.htpasswd
unset SITE_PASSWORD
export GATEWAY_HOST GATEWAY_PORT PORT RESOLVERS
envsubst '${GATEWAY_HOST} ${GATEWAY_PORT} ${PORT} ${RESOLVERS}' < /etc/nginx/railway.conf.template > /etc/nginx/conf.d/default.conf
nginx -t
exec nginx -g 'daemon off;'

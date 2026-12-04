#!/bin/sh
set -eu
umask 077
: "${SITE_AUTH_ENABLED:=1}"
case "$SITE_AUTH_ENABLED" in
  1) : "${SITE_PASSWORD:?Railway-only site password required}"
     SITE_AUTH_REALM='"Private demonstration"' ;;
  0) SITE_AUTH_REALM=off ;;
  *) echo 'SITE_AUTH_ENABLED must be 0 or 1' >&2; exit 1 ;;
esac
: "${GATEWAY_HOST:=api-gateway.railway.internal}"
: "${GATEWAY_PORT:=8000}"
: "${PORT:=3000}"
: "${ACCOUNT_PROXY_SECRET:=}"
# Empty preserves the legacy frontend. Membership uses a shared private-hop
# secret (64 lowercase hex), injected only after deployment confirmation.
if [ -n "$ACCOUNT_PROXY_SECRET" ]; then
  test "${#ACCOUNT_PROXY_SECRET}" = 64
  case "$ACCOUNT_PROXY_SECRET" in *[!a-f0-9]*) exit 1;; esac
fi
case "$GATEWAY_HOST" in *[!a-zA-Z0-9.-]*) exit 1;; esac
case "$GATEWAY_PORT:$PORT" in *[!0-9:]*) exit 1;; esac
test -n "$GATEWAY_PORT" && test -n "$PORT"
# Use the platform resolver, not Docker's hard-coded 127.0.0.11.
RESOLVERS=$(awk '$1=="nameserver" { if ($2 ~ /:/) printf "[%s] ",$2; else printf "%s ",$2 }' /etc/resolv.conf)
test -n "$RESOLVERS"
if [ "$SITE_AUTH_ENABLED" = 1 ]; then
  printf 'viewer:' > /tmp/site.htpasswd
  printf '%s\n' "$SITE_PASSWORD" | openssl passwd -6 -stdin >> /tmp/site.htpasswd
  chown root:nginx /tmp/site.htpasswd
  chmod 640 /tmp/site.htpasswd
fi
unset SITE_PASSWORD
export GATEWAY_HOST GATEWAY_PORT PORT RESOLVERS ACCOUNT_PROXY_SECRET SITE_AUTH_REALM
envsubst '${GATEWAY_HOST} ${GATEWAY_PORT} ${PORT} ${RESOLVERS} ${ACCOUNT_PROXY_SECRET} ${SITE_AUTH_REALM}' < /etc/nginx/railway.conf.template > /etc/nginx/conf.d/default.conf
unset ACCOUNT_PROXY_SECRET
nginx -t
exec nginx -g 'daemon off;'

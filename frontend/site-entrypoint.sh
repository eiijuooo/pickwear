#!/bin/sh
set -eu
umask 027
: "${SITE_PASSWORD:?SITE_PASSWORD required}"
hash=$(printf '%s' "$SITE_PASSWORD" | openssl passwd -6 -stdin)
printf 'viewer:%s\n' "$hash" > /tmp/site.htpasswd
unset SITE_PASSWORD hash
chown root:nginx /tmp/site.htpasswd
chmod 640 /tmp/site.htpasswd
if [ "${SITE_TLS:-0}" = 1 ]; then
  test -s /etc/nginx/tls/fullchain.pem
  test -s /etc/nginx/tls/privkey.pem
  cp /etc/nginx/site/https.conf /tmp/site-server.conf
elif [ "${SITE_TLS:-0}" = acme ]; then
  cp /etc/nginx/site/acme.conf /tmp/site-server.conf
else
  cp /etc/nginx/site/http.conf /tmp/site-server.conf
fi
exec nginx -c /etc/nginx/site/nginx.conf -g 'daemon off;'

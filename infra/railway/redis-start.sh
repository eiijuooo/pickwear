#!/bin/sh
set -eu
umask 077
: "${REDIS_PASSWORD:?Railway Redis password required}"
# Deployment-generated URL-safe credentials; never interpolate arbitrary config.
case "$REDIS_PASSWORD" in *[!a-zA-Z0-9_-]*) exit 1;; esac
printf 'bind 0.0.0.0\nport 6379\ndir /data\nappendonly yes\nrequirepass %s\n' "$REDIS_PASSWORD" > /tmp/redis.conf
chown redis:redis /tmp/redis.conf
unset REDIS_PASSWORD
exec docker-entrypoint.sh redis-server /tmp/redis.conf

FROM redis:7.4-alpine
COPY infra/railway/redis-start.sh /usr/local/bin/railway-redis
RUN chmod 755 /usr/local/bin/railway-redis
ENTRYPOINT ["/usr/local/bin/railway-redis"]

#!/usr/bin/env bash
# Run only on the approved Ubuntu host, after ACME ingress is reachable.
set -euo pipefail
[[ $EUID = 0 ]] || { echo 'Requires sudo'; exit 2; }
mode=${1:?install|staging|issue|renew-test}
root=$(cd "$(dirname "$0")/.." && pwd)
certbot=/opt/pickwear-certbot/bin/certbot
if [[ "$mode" = install ]]; then
  apt-get update
  apt-get install -y python3-venv openssl
  python3 -m venv /opt/pickwear-certbot
  /opt/pickwear-certbot/bin/pip install 'certbot>=5.4,<6'
  "$certbot" --version
  exit
fi
ip=${2:?Public IPv4 required}
python3 -c 'import ipaddress,sys; a=ipaddress.IPv4Address(sys.argv[1]); assert a.is_global' "$ip"
"$certbot" --version
install -d -m 0755 "$root/acme/.well-known/acme-challenge"
args=(certonly --non-interactive --agree-tos --register-unsafely-without-email
  --required-profile shortlived --webroot --webroot-path "$root/acme" --ip-address "$ip" --cert-name "$ip")
case "$mode" in
  staging)
    "$certbot" "${args[@]}" --staging --config-dir /etc/letsencrypt-staging \
      --work-dir /var/lib/letsencrypt-staging --logs-dir /var/log/letsencrypt-staging
    ;;
  issue)
    # Separate public trust account/lineage from staging. No forced repeat issuance.
    "$certbot" "${args[@]}"
    python3 "$root/tools/deploy_tls.py" --root "$root" --lineage "/etc/letsencrypt/live/$ip" --ip "$ip" --prepare
    install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
    hook=/etc/letsencrypt/renewal-hooks/deploy/pickwear-reload
    printf '#!/usr/bin/env bash\nset -euo pipefail\n' > "$hook"
    printf '[[ "$RENEWED_LINEAGE" = %q ]] || exit 0\n' "/etc/letsencrypt/live/$ip" >> "$hook"
    printf 'exec python3 %q --root %q --lineage "$RENEWED_LINEAGE" --ip %q\n' "$root/tools/deploy_tls.py" "$root" "$ip" >> "$hook"
    chmod 0750 "$hook"
    cat > /etc/systemd/system/pickwear-certbot.service <<EOF
[Unit]
Description=Renew IP certificate and reload verified nginx configuration
[Service]
Type=oneshot
ExecStart=$certbot renew --quiet
EOF
    cat > /etc/systemd/system/pickwear-certbot.timer <<EOF
[Unit]
Description=Check short-lived certificate twice daily
[Timer]
OnCalendar=*-*-* 00,12:00:00
RandomizedDelaySec=3600
Persistent=true
[Install]
WantedBy=timers.target
EOF
    systemctl daemon-reload
    systemctl enable --now pickwear-certbot.timer
    echo 'Set SITE_TLS=1 in server .env, recreate frontend, verify HTTPS, then run renew-test.'
    ;;
  renew-test)
    "$certbot" renew --cert-name "$ip" --dry-run --run-deploy-hooks
    systemctl list-timers pickwear-certbot.timer --no-pager
    ;;
  *) echo 'Unknown mode'; exit 2;;
esac

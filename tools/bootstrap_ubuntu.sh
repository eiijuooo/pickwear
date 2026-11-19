#!/usr/bin/env bash
# Run on the approved NEW server only, not on the current Windows host.
set -euo pipefail
[[ "${1:-}" = --install ]] || { echo 'Usage: sudo bash tools/bootstrap_ubuntu.sh --install'; exit 2; }
[[ $EUID = 0 ]] || { echo 'Run using sudo'; exit 2; }
. /etc/os-release
[[ "$ID" = ubuntu && "$VERSION_ID" = 24.04 && "$(uname -m)" = x86_64 ]] || { echo 'Requires Ubuntu 24.04 x86_64'; exit 2; }
apt-get update
apt-get install -y ca-certificates curl python3-venv openssl rsync
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
cat > /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: amd64
Signed-By: /etc/apt/keyrings/docker.asc
EOF
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker version --format '{{.Server.Version}}'
docker compose version
echo 'Docker installed. Keep SSH key permissions private. Configure cloud firewall before public access.'

#!/usr/bin/env bash
# install.sh - install ObfuscateJS natively on Debian (no Docker) and run it
# as a systemd service that comes back after a reboot.
#
#   sudo bash deploy/install.sh
#
# Uninstall: sudo bash deploy/uninstall.sh
set -euo pipefail
cd "$(dirname "$0")/.."

INSTALL_DIR="/opt/obfuscatejs"
SERVICE="obfuscatejs.service"
NAME="obfuscatejs"

if [[ $EUID -ne 0 ]]; then
    echo "[-] install.sh must be run as root (sudo bash deploy/install.sh)" >&2
    exit 1
fi

PORT=$(grep -E '^[[:space:]]*port[[:space:]]*=' config.ini 2>/dev/null \
       | head -1 | cut -d= -f2 | sed 's/#.*//' | tr -d '[:space:]')
PORT=${PORT:-32552}

if ! command -v python3 >/dev/null 2>&1; then
    echo "[+] installing python3..."
    apt-get update && apt-get install -y --no-install-recommends python3
fi
if ! command -v systemctl >/dev/null 2>&1; then
    echo "[-] systemctl not found - this installer requires systemd" >&2
    exit 1
fi

echo "[+] Installing to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR/data/logs"
cp -r ./*.py ./config.ini ./template.html ./webui ./deadcode "$INSTALL_DIR"/

# Optional HTTPS: set OBFUSCATE_DOMAIN to a domain pointing at this host and
# the installer puts Caddy in front with automatic TLS. Plain HTTP otherwise.
DOMAIN="${OBFUSCATE_DOMAIN:-}"
BIND_HOST="0.0.0.0"
if [[ -n "$DOMAIN" ]]; then
    BIND_HOST="127.0.0.1"
    if ! command -v caddy >/dev/null 2>&1; then
        echo "[+] installing caddy for HTTPS..."
        apt-get update && apt-get install -y --no-install-recommends caddy
    fi
    cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN

reverse_proxy 127.0.0.1:$PORT
EOF
    systemctl enable --now caddy 2>/dev/null || true
    echo "[+] HTTPS enabled for $DOMAIN (Caddy -> 127.0.0.1:$PORT)"
fi

echo "[+] Writing systemd unit /etc/systemd/system/$SERVICE (port $PORT)..."
cat > "/etc/systemd/system/$SERVICE" <<EOF
[Unit]
Description=ObfuscateJS web UI + API
After=network.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
ExecStart=/usr/bin/python3 $INSTALL_DIR/server.py
Restart=always
RestartSec=5
Environment=OBFUSCATE_PORT=$PORT
Environment=OBFUSCATE_HOST=$BIND_HOST
Environment=OBF_LOG_DIR=$INSTALL_DIR/data/logs
Environment=OBF_API_KEY=${OBF_API_KEY:-}
Environment=OBF_RATE_LIMIT=${OBF_RATE_LIMIT:-30}
NoNewPrivileges=true
ProtectSystem=full
ReadWritePaths=$INSTALL_DIR/data
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

echo "[+] Enabling and starting the service..."
systemctl daemon-reload
systemctl enable --now "$SERVICE"
# enable --now does not restart an already-running service, but the code in
# /opt may have changed: make sure the running process is current
systemctl restart "$SERVICE"

echo "[+] Done. ObfuscateJS survives reboots via systemd (Restart=always)."
if [[ -n "$DOMAIN" ]]; then
    echo "    URL:     https://$DOMAIN"
else
    echo "    URL:     http://localhost:$PORT"
fi
echo "    status:  systemctl status $SERVICE"
echo "    logs:    journalctl -u $SERVICE -f   (app log: $INSTALL_DIR/data/logs/app.log)"

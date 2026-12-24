#!/usr/bin/env bash
# install.sh - install ObfuscateJS into /opt and register a systemd service
# so the container comes back after a reboot (docker restart policy +
# systemd enablement). Requires root.
#
#   sudo bash install.sh            # install + build + start
#   sudo bash install.sh --build    # force an image rebuild
#
# Uninstall:
#   sudo systemctl disable --now obfuscatejs
#   sudo rm /etc/systemd/system/obfuscatejs.service
#   sudo rm -rf /opt/obfuscatejs
set -euo pipefail
cd "$(dirname "$0")"

INSTALL_DIR="/opt/obfuscatejs"
SERVICE="obfuscatejs.service"
IMAGE="obfuscatejs:latest"
NAME="obfuscatejs"

if [[ $EUID -ne 0 ]]; then
    echo "[-] install.sh must be run as root (sudo bash install.sh)" >&2
    exit 1
fi
if ! command -v docker >/dev/null 2>&1; then
    echo "[-] docker not found on PATH" >&2
    exit 1
fi
if ! command -v systemctl >/dev/null 2>&1; then
    echo "[-] systemctl not found - this installer requires systemd" >&2
    exit 1
fi

# Port comes from config.ini (default 32552).
PORT=$(grep -E '^[[:space:]]*port[[:space:]]*=' config.ini 2>/dev/null \
       | head -1 | cut -d= -f2 | sed 's/#.*//' | tr -d '[:space:]')
PORT=${PORT:-32552}

echo "[+] Installing to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
cp -r ./*.py ./config.ini ./template.html ./webui ./deadcode "$INSTALL_DIR"/
# start.sh / test.sh travel along for convenience once installed
cp ./start.sh ./test.sh "$INSTALL_DIR"/

if [[ "${1:-}" == "--build" ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "[+] Building image ($IMAGE) from $INSTALL_DIR..."
    docker build -t "$IMAGE" "$INSTALL_DIR"
fi

echo "[+] Writing systemd unit /etc/systemd/system/$SERVICE (port $PORT)..."
cat > "/etc/systemd/system/$SERVICE" <<EOF
[Unit]
Description=ObfuscateJS web UI + API
After=docker.service
Requires=docker.service

[Service]
Restart=always
RestartSec=5
ExecStartPre=-/usr/bin/docker stop $NAME
ExecStartPre=-/usr/bin/docker rm $NAME
ExecStart=/usr/bin/docker run --name $NAME \\
    --restart unless-stopped \\
    -p $PORT:$PORT \\
    -e OBFUSCATE_PORT=$PORT \\
    $IMAGE
ExecStop=/usr/bin/docker stop $NAME

[Install]
WantedBy=multi-user.target
EOF

echo "[+] Enabling and starting the service..."
systemctl daemon-reload
systemctl enable --now "$SERVICE"

echo "[+] Done. ObfuscateJS survives reboots via systemd + docker restart policy."
echo "    URL:     http://localhost:$PORT"
echo "    status:  systemctl status $SERVICE"
echo "    logs:    journalctl -u $SERVICE -f   (or: docker logs -f $NAME)"

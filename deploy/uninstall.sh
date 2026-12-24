#!/usr/bin/env bash
# uninstall.sh - stop and remove the native ObfuscateJS installation.
#
#   sudo bash deploy/uninstall.sh
set -euo pipefail

INSTALL_DIR="/opt/obfuscatejs"
SERVICE="obfuscatejs.service"

if [[ $EUID -ne 0 ]]; then
    echo "[-] uninstall.sh must be run as root" >&2
    exit 1
fi

systemctl disable --now "$SERVICE" 2>/dev/null || true
rm -f "/etc/systemd/system/$SERVICE"
systemctl daemon-reload
rm -rf "$INSTALL_DIR"
echo "[+] ObfuscateJS removed."

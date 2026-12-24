#!/usr/bin/env bash
# start.sh - build (if needed) and start the ObfuscateJS container.
# The port comes from config.ini (default 32552).
#
#   bash start.sh           # start / restart the container
#   bash start.sh --build   # force an image rebuild first
set -euo pipefail
cd "$(dirname "$0")"

IMAGE="obfuscatejs:latest"
NAME="obfuscatejs"

# Read the port from config.ini, falling back to the default.
PORT=$(grep -E '^[[:space:]]*port[[:space:]]*=' config.ini 2>/dev/null \
       | head -1 | cut -d= -f2 | sed 's/#.*//' | tr -d '[:space:]')
PORT=${PORT:-32552}

if [[ "${1:-}" == "--build" ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "[+] Building image ($IMAGE)..."
    docker build -t "$IMAGE" .
fi

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
    echo "[+] Replacing existing container '$NAME'..."
    docker rm -f "$NAME" >/dev/null
fi

echo "[+] Starting '$NAME' on port $PORT..."
docker run -d \
    --name "$NAME" \
    --restart unless-stopped \
    -p "$PORT:$PORT" \
    -e OBFUSCATE_PORT="$PORT" \
    "$IMAGE" >/dev/null

echo "[+] ObfuscateJS is running:  http://localhost:$PORT"
echo "    logs:    docker logs -f $NAME"
echo "    stop:    docker stop $NAME"

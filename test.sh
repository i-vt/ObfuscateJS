#!/usr/bin/env bash
# test.sh - build the test image and run the full pytest suite inside Docker.
#
#   bash test.sh                 # run all tests
#   bash test.sh tests/test_api.py -v   # pass extra pytest args
set -euo pipefail
cd "$(dirname "$0")"

IMAGE="obfuscatejs:test"

echo "[+] Building test image ($IMAGE)..."
docker build --target test -t "$IMAGE" .

echo "[+] Running test suite inside Docker..."
docker run --rm "$IMAGE" "$@"

echo "[+] All tests passed."

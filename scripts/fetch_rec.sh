#!/usr/bin/env bash
# Download last ESP32 mic recording to ./recordings/
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IP="${1:-192.168.0.102}"
OUT_DIR="$ROOT/recordings"
mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$OUT_DIR/rec-$STAMP.wav"
curl -fsSL --connect-timeout 5 "http://${IP}/rec.wav" -o "$OUT"
ln -sfn "rec-$STAMP.wav" "$OUT_DIR/latest.wav"
echo "Saved $OUT"
echo "Play:  afplay \"$OUT\"   # macOS"
ls -la "$OUT"

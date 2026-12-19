#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${POLYGUARD_VENV:-$ROOT_DIR/.venv}"
PYTHON_BIN="$VENV_DIR/bin/python"

if ! command -v python3 >/dev/null 2>&1; then
    echo "python3 is required to start PolyGuard." >&2
    exit 1
fi

if [[ ! -x "$PYTHON_BIN" ]]; then
    python3 -m venv "$VENV_DIR"
fi

if ! "$PYTHON_BIN" -c \
    'import flask, flask_cors, flask_sqlalchemy, google.genai, httpx, openai, pydantic, requests' \
    >/dev/null 2>&1; then
    echo "Installing Python dependencies..."
    "$PYTHON_BIN" -m pip install -r "$ROOT_DIR/back_end/requirements.txt"
fi

LAN_IP=""
LAN_IP="$("$PYTHON_BIN" -c \
    'import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("192.0.2.1", 9)); print(s.getsockname()[0]); s.close()' \
    2>/dev/null)" || LAN_IP=""

cd "$ROOT_DIR/back_end"
"$PYTHON_BIN" app.py &
BACKEND_PID=$!

"$PYTHON_BIN" -m http.server 8000 --bind 0.0.0.0 \
    --directory "$ROOT_DIR/front_end" &
FRONTEND_PID=$!

cleanup() {
    local status=$?
    trap - EXIT INT TERM
    kill "$FRONTEND_PID" "$BACKEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
    exit "$status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "PolyGuard frontend: http://localhost:8000/patient.html"
if [[ -n "${LAN_IP:-}" ]]; then
    echo "LAN frontend: http://$LAN_IP:8000/patient.html"
    echo "LAN API health: http://$LAN_IP:5001/api/health"
else
    echo "LAN URL: replace <LAN-IP> with this computer's local network address."
fi
echo "Press Ctrl+C to stop both services."

wait -n "$BACKEND_PID" "$FRONTEND_PID"

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PID_FILE="wisp.pid"

if [ ! -f "$PID_FILE" ]; then
    echo "WISP is not running (no PID file)."
    exit 0
fi

PID="$(cat "$PID_FILE")"

if ! kill -0 "$PID" 2>/dev/null; then
    echo "WISP is not running (stale PID $PID)."
    rm -f "$PID_FILE"
    exit 0
fi

kill "$PID"

for _ in $(seq 1 10); do
    if ! kill -0 "$PID" 2>/dev/null; then
        break
    fi
    sleep 0.5
done

if kill -0 "$PID" 2>/dev/null; then
    echo "WISP did not exit, sending SIGKILL..."
    kill -9 "$PID" 2>/dev/null || true
fi

rm -f "$PID_FILE"
echo "WISP stopped."

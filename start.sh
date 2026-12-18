#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PID_FILE="wisp.pid"
LOG_FILE="wisp.log"

if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "WISP is already running (PID $(cat "$PID_FILE"))."
    exit 0
fi

nohup "$PYTHON" -u main.py >>"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"

sleep 1
if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "WISP started (PID $(cat "$PID_FILE")). Logs: $LOG_FILE"
else
    echo "WISP failed to start. Last log lines:" >&2
    tail -n 20 "$LOG_FILE" >&2
    rm -f "$PID_FILE"
    exit 1
fi

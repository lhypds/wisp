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

touch "$LOG_FILE"
log_offset=$(wc -c <"$LOG_FILE")
# Start an independent session so closing the launching terminal does not
# terminate the monitor or leave it holding the terminal's standard streams.
"$PYTHON" - "$LOG_FILE" "$@" >"$PID_FILE" <<'PY'
import subprocess
import sys

with open(sys.argv[1], "ab") as log:
    process = subprocess.Popen(
        [sys.executable, "-u", "main.py", *sys.argv[2:]],
        stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
    )
print(process.pid)
PY

sleep 1
if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "WISP started (PID $(cat "$PID_FILE")). Logs: $LOG_FILE"
    tail -c "+$((log_offset + 1))" "$LOG_FILE" | grep -E 'Dashboard at |Phone server at ' || true
else
    echo "WISP failed to start. Last log lines:" >&2
    tail -n 20 "$LOG_FILE" >&2
    rm -f "$PID_FILE"
    exit 1
fi

#!/usr/bin/env bash
# Only manages the service started by this script under the current account.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
mkdir -p .run
PIDFILE=.run/pulse.pid
LOG=.run/pulse.log
alive() {
  [[ -f "$PIDFILE" ]] || return 1
  local pid
  pid=$(cat "$PIDFILE")
  [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]] || return 1
  [[ "$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)" == "$ROOT" ]] || return 1
  tr '\0' ' ' < "/proc/$pid/cmdline" | grep -Fq 'uvicorn backend.app.main:app'
}
start() {
  if alive; then echo "Already running: $(cat "$PIDFILE")"; return; fi
  rm -f "$PIDFILE"
  nohup bash scripts/start.sh >> "$LOG" 2>&1 </dev/null &
  echo $! > "$PIDFILE"
  sleep 2
  if ! alive; then echo "Start failed; see $LOG" >&2; rm -f "$PIDFILE"; return 1; fi
  echo "Started PID $(cat "$PIDFILE"). Check /api/v1/health. Log: $LOG"
}
stop() {
  if alive; then
    kill "$(cat "$PIDFILE")"
    for i in {1..30}; do alive || break; sleep .2; done
    if alive; then echo 'Still stopping; retry status.' >&2; return 1; fi
  fi
  rm -f "$PIDFILE"; echo 'Stopped.'
}
case "${1:-status}" in
 start) start;; stop) stop;; restart) stop; start;; status) if alive; then echo "Running PID $(cat "$PIDFILE")"; else echo 'Not running'; exit 1; fi;; *) echo 'Usage: bash scripts/manage.sh start|stop|restart|status' >&2; exit 2;;
esac

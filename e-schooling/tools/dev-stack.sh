#!/usr/bin/env bash
# Starts the whole stack without Docker.
#
# The original project's Makefile brings SurrealDB up with `docker compose`, but
# Docker Desktop does not work on this machine. SurrealDB is a standalone binary,
# so it runs natively; the rest of the stack (API, worker, frontend) already was.
# docker-compose.yml is left untouched for server deployment.
#
# Usage:  ./e-schooling/tools/dev-stack.sh start | stop | status | logs <service>

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN="$ROOT/.dev-stack"
SURREAL="${SURREAL_BIN:-$HOME/.local/bin/surreal}"

mkdir -p "$RUN"

# The project pins SurrealDB v2 throughout its documentation: Homebrew only
# offers v3, which does not work. That is why the binary lives in ~/.local/bin and
# not in /opt/homebrew.
require_surreal() {
  if [[ ! -x "$SURREAL" ]]; then
    echo "Cannot find SurrealDB at $SURREAL"
    echo "Install it with:"
    echo "  curl -fsSL -o /tmp/s.tgz https://download.surrealdb.com/v2.6.5/surreal-v2.6.5.darwin-universal.tgz"
    echo "  tar -xzf /tmp/s.tgz && mkdir -p ~/.local/bin && mv surreal ~/.local/bin/"
    exit 1
  fi
}

up() { curl -sf -o /dev/null "$1" 2>/dev/null; }

wait_for() {
  local url="$1" name="$2" tries=0
  until up "$url"; do
    tries=$((tries + 1))
    [[ $tries -gt 60 ]] && { echo "  $name did not start; see $RUN/$name.log"; exit 1; }
    sleep 2
  done
  echo "  $name ready"
}

# Each service's port, so the system can be asked who is occupying it instead of
# trusting the PID file.
port_of() {
  case "$1" in
    surrealdb) echo 8000 ;;
    api) echo 5055 ;;
    eschooling) echo 5056 ;;
    frontend) echo 3000 ;;
    plataforma) echo 3001 ;;
    *) echo 0 ;;
  esac
}

# A PID file lies the moment the process dies and the system reuses the number:
# `launch` thought the service was still alive, or `stop` killed an innocent and
# left the port occupied. Then the new process could not listen, died silently,
# and the PREVIOUS version of the code was left running — one of the most
# expensive failures to diagnose, because everything answers, just with the old
# behaviour. So the port is authoritative, not the PID.
launch() {
  local name="$1"; shift
  local port; port="$(port_of "$name")"
  if [[ "$port" != 0 ]] && lsof -ti ":$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "  $name was already running"
    return
  fi
  if [[ "$port" == 0 ]] && [[ -f "$RUN/$name.pid" ]] && kill -0 "$(cat "$RUN/$name.pid")" 2>/dev/null; then
    echo "  $name was already running"
    return
  fi
  ( cd "$ROOT" && nohup "$@" >"$RUN/$name.log" 2>&1 & echo $! >"$RUN/$name.pid" )
}

start() {
  require_surreal
  cd "$ROOT"
  [[ -f .env ]] || { echo "Missing .env (copy .env.example and set OPEN_NOTEBOOK_ENCRYPTION_KEY)"; exit 1; }

  # With no password, the inherited middleware disables authentication entirely
  # and port 5055 is left wide open. It is the kind of failure with no symptom at
  # all: everything works just as well, only for anyone. So it is checked at
  # startup and it does not start without one.
  local password; password="$(grep -E '^OPEN_NOTEBOOK_PASSWORD=' .env | head -1 | cut -d= -f2-)"
  if [[ ${#password} -lt 16 ]]; then
    echo "OPEN_NOTEBOOK_PASSWORD is missing from .env, or too short (min. 16)."
    echo "Without it the inherited API has no authentication. Generate one with:"
    echo "  python3 -c 'import secrets; print(secrets.token_urlsafe(24))'"
    exit 1
  fi

  echo "Starting eSchooling..."
  # The order matters: each layer depends on the one below.
  SURREAL_EXPERIMENTAL_GRAPHQL=true launch surrealdb "$SURREAL" start \
    --log info --user root --pass root --bind 127.0.0.1:8000 \
    "rocksdb:$ROOT/surreal_data/mydatabase.db"
  wait_for http://127.0.0.1:8000/health surrealdb

  # Schema migrations run here, when the API starts.
  launch api uv run --env-file .env run_api.py
  wait_for http://localhost:5055/health api

  # Without the worker, podcasts, embeddings and source processing queue up
  # forever in silence. One task at a time: the local models share the GPU and in
  # parallel they knock each other over.
  launch worker uv run --env-file .env surreal-commands-worker \
    --import-modules commands --max-tasks "${OPEN_NOTEBOOK_WORKER_MAX_TASKS:-1}"
  echo "  worker launched"

  # Our own service: the family panel API and the child's view. It lives apart
  # from the inherited API, see
  # e-schooling/decisions/001-where-the-family-interface-lives.md
  launch eschooling uv run --env-file .env python e-schooling/server/app.py
  wait_for http://127.0.0.1:5056/health eschooling

  launch frontend npm --prefix frontend run dev
  wait_for http://localhost:3000 frontend

  # Our own product. The inherited one (3000) stays as the technical panel.
  launch plataforma npm --prefix plataforma run dev -- --port 3001
  wait_for http://localhost:3001 plataforma

  echo
  echo "  Frontend  http://localhost:3000"
  echo "  API       http://localhost:5055/docs"
  echo "  eSchooling  http://localhost:3001"
}

stop() {
  echo "Stopping eSchooling..."
  for name in plataforma frontend eschooling worker api surrealdb; do
    local pidfile="$RUN/$name.pid"
    if [[ -f "$pidfile" ]]; then
      kill "$(cat "$pidfile")" 2>/dev/null || true
      rm -f "$pidfile"
    fi
    # And whoever is still listening on the port, whoever they are: it is the
    # only thing that guarantees the next start does not inherit the old
    # process.
    local port; port="$(port_of "$name")"
    if [[ "$port" != 0 ]]; then
      local occupants; occupants="$(lsof -ti ":$port" -sTCP:LISTEN 2>/dev/null || true)"
      [[ -n "$occupants" ]] && kill $occupants 2>/dev/null || true
    fi
    echo "  $name stopped"
  done
  pkill -f "next dev" 2>/dev/null || true
  pkill -f "surreal-commands-worker" 2>/dev/null || true
  pkill -f "run_api.py" 2>/dev/null || true
  pkill -f "e-schooling/server/app.py" 2>/dev/null || true
}

# Ollama restarts itself now and then and recomputes its GPU budget from the
# memory free at that instant. If that happens under load it comes back degraded:
# the large model moves to CPU, takes twenty times longer and ends up returning
# 502. It warns about nothing, so it has to be looked at deliberately.
#
# The second trigger, found in phase D: when the language model and the embedding
# model live side by side, the split is recomputed with less room free and the
# large one falls back to CPU. And «ask» uses both in the same request — it
# searches and then drafts — so it triggers this every time. If an answer takes
# minutes instead of seconds, this is the first thing to look at.
gpu() {
  local ps_out split
  ps_out="$(ollama ps 2>/dev/null || true)"
  split="$(echo "$ps_out" | awk '/gpt-oss/ {print $5}')"

  if [[ -z "$split" ]]; then
    echo "  gpt-oss is not loaded; checking by loading it..."
    curl -s http://localhost:11434/api/generate \
      -d '{"model":"gpt-oss:20b","prompt":"ok","stream":false}' >/dev/null 2>&1 || true
    split="$(ollama ps 2>/dev/null | awk '/gpt-oss/ {print $5}')"
  fi

  echo "  gpt-oss:20b split: ${split:-unknown}"
  if [[ "$split" == "100%" ]]; then
    echo "  correct"
    return 0
  fi

  echo "  DEGRADED. Restoring..."
  [[ "$(sysctl -n iogpu.wired_limit_mb 2>/dev/null)" == "0" ]] && {
    echo "  the GPU ceiling is missing; this needs your password:"
    echo "    sudo sysctl iogpu.wired_limit_mb=20480"
    return 1
  }
  ollama stop gpt-oss:20b 2>/dev/null || true
  launchctl kickstart -k "gui/$(id -u)/com.ollama.ollama"
  until curl -sf -o /dev/null http://localhost:11434/api/tags 2>/dev/null; do sleep 2; done
  curl -s http://localhost:11434/api/generate \
    -d '{"model":"gpt-oss:20b","prompt":"ok","stream":false}' >/dev/null 2>&1
  echo "  now: $(ollama ps 2>/dev/null | awk '/gpt-oss/ {print $5}')"
}

status() {
  printf "  %-11s %s\n" surrealdb "$(up http://127.0.0.1:8000/health && echo OK || echo down)"
  printf "  %-11s %s\n" api       "$(up http://localhost:5055/health && echo OK || echo down)"
  printf "  %-11s %s\n" frontend  "$(up http://localhost:3000 && echo OK || echo down)"
  printf "  %-11s %s\n" plataforma "$(up http://localhost:3001 && echo OK || echo down)"
  printf "  %-11s %s\n" eschooling "$(up http://127.0.0.1:5056/health && echo OK || echo down)"
  printf "  %-11s %s\n" worker    "$(pgrep -f surreal-commands-worker >/dev/null && echo OK || echo down)"
  printf "  %-11s %s\n" ollama    "$(up http://localhost:11434/api/tags && echo OK || echo down)"
}

case "${1:-status}" in
  start)  start ;;
  stop)   stop ;;
  restart) stop; sleep 2; start ;;
  status) status ;;
  gpu)    gpu ;;
  logs)   tail -f "$RUN/${2:?name the service: surrealdb, api, worker or frontend}.log" ;;
  *) echo "usage: $0 start|stop|restart|status|gpu|logs <service>"; exit 1 ;;
esac

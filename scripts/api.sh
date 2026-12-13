#!/bin/sh
set -eu

PROJECT_ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
STATE_DIR="$PROJECT_ROOT/.wiseai"
PID_FILE="$STATE_DIR/api.pid"
LOG_FILE="$STATE_DIR/api.log"
LIFECYCLE_LOCK_FILE="$STATE_DIR/lifecycle.lock"

if [ "${1:-}" = "--locked" ]; then
    shift
else
    case "${1:-help}" in
        start|stop|restart)
            if ! command -v flock >/dev/null 2>&1; then
                printf 'flock is required for API lifecycle commands.\n' >&2
                exit 1
            fi
            mkdir -p "$STATE_DIR"
            if flock -n -o -E 75 "$LIFECYCLE_LOCK_FILE" sh "$0" --locked "$@"; then
                exit 0
            else
                lock_status=$?
                if [ "$lock_status" -eq 75 ]; then
                    printf 'Another API lifecycle command is already running.\n' >&2
                fi
                exit "$lock_status"
            fi
            ;;
    esac
fi

read_pid() {
    {
        IFS= read -r pid || return 1
        IFS= read -r process_started || return 1
    } <"$PID_FILE"
    case "$pid" in
        ''|*[!0-9]*)
            printf 'Invalid PID in %s\n' "$PID_FILE" >&2
            return 1
            ;;
    esac
    if [ -z "$process_started" ]; then
        printf 'Missing process start time in %s\n' "$PID_FILE" >&2
        return 1
    fi
}

process_start_time() {
    ps -p "$1" -o lstart= 2>/dev/null | awk '{$1=$1; print}'
}

is_api_process() {
    process_id=$1
    kill -0 "$process_id" 2>/dev/null || return 1
    [ "$(process_start_time "$process_id")" = "$process_started" ] || return 1
    process_command=$(ps -p "$process_id" -o args= 2>/dev/null || true)
    case "$process_command" in
        *'wiseai.api:app'*) return 0 ;;
        *) return 1 ;;
    esac
}

start_api() {
    if [ ! -f "$PROJECT_ROOT/.env" ]; then
        printf 'Missing %s; copy .env.example and add provider keys first.\n' \
            "$PROJECT_ROOT/.env" >&2
        exit 1
    fi
    if ! command -v uv >/dev/null 2>&1; then
        printf 'uv is not installed or is missing from PATH.\n' >&2
        exit 1
    fi
    if ! command -v curl >/dev/null 2>&1; then
        printf 'curl is required to check API readiness.\n' >&2
        exit 1
    fi
    if ! command -v npm >/dev/null 2>&1; then
        printf 'npm is required to build the WiseAI web interface.\n' >&2
        exit 1
    fi

    (cd "$PROJECT_ROOT" && npm run build:web) || exit 1

    mkdir -p "$STATE_DIR"
    if [ -f "$PID_FILE" ]; then
        read_pid || exit 1
        if is_api_process "$pid"; then
            printf 'WiseAI API is already running (pid %s).\n' "$pid"
            exit 0
        fi
        if kill -0 "$pid" 2>/dev/null; then
            current_start=$(process_start_time "$pid")
            if [ "$current_start" = "$process_started" ]; then
                printf 'PID %s is not the WiseAI API; refusing to start or stop it.\n' \
                    "$pid" >&2
                exit 1
            fi
        fi
        rm -f "$PID_FILE"
    fi

    if curl --silent --max-time 1 --output /dev/null \
        http://127.0.0.1:8000/; then
        printf 'Port 8000 already has an HTTP service; stop it before starting WiseAI.\n' \
            >&2
        return 1
    fi

    (
        trap '' HUP
        cd "$PROJECT_ROOT"
        exec uv run --env-file .env uvicorn wiseai.api:app \
            --host 127.0.0.1 --port 8000 --reload
    ) >>"$LOG_FILE" 2>&1 </dev/null &
    pid=$!
    process_started=$(process_start_time "$pid")
    if [ -z "$process_started" ]; then
        printf 'Could not inspect the API process after launch.\n' >&2
        return 1
    fi
    printf '%s\n%s\n' "$pid" "$process_started" >"$PID_FILE"
    attempt=0
    while [ "$attempt" -lt 10 ]; do
        if is_api_process "$pid"; then
            health_response=$(curl -fsS -i --max-time 1 \
                http://127.0.0.1:8000/health 2>/dev/null || true)
            health_body=$(printf '%s\n' "$health_response" | tail -n 1)
            health_request_id=$(printf '%s\n' "$health_response" | \
                awk 'tolower($1) == "x-request-id:" {gsub("\\r", "", $2); print $2}')
            case "$health_request_id" in
                ''|*[!a-f0-9]*) health_request_id= ;;
            esac
            if [ "$health_body" = '{"status":"ok"}' ] &&
                [ -n "$health_request_id" ] &&
                grep -Fq "$health_request_id" "$LOG_FILE"; then
                printf 'WiseAI API started (pid %s): http://127.0.0.1:8000/docs\n' "$pid"
                return 0
            fi
        fi
        sleep 1
        attempt=$((attempt + 1))
    done

    if is_api_process "$pid"; then
        stop_api || return 1
    elif ! kill -0 "$pid" 2>/dev/null ||
        [ "$(process_start_time "$pid")" != "$process_started" ]; then
        rm -f "$PID_FILE"
    fi
    printf 'WiseAI API did not stay running. Recent log output:\n' >&2
    tail -n 20 "$LOG_FILE" >&2 || true
    return 1
}

stop_api() {
    if [ ! -f "$PID_FILE" ]; then
        printf 'No Make-managed WiseAI API is running.\n'
        return 0
    fi
    read_pid || return 1
    if ! kill -0 "$pid" 2>/dev/null ||
        [ "$(process_start_time "$pid")" != "$process_started" ]; then
        rm -f "$PID_FILE"
        printf 'Removed stale API PID file; its process is no longer running.\n'
        return 0
    fi
    if ! is_api_process "$pid"; then
        printf 'PID %s is not the WiseAI API; refusing to stop it.\n' "$pid" >&2
        return 1
    fi

    kill -TERM "$pid"
    attempt=0
    while is_api_process "$pid" && [ "$attempt" -lt 10 ]; do
        sleep 1
        attempt=$((attempt + 1))
    done
    if is_api_process "$pid"; then
        printf 'WiseAI API (pid %s) did not stop within 10 seconds.\n' "$pid" >&2
        return 1
    fi

    rm -f "$PID_FILE"
    printf 'WiseAI API stopped.\n'
}

status_api() {
    if [ ! -f "$PID_FILE" ]; then
        printf 'WiseAI API is not running under Make.\n'
        return 0
    fi
    read_pid || return 1
    if is_api_process "$pid"; then
        printf 'WiseAI API is running (pid %s): http://127.0.0.1:8000/docs\n' "$pid"
        return 0
    fi
    if kill -0 "$pid" 2>/dev/null &&
        [ "$(process_start_time "$pid")" = "$process_started" ]; then
        printf 'PID %s belongs to another process; refusing to inspect it.\n' "$pid" >&2
    else
        printf 'WiseAI API is not running; PID file is stale.\n' >&2
    fi
    return 1
}

show_logs() {
    if [ ! -f "$LOG_FILE" ]; then
        printf 'No API log exists yet. Run make start first.\n'
        return 0
    fi
    tail -n 100 -f "$LOG_FILE"
}

case "${1:-help}" in
    start) start_api ;;
    stop) stop_api ;;
    restart) stop_api && start_api ;;
    status) status_api ;;
    logs|log) show_logs ;;
    *)
        printf 'Usage: make start|stop|restart|status|logs\n' >&2
        exit 2
        ;;
esac

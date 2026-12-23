#!/bin/sh
set -u

DATA_DIR="${DATA_DIR:-/app/data}"
CONFIG_FILE="${DATA_DIR}/config.json"
STATUS_FILE="${DATA_DIR}/tunnel_status.json"
LOG_FILE="/tmp/chisel.log"

mkdir -p "${DATA_DIR}"
touch "${LOG_FILE}"

CURRENT_PID=""
CURRENT_SIG=""
LAST_STATE=""

write_status() {
    state="$1"
    server_url="${2:-}"
    remote_port="${3:-0}"
    local_target="${4:-api:8080}"
    last_error="${5:-}"
    pid_val="${6:-0}"
    ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    tmp_file="${STATUS_FILE}.tmp.$$"

    jq -n \
        --arg state "$state" \
        --arg server_url "$server_url" \
        --argjson remote_port "${remote_port:-0}" \
        --arg local_target "$local_target" \
        --arg last_error "$last_error" \
        --argjson pid "${pid_val:-0}" \
        --arg updated_at "$ts" \
        '{
            state: $state,
            server_url: $server_url,
            remote_port: $remote_port,
            local_target: $local_target,
            last_error: $last_error,
            pid: $pid,
            updated_at: $updated_at
        }' > "${tmp_file}" && mv "${tmp_file}" "${STATUS_FILE}"
}

stop_chisel() {
    if [ -n "${CURRENT_PID}" ] && kill -0 "${CURRENT_PID}" 2>/dev/null; then
        echo "[chisel-sidecar] Deteniendo proceso Chisel (PID ${CURRENT_PID})..."
        kill "${CURRENT_PID}" 2>/dev/null || true
        i=0
        while [ "$i" -lt 10 ] && kill -0 "${CURRENT_PID}" 2>/dev/null; do
            sleep 0.2
            i=$((i + 1))
        done
        kill -9 "${CURRENT_PID}" 2>/dev/null || true
        wait "${CURRENT_PID}" 2>/dev/null || true
    fi
    CURRENT_PID=""
}

trap 'stop_chisel; write_status "stopped" "" 0 "${LOCAL_TARGET:-api:8080}" "Contenedor detenido" 0; exit 0' TERM INT

echo "[chisel-sidecar] Iniciado. Observando ${CONFIG_FILE}..."
write_status "disabled" "" 0 "${LOCAL_TARGET:-api:8080}" "" 0

while true; do
    ENABLED="false"
    SERVER_URL="${CHISEL_SERVER_URL:-}"
    AUTH="${CHISEL_AUTH:-}"
    REMOTE_PORT="${TUNNEL_REMOTE_PORT:-0}"
    LOCAL_TARGET_VAL="${LOCAL_TARGET:-api:8080}"
    KEEPALIVE="${TUNNEL_KEEPALIVE:-25s}"

    if [ -f "${CONFIG_FILE}" ] && jq -e . "${CONFIG_FILE}" >/dev/null 2>&1; then
        cfg_enabled="$(jq -r '.tunnel.enabled // false' "${CONFIG_FILE}")"
        cfg_mode="$(jq -r '.connection_mode // "tunnel"' "${CONFIG_FILE}")"
        cfg_server="$(jq -r '.tunnel.server_url // ""' "${CONFIG_FILE}")"
        cfg_auth="$(jq -r '.tunnel.auth // ""' "${CONFIG_FILE}")"
        cfg_port="$(jq -r '.tunnel.remote_port // 0' "${CONFIG_FILE}")"
        cfg_target="$(jq -r '.tunnel.local_target // ""' "${CONFIG_FILE}")"
        cfg_keepalive="$(jq -r '.tunnel.keepalive // ""' "${CONFIG_FILE}")"

        if [ "${cfg_mode}" = "tunnel" ] && [ "${cfg_enabled}" = "true" ]; then
            ENABLED="true"
            [ -n "${cfg_server}" ] && SERVER_URL="${cfg_server}"
            [ -n "${cfg_auth}" ] && AUTH="${cfg_auth}"
            [ -n "${cfg_port}" ] && [ "${cfg_port}" != "0" ] && REMOTE_PORT="${cfg_port}"
            [ -n "${cfg_target}" ] && LOCAL_TARGET_VAL="${cfg_target}"
            [ -n "${cfg_keepalive}" ] && KEEPALIVE="${cfg_keepalive}"
        else
            ENABLED="false"
        fi
    else
        # Fallback opcional si se definieron variables de entorno sin config.json
        if [ -n "${SERVER_URL}" ] && [ "${REMOTE_PORT:-0}" -gt 0 ] 2>/dev/null; then
            ENABLED="true"
        fi
    fi

    if [ "${ENABLED}" != "true" ] || [ -z "${SERVER_URL}" ] || [ "${REMOTE_PORT:-0}" -le 0 ] 2>/dev/null; then
        if [ -n "${CURRENT_PID}" ]; then
            stop_chisel
            CURRENT_SIG=""
        fi
        if [ "${LAST_STATE}" != "disabled" ]; then
            write_status "disabled" "${SERVER_URL}" "${REMOTE_PORT:-0}" "${LOCAL_TARGET_VAL}" "" 0
            LAST_STATE="disabled"
        fi
        sleep 2
        continue
    fi

    NEW_SIG="${SERVER_URL}|${AUTH}|${REMOTE_PORT}|${LOCAL_TARGET_VAL}|${KEEPALIVE}"

    if [ "${NEW_SIG}" != "${CURRENT_SIG}" ]; then
        stop_chisel
        CURRENT_SIG="${NEW_SIG}"
        : > "${LOG_FILE}"
        REMOTE_SPEC="R:0.0.0.0:${REMOTE_PORT}:${LOCAL_TARGET_VAL}"
        echo "[chisel-sidecar] Conectando a ${SERVER_URL} (${REMOTE_SPEC})..."

        if [ -n "${AUTH}" ]; then
            chisel client --keepalive "${KEEPALIVE}" --max-retry-interval 10s --auth "${AUTH}" "${SERVER_URL}" "${REMOTE_SPEC}" > "${LOG_FILE}" 2>&1 &
        else
            chisel client --keepalive "${KEEPALIVE}" --max-retry-interval 10s "${SERVER_URL}" "${REMOTE_SPEC}" > "${LOG_FILE}" 2>&1 &
        fi
        CURRENT_PID="$!"
        write_status "connecting" "${SERVER_URL}" "${REMOTE_PORT}" "${LOCAL_TARGET_VAL}" "" "${CURRENT_PID}"
        LAST_STATE="connecting"
    elif [ -z "${CURRENT_PID}" ] || ! kill -0 "${CURRENT_PID}" 2>/dev/null; then
        last_err="$(tail -n 3 "${LOG_FILE}" 2>/dev/null | tr '\n' ' ' | sed 's/  */ /g')"
        echo "[chisel-sidecar] Túnel caído (${last_err}). Reintentando en 3s..."
        write_status "reconnecting" "${SERVER_URL}" "${REMOTE_PORT}" "${LOCAL_TARGET_VAL}" "${last_err}" 0
        LAST_STATE="reconnecting"
        sleep 3
        CURRENT_SIG=""
        continue
    else
        if grep -qi "Connected" "${LOG_FILE}" 2>/dev/null; then
            if [ "${LAST_STATE}" != "connected" ]; then
                echo "[chisel-sidecar] Túnel conectado: ${SERVER_URL} <- ${REMOTE_PORT} -> ${LOCAL_TARGET_VAL}"
                write_status "connected" "${SERVER_URL}" "${REMOTE_PORT}" "${LOCAL_TARGET_VAL}" "" "${CURRENT_PID}"
                LAST_STATE="connected"
            fi
        else
            last_err="$(grep -iE "error|fail|denied|refused|reset|timeout" "${LOG_FILE}" 2>/dev/null | tail -n 1 || true)"
            if [ -n "${last_err}" ]; then
                write_status "reconnecting" "${SERVER_URL}" "${REMOTE_PORT}" "${LOCAL_TARGET_VAL}" "${last_err}" "${CURRENT_PID}"
                LAST_STATE="reconnecting"
            fi
        fi
    fi

    sleep 2
done

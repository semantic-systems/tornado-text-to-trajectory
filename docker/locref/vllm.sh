#!/usr/bin/env bash
# Start, stop and inspect this project's own vLLM server on a shared GPU server.
#
#   docker/locref/vllm.sh up        start (refuses busy GPUs, a taken port or a bad name)
#   docker/locref/vllm.sh status    our containers only (label org.locref.owner)
#   docker/locref/vllm.sh logs      follow our server's log (Ctrl-C stops following only)
#   docker/locref/vllm.sh models    what our server serves (with our API key)
#   docker/locref/vllm.sh env       print the exports the pipeline needs: eval "$(... env)"
#   docker/locref/vllm.sh down      stop and remove our server (never anyone else's)
#
# Settings: docker/locref/vllm.env (copy vllm.env.example). The API key is created once in
# ~/.config/locref/vllm_api_key (readable by you only).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
env_file=${LOCREF_ENV:-$here/vllm.env}
[ -f "$env_file" ] || { echo "missing $env_file: copy $here/vllm.env.example and fill it in" >&2; exit 2; }
shell_data_dir=${TORNADO_DATA_DIR:-}
set -a; . "$env_file"; set +a
# the shell's TORNADO_DATA_DIR wins over the settings file, as everywhere else in the project
export TORNADO_DATA_DIR=${shell_data_dir:-${TORNADO_DATA_DIR:-}}
[ -n "$TORNADO_DATA_DIR" ] || { echo "set TORNADO_DATA_DIR in $env_file" >&2; exit 2; }

owner=$(id -un | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n' '-')
export LOCREF_OWNER=$owner LOCREF_UID=$(id -u) LOCREF_GID=$(id -g)
key_file=${LOCREF_API_KEY_FILE:-$HOME/.config/locref/vllm_api_key}
if [ ! -s "$key_file" ]; then
  mkdir -p "$(dirname "$key_file")"
  (umask 077 && python3 -c 'import secrets; print(secrets.token_hex(24))' > "$key_file")
fi
export LOCREF_API_KEY=$(cat "$key_file")
port=${LOCREF_PORT:-18000}
dc() { docker compose -p "locref-$owner" -f "$here/compose.yaml" "$@"; }

case "${1:-}" in
  up)
    case "${LOCREF_NAME:-}" in locref-*) ;; *) echo "LOCREF_NAME must start with locref- (is '${LOCREF_NAME:-}')" >&2; exit 2;; esac
    if grep -q PLACEHOLDER "$env_file"; then echo "fill in the PLACEHOLDER values in $env_file" >&2; exit 2; fi
    if docker ps --format '{{.Names}}' | grep -qx "locref-vllm-$owner"; then
      echo "already running: locref-vllm-$owner (vllm.sh down first to switch models)" >&2; exit 2
    fi
    if ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$port\$"; then
      echo "port $port is in use (ss -ltn); choose another LOCREF_PORT" >&2; exit 2
    fi
    echo "GPUs on this server (index, name, memory in use, processes):"
    nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader
    nvidia-smi --query-compute-apps=gpu_bus_id,pid,used_memory --format=csv,noheader 2>/dev/null \
      | while IFS=, read -r bus pid mem; do
          echo "  process $pid ($(ps -o user= -p "$pid" 2>/dev/null || echo '?')) on $bus:$mem"; done
    busy=0
    for g in ${LOCREF_GPUS//,/ }; do
      used=$(nvidia-smi --id="$g" --query-gpu=memory.used --format=csv,noheader,nounits | tr -d ' ')
      echo "GPU $g: ${used} MiB in use"
      if [ "${used:-0}" -gt 1000 ]; then busy=1; fi
    done
    if [ "$busy" = 1 ] && [ "${LOCREF_FORCE:-0}" != 1 ]; then
      echo "a GPU you named is in use by someone else; pick free GPUs (LOCREF_GPUS) or agree on a" >&2
      echo "time with its user. (LOCREF_FORCE=1 overrides, with LOCREF_GPU_UTIL lowered to fit.)" >&2
      exit 2
    fi
    mkdir -p "$HF_CACHE"
    dc up -d vllm
    echo "started locref-vllm-$owner: $LOCREF_NAME on 127.0.0.1:$port (GPUs $LOCREF_GPUS)."
    echo "Loading takes minutes; follow with: $0 logs   then check: $0 models"
    ;;
  down)   dc down ;;
  status) docker ps -a --filter "label=org.locref.owner=$owner" \
            --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}\t{{.Label "org.locref.model"}}' ;;
  logs)   dc logs -f --tail 100 vllm ;;
  models) curl -sf -H "Authorization: Bearer $LOCREF_API_KEY" "http://127.0.0.1:$port/v1/models" \
            | python3 -m json.tool || { echo "no answer on 127.0.0.1:$port (still loading? $0 logs)" >&2; exit 1; } ;;
  env)    echo "export TORNADO_DATA_DIR=$TORNADO_DATA_DIR"
          echo "export TORNADO_LLM_BASE=http://127.0.0.1:$port/v1"
          echo "export TORNADO_LLM_API_KEY=$LOCREF_API_KEY" ;;
  *)      sed -n '2,13p' "$0"; exit 2 ;;
esac

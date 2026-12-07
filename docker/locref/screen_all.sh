#!/usr/bin/env bash
# Run the D4 screen for every candidate in config.toml, one after another, unattended.
#
#   docker/locref/screen_all.sh            screen every candidate not screened yet
#   docker/locref/screen_all.sh --redo     screen all of them again (answers come from the cache)
#   docker/locref/screen_all.sh --part dev [served names]
#                                          phase 5: each model on the development parts, every
#                                          article asked anew (--fresh, throughput for R1), then
#                                          66 select (R1) over the models that ran
#   docker/locref/screen_all.sh --fewshot <served names>
#                                          R3: each model on the development parts with the few-shot
#                                          examples (checked first), then 66 fewshot per model
#   docker/locref/screen_all.sh --tune [served names]
#                                          R4, decision 29: checks that nothing is missing (68 ready),
#                                          calibrates every model, chooses the NER members and the vote
#                                          rule for all models (67), runs each model as its own
#                                          adjudicator (68 escalation), and decides for all models
#                                          whether the adjudicator is used (68 adjudicator) and whether
#                                          a trained combiner replaces the vote (68 stack). Finished
#                                          models are skipped; --redo runs them again
#   docker/locref/screen_all.sh --final [--part dev] [served names]
#                                          the final test (stage 69): checks that nothing is missing,
#                                          runs the NER members while no server is up, then every
#                                          pipeline model on every held-out part, with and without
#                                          the examples (decision 35), then 66 final.
#                                          Each part runs once; after an interruption, the same
#                                          command goes on. --part dev: a rehearsal on the
#                                          development parts
#   docker/locref/screen_all.sh --prompts [served names]
#                                          screen nothing: write each model's request and the prompt
#                                          after its chat template for the first screen article of
#                                          every dataset (63 show-prompt; outputs/locref/prompts/)
#
# For each candidate that is not excluded ([[llm.candidates]] without `excluded`): stop our
# vLLM server, start it with that model (repository, commit, served name and extra flags from
# config.toml; everything else from docker/locref/vllm.env), wait until it serves the model,
# run `63_run_llm_extractor.py ... screen`, and go on. A model whose server does not come up
# is logged and skipped. At the end our server is stopped (the GPUs are free for others), and
# all screened candidates are scored together (66 recognition --part screen).
#
# Run it inside tmux. Logs: ~/locref_screen_logs/<served name>.log
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
py="$repo/.venv/bin/python"
per_dataset=${PER_DATASET:-20}
wait_minutes=${WAIT_MINUTES:-45}
redo=0 prompts=0 fewshot=0 tune=0 final=0 part=screen only=() expect_part=0
for arg in "$@"; do
  if [ "$expect_part" = 1 ]; then part=$arg; expect_part=0; continue; fi
  case "$arg" in --redo) redo=1 ;; --prompts) prompts=1 ;; --fewshot) fewshot=1 part=dev ;;
    --tune) tune=1 part=dev ;; --final) final=1 ;; --part) expect_part=1 ;;
    locref-*) only+=("$arg") ;; *) echo "unknown argument: $arg" >&2; exit 2 ;; esac
done
case "$part" in screen|dev) ;; *) echo "--part must be screen or dev (test parts run only from a frozen release)" >&2; exit 2 ;; esac
if [ "$fewshot" = 1 ] && { [ "${#only[@]}" -eq 0 ] || [ "$prompts" = 1 ] || [ "$part" != dev ]; }; then
  echo "--fewshot needs served names, and neither --prompts nor --part screen" >&2; exit 2
fi
if [ "$final" = 1 ]; then
  [ "$redo$prompts$fewshot$tune" = 0000 ] || { echo "--final takes only --part dev and served names" >&2; exit 2; }
  [ "$part" = dev ] || part=test
fi
if [ "$tune" = 1 ] && { [ "$prompts" = 1 ] || [ "$fewshot" = 1 ] || [ "$part" != dev ]; }; then
  echo "--tune takes neither --prompts, --fewshot nor --part screen" >&2; exit 2
fi
datasets=(geowebnews harvey2017 fgloctweet gandr)
logs=~/locref_screen_logs; mkdir -p "$logs"
base_env=${LOCREF_ENV:-$here/vllm.env}
[ -f "$base_env" ] || { echo "missing $base_env (copy vllm.env.example)" >&2; exit 2; }

# candidates: served|hf_id|revision|extra_args, in config order, excluded ones left out
mapfile -t cands < <("$py" - "$repo/src/tornado_dataset/locref/resources/config.toml" <<'EOF'
import sys, tomllib
for c in tomllib.load(open(sys.argv[1], "rb"))["llm"]["candidates"]:
    if not c.get("excluded"):
        print("|".join([c["served"], c["hf_id"], c["revision"], c.get("vllm_extra_args", "")]))
EOF
)

done_ok() {   # a complete run: every dataset with all answers valid and confidences present
  if [ "$tune" = 1 ]; then [ -f "$TORNADO_DATA_DIR/interim/locref/scores/escalation_$1_k3_dev.json" ]; return; fi
  if [ "$final" = 1 ]; then return 1; fi          # stage 69 skips the parts that have run
  "$py" - "$1" "$part$([ "$fewshot" = 1 ] && echo _k3)" <<'EOF'
import json, os, sys
p = os.path.join(os.environ["TORNADO_DATA_DIR"], "interim/locref/llm", sys.argv[1], "summary_%s.json" % sys.argv[2])
try:
    d = json.load(open(p))["datasets"]
except (OSError, KeyError, ValueError):
    sys.exit(1)
sys.exit(0 if d and all(v["ok"] == v["articles"] and v["confidence_unavailable"] == 0
                        for v in d.values()) else 1)
EOF
}

if [ "$fewshot" = 1 ] && ! (cd "$repo" && "$py" scripts/63d_check_fewshot.py) > "$logs/fewshot_check.log" 2>&1; then
  echo "the few-shot examples are not ready:" >&2; grep -E 'ERROR|Error' "$logs/fewshot_check.log" >&2 || true; exit 2
fi

tmp_env=$(mktemp "$logs/vllm_env.XXXXXX")
trap 'rm -f "$tmp_env"' EXIT
cp "$base_env" "$tmp_env"
export LOCREF_ENV=$tmp_env
eval "$("$here/vllm.sh" env)"       # TORNADO_DATA_DIR, TORNADO_LLM_BASE, TORNADO_LLM_API_KEY
screened=() failed=() ran=()

if [ "$tune$final" != 00 ] && [ "${#only[@]}" -eq 0 ]; then
  mapfile -t only < <("$py" -c 'import sys, tomllib
print(*tomllib.load(open(sys.argv[1], "rb"))["llm"]["pipeline_models"], sep="\n")' \
    "$repo/src/tornado_dataset/locref/resources/config.toml")
fi
if [ "$final" = 1 ]; then
  if [ "$part" = test ]; then (cd "$repo" && "$py" scripts/69_run_locref.py --check) || exit 2; fi
  "$here/vllm.sh" down >/dev/null 2>&1 || true     # the NER members need the GPU
  echo "== NER members on the $part parts — $(date '+%H:%M')"
  echo "   GazPNE2 runs on the CPU, so this takes hours (dev: about 2, test: longer); log: $logs/final_ner.log"
  (cd "$repo" && "$py" scripts/69_run_locref.py --ner --part "$part") >"$logs/final_ner.log" 2>&1 \
    || { echo "the NER members did not finish: $logs/final_ner.log" >&2; tail -5 "$logs/final_ner.log" >&2; exit 1; }
fi
if [ "$tune" = 1 ]; then
  (cd "$repo" && "$py" scripts/68_tune_locref.py ready) || exit 2
  for n in "${only[@]}"; do
    for v in "$n+k0" "$n+k3"; do
      (cd "$repo" && "$py" scripts/64_combine_locref.py calibrate --llm-model "$v") >"$logs/tune_$v.log" 2>&1 \
        || { echo "calibration failed: $logs/tune_$v.log" >&2; exit 1; }
    done
  done
  echo "== choosing the NER members and the vote rule — $(date '+%H:%M')"
  (cd "$repo" && "$py" scripts/67_select_members.py) | tee "$logs/tune_members.log" | tail -2
fi

for c in "${cands[@]}"; do
  IFS='|' read -r name hf rev extra <<<"$c"
  if [ "${#only[@]}" -gt 0 ] && ! printf '%s\n' "${only[@]}" | grep -qx "$name"; then continue; fi
  if [ "$prompts" = 0 ] && [ "$redo" = 0 ] && done_ok "$name"; then
    echo "== $name: $([ "$tune" = 1 ] && echo tuning || echo "$part part") already complete, skipped"; screened+=("$name"); continue
  fi
  echo "== $name ($hf @ ${rev:0:7}) — $(date '+%H:%M')"
  # this model's lines replace the model lines of vllm.env
  grep -v -E '^(LOCREF_MODEL|LOCREF_REVISION|LOCREF_NAME|LOCREF_EXTRA_ARGS)=' "$base_env" > "$tmp_env"
  printf 'LOCREF_MODEL=%s\nLOCREF_REVISION=%s\nLOCREF_NAME=%s\nLOCREF_EXTRA_ARGS="%s"\n' \
    "$hf" "$rev" "$name" "$extra" >> "$tmp_env"
  "$here/vllm.sh" down >/dev/null 2>&1 || true
  if ! "$here/vllm.sh" up >>"$logs/$name.log" 2>&1; then
    echo "   could not start (see $logs/$name.log)"; failed+=("$name"); continue
  fi
  owner=$(id -un | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n' '-')
  ready=0 state=starting
  for _ in $(seq 1 $((wait_minutes * 6))); do
    if "$here/vllm.sh" models 2>/dev/null | grep -q "\"$name\""; then ready=1; break; fi
    state=$(docker inspect -f '{{.State.Status}}' "locref-vllm-$owner" 2>/dev/null || echo gone)
    case "$state" in exited|dead|gone) break ;; esac      # created/restarting: still starting
    sleep 10
  done
  docker logs --tail 200 "locref-vllm-$owner" >>"$logs/$name.log" 2>&1 || true
  if [ "$ready" != 1 ]; then
    case "$state" in
      exited|dead|gone)
        code=$(docker inspect -f '{{.State.ExitCode}}' "locref-vllm-$owner" 2>/dev/null || echo '?')
        echo "   server stopped (exit code $code); its last lines:"
        docker logs --tail 8 "locref-vllm-$owner" 2>&1 | sed 's/^/     | /' || true ;;
      *) echo "   server did not serve the model within $wait_minutes min" ;;
    esac
    echo "   full log: $logs/$name.log"
    failed+=("$name")
    if [ "${#screened[@]}" -eq 0 ] && [ "${#failed[@]}" -ge 2 ]; then
      echo "== the first two models both failed: stopping (fix the cause, then run again)"; break
    fi
    continue
  fi
  if [ "$prompts" = 1 ]; then
    ok=1
    for ds in "${datasets[@]}"; do
      (cd "$repo" && "$py" scripts/63_run_llm_extractor.py --model "$name" show-prompt \
          --dataset "$ds" --per-dataset "$per_dataset") 2>&1 | tee -a "$logs/$name.log" | sed 's/^/   /' || ok=0
    done
    if [ "$ok" = 1 ]; then screened+=("$name"); else failed+=("$name"); fi
    continue
  fi
  echo "   serving; running $([ "$tune" = 1 ] && echo "the escalation stage" || echo "the $part part") — $(date '+%H:%M')"
  if [ "$fewshot" = 1 ]; then
    run63=(--model "$name" --fewshot --datasets "${datasets[@]}" --part dev)
  elif [ "$part" = dev ]; then
    run63=(--model "$name" --fresh --datasets "${datasets[@]}" --part dev)
  else
    run63=(--model "$name" screen --per-dataset "$per_dataset")
  fi
  if (cd "$repo" && if [ "$final" = 1 ]; then "$py" scripts/69_run_locref.py --part "$part" --model "$name" \
        && "$py" scripts/69_run_locref.py --part "$part" --model "$name+k0"; elif [ "$tune" = 1 ]; then "$py" scripts/68_tune_locref.py escalation --llm-model "$name"; else
        "$py" scripts/63_run_llm_extractor.py "${run63[@]}"; fi) 2>&1 | tee -a "$logs/$name.log"; then
    ran+=("$name")
    if [ "$final" = 1 ] || done_ok "$name"; then screened+=("$name"); else failed+=("$name"); fi
  else
    failed+=("$name")
  fi
done

"$here/vllm.sh" down >/dev/null 2>&1 || true
echo "== our vLLM server is stopped — $(date '+%H:%M')"
echo "$([ "$prompts" = 1 ] && echo 'prompts: ' || { [ "$tune$final" = 00 ] && echo 'screened:' || echo 'finished:'; }) ${screened[*]:-none}"
echo "failed:   ${failed[*]:-none}"
if [ "$tune" = 1 ]; then
  # refuses, and lists what is left, until every model of the comparison has run
  (cd "$repo" && "$py" scripts/68_tune_locref.py adjudicator) || true
  (cd "$repo" && "$py" scripts/68_tune_locref.py steps) || true
  # vote or trained combiner; TabICL and TabPFN use the first of our GPUs, now that our server is down
  gpus=$(set +u; . "$base_env"; echo "${LOCREF_GPUS:-0}")
  export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=${gpus%%,*} TABPFN_NO_BROWSER=1
  (cd "$repo" && "$py" scripts/68_tune_locref.py stack) || true
elif [ "$final" = 1 ]; then
  (cd "$repo" && "$py" scripts/66_score_locref.py final --part "$part") || true
elif [ "$fewshot" = 1 ]; then
  for n in $(printf '%s\n' "${ran[@]}" "${screened[@]}" | sort -u); do
    (cd "$repo" && "$py" scripts/66_score_locref.py fewshot --model "$n") 2>&1 | tee "$logs/fewshot_$n.log" || true
  done
elif [ "$prompts" = 0 ] && [ "$part" = dev ]; then
  # R1 over every model whose run finished (also those that failed the entry condition: the
  # table shows why). Models skipped as already done count as run.
  sel=("${ran[@]}"); for n in "${screened[@]}"; do printf '%s\n' "${sel[@]}" | grep -qx "$n" || sel+=("$n"); done
  if [ "${#sel[@]}" -gt 0 ]; then
    (cd "$repo" && "$py" scripts/66_score_locref.py select --models "${sel[@]}" --part dev \
        --out "select_dev_$(sed -n 's|^prompt = "prompts/\(extractor_v[0-9]*\)\.txt".*|\1|p' \
                            src/tornado_dataset/locref/resources/config.toml)") \
      2>&1 | tee "$logs/select_dev.log" | tail -4
  fi
elif [ "$prompts" = 0 ] && [ "${#screened[@]}" -gt 0 ]; then
  systems=(); for n in "${screened[@]}"; do systems+=("llm:$n"); done
  (cd "$repo" && "$py" scripts/66_score_locref.py recognition --part screen \
      --datasets geowebnews harvey2017 fgloctweet gandr --systems "${systems[@]}" --out screen_all) \
    2>&1 | tee "$logs/scores.log" | tail -5
fi
[ "${#failed[@]}" -eq 0 ]

#!/bin/sh
# Render the bundle and print what each worker would run, running nothing.
#   factory/dry-run.sh [worker ...]     (default: every worker in the bundle)
# On a machine without the runner's paths (/home/runner/factory/...) each line carries a `cannotRun`
# note; the argv is still what the runner would execute.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${FACTORY_DRY_RUN_OUT:-$(mktemp -d)/bundle}
python3 "$here/manual/runtime/render/render.py" --instance "$here/instance" \
  --host "$here/instance/hosts/github-actions.json" --out "$out" >/dev/null
workers=${*:-$(python3 -c "import json,sys; print(' '.join(json.load(open(sys.argv[1]))))" "$out/workers.json")}
for w in $workers; do
  FACTORY_BUNDLE="$out" python3 "$out/scripts/runtime/run_worker.py" "$w" --dry-run
done
echo "bundle: $out" >&2

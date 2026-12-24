#!/usr/bin/env bash
# After an edit tool, in every harness. Exit 2 feeds stderr back to the agent,
# closing the loop edit -> check -> correct in the same turn; Antigravity reads
# the same message from JSON on stdout instead.
#
#   *.py            ruff --fix + format, then re-check. Only UNFIXABLE findings
#                   reach the agent. mypy/pytest need the whole package and run
#                   at turn end (./check, through gate.py) and on push.
#   pyproject.toml  uv lock --check. A hand-edited dependency silently desyncs
#                   uv.lock; the agent must use uv add / uv remove instead.
#
# Only files inside THIS repo: the session can edit other working dirs, and
# this repo's rules must not be enforced there.
set -euo pipefail

hooks="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "${CLAUDE_PROJECT_DIR:-$hooks/../..}" && pwd -P)"
input="$(cat)"

# The harness, then each edited file inside the root, one a line.
listed="$(printf '%s' "$input" | PYTHONPATH="$hooks" python3 -c '
import json, sys
from pathlib import Path
from guard import edited_files, tool_call
harness, cwd, _, given, _ = tool_call(json.load(sys.stdin))
print(harness)
for name in edited_files(given):
    path = (Path(cwd) / name).resolve()
    if path.is_file() and path.is_relative_to(sys.argv[1]):
        print(path)
' "$root" 2>/dev/null || true)"

check_file() {
  file="$1"
  case "$file" in
    *.py)
      # Venv binary directly: `uv run` re-checks the environment on every call.
      ruff=("$root/.venv/bin/ruff"); [ -x "${ruff[0]}" ] || ruff=(uv run --project "$root" ruff)
      # --ignore F401: an import added one edit before its first use must survive; ./check catches it unused.
      "${ruff[@]}" check --fix --ignore F401 --force-exclude "$file" >/dev/null 2>&1 || true
      "${ruff[@]}" format --force-exclude "$file" >/dev/null 2>&1 || true
      # ruff exits 1 for findings; anything else is ruff itself failing (report, don't block).
      code=0; output="$("${ruff[@]}" check --ignore F401 --force-exclude "$file" 2>&1)" || code=$?
      if [ "$code" -eq 1 ]; then
        echo "ruff found issues in $file that need a real fix (not auto-fixable):"
        echo "$output"
      elif [ "$code" -ne 0 ]; then
        echo "post-edit hook: ruff failed to run (exit $code): $output" >&2
      fi
      ;;
    "$root"/pyproject.toml)
      if ! output="$(cd "$root" && uv lock --check 2>&1)"; then
        echo "pyproject.toml no longer matches uv.lock:"
        echo "$output"
        echo "Change dependencies with 'uv add <pkg>' / 'uv remove <pkg>', never by hand."
        echo "If this edit was not a dependency change, run 'uv lock' to regenerate."
      fi
      ;;
  esac
}

found="$(printf '%s\n' "$listed" | tail -n +2 | while IFS= read -r path; do check_file "$path"; done)"
if [ "$(printf '%s\n' "$listed" | head -n 1)" = antigravity ]; then
  # Its answer replaces the tool's result, so the result goes back in front.
  # On stdin: a large write is too long for an argument.
  printf '%s' "$input" | FOUND="$found" python3 -c '
import json, os, sys
found = os.environ["FOUND"]
result = json.load(sys.stdin).get("result") or ""
print(json.dumps({"overwriteResult": f"{result}\n\n{found}"} if found else {}))
'
  exit 0
fi
[ -z "$found" ] || { printf '%s\n' "$found" >&2; exit 2; }

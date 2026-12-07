#!/usr/bin/env bash
# Run a Python script inside a live Rhino (8/9) from WSL and print its output.
#
#   tools/rhino_run.sh <script.py>
#
# Requires: Rhino running on Windows with `StartScriptServer` executed.
# Works around two rhinocode quirks seen on Rhino 9.1:
#   - `rhinocode script <path>` exits 0 but runs nothing, so this uses
#     `rhinocode command _-RunPythonScript` instead;
#   - print() goes to Rhino's command history, so runner.py captures stdout
#     and tracebacks to job.log, which this script waits for and prints.
#
# Env: RHINOCODE  path to RhinoCode.exe (default: Rhino 9, then Rhino 8)
#      LINEART_WORKDIR  Windows-side work folder (default: %TEMP%\rhino3d_lineart)
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: $0 <script.py>" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(dirname "$HERE")"

if [ -z "${RHINOCODE:-}" ]; then
  for v in 9 8; do
    c="/mnt/c/Program Files/Rhino $v/System/RhinoCode.exe"
    [ -x "$c" ] && { RHINOCODE="$c"; break; }
  done
fi
[ -n "${RHINOCODE:-}" ] || { echo "RhinoCode.exe not found; set RHINOCODE" >&2; exit 1; }
"$RHINOCODE" list | grep -q rhinocode_remotepipe || {
  echo "no Rhino instance visible: run StartScriptServer in Rhino (check: rhinocode list)" >&2; exit 1; }

if [ -z "${LINEART_WORKDIR:-}" ]; then
  wintemp="$(cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r')"
  LINEART_WORKDIR="$(wslpath -u "$wintemp")/rhino3d_lineart"
fi
mkdir -p "$LINEART_WORKDIR"

# Rhino reads from the Windows side: copy the job, the runner and the
# main script (tests import it from next to the job).
cp "$1" "$LINEART_WORKDIR/job.py"
cp "$HERE/runner.py" "$REPO/manual_lineart.py" "$LINEART_WORKDIR/"
rm -f "$LINEART_WORKDIR/job.log"
runner_win="$(wslpath -w "$LINEART_WORKDIR/runner.py")"
"$RHINOCODE" command "_-RunPythonScript \"$runner_win\"" >/dev/null

for _ in $(seq 1 1200); do   # up to 10 min
  [ -f "$LINEART_WORKDIR/job.log" ] && grep -q '^\[END\]' "$LINEART_WORKDIR/job.log" && break
  sleep 0.5
done
[ -f "$LINEART_WORKDIR/job.log" ] || { echo "no output from Rhino (is StartScriptServer running? rhinocode list)" >&2; exit 1; }
cat "$LINEART_WORKDIR/job.log"

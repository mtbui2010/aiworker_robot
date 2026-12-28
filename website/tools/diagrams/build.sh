#!/bin/bash
# Rebuild every diagram listed in list.txt ("<spec name> <svg path relative to website/>").
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$(dirname "$HERE")")"
# newest installed make-doc-diagram script
SCRIPT="$(ls -d "$HOME"/.claude/plugins/cache/claude-kit/kit-dev/*/skills/make-doc-diagram/scripts/fixed_diagram.py | sort -V | tail -1)"

while read -r name out; do
  [ -n "$name" ] || continue
  mkdir -p "$ROOT/$(dirname "$out")"
  # a relative spec path: the svg label then holds no absolute path of this machine
  (cd "$ROOT" && python3 "$SCRIPT" "tools/diagrams/$name.json" | python3 "$HERE/standalone.py" "$SCRIPT" > "$ROOT/$out")
  echo "wrote $out"
done < "$HERE/list.txt"

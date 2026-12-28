#!/bin/bash
# Rebuild every diagram: each line of tools/diagrams/builds/*.txt is "<spec name> <svg path relative to docs/>",
# and the spec is tools/diagrams/<spec name>.json. Usage: bash tools/diagrams/build.sh   (run from anywhere)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$(dirname "$HERE")")"   # the site folder (where mkdocs.yml is)
SITE="$ROOT/docs"
# newest installed make-doc-diagram script (skill kit-dev:make-doc-diagram)
SCRIPT="$(ls -d "$HOME"/.claude/plugins/cache/claude-kit/kit-dev/*/skills/make-doc-diagram/scripts/fixed_diagram.py | sort -V | tail -1)"

render() {  # render <spec name> <output svg path relative to docs/>
  mkdir -p "$SITE/$(dirname "$2")"
  # standalone.py adds the namespace and the stylesheet, so the file also works inside an image tag;
  # a relative spec path keeps the absolute path of this machine out of the svg
  (cd "$ROOT" && python3 "$SCRIPT" "tools/diagrams/$1.json" | python3 "$HERE/standalone.py" "$SCRIPT" > "$SITE/$2")
  echo "wrote $2"
}

for list in "$HERE"/builds/*.txt; do
  [ -e "$list" ] || continue
  while read -r name out; do
    [ -n "$name" ] && render "$name" "$out"
  done < "$list"
done

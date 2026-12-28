#!/bin/bash
# step_time.sh [label]: with no label start the clock of `make run`; with one, print the seconds since the call before.
mark=run/.run_step
mkdir -p run
now=$(date +%s.%N)
[ -z "$1" ] || awk -v a="$(cat "$mark" 2>/dev/null || echo "$now")" -v b="$now" -v l="$1" 'BEGIN { printf "[time] %s: %.1f s\n", l, b - a }'
echo "$now" > "$mark"

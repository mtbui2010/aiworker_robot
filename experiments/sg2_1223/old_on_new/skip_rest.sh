#!/bin/bash
# Mark the jobs not started yet as claimed, so the queued processes of queue.sh exit at once and use no memory.
CLAIMS=${FT_ROOT:-/opt/ft}/sg2_1223/old_on_new/claims
mkdir -p "$CLAIMS"
for n in smolvla-v5-s1002 smolvla-v5-s1003 smolvla-v4v5-s1002; do
    for a in g49 g100 h20; do : > "$CLAIMS/$n.$a"; done
done
for n in smolvla-v5-s1000-old8 smolvla-v5-s1001-old8 smolvla-v4v5-s1001-old8; do
    for a in g49 g100; do : > "$CLAIMS/$n.$a"; done
done

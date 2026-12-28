#!/bin/bash
# Return when the three running evals have finished g100, or when memory gets low (then my evals must be stopped).
HERE=${FT_ROOT:-/opt/ft}/sg2_1223/old_on_new
while true; do
    avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
    if [ "$avail" -lt 10000 ]; then echo "LOW MEMORY $avail MiB"; exit 0; fi
    done_count=$(ls $HERE/smolvla-v5-s1000__g100.json $HERE/smolvla-v5-s1001__g100.json \
        $HERE/smolvla-v4v5-s1001__g100.json $HERE/smolvla-v4v5-s1001.json 2>/dev/null | wc -l)
    # the running processes use the older writer (NAME.json), so look at their logs
    if [ "$(grep -l 'g100: all33' $HERE/smolvla-v5-s1000.log $HERE/smolvla-v5-s1001.log $HERE/smolvla-v4v5-s1001.log 2>/dev/null | wc -l)" -ge 3 ]; then
        echo "g100 done, $avail MiB"; exit 0
    fi
    sleep 20
done

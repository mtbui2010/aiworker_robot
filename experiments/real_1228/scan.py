"""Print one line per real run of 2026-12-28 and the file layout of the newest one."""
import glob
import os
import re

ROOT = __import__('os').path.expandvars("$WORK_ROOT/aiworker_data/vla_runs")

for d in sorted(glob.glob(ROOT + "/20261228_*_real")):
    end = open(d + "/end.txt").read() if os.path.exists(d + "/end.txt") else ""

    def get(pattern):
        match = re.search(pattern, end)
        return match.group(1) if match else None

    print(d.split("/")[-1][9:15], get(r"model ([^;]+)"), get(r"steps (\d+)"),
          get(r"smooth ([\d.]+)"), get(r"(\d+) actions"), end.split(";")[0][:70],
          "mix" if os.path.exists(d + "/chunks.csv") else "")

mix = sorted(glob.glob(ROOT + "/20261228_*_real/chunks.csv"))
if mix:
    print(mix[0])
    print("".join(open(mix[0]).readlines()[:8]))
    print(open(os.path.dirname(mix[0]) + "/end.txt").read())
print(os.listdir(d))
print(sorted(os.listdir(d + "/images"))[:8])
print("".join(open(d + "/steps.csv").readlines()[:2]))

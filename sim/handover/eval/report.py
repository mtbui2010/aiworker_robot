"""Counts per stage of every model and condition in a results folder.

  python sim/handover/eval/report.py DIR
"""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
STAGE_NAMES = ("reach", "grasp", "lift", "handover", "in_box", "success")


def furthest(result):
    """The first stage a run did not get: 'reach' .. 'success', or None for a success."""
    if result["success"]:
        return None
    reached = [i for i, name in enumerate(STAGE_NAMES) if result[name]]
    return STAGE_NAMES[max(reached) + 1 if reached else 0]


def ended_kind(result):
    return result["ended"].split(":")[0]


def summary(results):
    """Counts over one model and condition."""
    out = {"n": len(results), **{name: sum(r[name] for r in results) for name in STAGE_NAMES}}
    out["knocked_over"] = sum(r.get("knocked_over", False) for r in results)
    out["failed_at"] = dict(Counter(furthest(r) for r in results if not r["success"]))
    out["ended"] = dict(Counter(ended_kind(r) for r in results))
    done = [r["stopped_s"] for r in results if r["success"]]
    out["success_s_median"] = round(statistics.median(done), 1) if done else None
    return out


def load(folder):
    """{(model, condition): [results sorted by episode name]}."""
    out = {}
    for path in sorted(Path(folder).glob("*/*/ep_*.json")):
        out.setdefault((path.parts[-3], path.parts[-2]), []).append(json.loads(path.read_text()))
    return out


def main():
    print(f"{'model':18} {'condition':13} {'n':>3} " + " ".join(f"{n:>8}" for n in STAGE_NAMES))
    loaded = load(sys.argv[1])
    for (model, condition), results in loaded.items():
        s = summary(results)
        print(f"{model:18} {condition:13} {s['n']:3} " + " ".join(f"{s[n]:8}" for n in STAGE_NAMES))
    for (model, condition), results in loaded.items():
        s = summary(results)
        print(f"{model} {condition}: failed at {s['failed_at']}, ended {s['ended']}, knocked over {s['knocked_over']}, "
              f"median success time {s['success_s_median']} s")


if __name__ == "__main__":
    main()

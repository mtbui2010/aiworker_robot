"""Join datasets written by export_lerobot.py from parts of one run into one of the same format.

  <lerobot python> sim/handover/join_parts.py OUT PART [PART ...]

LeRobot's own aggregation joins the data; the two files it does not know are carried over: the export settings (of the
first part) and which sim folder each episode came from (renumbered).
"""
import json
import shutil
import sys
from pathlib import Path


def joined_index(parts):
    """{new episode index: sim folder} from the parts' own {index: folder}, in the parts' order."""
    out = {}
    for part in parts:
        for key in sorted(part, key=int):
            out[len(out)] = part[key]
    return out


def main():
    from lerobot.datasets.aggregate import aggregate_datasets

    target, parts = Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]
    name = target.name
    aggregate_datasets(repo_ids=[f"local/{p.name}" for p in parts], aggr_repo_id=f"local/{name}", roots=parts, aggr_root=target)
    shutil.copy(parts[0] / "meta/kcare_export.json", target / "meta/kcare_export.json")
    export = json.loads((target / "meta/kcare_export.json").read_text())
    export["name"] = name
    (target / "meta/kcare_export.json").write_text(json.dumps(export, indent=1))
    index = joined_index([json.loads((p / "meta/sim_episodes.json").read_text()) for p in parts])
    (target / "meta/sim_episodes.json").write_text(json.dumps(index, indent=1))
    info = json.loads((target / "meta/info.json").read_text())
    print(f"{info['total_episodes']} episodes, {info['total_frames']} frames -> {target}")


if __name__ == "__main__":
    main()

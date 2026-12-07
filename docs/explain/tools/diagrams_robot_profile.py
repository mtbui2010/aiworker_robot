"""Draw the figures of docs/explain/21_robot_profile.md (English labels only) into img/en/.

Usage: python docs/explain/tools/diagrams_robot_profile.py PATH/TO/block-diagram/scripts
Same pattern as the other diagrams_*.py (the renderer comes from the `block-diagram` skill).
"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "img" / "en"
# the skill's page colours, fixed here because an image file has no page to take them from
TOKENS = {"--node": "#f2f4f7", "--mute": "#555555", "--fg": "#222222", "--accent": "#1b6fb8",
          "--warn": "#b00020", "--card": "#ffffff"}

# (column titles), {key: (column, row, title, subtitle, kind)}, [(from, to, label)]
FIGURES = {
    "21_robot_profile_files": (
        ["1", "2", "3", "4", "5"],
        {"m": (0, 0, "Vendor files", "MJCF lines,\nhardware page", "ok"),
         "p": (1, 0, "Profile", "ffw_bg2.yaml:\n19 joints + facts", "new"),
         "r": (2, 0, "robot.yaml", "limits, tools,\ngrippers, poses", "new"),
         "v": (3, 0, "Variant", "variants/ file:\nstatus, diffs", "new"),
         "d": (4, 0, "Declaration", "robot_body\nload_declaration", "ok")},
        [("m", "p", ""), ("p", "r", "test"), ("r", "v", ""), ("v", "d", "")]),
    "21_robot_profile_loader": (
        ["1", "2", "3", "4", "5"],
        {"f": (0, 0, "Read file", "yaml, key\nhardware_facts", "ok"),
         "e": (1, 0, "Merge parent", "extends:,\nchild wins", "ok"),
         "l": (2, 0, "Check labels", "source and ref\non every fact", "stop"),
         "q": (3, 0, "Check required", "17 names,\nnull allowed", "stop"),
         "u": (4, 0, "Use", "value() / has()\nnull = off", "new")},
        [("f", "e", ""), ("e", "l", ""), ("l", "q", ""), ("q", "u", "")]),
}


def spec_for(figure):
    """The renderer's spec of one figure (English only)."""
    cols, nodes, edges = figure
    return {"cols": cols,
            "nodes": {k: [c, r, t, s, kind] for k, (c, r, t, s, kind) in nodes.items()},
            "edges": [[a, b, label, ""] for a, b, label in edges]}


def main(skill_scripts):
    """Write every figure as a standalone SVG: img/en/<name>.svg."""
    sys.path.insert(0, skill_scripts)
    from fixed_diagram import CSS, render  # noqa: PLC0415  (the path is only known now)
    css = CSS
    for token, colour in TOKENS.items():
        css = css.replace(f"var({token})", colour)
    css = css.split("/* tokens")[0]
    OUT.mkdir(parents=True, exist_ok=True)
    for name, figure in FIGURES.items():
        svg = render(spec_for(figure), name)
        head, body = svg.split(">", 1)  # add the namespace, a white page and the style
        svg = (f'{head} xmlns="http://www.w3.org/2000/svg">'
               f'<style>{css}</style><rect width="100%" height="100%" fill="#ffffff"/>{body}')
        (OUT / f"{name}.svg").write_text(svg + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])

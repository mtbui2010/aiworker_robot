"""Draw the figure of docs/explain/00_start_here.md (English labels only) into img/en/.

Usage: python docs/explain/tools/diagrams_start.py PATH/TO/block-diagram/scripts
The renderer comes from the `block-diagram` skill; this file only holds the content of the figure.
"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "img" / "en"  # where the SVG goes
# the skill's page colours, fixed here because an image file has no page to take them from
TOKENS = {"--node": "#f2f4f7", "--mute": "#555555", "--fg": "#222222", "--accent": "#1b6fb8",
          "--warn": "#b00020", "--card": "#ffffff"}

# (columns, nodes {key: (col, row, title, subtitle, kind)}, edges [(from, to, label)])
FIGURES = {
    "00_big_picture": (
        ["CALLER", "API 21021", "SKILLS", "SCENE 22021", "ENGINE"],
        {"d": (0, 0, "Dashboard", "robotapp", ""),
         "a": (1, 0, "robot_agent", "the brain, in API", ""),
         "k": (2, 0, "17 skills", "aiworker_robot", "new"),
         "s": (3, 0, "Scene server", "sim/scripts", ""),
         "m": (4, 0, "MuJoCo", "in a container", ""),
         "c": (1, 1, "3 AI cards", "vlm, stt, detector", ""),
         "b": (2, 1, "robot_body", "limits, doors", ""),
         "i": (4, 1, "Isaac", "API 21022", ""),
         "r": (4, 2, "Real robot", "API 21020", "stop")},
        [("d", "a", "HTTP"), ("a", "k", "calls"), ("k", "s", "HTTP"), ("s", "m", ""),
         ("a", "c", ""), ("k", "b", ""), ("s", "i", ""), ("s", "r", "")]),
}


def spec_for(figure):
    """The renderer's spec of one figure."""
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

"""Draw the figure of docs/explain/13_find.md (English labels only) into img/en/.

Usage: python docs/explain/tools/diagrams_find.py PATH/TO/block-diagram/scripts
The renderer comes from the `block-diagram` skill; this file only holds the content of the find figure.
"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "img" / "en"
# the skill's page colours, fixed here because an image file has no page to take them from
TOKENS = {"--node": "#f2f4f7", "--mute": "#555555", "--fg": "#222222", "--accent": "#1b6fb8",
          "--warn": "#b00020", "--card": "#ffffff"}

# (column title, ...), {key: (column, row, title, subtitle, kind)}, [(from, to, label)]
FIGURES = {
    "13_find_gates": (
        ["1", "2", "3", "4", "5"],
        {"a": (0, 0, "Look down", "head tilts, one\nRGB-D picture", "new"),
         "b": (1, 0, "Ask once", "every known name\nin one request", "new"),
         "c": (2, 0, "Same thing?", "score floor, merge\noverlapping boxes", "stop"),
         "d": (3, 0, "Depth fits?", "size, height,\nshape of its top", "stop"),
         "e": (4, 0, "Colour fits?", "60 % of the top\nin the hue range", "stop")},
        [("a", "b", ""), ("b", "c", ""), ("c", "d", ""), ("d", "e", "")]),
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

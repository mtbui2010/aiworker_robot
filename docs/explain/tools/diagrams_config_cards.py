"""Draw the two figures of docs/explain/20_config_and_cards.md (English labels only) into img/en/.

Usage: python docs/explain/tools/diagrams_config_cards.py PATH/TO/block-diagram/scripts
Same pattern as robot_body's diagrams_safety.py (the renderer comes from the `block-diagram` skill).
"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "img" / "en"  # where the SVG files go
# the skill's page colours, fixed here because an image file has no page to take them from
TOKENS = {"--node": "#f2f4f7", "--mute": "#555555", "--fg": "#222222", "--accent": "#1b6fb8",
          "--warn": "#b00020", "--card": "#ffffff"}

# (column titles), {key: (column, row, title, subtitle, kind)}, [(from, to, label)]
FIGURES = {
    "20_config_merge": (
        ["1", "2", "3", "4", "5"],
        {"t": (0, 0, "tasks.py", "the value in code,\nlast fallback", ""),
         "c": (1, 0, "Common file", "one file for\nevery site", ""),
         "s": (2, 0, "Site file", "only the keys\nthat differ", ""),
         "m": (3, 0, "Merge per key", "null removes a key,\nother value replaces", "new"),
         "r": (4, 0, "Skill reads", "one group,\nlive", "")},
        [("t", "c", ""), ("c", "s", ""), ("s", "m", ""), ("m", "r", "")]),
    "20_cards_flow": (
        ["1", "2", "3", "4", "5"],
        {"a": (0, 0, "AI_CARDS", "declared in\ntasks.py", ""),
         "b": (1, 0, "Start", "creates a card\nthe site lacks", "new"),
         "c": (2, 0, "Connection", "the card is saved\nin connections.json", ""),
         "d": (3, 0, "ai('detector')", "a skill names\nthe card only", ""),
         "e": (4, 0, "First line up", "url + model,\nnext one if down", "")},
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
    for token, colour in TOKENS.items():  # an image file has no page tokens: fix the colours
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

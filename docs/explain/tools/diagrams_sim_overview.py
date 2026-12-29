"""Draw the figures of docs/explain/30_sim_overview.md (English labels only) into img/en/.

Usage: python docs/explain/tools/diagrams_sim_overview.py PATH/TO/block-diagram/scripts
The renderer comes from the `block-diagram` skill; this file only holds the content of the figures.
"""
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "img" / "en"
# the skill's page colours, fixed here because an image file has no page to take them from
TOKENS = {"--node": "#f2f4f7", "--mute": "#555555", "--fg": "#222222", "--accent": "#1b6fb8",
          "--warn": "#b00020", "--card": "#ffffff"}

# (column title, ...), {key: (column, row, title, subtitle, kind)}, [(from, to, label)]
FIGURES = {
    # one claim: make runs on the host, everything else runs inside one container
    "30_sim_chain": (
        ["host", "container", "container", "container", "container"],
        {"m": (0, 0, "make run", "on the host,\ncalls docker", "stop"),
         "d": (1, 0, "docker exec", "into aiworker_<distro>", ""),
         "r": (2, 0, "run_scene.sh", "starts two\nprocesses", ""),
         "s": (3, 0, "Scene server", "physics + cameras\n(sim venv)", "new"),
         "a": (4, 0, "API", "robot_agent, :PORT\n(aiworker_venv)", "new")},
        [("m", "d", ""), ("d", "r", ""), ("r", "s", ""), ("r", "a", "")]),
    # one claim: the two sims are two containers, with their own ports and venvs
    "30_sim_modes": (
        ["make", "container", "scene server", "API"],
        {"m1": (0, 0, "SIM=mujoco", "default humble", "stop"),
         "c1": (1, 0, "aiworker_humble", "ROS domain 51", ""),
         "s1": (2, 0, "mujoco_venv", "scene port 22021", "new"),
         "a1": (3, 0, "API :21021", "aiworker_venv", "new"),
         "m2": (0, 1, "SIM=issac", "picks jazzy", "stop"),
         "c2": (1, 1, "aiworker_jazzy", "ROS domain 52", ""),
         "s2": (2, 1, "issac_venv", "scene port 22022", "new"),
         "a2": (3, 1, "API :21022", "aiworker_venv", "new")},
        [("m1", "c1", ""), ("c1", "s1", ""), ("s1", "a1", "HTTP"),
         ("m2", "c2", ""), ("c2", "s2", ""), ("s2", "a2", "HTTP")]),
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

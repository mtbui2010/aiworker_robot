"""Fill the figure markers of website/docs/*.md with block diagrams, then check the links.

Usage: python3 website/tools/make_figs.py   (run from the repo root)
A marker pair `<!--fig:NAME-->` ... `<!--/fig-->` in a page is replaced by the SVG of SPECS[NAME].
The drawing script is the block-diagram skill's fixed_diagram.py (path in DIAGRAM_DIR).
"""
import os
import re
import sys
from pathlib import Path

# BLOCK_DIAGRAM_DIR, else a claude-kit checkout next to this repo
DIAGRAM_DIR = os.environ.get("BLOCK_DIAGRAM_DIR") or str(Path(__file__).resolve().parents[3] / "claude-kit/plugins/kit-dev/skills/block-diagram/scripts")
sys.path.insert(0, DIAGRAM_DIR)
import fixed_diagram as fd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "website" / "docs"
CODE_BASE = "https://github.com/mtbui2010/aiworker_robot/blob/main/"  # no remote yet: link not checked online

SPECS = {
    "home": {  # the general figure: one request path through this repo
        "code_base": CODE_BASE,
        "cols": ["PEOPLE", "BRAIN", "THIS REPO", "THIS REPO", "WORLD"],
        "nodes": {
            "app": [0, 0, "robotapp", "dashboard\nsees 4 cameras", "", {"href": "#robotapp"}],
            "api": [1, 0, "robot_agent API", "port 8211\nplans and runs", "",
                    {"href": "#api", "code": "aiworker_robot/serve.py#L58-L63"}],
            "skills": [2, 0, "2 skills", "scene_info\nlook", "new",
                       {"href": "#skills", "code": "aiworker_robot/skills/scene.py#L33-L51"}],
            "scene": [3, 0, "scene server", "port 9011\nHTTP door + ROS", "",
                      {"href": "#scene-server", "code": "sim/scripts/scene_server.py#L48-L76"}],
            "mj": [4, 0, "MuJoCo scene", "3 workshop\nscenes", "",
                   {"href": "#mujoco", "code": "sim/scripts/scene_loader.py#L56-L66"}],
        },
        "edges": [["app", "api", "HTTP"], ["api", "skills", "calls"], ["skills", "scene", "HTTP"],
                  ["scene", "mj", "steps"]],
    },
    "cameras": {  # the camera path of docs/api.md
        "code_base": CODE_BASE,
        "cols": ["SIM", "ROS 2", "BRAIN", "PEOPLE"],
        "nodes": {
            "render": [0, 0, "scene server", "renders 4\ncameras", "",
                       {"href": "#cam-render", "code": "sim/scripts/scene_loader.py#L89-L120"}],
            "pub": [1, 0, "camera publisher", "10 Hz rgb8\nimage_raw", "new",
                    {"href": "#cam-publisher", "code": "sim/scripts/camera_publisher.py#L23-L117"}],
            "api": [2, 0, "robot_agent API", "ros_topic\nconnections", "",
                    {"href": "#cam-connections", "code": "aiworker_robot/site.py#L17-L38"}],
            "app": [3, 0, "robotapp", "live streams", "", {"href": "#cam-dashboard"}],
        },
        "edges": [["render", "pub", "frames"], ["pub", "api", "topic"], ["api", "app", "ws"]],
    },
}


def fill_markers():
    """Replace each figure marker pair by its SVG; return {page: html}."""
    pages = {}
    for md in sorted(DOCS.glob("*.md")):
        text = md.read_text()

        def repl(m):
            return f"<!--fig:{m[1]}-->\n<figure markdown=\"0\">{fd.render(SPECS[m[1]], m[1])}</figure>\n<!--/fig-->"

        new = re.sub(r"<!--fig:(\w+)-->.*?<!--/fig-->", repl, text, flags=re.S)
        if new != text:
            md.write_text(new)
        pages[md.name] = new
    return pages


def main():
    pages = fill_markers()
    bad = False
    for name, html in pages.items():  # anchors: href="#id" needs a heading {#id} or id="id" on the same page
        have = set(re.findall(r"\{#([\w-]+)\}", html)) | set(re.findall(r'\bid="([^"]+)"', html))
        miss = sorted({w for w in re.findall(r'href="#([^"]+)"', html) if w not in have})
        if miss:
            bad = True
            print(f"{name}: missing anchors {miss}")
    for key, spec in SPECS.items():  # code links: file exists, lines inside the file
        for p in fd.check_code_links(spec, REPO):
            bad = True
            print(f"{key}: {p}")
    print("figures: problems" if bad else "figures: anchors and code links OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

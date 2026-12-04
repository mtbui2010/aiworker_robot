"""The pip lists of the venvs are requirement files (robot_body docs/container_contract.md).

robot_body's deps.sh installs them in the container; its pip_into.sh and install_pkgs.sh (mujoco) read the same
files for USE_CURRENT=1.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "sim" / "requirements"


def names(kind):
    lines = (REQUIREMENTS / f"{kind}.txt").read_text().splitlines()
    return {re.match(r"[A-Za-z0-9_.-]+", line).group().lower() for line in lines if line and line[0] != "#"}


def release(distro):
    text = (ROOT / "sim" / "docker" / "ros" / f"{distro}.env").read_text()
    return dict(line.split("=", 1) for line in text.splitlines() if line and line[0] != "#")


class Requirements(unittest.TestCase):
    def test_each_venv_has_its_list(self):
        self.assertLessEqual({"fastapi", "uvicorn", "pydantic", "msgpack", "pyyaml", "pillow"}, names("robot"))
        self.assertLessEqual({"mujoco", "trimesh", "coacd", "scipy", "lxml", "rtree", "imageio"}, names("mujoco"))

    def test_the_ai_clients_are_left_to_the_shared_script(self):
        for kind in ("robot", "mujoco"):
            self.assertFalse(names(kind) & {"visionserve", "vlaserve", "ollama"}, kind)

    def test_the_pins_are_those_of_every_release_file(self):
        text = (REQUIREMENTS / "mujoco.txt").read_text()
        for distro in ("humble", "jazzy"):
            pins = release(distro)
            for line in (f"numpy=={pins['NUMPY_PIN']}", f"scipy<{pins['SCIPY_PIN']}",
                         f"setuptools<{pins['SETUPTOOLS_PIN']}"):
                self.assertIn(line, text.splitlines(), distro)

    def test_the_api_list_caps_opentelemetry(self):
        # fastapi takes any newer opentelemetry-api; with 1.46 every request ends in a TypeError (HTTP 500)
        lines = (REQUIREMENTS / "robot.txt").read_text().splitlines()
        self.assertIn("opentelemetry-api>=1.44,<1.46", lines)

    def test_no_script_holds_a_list_or_a_setup_of_its_own(self):
        scripts = ROOT / "sim" / "scripts"
        for name in ("setup_api.sh", "setup_mujoco.sh"):
            self.assertFalse((scripts / name).exists(), name)
        install = (scripts / "install_pkgs.sh").read_text()
        for word in ("trimesh>=", "fastapi \"uvicorn"):
            self.assertNotIn(word, install)


if __name__ == "__main__":
    unittest.main()

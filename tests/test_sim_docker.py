"""The sim's docker files agree with each other and do not collide with kcare_sim (no docker, no network needed)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import re
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1] / "sim"
ROS = SIM / "docker" / "ros"
RELEASES = ("humble", "jazzy")
REQUIRED = ("ROS_DISTRO", "BASE_FROM", "NUMPY_PIN", "RUN_DOMAIN_ID", "SCENE_PORT", "MATRIX_DOMAIN_ID", "MATRIX_PORT", "ASSUMED")


def read_env(path: Path) -> dict:
    """KEY=value lines of an env file; comments and blank lines are skipped."""
    out = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            out[key.strip()] = value.strip()
    return out


def code_lines(path: Path) -> str:
    """The file without comment lines (names inside comments may point at kcare_sim)."""
    return "\n".join(l for l in path.read_text().splitlines() if not l.lstrip().startswith("#"))


class ReleaseFiles(unittest.TestCase):
    def test_each_release_has_its_files_and_required_keys(self):
        for distro in RELEASES:
            env = read_env(ROS / f"{distro}.env")
            self.assertTrue((ROS / f"{distro}.apt").exists(), distro)
            for key in REQUIRED:
                self.assertIn(key, env, f"{distro}.env lacks {key}")
            self.assertEqual(env["ROS_DISTRO"], distro)
            self.assertEqual(env["BASE_FROM"], f"ros:{distro}-ros-base")

    def test_assumed_keys_are_real_keys(self):
        for distro in RELEASES:
            env = read_env(ROS / f"{distro}.env")
            for key in filter(None, env["ASSUMED"].split(",")):
                self.assertIn(key, env, f"{distro}.env: ASSUMED names {key}, which is not a key")


class NoCollisionWithKcareSim(unittest.TestCase):
    def test_domains_and_ports_are_unique_and_not_reserved(self):
        reserved = read_env(ROS / "reserved.txt")
        bad_domains = set(reserved["RESERVED_DOMAINS"].split(","))
        bad_ports = set(reserved["RESERVED_PORTS"].split(","))
        domains, ports = [], []
        for distro in RELEASES:
            env = read_env(ROS / f"{distro}.env")
            domains += [env["RUN_DOMAIN_ID"], env["MATRIX_DOMAIN_ID"]]
            ports += [env["SCENE_PORT"], env["MATRIX_PORT"]]   # SCENE_PORT: the scene server behind the API
        self.assertEqual(len(domains), len(set(domains)), "a ROS domain id is used twice")
        self.assertEqual(len(ports), len(set(ports)), "a port is used twice")
        self.assertFalse(set(domains) & bad_domains, f"domain taken by kcare_sim: {set(domains) & bad_domains}")
        self.assertFalse(set(ports) & bad_ports, f"port taken by kcare_sim: {set(ports) & bad_ports}")


class Names(unittest.TestCase):
    def test_images_and_container_are_ours_not_kcare(self):
        for path in (SIM / "docker" / "Dockerfile", SIM / "docker-compose.yml", SIM / "docker-compose.gpu.yml"):
            self.assertNotIn("kcare", code_lines(path).lower(), f"{path.name} uses a kcare name outside comments")
        compose = code_lines(SIM / "docker-compose.yml")
        self.assertIn("image: aiworker:${ROS_DISTRO", compose)  # the one image: aiworker:<distro>
        self.assertIn("aiworker_${ROS_DISTRO", compose)  # the container: aiworker_<distro>
        self.assertNotIn("aiworker_sim_", compose)

    def test_compose_has_no_machine_specific_path(self):
        for name in ("docker-compose.yml", "docker-compose.gpu.yml"):
            compose = code_lines(SIM / name)
            self.assertIsNone(re.search(r"/media/|/home/|/mnt/", compose), f"a machine-specific path is in {name}")

    def test_every_apt_package_line_is_a_package_name(self):
        for name in ("common.apt", "humble.apt", "jazzy.apt"):
            for line in code_lines(ROS / name).splitlines():
                if line.strip():
                    self.assertRegex(line.strip(), r"^[a-z0-9@_.+-]*(@ROS_DISTRO@)?[a-z0-9_.+-]*$", f"{name}: {line!r}")


if __name__ == "__main__":
    unittest.main()

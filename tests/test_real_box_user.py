"""The robot PC's own container is started again when its user is root (the image names it), refused for a normal user."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import tempfile
import unittest
from pathlib import Path

BOX = Path(__file__).resolve().parents[1] / "sim" / "scripts" / "real_box.sh"


class ContainerUser(unittest.TestCase):
    def box(self, user: str):
        """Run real_box.sh with a fake docker whose container exists with this Config.User; (exit code, docker calls)."""
        with tempfile.TemporaryDirectory() as tmp:
            docker, log = Path(tmp) / "docker", Path(tmp) / "log"
            docker.write_text(f'#!/bin/bash\necho "$*" >> {log}\ncase "$*" in *Config.User*) echo "{user}";; esac\n')
            docker.chmod(0o755)
            done = subprocess.run(["bash", str(BOX), "/w"], env={"PATH": "/usr/bin:/bin", "DOCKER": str(docker)},
                                  capture_output=True, text=True)
            return done.returncode, log.read_text()

    def test_no_user_and_root_are_started(self):
        for user in ("", "root", "0", "0:0"):
            with self.subTest(user=user):
                code, calls = self.box(user)
                self.assertEqual(code, 0)
                self.assertIn("start aiworker_jazzy", calls)

    def test_a_normal_user_is_refused(self):
        code, calls = self.box("1000:1000")
        self.assertNotEqual(code, 0)
        self.assertNotIn("start aiworker_jazzy", calls)


if __name__ == "__main__":
    unittest.main()

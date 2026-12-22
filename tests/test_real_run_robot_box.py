"""`make run` of the REAL robot on the robot PC: our own container from the image of the robot's one. A fake docker only."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # the fakes of the host-mode tests, also under `-m unittest tests.<module>`
from test_real_run_host import Fakes, ROOT, needs_body, probe, run_make, script  # noqa: E402

BOX = ROOT / "sim" / "scripts" / "real_box.sh"


class RobotPc:
    """A fake docker that records its calls and has only the containers named in `have`."""

    def __init__(self, tmp: str, have: str, label: str = ""):
        self.log = Path(tmp) / "docker.log"
        body = f'''echo "$*" >> {self.log}
if [ "$1 $2" = "container inspect" ]; then
  name="${{@: -1}}"
  case " {have} " in *" $name "*) ;; *) exit 1;; esac
  case "$*" in *aiworker.runner*) echo "{label}";; *Config.Image*) echo robotis/ai-worker:9.9;; esac
fi
'''
        self.docker = script(Path(tmp) / "docker_robot", body)

    def calls(self) -> str:
        return self.log.read_text() if self.log.exists() else ""


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        self.f = Fakes(self.tmp)

    def box(self, pc: RobotPc) -> None:
        subprocess.run(["bash", str(BOX), "/w"], env={"PATH": "/usr/bin:/bin", "DOCKER": pc.docker}, check=True,
                       capture_output=True, text=True)


class Probe(Base):
    def test_the_robot_container_means_robot(self):
        pc = RobotPc(self.tmp, "ai_worker")
        self.assertTrue(probe(DOCKER=pc.docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain).startswith("robot "))

    def test_our_container_made_on_the_robot_stays_robot(self):
        pc = RobotPc(self.tmp, "ai_worker aiworker_jazzy", label="robot")
        self.assertTrue(probe(DOCKER=pc.docker).startswith("robot "))

    def test_a_lab_container_is_still_container(self):
        pc = RobotPc(self.tmp, "aiworker_jazzy")
        self.assertTrue(probe(DOCKER=pc.docker).startswith("container "))


class Box(Base):
    def test_it_is_made_from_the_robot_image_and_the_robot_container_is_not_touched(self):
        pc = RobotPc(self.tmp, "ai_worker")
        self.box(pc)
        run = [line for line in pc.calls().splitlines() if line.startswith("run ")][0]
        for word in ("--name aiworker_jazzy", "aiworker.runner=robot", "--net host", "--restart no", "-v /w:/w",
                     "robotis/ai-worker:9.9"):
            self.assertIn(word, run)
        self.assertNotIn("--privileged", run)
        for verb in ("stop ai_worker", "rm ai_worker", "restart ai_worker", "start ai_worker", "exec ai_worker"):
            self.assertNotIn(verb, pc.calls())

    def test_an_existing_one_is_only_started(self):
        pc = RobotPc(self.tmp, "ai_worker aiworker_jazzy", label="robot")
        self.box(pc)
        self.assertIn("start aiworker_jazzy", pc.calls())
        self.assertNotIn("run -d", pc.calls())


@needs_body
class Make(Base):
    def run_on_robot(self, goal: str, **given: str):
        pc = RobotPc(self.tmp, "ai_worker")
        return run_make(goal, DOCKER=pc.docker, ROS_SETUP=self.f.missing_setup, PY=self.f.py_plain, **given)

    def test_run_makes_the_box_then_runs_inside_it_with_the_local_router(self):
        result = self.run_on_robot("run")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertIn("runner=robot", out.splitlines()[0])
        self.assertIn("router tcp/127.0.0.1:7447", out.splitlines()[0])
        self.assertLess(out.index("real_box.sh"), out.index("run_real.sh start"))
        self.assertIn("exec -w %s aiworker_jazzy env RUN_OUT=%s/sim/out/robot_pc REAL_RUNNER=host" % (ROOT, ROOT), out)

    def test_a_given_endpoint_wins(self):
        out = self.run_on_robot("run", REAL_ZENOH_ENDPOINT="tcp/10.0.0.1:7447").stdout
        self.assertIn("router tcp/10.0.0.1:7447", out.splitlines()[0])

    def test_status_makes_nothing(self):
        self.assertNotIn("real_box.sh", self.run_on_robot("status").stdout)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""robot_body's shared behaviour suite on the LIVE AI Worker Isaac service (in the container, with issac_venv).

    live_suite.py --port 8132          # env as the live service: ISSAC_OUT, SCENE_MANIFEST_DIR; PYTHONPATH = repo, robot_body

It builds exactly what `make run SIM=issac` serves (scene_server.build_door, backend issac), serves HTTP on --port
and runs the scenarios from a second thread while the main thread keeps the engine. The faults of the scenarios are
injected into the driver, which only this process can do: that is why the suite is not run over HTTP (tests/live_smoke.py
--url does the HTTP side against a running service). Writes $ISSAC_OUT/behaviour.json; exit 1 on a failed scenario.
"""
import argparse
import logging
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOINT = "arm_l_joint7"  # as tests/behaviour: the wrist roll is free whatever the arm rests on


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, required=True, help="loopback port the service answers on meanwhile")
    port = parser.parse_args(argv).port
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    os.environ.update(BACKEND="issac", MOTION="1", ROBOT="ffw_bg2")  # before scene_server reads its settings
    sys.path[:0] = [str(ROOT / "sim" / "scripts"), str(ROOT)]
    import scene_server
    from robot_body.unified.isaac.check import run_live_suite

    door = scene_server.build_door(port=port)
    code = 1  # until the scenarios have passed
    try:
        door.start()
        door.api.driver.ready_pose["lift_joint"] = 0.0  # hands clear of the bench, as in the MuJoCo behaviour test
        report = run_live_suite(door.api, "arm", joint=JOINT)
        code = 1 if report["failed"] else 0
    except Exception as err:
        traceback.print_exc()
        print("FAILED live suite: %s" % err, flush=True)
    finally:
        door.close()
        door.api.driver.exit_code = code  # closing Isaac ENDS the process, with this status
        door.api.close()
    return code


if __name__ == "__main__":
    sys.exit(main())

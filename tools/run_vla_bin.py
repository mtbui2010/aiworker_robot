"""Run the `vla_bin` skill from a terminal, inside the container of the real robot service (it needs rclpy).

    docker exec -w /workdir/aiworker_robot aiworker_jazzy bash -c 'source /opt/ros/jazzy/setup.bash; \
      RMW_IMPLEMENTATION=rmw_zenoh_cpp ROS_DOMAIN_ID=30 ZENOH_CONFIG_OVERRIDE=... \
      /venv/aiworker_venv/bin/python tools/run_vla_bin.py --dry-run --seconds 8'

Dry run reads the cameras and the joints, asks the server and sends NOTHING. Without --dry-run the arms move (the service must be
armed, someone holds the E-STOP). The server is the one of AIWORKER_VLASERVE_URL (default http://127.0.0.1:11450).
`--save-frames DIR` writes the three frames the policy gets (a check of the image order and the turn).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aiworker_robot.skills import vla_bin  # noqa: E402


def save_frames(folder):
    """Write one set of frames the policy would get, as PNG files, and the state."""
    import cv2  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415
    io = vla_bin.robot_io()
    observation = io.read()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in observation['images'].items():
        cv2.imwrite(str(folder / ('%s.png' % name)), cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR))
    print('state', np.round(observation['state'], 3).tolist())
    print('frames written to', folder, {name: list(frame.shape) for name, frame in observation['images'].items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--inputs', default=vla_bin.PROMPT, help='the prompt (only the trained one is accepted)')
    parser.add_argument('--seconds', type=float, default=10.0)
    parser.add_argument('--dry-run', action='store_true', help='read and ask the policy, send nothing')
    parser.add_argument('--save-frames', metavar='DIR', help='only write the frames the policy gets, then exit')
    args = parser.parse_args()
    if args.save_frames:
        save_frames(args.save_frames)
        return 0
    result = vla_bin.vla_bin(None, inputs=args.inputs, execute=not args.dry_run, seconds=args.seconds)
    print(json.dumps(result, indent=1, default=str))
    return 0 if result.get('isdone') else 1


if __name__ == '__main__':
    sys.exit(main())

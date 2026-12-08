"""The isolated ROS environment of a SLAM run in the SG2 sim (job SL1): printed as shell lines for `eval`, or refused.

slam_toolbox must meet the sim's topics and nobody else's: above all never the real robot's (ROS domain 30 over Zenoh, 192.168.6.2).
robot_body's simros isolation gives the sim its own domain (40 + the profile's port slot: 41), loopback only and no Zenoh setting;
`assert_isolated` refuses anything else. `sim/scripts/run_slam.sh` runs `eval "$(python -m aiworker_robot.slam_env)"` before it starts
a single ROS process, so a SLAM run can only ever be on that domain. Needs robot_body with its `simros` package.

    python -m aiworker_robot.slam_env [PROFILE]     prints `unset ...` / `export ...` lines; exit 1 and the reason on stderr when refused
"""
import os
import shlex
import sys

from . import profile as facts

DEFAULT_PROFILE = 'ffw_sg2'


def isolated_environment(profile_name=DEFAULT_PROFILE, base_env=None, profile_dir=None):
    """The environment (a dict) the sim's own domain needs, from `base_env` (default os.environ); raises NotIsolated if it cannot be one."""
    from robot_body.simros import isolation  # noqa: PLC0415  (a robot_body without simros: ImportError, the run does not start)
    body = facts.load_body(profile_name, profile_dir)
    environment = isolation.isolation_env(body, base_env=dict(os.environ if base_env is None else base_env))
    isolation.assert_isolated(environment)  # the same check the sim's own bridge makes before rclpy starts
    return environment


def shell_lines(profile_name=DEFAULT_PROFILE, base_env=None, profile_dir=None):
    """`unset NAME` for every variable the isolation removes and `export NAME=value` for every one it sets or changes."""
    before = dict(os.environ if base_env is None else base_env)
    after = isolated_environment(profile_name, before, profile_dir)
    lines = ['unset %s' % name for name in sorted(set(before) - set(after))]
    lines += ['export %s=%s' % (name, shlex.quote(after[name])) for name in sorted(after) if before.get(name) != after[name]]
    return lines


def main(argv=None):
    words = list(sys.argv[1:] if argv is None else argv)
    try:
        lines = shell_lines(words[0] if words else DEFAULT_PROFILE)
    except Exception as err:  # noqa: BLE001  (anything that stops the isolation stops the run, with its reason)
        print('SLAM refused: %s: %s' % (type(err).__name__, err), file=sys.stderr)
        return 1
    print('\n'.join(lines))
    return 0


if __name__ == '__main__':
    sys.exit(main())

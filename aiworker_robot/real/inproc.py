"""The motion service INSIDE the API process: the same RealApi, safety layer and routes, no HTTP hop.

`AIWORKER_MOTION` picks how the skills reach it: `inproc` (default on the real robot) or `http` (default elsewhere: a
service of its own, as before). `AIWORKER_MOTION_ARGS` holds the service's command line words (sim/scripts/run_real.sh
gives the ones it would give `python -m aiworker_robot.real`). The service starts DISARMED, as it does on its own.
"""
import logging
import os
import shlex
import threading

from robot_body.skill.inproc import service_dispatch

from ..configs import real_pack
from ..profile import require_fact_tree_dict

MODE_VARIABLE = 'AIWORKER_MOTION'
ARGS_VARIABLE = 'AIWORKER_MOTION_ARGS'
MODES = ('inproc', 'http')
LOGGERS = ('aiworker_robot.real', 'robot_body.unified.service')  # the audit lines of the service (who armed, what moved)


def motion_mode(env=None):
    """'inproc' or 'http'; ValueError for another word."""
    env = os.environ if env is None else env
    word = str(env.get(MODE_VARIABLE, '')).strip().lower()
    if not word:  # not said: in process on the real robot, a service of its own elsewhere
        return 'inproc' if real_pack.real_mode(env) else 'http'
    if word not in MODES:
        raise ValueError('%s must be one of %s, got %r' % (MODE_VARIABLE, ', '.join(MODES), word))
    return word


def service_args(env=None):
    """The words for the service's parser; ValueError when a non-real process names no link (it would open the robot)."""
    from .__main__ import SIM_KINEMATICS  # noqa: PLC0415  (the factory the real run names)

    env = os.environ if env is None else env
    words = shlex.split(env.get(ARGS_VARIABLE, ''))
    if '--link' not in words and not real_pack.real_mode(env):
        raise ValueError('%s=inproc without AIWORKER_REAL_ROBOT=1 needs --link in %s' % (MODE_VARIABLE, ARGS_VARIABLE))
    if '--kinematics' not in words:  # without it there are no straight lines
        words += ['--kinematics', SIM_KINEMATICS]
    return words + ['--port', '0']  # no port of its own: the socket is closed right after the start


def _log_to_stderr():
    """Show the service's INFO lines in the API's log, as the service's own process does."""
    for name in LOGGERS:
        logger = logging.getLogger(name)
        if not logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)


class InProcessMotion:
    """The running service of this process: `dispatch` for the clients, `stop_now` and `close` for the launcher."""

    def __init__(self, api, service):
        self.api, self.service = api, service
        self.dispatch = service_dispatch(service)

    def stop_now(self):
        """Disarm (cancels the goals and halts the base) without blocking the caller: safe from a signal handler."""
        worker = threading.Thread(target=self.api.disarm, daemon=True, name='motion-disarm')
        worker.start()
        return worker

    def close(self):
        """Cancel what runs, disarm and close the link."""
        self.service.close()
        self.api.close()


def start(env=None):
    """Build the service from the environment; the errors of `python -m aiworker_robot.real` stop the start."""
    from .__main__ import build, parse_args  # noqa: PLC0415

    words = service_args(env)
    require_fact_tree_dict()  # an old robot_body is one clear sentence, not a traceback
    _log_to_stderr()
    api, service = build(parse_args(words))
    service._server.server_close()  # RobotService binds when it is made: here nothing may listen
    return InProcessMotion(api, service)

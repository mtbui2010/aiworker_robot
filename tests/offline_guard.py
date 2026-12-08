"""No test may reach a running sim or service. `import offline_guard` is the first import of every test module
(test_offline_guard.py checks it); importing it is enough.

1. The service address variables point at a dead port; child processes inherit them. A test with its own server
   sets the variable itself, as before.
2. In this process a TCP connect goes through only to a loopback port that this process has itself bound (its fake
   servers, and the free ports it picked for the servers it starts). Anything else is refused like a closed port.

Child processes get (1) only; so do C libraries that open sockets themselves.

It also gives the saved e-stop latch a temporary folder: no test reads or writes the one of a checkout's sim/out.
"""
import atexit
import errno
import os
import shutil
import socket
import tempfile

DEAD_URL = 'http://127.0.0.1:1'  # nothing listens on port 1
# every variable that tells the skills or robot_agent where a service is
SERVICE_ENV = {'AIWORKER_SCENE_URL': DEAD_URL, 'OLLAMA_URL': DEAD_URL}
# D1: the SG2 is the default robot of the repo, and most tests were written when the default was the BG2: they run as the BG2
# by naming it (ROBOT for the Makefile, run_scene.sh and site.py; AIWORKER_PROFILE for the skills). tests/test_sg2_default.py
# removes both to test the defaults themselves.
LEGACY_ROBOT_ENV = {'ROBOT': 'ffw_bg2', 'AIWORKER_PROFILE': 'ffw_bg2'}
LOOPBACK_NAMES = ('', 'localhost', '0.0.0.0', '::', '::1')

_own_ports = set()  # TCP ports bound by this process
_real_bind = socket.socket.bind
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


def _is_tcp(sock):
    return sock.family in (socket.AF_INET, socket.AF_INET6) and sock.type == socket.SOCK_STREAM


def is_allowed(address):
    """True when (host, port, ...) is a loopback port this process bound."""
    host, port = address[0], address[1]
    loopback = host in LOOPBACK_NAMES or host.startswith(('127.', '::ffff:127.'))
    return loopback and port in _own_ports


def _refusal(address):
    return ConnectionRefusedError(errno.ECONNREFUSED, 'Connection refused: %s:%s blocked by the test guard '
                                  '(tests/offline_guard.py)' % (address[0], address[1]))


def guarded_bind(sock, address):
    _real_bind(sock, address)
    if _is_tcp(sock):
        _own_ports.add(sock.getsockname()[1])  # the real number, also when port 0 was asked


def guarded_connect(sock, address):
    if _is_tcp(sock) and not is_allowed(address):
        raise _refusal(address)
    return _real_connect(sock, address)


def guarded_connect_ex(sock, address):
    if _is_tcp(sock) and not is_allowed(address):
        return errno.ECONNREFUSED  # connect_ex reports, it does not raise
    return _real_connect_ex(sock, address)


def install():
    """Redirect the service variables and guard the sockets of this process."""
    os.environ.update(SERVICE_ENV)  # overrides the shell: a value there may name a live sim
    os.environ.update(LEGACY_ROBOT_ENV)  # D1: the older tests were written for the BG2; the SG2 default has its own tests
    latch_folder = tempfile.mkdtemp(prefix='aiworker_test_latch_')  # inherited by the servers the tests start
    os.environ['ROBOT_LATCH_DIR'] = latch_folder
    atexit.register(shutil.rmtree, latch_folder, ignore_errors=True)
    socket.socket.bind = guarded_bind
    socket.socket.connect = guarded_connect
    socket.socket.connect_ex = guarded_connect_ex


install()

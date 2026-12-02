"""Skills that talk to the MuJoCo scene server (sim/scripts/scene_server.py); stdlib only.

Each skill is `skill(node, **params) -> {'isdone': bool, 'msg': str, ...}` as robot_agent expects.
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_SCENE_URL = 'http://127.0.0.1:9011'  # SCENE_PORT of the humble release (sim/docker/ros/humble.env)
TIMEOUT_S = 10  # a render can take a few seconds on a busy GPU


def scene_url():
    """Base URL of the scene server; AIWORKER_SCENE_URL overrides the default."""
    return os.environ.get('AIWORKER_SCENE_URL', DEFAULT_SCENE_URL).rstrip('/')


def _call(path, method='GET'):
    """Send one request to the scene server and return the decoded JSON body."""
    data = b'{}' if method == 'POST' else None  # the scene server reads a JSON body on POST
    request = urllib.request.Request(scene_url() + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.loads(response.read().decode('utf-8'))


def _fail(msg):
    """The failure result shape (the core maps the text to a failure code)."""
    return {'isdone': False, 'msg': msg}


def scene_info(node=None, **params):
    """Read the scene: its name, cameras and graspable items."""
    try:
        info = _call('/scene')
    except (urllib.error.URLError, OSError, ValueError) as exc:  # down, refused, timeout, bad JSON
        return _fail('scene server not reachable at %s: %s' % (scene_url(), exc))
    return dict(info, isdone=True, msg='scene %s' % info.get('scene', '?'))


def look(node=None, camera='head_cam', **params):
    """Render one camera and report the image size (the picture itself is read via the camera API)."""
    try:
        frame = _call('/camera/%s' % camera, method='POST')
    except urllib.error.HTTPError as exc:  # the server answers 404 for an unknown camera
        return _fail('camera %s: %s' % (camera, exc))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return _fail('scene server not reachable at %s: %s' % (scene_url(), exc))
    return {'isdone': True, 'msg': 'looked through %s' % camera, 'camera': camera,
            'width': frame.get('width'), 'height': frame.get('height')}

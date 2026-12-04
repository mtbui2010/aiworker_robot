"""Skills that talk to the MuJoCo scene server (sim/scripts/scene_server.py); stdlib only.

Each skill is `skill(node, **params) -> {'isdone': bool, 'msg': str, ...}` as robot_agent expects.
"""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from aiworker_robot.skills._rgbd import decode_depth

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


def _error_text(exc):
    """The server's own reason of an HTTP refusal ({'error': ...}), else the status line."""
    try:
        reason = json.loads(exc.read().decode('utf-8'))['error']
    except (OSError, ValueError, KeyError, TypeError):
        reason = exc.reason
    return 'HTTP %s: %s' % (exc.code, reason)


def rgbd_shot(node=None, camera='head_cam', **params):
    """One RGB-D shot of `camera` (not a plan step); never raises.

    On success: {'isdone': True, 'msg', 'camera', 'width', 'height', 'sim_time', 'frame', 'rgb_jpeg' (bytes),
    'depth_m' (array of floats, row-major, 0 = nothing), 'intrinsics', 'camera_pose'}. A pixel becomes a base-frame
    point with _rgbd.back_project(u, v, _rgbd.depth_at(shot, u, v), shot['intrinsics'], shot['camera_pose'])."""
    try:
        body = _call('/rgbd?camera=%s' % urllib.parse.quote(camera))
        shot = {key: body[key] for key in
                ('camera', 'width', 'height', 'sim_time', 'frame', 'intrinsics', 'camera_pose')}
        shot['rgb_jpeg'] = base64.b64decode(body['rgb'])
        shot['depth_m'] = decode_depth(body['depth'], body['width'], body['height'])
    except urllib.error.HTTPError as exc:  # unknown camera, lost camera, or a backend without depth
        return _fail('camera %s: %s' % (camera, _error_text(exc)))
    except (urllib.error.URLError, OSError) as exc:
        return _fail('scene server not reachable at %s: %s' % (scene_url(), exc))
    except (ValueError, KeyError, TypeError) as exc:  # a reply that is not what docs/api.md describes
        return _fail('camera %s: bad RGB-D reply: %s' % (camera, exc))
    return dict(shot, isdone=True, msg='RGB-D of %s' % camera)

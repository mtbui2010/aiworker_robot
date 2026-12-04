"""Skills that talk to the MuJoCo scene server (sim/scripts/scene_server.py), through the shared skill client.

Each skill is `skill(node, **params) -> {'isdone', 'ok', 'code', 'msg', ...}` as robot_agent expects.
"""
import base64
import urllib.parse

from aiworker_robot.skills._rgbd import decode_depth

from ._common import fail, skill
from ._motion_client import (DEFAULT_SCENE_URL, MotionClient, MotionError,  # noqa: F401  (the address and
                             scene_url)  # its default: also read from here)

# an HTTP refusal of GET /rgbd -> failure code; any other one is a fault of the server or the camera
RGBD_REFUSALS = {404: 'absent', 501: 'unsupported'}  # no such camera; this backend has no depth
SHOT_KEYS = ('camera', 'width', 'height', 'sim_time', 'frame', 'intrinsics', 'camera_pose')


def _client():
    """The scene routes' own words: this server also answers with motion off."""
    return MotionClient(noun='scene server', hint_404='')


@skill
def scene_info(node=None, **params):
    """Read the scene: its name, cameras and graspable items."""
    client = _client()
    try:
        info = client.fetch('/scene')  # any object will do
    except MotionError as exc:  # down, refused, timeout, bad reply
        return fail('hw_fault', str(exc))
    return dict(info, isdone=True, msg='scene %s' % info.get('scene', '?'))


@skill
def look(node=None, camera='head_cam', **params):
    """Render one camera and report the image size (the picture itself is read via the camera API)."""
    client = _client()
    try:
        frame = client.fetch('/camera/%s' % camera, {})  # the server reads a JSON body
    except MotionError as exc:
        if exc.status is None:  # no answer at all
            return fail('hw_fault', str(exc))
        # the server answers 404 for an unknown camera; the cause holds the HTTP line
        return fail('absent' if exc.status == 404 else 'hw_fault', 'camera %s: %s' % (camera, exc.__cause__))
    return {'isdone': True, 'msg': 'looked through %s' % camera, 'camera': camera,
            'width': frame.get('width'), 'height': frame.get('height')}


@skill
def rgbd_shot(node=None, camera='head_cam', **params):
    """One RGB-D shot of `camera` (not a plan step); never raises.

    On success: {'isdone': True, 'msg', 'camera', 'width', 'height', 'sim_time', 'frame', 'rgb_jpeg' (bytes),
    'depth_m' (array of floats, row-major, 0 = nothing), 'intrinsics', 'camera_pose'}. A pixel becomes a base-frame
    point with _rgbd.back_project(u, v, _rgbd.depth_at(shot, u, v), shot['intrinsics'], shot['camera_pose'])."""
    client = _client()
    try:
        body = client.fetch('/rgbd?camera=%s' % urllib.parse.quote(camera))
        shot = {key: body[key] for key in SHOT_KEYS}
        shot['rgb_jpeg'] = base64.b64decode(body['rgb'])
        shot['depth_m'] = decode_depth(body['depth'], body['width'], body['height'])
    except MotionError as exc:
        if exc.status is None:  # no answer at all
            return fail('hw_fault', str(exc))
        refusal = 'camera %s: HTTP %s: %s' % (camera, exc.status, exc.reason)  # the server's own words
        return fail(RGBD_REFUSALS.get(exc.status, 'hw_fault'), refusal)
    except (ValueError, KeyError, TypeError) as exc:  # a reply that is not what docs/api.md describes
        return fail('perception_unavailable', 'camera %s: bad RGB-D reply: %s' % (camera, exc))
    return dict(shot, isdone=True, msg='RGB-D of %s' % camera)

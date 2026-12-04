"""Skills that talk to the MuJoCo scene server (sim/scripts/scene_server.py), through the shared skill client.

Each skill is `skill(node, **params) -> {'isdone', 'ok', 'code', 'msg', ...}` as robot_agent expects.
"""
from ._common import fail, skill
from ._motion_client import MotionClient, MotionError, scene_url  # noqa: F401  (scene_url: also read from here)


def _client():
    """The scene routes' own words: this server also answers with motion off."""
    return MotionClient(noun='scene server', hint_404='')


@skill
def scene_info(node=None, **params):
    """Read the scene: its name, cameras and graspable items."""
    client = _client()
    try:
        info = client._expect(client._request('/scene'), ())  # any object will do
    except MotionError as exc:  # down, refused, timeout, bad reply
        return fail('hw_fault', str(exc))
    return dict(info, isdone=True, msg='scene %s' % info.get('scene', '?'))


@skill
def look(node=None, camera='head_cam', **params):
    """Render one camera and report the image size (the picture itself is read via the camera API)."""
    client = _client()
    try:
        frame = client._expect(client._request('/camera/%s' % camera, {}), ())  # the server reads a JSON body
    except MotionError as exc:
        if exc.status is None:  # no answer at all
            return fail('hw_fault', str(exc))
        # the server answers 404 for an unknown camera; the cause holds the HTTP line
        return fail('absent' if exc.status == 404 else 'hw_fault', 'camera %s: %s' % (camera, exc.__cause__))
    return {'isdone': True, 'msg': 'looked through %s' % camera, 'camera': camera,
            'width': frame.get('width'), 'height': frame.get('height')}

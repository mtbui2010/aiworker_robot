"""MotionClient: the motion routes of the scene server (robot_body HttpDoor with `motion=`); stdlib only.

Units on the wire: rad, m, quaternion (x, y, z, w), frame "base". A move blocks until the robot is done;
a move the robot could not finish is a result with success false, anything else that goes wrong is MotionError.
"""
import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from .scene import scene_url

READ_TIMEOUT_S = 10  # joint state and tool pose answer at once
MOVE_TIMEOUT_S = 180  # a slow move over a long way (lift 0.5 m at speed_scale 0.1 takes 100 s)
RESULT_KEYS = ('success', 'status', 'message', 'final')  # what a move reply must carry


class MotionError(RuntimeError):
    """The motion server could not be asked, refused the request or answered nonsense."""


class JointState(dict):
    """{joint name: position}. `commands` = {joint: commanded target} of the joints at rest; None = not reported."""

    def __init__(self, joints, commands=None):
        super().__init__(joints)
        self.commands = commands


class MotionClient:
    def __init__(self, url=None, read_timeout_s=READ_TIMEOUT_S, move_timeout_s=MOVE_TIMEOUT_S):
        self.url = (url or scene_url()).rstrip('/')  # same server as the scene and cameras
        self.read_timeout_s, self.move_timeout_s = read_timeout_s, move_timeout_s

    def joint_state(self):
        """JointState: {joint name: position} in rad or m, with the commands when the server has them."""
        reply = self._expect(self._request('/joint_states'), ('joints',))
        return JointState(reply['joints'], reply.get('commands'))

    def tool_pose(self, arm):
        """{'position': [x, y, z], 'quaternion': [x, y, z, w]} of one arm's tool in the base frame."""
        path = '/tool_pose?' + urllib.parse.urlencode({'arm': arm})
        return self._expect(self._request(path), ('position', 'quaternion'))

    def move_joints(self, targets, speed_scale=1.0):
        """Move the named joints to their targets; returns {success, status, message, final}."""
        body = {'targets': dict(targets), 'speed_scale': speed_scale}
        return self._expect(self._request('/move_joints', body), RESULT_KEYS)

    def move_cartesian(self, arm, position, quaternion, speed_scale=1.0):
        """Move one tool to a pose on a straight line; same result shape as move_joints."""
        body = {'arm': arm, 'position': list(position), 'quaternion': list(quaternion),
                'speed_scale': speed_scale}
        return self._expect(self._request('/move_cartesian', body), RESULT_KEYS)

    def _request(self, path, body=None):
        """GET `path`, or POST `body` as JSON; returns the decoded reply."""
        timeout = self.read_timeout_s if body is None else self.move_timeout_s
        try:
            # allow_nan=False: a NaN target must never leave this process
            data = None if body is None else json.dumps(body, allow_nan=False).encode()
            # the door refuses a command without the JSON content type
            request = urllib.request.Request(self.url + path, data=data,
                                             headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:  # the server refused: pass on its words
            # 404 = the server has no motion routes: say which switch adds them
            hint = ' (is the scene server running with MOTION=1?)' if exc.code == 404 else ''
            raise MotionError('%s refused (%d): %s%s' % (path, exc.code, _error_text(exc), hint)) from exc
        except socket.timeout as exc:  # sent, but no answer: the move is not known to be over
            raise MotionError('no reply from %s%s in %g s; the robot may still be moving'
                              % (self.url, path, timeout)) from exc
        except (OSError, http.client.HTTPException) as exc:  # down, refused, cut off
            raise MotionError('motion server not reachable at %s: %s' % (self.url, exc)) from exc
        except ValueError as exc:  # a bad URL, a NaN to send, or a reply that is not JSON
            raise MotionError('%s: bad request or reply: %s' % (path, exc)) from exc

    @staticmethod
    def _expect(reply, keys):
        """The reply, if it is an object with every key; else MotionError."""
        if not isinstance(reply, dict) or any(key not in reply for key in keys):
            raise MotionError('unexpected reply from the motion server: %.200r' % (reply,))
        return reply


def _error_text(exc):
    """The "error" field of an error reply, else the HTTP reason."""
    try:
        return json.loads(exc.read().decode('utf-8'))['error']
    except (OSError, ValueError, KeyError, TypeError):
        return exc.reason

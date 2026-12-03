"""The old motion routes of the scene server, answered by the unified robot API (aiworker_robot/service.py).

GET /joint_states, /tool_pose and POST /move_joints, /move_cartesian keep their shapes (robot_body's
motion_routes): 19 joint names with the two finger joints in rad, replies {success, status, message, final}.
Nothing is decided here: limits, busy, timeout, cancel and estop are the API's, and `status`/`code` are its words.
  - /move_joints: finger joint targets become gripper widths; arm joints move first, then each gripper, and the
    first command that fails ends the request;
  - bad input (unknown name, over a limit) is a ValueError, which the route answers with 400;
  - a close that stops on something is success with `blocked` true.
"""
SLACK = 0.002  # rad: the rounding the API also accepts just past a limit
CALLER = 'legacy-route'  # how these commands show in the service log


class MotionProvider:
    def __init__(self, api):
        self.api = api
        capabilities = api.declaration.capabilities
        self.joints = capabilities['joints']['joints']
        self.tools = capabilities['joints']['tools']
        self.groups = capabilities['joints']['groups']
        grippers = capabilities.get('gripper', {}).get('grippers', {})
        self.fingers = {spec['joint']: (name, spec) for name, spec in grippers.items()}  # by finger joint

    # ----- gripper units -----
    @staticmethod
    def _angle(spec, width):
        """The finger joint value (rad) of an opening in m."""
        return spec['joint_closed'] + (spec['joint_open'] - spec['joint_closed']) * width / spec['max_width']

    @staticmethod
    def _width(finger, spec, angle):
        """The opening in m of a finger joint value; ValueError outside its range."""
        low, high = sorted((spec['joint_open'], spec['joint_closed']))
        if not low - SLACK <= angle <= high + SLACK:
            raise ValueError('%s: %g is outside its limits %g..%g' % (finger, angle, low, high))
        share = (angle - spec['joint_closed']) / (spec['joint_open'] - spec['joint_closed'])
        return min(max(share, 0.0), 1.0) * spec['max_width']

    # ----- reads -----
    def joint_state(self):
        """{joint: position}, the finger joints included."""
        state = self.api.state()
        positions = dict(state['joints'])
        for finger, (name, spec) in self.fingers.items():
            positions[finger] = self._angle(spec, state['gripper'][name]['width'])
        return positions

    def joint_commands(self):
        """{joint: commanded target} of the joints no running command moves, or None when not known."""
        read = getattr(self.api.driver, 'commands', None)
        if read is None:
            return None
        busy = set()
        for part in self.api.busy_parts():
            kind, name = part.split(':', 1)
            busy.add(name if kind == 'joint' else self.api.declaration.capabilities['gripper']['grippers'][name]['joint'])
        return {name: value for name, value in read().items() if name not in busy}

    def _tool(self, arm):
        if arm not in self.tools:
            raise ValueError('unknown arm %r (known: %s)' % (arm, ', '.join(sorted(self.tools))))
        return arm

    def tool_pose(self, arm):
        pose = self.api.driver.tool_pose(self._tool(arm), self.api.state()['joints'])
        return {'position': list(pose.position), 'quaternion': list(pose.quaternion)}

    # ----- moves -----
    def move_joints(self, targets, speed_scale):
        if not targets:
            raise ValueError('targets is empty')
        unknown = sorted(set(targets) - set(self.joints) - set(self.fingers))
        if unknown:
            raise ValueError('unknown joint(s): %s' % ', '.join(unknown))
        # every finger value is checked before anything is sent; the API checks the joints itself
        grippers = [('gripper', 'move', {'name': self.fingers[finger][0], 'speed_scale': speed_scale,
                                         'width': self._width(finger, self.fingers[finger][1], value)})
                    for finger, value in targets.items() if finger in self.fingers]
        arms = {name: value for name, value in targets.items() if name in self.joints}
        commands = [('joints', 'move', {'targets': arms, 'speed_scale': speed_scale})] if arms else []
        return self._run(commands + grippers, tuple(targets), bad_input=True)

    def move_cartesian(self, arm, position, quaternion, speed_scale):
        params = {'arm': self._tool(arm), 'position': list(position), 'quaternion': list(quaternion),
                  'speed_scale': speed_scale}
        return self._run([('joints', 'move_linear', params)], tuple(self.groups[arm]), bad_input=False)

    def _run(self, commands, moved, bad_input):
        """Run the commands in order and put their Results together as one old-style reply."""
        final, blocked = {}, False
        for capability, command, params in commands:
            result = self.api.command(capability, command, params, caller=CALLER)
            if result.status == 'rejected' and (bad_input or result.code != 'unreachable'):
                raise ValueError(result.msg)
            final.update(self._final(result.final))
            blocked = blocked or bool(result.data.get('blocked'))
            if not result.ok:
                status = 'unreachable' if result.status == 'rejected' else result.status
                return self._reply(False, status, result.msg, result.code, final or self._now(moved))
        reply = self._reply(True, 'succeeded', 'ok', '', final)
        return dict(reply, blocked=True) if blocked else reply

    def _final(self, measured):
        """A Result's `final` in joint terms: a gripper width becomes its finger angle."""
        found = dict(measured)
        for finger, (name, spec) in self.fingers.items():
            if name in found:
                found[finger] = self._angle(spec, found.pop(name))
        return found

    def _now(self, names):
        state = self.joint_state()
        return {name: state[name] for name in names}

    @staticmethod
    def _reply(success, status, message, code, final):
        return {'success': success, 'status': status, 'message': message, 'code': code, 'final': final}

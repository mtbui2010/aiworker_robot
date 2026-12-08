"""Send one goal pose to Nav2 in the SG2 sim and say how near the base ended (job NV1).

    python -m aiworker_robot.nav.goal X Y YAW [--degrees] [--frame map] [--timeout 300]     (inside the sim container, domain 41)

X and Y are metres in the map frame (the saved map's frame: the scene's world frame, the robot starts at 0 0 facing +x), YAW radians
(or degrees with --degrees). It uses the NavigateToPose action of Nav2 (rclpy), prints Nav2's feedback every few seconds and ONE
final JSON line: Nav2's status, the pose of base_link in the map frame (tf, the pose AMCL believes), the error to the goal and
whether it is within 0.15 m and 0.2 rad. Exit 0 only when Nav2 succeeded AND the base is within both tolerances.

It publishes no velocity: Nav2's output goes to /nav_cmd_vel and the bridge (cmd_bridge.py) turns it into base-service moves. The base
moves only while the service is ARMED (POST /arm, an operator's act); this tool never arms it. The pure parts are tested without ROS.
"""
import argparse
import json
import math
import os
import sys
import time

XY_TOLERANCE_M = 0.15  # a goal counts as reached within this distance ...
YAW_TOLERANCE_RAD = 0.2  # ... and this heading error (the job's numbers)
MAX_COORDINATE_M = 100.0  # a goal further from the map origin than this is a typo, not a place
ACTION = '/navigate_to_pose'
FEEDBACK_EVERY_S = 3.0


def yaw_to_quaternion(yaw):
    """(x, y, z, w) of a rotation of `yaw` radians about the vertical axis."""
    return (0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0))


def quaternion_to_yaw(x, y, z, w):
    """The heading (rad, in (-pi, pi]) of a quaternion, about the vertical axis."""
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def wrap(angle):
    """The angle in (-pi, pi]."""
    return math.atan2(math.sin(angle), math.cos(angle))


def goal_pose(x, y, yaw, frame='map'):
    """The pose of a NavigateToPose goal as plain data (ROS-free); ValueError for a number that is not finite or absurdly far."""
    if not all(math.isfinite(value) for value in (x, y, yaw)):
        raise ValueError('the goal must be finite numbers, got x=%r y=%r yaw=%r' % (x, y, yaw))
    if abs(x) > MAX_COORDINATE_M or abs(y) > MAX_COORDINATE_M:
        raise ValueError('the goal (%g, %g) is more than %g m from the map origin: a typo?' % (x, y, MAX_COORDINATE_M))
    return {'frame_id': frame, 'x': x, 'y': y, 'z': 0.0, 'orientation': yaw_to_quaternion(yaw)}


def pose_error(goal, pose):
    """(distance in m, heading error in rad, signed, the short way round) between two (x, y, yaw)."""
    return math.hypot(pose[0] - goal[0], pose[1] - goal[1]), wrap(pose[2] - goal[2])


def reached(distance, turn, xy_tolerance=XY_TOLERANCE_M, yaw_tolerance=YAW_TOLERANCE_RAD):
    """True when the base is within both tolerances of the goal."""
    return abs(distance) <= xy_tolerance and abs(turn) <= yaw_tolerance


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('x', type=float, help='metres, map frame')
    parser.add_argument('y', type=float, help='metres, map frame')
    parser.add_argument('yaw', type=float, help='radians (degrees with --degrees), counter-clockwise from +x')
    parser.add_argument('--degrees', action='store_true', help='YAW is in degrees')
    parser.add_argument('--frame', default='map', help='the frame of the goal (default map)')
    parser.add_argument('--timeout', type=float, default=300.0, help='seconds to wait for the result (default 300)')
    args = parser.parse_args(argv)
    if args.degrees:
        args.yaw = math.radians(args.yaw)
    return args


# ----- the ROS side (needs rclpy: run inside the sim container, in the sim's own domain) -----
def base_pose_in_map(node, buffer, frame='map'):
    """(x, y, yaw) of base_link in `frame` from tf, or None when the transform is not there."""
    import rclpy.time  # noqa: PLC0415  (only where ROS is)
    try:
        t = buffer.lookup_transform(frame, 'base_link', rclpy.time.Time()).transform
    except Exception:  # noqa: BLE001  (tf says it in many ways: no transform, not yet, extrapolation)
        return None
    return t.translation.x, t.translation.y, quaternion_to_yaw(t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w)


def send_goal(args):
    """Run the action; the final JSON as a dict."""
    import rclpy  # noqa: PLC0415
    import tf2_ros  # noqa: PLC0415
    from geometry_msgs.msg import PoseStamped  # noqa: PLC0415
    from nav2_msgs.action import NavigateToPose  # noqa: PLC0415
    from rclpy.action import ActionClient  # noqa: PLC0415
    from action_msgs.msg import GoalStatus  # noqa: PLC0415
    pose = goal_pose(args.x, args.y, args.yaw, args.frame)
    rclpy.init()
    node = rclpy.create_node('nav_goal_sender')
    buffer = tf2_ros.Buffer()
    tf2_ros.TransformListener(buffer, node)
    client = ActionClient(node, NavigateToPose, ACTION)
    names = {value: name for name, value in vars(GoalStatus).items() if name.startswith('STATUS_')}
    report = {'goal': {'x': args.x, 'y': args.y, 'yaw': args.yaw}, 'status': 'no_server'}
    try:
        if not client.wait_for_server(timeout_sec=10.0):
            return report
        message = NavigateToPose.Goal()
        message.pose = PoseStamped()
        message.pose.header.frame_id = pose['frame_id']
        message.pose.pose.position.x, message.pose.pose.position.y = pose['x'], pose['y']
        (message.pose.pose.orientation.x, message.pose.pose.orientation.y,
         message.pose.pose.orientation.z, message.pose.pose.orientation.w) = pose['orientation']
        last = [0.0]

        def feedback(feedback_message):
            if time.monotonic() - last[0] >= FEEDBACK_EVERY_S:
                last[0] = time.monotonic()
                now = base_pose_in_map(node, buffer)
                print('feedback: %.2f m to go%s' % (feedback_message.feedback.distance_remaining,
                                                    '' if now is None else ' (base at %.2f %.2f yaw %.2f)' % now), flush=True)

        sent = client.send_goal_async(message, feedback_callback=feedback)
        rclpy.spin_until_future_complete(node, sent, timeout_sec=10.0)
        handle = sent.result()
        if handle is None or not handle.accepted:
            return dict(report, status='rejected')
        finished = handle.get_result_async()
        try:
            rclpy.spin_until_future_complete(node, finished, timeout_sec=args.timeout)
        except KeyboardInterrupt:  # SIGINT: the navigate_to skill's Stop; drop the goal and say so
            rclpy.spin_until_future_complete(node, handle.cancel_goal_async(), timeout_sec=3.0)
            final = base_pose_in_map(node, buffer)
            return dict(report, status='canceled', **({} if final is None else {'final': {'x': final[0], 'y': final[1], 'yaw': final[2]}}))
        if not finished.done():
            handle.cancel_goal_async()
            return dict(report, status='timeout')
        report['status'] = names.get(finished.result().status, str(finished.result().status)).replace('STATUS_', '').lower()
        report['error_code'] = int(getattr(finished.result().result, 'error_code', 0))
        deadline = time.monotonic() + 3.0  # tf may be a tick behind the last move
        final = base_pose_in_map(node, buffer)
        while final is None and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
            final = base_pose_in_map(node, buffer)
        if final is not None:
            distance, turn = pose_error((args.x, args.y, args.yaw), final)
            report.update(final={'x': final[0], 'y': final[1], 'yaw': final[2]}, error_m=distance, error_rad=turn,
                          reached=reached(distance, turn))
        return report
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def main(argv=None):
    args = parse_args(argv)
    try:
        goal_pose(args.x, args.y, args.yaw, args.frame)
    except ValueError as err:
        print('goal refused: %s' % err, file=sys.stderr)
        return 2
    if os.environ.get('ROS_DOMAIN_ID', '') in ('', '30'):
        print("goal refused: ROS_DOMAIN_ID is '%s', not the sim's own domain (run it through sim/scripts/run_nav.sh goal)"
              % os.environ.get('ROS_DOMAIN_ID', ''), file=sys.stderr)
        return 2
    report = send_goal(args)
    print(json.dumps(report))
    return 0 if report.get('status') == 'succeeded' and report.get('reached') else 1


if __name__ == '__main__':
    sys.exit(main())

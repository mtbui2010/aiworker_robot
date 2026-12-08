"""Nav2 + AMCL on the saved map of the SG2 sim (job NV1). Started by sim/scripts/run_nav.sh, never by hand on the real robot.

    ros2 launch navigation_launch.py map:=<map.yaml> params_file:=<navigation_mppi.yaml> initial_pose:='x y yaw'

Two lifecycle managers (the way nav2_bringup does it): localization = map_server + amcl, navigation = controller, smoother, planner,
behaviors, bt_navigator. Two things differ from nav2_bringup on purpose:
  - the controller's and the behaviors' velocity output is remapped from `cmd_vel` to `nav_cmd_vel`: NOTHING here publishes `/cmd_vel`.
    aiworker_robot/nav/cmd_bridge.py listens to `/nav_cmd_vel` and moves the base through the base service (the one writer);
  - use_sim_time is false for every node (the sim has no /clock; its stamps are the wall clock).
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

OUTPUT_TOPIC = 'nav_cmd_vel'  # what Nav2 would call cmd_vel
LOCALIZATION = ['map_server', 'amcl']
NAVIGATION = ['controller_server', 'smoother_server', 'planner_server', 'behavior_server', 'bt_navigator']


def _initial_pose(text):
    """{'initial_pose.x': ..., 'initial_pose.y': ..., 'initial_pose.yaw': ...} from 'x y yaw'; nothing for an empty text (the yaml's own)."""
    words = text.split()
    if not words:
        return {}
    if len(words) != 3:
        raise ValueError("initial_pose must be 'x y yaw' (metres, metres, radians), got %r" % text)
    return {'initial_pose.x': float(words[0]), 'initial_pose.y': float(words[1]), 'initial_pose.yaw': float(words[2])}


def _nodes(context):
    params_file = LaunchConfiguration('params_file').perform(context)
    map_file = LaunchConfiguration('map').perform(context)
    common = {'use_sim_time': False}
    # velocity goes to nav_cmd_vel (see the header)
    remap = [('cmd_vel', OUTPUT_TOPIC)]
    nodes = [
        Node(package='nav2_map_server', executable='map_server', name='map_server', output='screen',
             parameters=[{'yaml_filename': map_file}, common]),
        Node(package='nav2_amcl', executable='amcl', name='amcl', output='screen',
             parameters=[params_file, common, _initial_pose(LaunchConfiguration('initial_pose').perform(context))]),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='lifecycle_manager_localization', output='screen',
             parameters=[{'autostart': True, 'node_names': LOCALIZATION, 'bond_timeout': 10.0}, common]),
        Node(package='nav2_controller', executable='controller_server', name='controller_server', output='screen',
             parameters=[params_file, common], remappings=remap),
        Node(package='nav2_smoother', executable='smoother_server', name='smoother_server', output='screen',
             parameters=[params_file, common]),
        Node(package='nav2_planner', executable='planner_server', name='planner_server', output='screen',
             parameters=[params_file, common]),
        Node(package='nav2_behaviors', executable='behavior_server', name='behavior_server', output='screen',
             parameters=[params_file, common], remappings=remap),
        Node(package='nav2_bt_navigator', executable='bt_navigator', name='bt_navigator', output='screen',
             parameters=[params_file, common]),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='lifecycle_manager_navigation', output='screen',
             parameters=[{'autostart': True, 'node_names': NAVIGATION, 'bond_timeout': 10.0}, common]),
    ]
    return nodes


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('map', description='the saved map (.yaml) the map server serves'),
        DeclareLaunchArgument('params_file', description='navigation_mppi.yaml'),
        DeclareLaunchArgument('initial_pose', default_value='', description="AMCL's start pose 'x y yaw'; empty = the yaml's (0 0 0)"),
        OpaqueFunction(function=lambda context: _nodes(context)),
    ])

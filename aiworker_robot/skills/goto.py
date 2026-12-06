"""move_to: the planner's MoveTo for a robot with no base.

The arms reach the places of the site from where the robot stands (robot.yaml: the base is welded to the world), so
there is nothing to drive. The skill only says that the named place is one of the site's (ENV, configs/tasks.py) and
returns done, so that robot_agent records the robot as being at that place: its run guard wants that before a Place.
"""
from . import _places
from ._common import fail, skill


@skill
def move_to(node=None, inputs=None, **params):
    """Arrive at a named place of the site; nothing moves (no base)."""
    env = _places.declared()  # one read: the live ENV hands out new dicts at every read
    name = str(inputs or '').strip()
    if not name:
        return fail('software', 'move_to: give the name of a place (one of %s)' % ', '.join(_places.names(env)))
    found = _places.lookup(name, env)
    if found is None:
        return fail('absent', 'move_to: %r is not a place of this site (places: %s)' % (name, ', '.join(_places.names(env))))
    key, entry = found
    point = [float(entry['point'][axis]) for axis in 'xyz']
    return {'isdone': True, 'msg': 'at %s: nothing moved, the arms reach it from where the robot stands' % key,
            'place': key, 'point': point}

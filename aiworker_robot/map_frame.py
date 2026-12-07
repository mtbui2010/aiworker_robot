"""The workbench seen from above: what the Map tab's picture shows and how a pixel and a world point map to each other.

The numbers come from the scene file (sim/scenes/<scene>.xml: the bench top, the target mat, the items), read with the
standard library only; nothing here needs MuJoCo. The frame is the Map tab's (robotapp lib/types.ts MapFrame, the ROS
map.yaml way): `origin` = world (x, y) in m of the picture's bottom-left corner, `resolution` m per pixel, image row 0 =
the top = the largest y, x to the right. sim/scripts/render_topdown.py draws the picture with the same frame.
"""
import xml.etree.ElementTree as ET


def _floats(text, default):
    """'0.1 0.2 0.3' -> (0.1, 0.2, 0.3); `default` when the attribute is absent."""
    return tuple(float(v) for v in text.split()) if text else default


def read_scene(path):
    """{'bench': {centre, half, top_z}, 'mat': {centre, half, top_z}, 'objects': {pick_*: (x, y, z)}} of a scene file."""
    world = ET.parse(path).getroot().find('worldbody')
    bench_body = next(b for b in world.findall('body') if b.get('name') == 'workbench')
    bench_at = _floats(bench_body.get('pos'), (0.0, 0.0, 0.0))
    top = next(g for g in bench_body.findall('geom') if g.get('name') == 'bench_top')
    top_at, top_half = _floats(top.get('pos'), (0.0, 0.0, 0.0)), _floats(top.get('size'), None)
    mat = next(g for g in world.findall('geom') if g.get('name') == 'target_mat')
    mat_at, mat_half = _floats(mat.get('pos'), None), _floats(mat.get('size'), None)
    return {'bench': {'centre': (bench_at[0] + top_at[0], bench_at[1] + top_at[1]), 'half': top_half[:2],
                      'top_z': bench_at[2] + top_at[2] + top_half[2]},
            'mat': {'centre': mat_at[:2], 'half': mat_half[:2], 'top_z': mat_at[2] + mat_half[2]},
            'objects': {b.get('name'): _floats(b.get('pos'), None) for b in world.findall('body')
                        if b.get('name', '').startswith('pick_')}}


def frame_of(bench, margin_m, resolution):
    """The frame of a picture that shows the bench top and `margin_m` of floor around it, `resolution` m per pixel."""
    (cx, cy), (hx, hy) = bench['centre'], bench['half']
    width, height = round((2 * hx + 2 * margin_m) / resolution), round((2 * hy + 2 * margin_m) / resolution)
    return {'resolution': resolution, 'origin': [round(cx - hx - margin_m, 6), round(cy - hy - margin_m, 6)],
            'width': width, 'height': height}


def to_pixel(frame, x, y):
    """(column, row) of the world point (x, y) in the picture; fractions are inside a pixel, row 0 is the top."""
    return ((x - frame['origin'][0]) / frame['resolution'],
            frame['height'] - (y - frame['origin'][1]) / frame['resolution'])


def to_world(frame, column, row):
    """The world (x, y) of a picture point; the inverse of to_pixel."""
    return (frame['origin'][0] + column * frame['resolution'],
            frame['origin'][1] + (frame['height'] - row) * frame['resolution'])

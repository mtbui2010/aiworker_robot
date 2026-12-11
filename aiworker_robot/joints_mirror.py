"""The 7 joints of one arm mirrored to the other arm of the SG2: `make joints-mirror J="23.62,46.34,..." [FROM=left|right] [UNIT=deg|rad]`.

The two arms are mirror images, so the other arm's joint values are the same numbers times a sign per joint (the rule of docs/arm_poses.md,
read from the taught poses): joints 1, 4 and 6 keep their sign, joints 2, 3, 5 and 7 flip. The same rule works both ways (left to right, right to left).
"""
import argparse
import math
import re

MIRROR_SIGNS = (1, -1, -1, 1, -1, 1, -1)  # joint 1..7: same, flip, flip, same, flip, same, flip


def parse_joints(text):
    """Seven numbers separated by commas and/or spaces; anything else is an error."""
    values = [float(item) for item in re.split(r'[,\s]+', text.strip().strip('[]')) if item]
    if len(values) != len(MIRROR_SIGNS):
        raise ValueError(f'need {len(MIRROR_SIGNS)} joint values, got {len(values)}')
    return values


def mirror(values):
    """The joint values of the other arm (-0.0 is written as 0.0)."""
    return [value * sign + 0.0 for value, sign in zip(values, MIRROR_SIGNS)]


def fmt(values, digits):
    return '[' + ', '.join(f'{round(value, digits):g}' for value in values) + ']'


def report(values, source, unit):
    """The lines to print: both arms in the input unit, then the paste-ready ARM_CONFIGS form and the other unit."""
    other = 'right' if source == 'left' else 'left'
    mirrored = mirror(values)
    pair = {source: values, other: mirrored}
    lines = [f'{source} ({unit}) {fmt(values, 4)}', f'{other} ({unit}, mirrored) {fmt(mirrored, 4)}',
             f"ARM_CONFIGS form: {{'left': {fmt(pair['left'], 4)}, 'right': {fmt(pair['right'], 4)}}}"]
    convert = math.radians if unit == 'deg' else math.degrees
    other_unit = 'rad' if unit == 'deg' else 'deg'
    lines.append(f"in {other_unit}: left {fmt([convert(v) for v in pair['left']], 4)}  right {fmt([convert(v) for v in pair['right']], 4)}")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('joints', help='7 joint values of the source arm, e.g. "23.62,46.34,4.1,-129.12,32.39,24.72,-20"')
    parser.add_argument('--from', dest='source', choices=('left', 'right'), default='left', help='the arm the values belong to (default left)')
    parser.add_argument('--unit', choices=('deg', 'rad'), default='deg', help='unit of the input and of the mirrored output (default deg)')
    args = parser.parse_args(argv)
    print('\n'.join(report(parse_joints(args.joints), args.source, args.unit)))


if __name__ == '__main__':
    main()

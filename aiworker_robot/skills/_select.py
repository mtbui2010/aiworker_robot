"""Which of several things that match one asked word is the one: kcare_robot's selector rule, stdlib only.

kcare_robot's find hands this to visionserve's `select_target_object`: every candidate gets a score from the weighted
criteria, each between 0 and 1, and the best total wins (the first one on a tie):
  conf      the detector's score
  distance  Gaussian closeness of the camera-to-object distance (m) to `target_distance`, width `distance_sigma`
  near      1 minus the pixel distance of the box centre to the picture centre, over the largest such distance
The weights and numbers are FIND_CONFIGS `select` (a copy of kcare_robot's `detect.object` profile, assumed here).
Without `select` the most confident candidate wins, as before.
"""
import math


def _closeness(value, target, sigma):
    """1.0 at the target, towards 0 far away (visionserve `_gauss_closeness`)."""
    sigma = sigma if sigma > 0 else 1e-6  # a zero width would divide by zero
    return math.exp(-0.5 * ((value - target) / sigma) ** 2)


def _near_scores(candidates, image_size):
    """{index: 1 - distance of its pixel to the picture centre / the largest such distance}."""
    centre = (image_size[0] / 2.0, image_size[1] / 2.0)
    away = [math.hypot(one['pixel'][0] - centre[0], one['pixel'][1] - centre[1]) for one in candidates]
    most = max(away)
    return [1.0 - gap / most if most > 0 else 1.0 for gap in away]


def choose(candidates, select, image_size):
    """The index of the best of `candidates` [{'score', 'distance' (m or None), 'pixel' (u, v of the box centre)}].

    `select` = FIND_CONFIGS `select` ({weight: {quality|conf, distance, near}, target_distance, distance_sigma}) or
    empty; `image_size` = (width, height)."""
    select = select or {}
    weights = {('conf' if name == 'quality' else name): float(value)
               for name, value in (select.get('weight') or {}).items() if float(value) > 0}
    if select.get('target_distance') is None:  # a criterion without its number does not count (as in visionserve)
        weights.pop('distance', None)
    if select.get('near_point') != 'center':  # the only point visionserve knows by name
        weights.pop('near', None)
    if not weights:  # nothing declared: the most confident one (the first on a tie)
        return max(range(len(candidates)), key=lambda at: (candidates[at]['score'], -at))
    near = _near_scores(candidates, image_size)
    best, best_total = 0, float('-inf')
    for at, one in enumerate(candidates):
        total = weights.get('conf', 0.0) * one['score']
        if 'distance' in weights and one['distance'] is not None:  # no depth: scores 0 but its weight still counts
            total += weights['distance'] * _closeness(
                one['distance'], float(select['target_distance']), float(select.get('distance_sigma', 0.01)))
        if 'near' in weights:
            total += weights['near'] * near[at]
        total /= sum(weights.values())  # every active criterion counts in the sum, as in visionserve
        if total > best_total:  # strictly: the first of equals stays
            best, best_total = at, total
    return best

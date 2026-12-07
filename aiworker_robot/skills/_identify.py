"""Which known object is each detected thing? Boxes in, one answer per thing out; no robot, no server.

The detector puts a box on whatever looks nearest to the words asked, so a label alone proves nothing. All known
names are asked together; the boxes on one thing are put together; a name can only win a thing whose size, height,
shape (_locate3d) and colour (_colour) fit its declared facts, and of those that fit the best label score wins.
"""
from aiworker_robot.skills._colour import MIN_SHARE, share_of
from aiworker_robot.skills._locate3d import NotSeen, seen_top

SAME_THING_IOU = 0.5  # boxes overlapping this much are the same thing


def label_owner(label, words):
    """Which of the asked `words` a detection's label means: itself, else the longest it contains or is part of."""
    label = ' '.join(str(label).lower().split())
    if label in words:
        return label
    hits = [asked for asked in words if label and (label in asked or asked in label)]
    return max(hits, key=len) if hits else None


def _overlap(a, b):
    """Intersection over union of two [x0, y0, x1, y1] boxes."""
    width = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    shared = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared
    return shared / union if union > 0 else 0.0


def things(detections, words, threshold):
    """[{words: (score, box)}] one per thing: the confident detections of the asked words, overlapping ones together."""
    found = []  # (box of the first, most confident label; {words: (score, box)})
    for seen in sorted(detections, key=lambda one: -one.conf):
        owner = label_owner(seen.cls, words)
        if owner is None or seen.conf < threshold:
            continue
        left, upper, width, height = (float(value) for value in seen.bbox)  # corner and size
        box = [left, upper, left + width, upper + height]
        labels = next((labels for first, labels in found if _overlap(first, box) >= SAME_THING_IOU), None)
        if labels is None:
            labels = {}
            found.append((box, labels))
        labels.setdefault(owner, (float(seen.conf), box))  # sorted: the first is the best
    return [labels for _, labels in found]


def _says(label, word):
    """Does a detection's label mean the asked free-text `word`: the same, or one holds the other ('red' in 'red cube')."""
    return bool(label) and (label == word or word in label or label in word)


def free_boxes(detections, free, threshold):
    """{word: [(score, box)]} of the confident detections whose label says the free-text word, best first.

    Boxes of one word that cover the same thing (overlap 0.5) are one: the better scored stays."""
    boxes = {word: [] for word in free}
    for seen in sorted(detections, key=lambda one: -one.conf):
        label = ' '.join(str(seen.cls).lower().split())
        if seen.conf < threshold:
            continue
        left, upper, width, height = (float(value) for value in seen.bbox)  # corner and size
        box = [left, upper, left + width, upper + height]
        for word in free:
            kept = boxes[word]
            if _says(label, word) and not any(_overlap(old, box) >= SAME_THING_IOU for _, old in kept):
                kept.append((float(seen.conf), box))
    return boxes


def _fit(shot, box, size, hues):
    """The centre of the thing in `box` when it fits the declared facts; NotSeen says what does not."""
    centre, pixels = seen_top(shot, box, size)
    colour = size.get('colour')
    if colour in hues:  # no declared range: the colour is not checked
        share = share_of(shot, pixels, hues[colour])
        if share < MIN_SHARE:
            raise NotSeen('only %d %% of its top is %s' % (round(share * 100), colour))
    return centre


def declared_fit(shot, box, sizes, bodies, hues):
    """(body, centre) of the first of the declared `bodies` whose facts the thing in `box` fits, else None.

    A free-text name that is really a declared object (size, height, shape and colour all fit) gets that object's facts."""
    for body in bodies:
        try:
            return body, _fit(shot, box, sizes[body], hues)
        except NotSeen:
            continue  # not this one: the next declared object
    return None


def identify(shot, detections, table, sizes, hues, threshold):
    """({words: [{'score', 'box', 'centre'}] of the things that name won}, {words: why a boxed thing was refused}).

    `table` = {words: body} of every known object, `sizes` = {body: declared facts}, `hues` = {colour: [from, to]}."""
    won, refused = {}, {}
    for labels in things(detections, table, threshold):
        fitting = []
        for words, (score, box) in labels.items():
            try:
                fitting.append((score, words, box, _fit(shot, box, sizes[table[words]], hues)))
            except NotSeen as why:
                refused.setdefault(words, str(why))
        if fitting:
            score, words, box, centre = max(fitting)
            won.setdefault(words, []).append({'score': score, 'box': box, 'centre': centre})
    return won, refused

"""The picture find shows on the dashboard's camera panel (robot_agent's `log_data({'log_image': ...})`).

`blank` pushes a black frame when a find starts, so the boxes of the last run do not stay on screen; `show` pushes the
camera frame with a box, label and score for every detection the detector returned, the located ones highlighted, and a
header line that says what was asked and what was found. Image work never changes the find: every failure here is
swallowed (a drawing failure pushes the raw frame and a `viz_error` note instead). Drawing needs numpy; the text needs
cv2 (both come with robot_agent); without cv2 the boxes are drawn and the labels are left out, with a `viz_error`.
"""
import numpy as np

from aiworker_robot.skills._colour import pixels_of

# robot.yaml sensors: head_cam (and the wrist cameras) are 640 x 480; a shot of another size is remembered per camera
DEFAULT_SIZE = (480, 640)  # (height, width)
_sizes = {}                # camera -> (height, width) of its last shot

SEEN = (255, 165, 0)       # a detection that was not taken: orange
TAKEN = (0, 255, 0)        # the located thing: green, thicker
TEXT = (255, 255, 0)       # the header and the labels: yellow
MISSING = (255, 64, 64)    # the header when something asked was not found: red
THIN, THICK = 2, 4         # box edge widths in pixels


def _push(data):
    """Hand `data` to the dashboard; nothing happens (and nothing raises) without a running agent step."""
    try:
        from robot_agent.skills import log_data  # noqa: PLC0415  (a bare script or test has no agent)
        log_data(data)
    except Exception:  # no agent, no emitter, an encoder error: the find goes on
        pass


def blank(camera):
    """A black frame of the camera's size: what the panel shows until this find has looked."""
    try:
        height, width = _sizes.get(camera, DEFAULT_SIZE)
        _push({'log_image': np.zeros((height, width, 3), np.uint8)})
    except Exception:  # image work never changes the find
        pass


def _frame(shot):
    """The shot as an array (height, width, 3) of rgb8 that may be drawn on."""
    try:
        raw = pixels_of(shot)  # decoded once by Pillow and kept in the shot
        return np.frombuffer(raw, np.uint8).reshape(shot['height'], shot['width'], 3).copy()
    except ImportError:  # no Pillow in this python: cv2 reads the JPEG
        import cv2  # noqa: PLC0415
        picture = cv2.imdecode(np.frombuffer(shot['rgb_jpeg'], np.uint8), cv2.IMREAD_COLOR)
        if picture is None:
            raise ValueError('the picture cannot be decoded') from None
        return np.ascontiguousarray(picture[:, :, ::-1])  # cv2 gives BGR


def _rectangle(frame, box, colour, width):
    """A box edge `width` pixels thick, clipped to the frame (numpy only)."""
    height, wide = frame.shape[:2]
    x0, y0, x1, y1 = (int(round(value)) for value in box)
    x0, x1 = max(0, min(x0, wide - 1)), max(0, min(x1, wide - 1))
    y0, y1 = max(0, min(y0, height - 1)), max(0, min(y1, height - 1))
    half = width // 2
    for line in (frame[max(0, y0 - half):y0 + half, x0:x1 + 1], frame[max(0, y1 - half):y1 + half, x0:x1 + 1],
                 frame[y0:y1 + 1, max(0, x0 - half):x0 + half], frame[y0:y1 + 1, max(0, x1 - half):x1 + half]):
        line[:] = colour  # the four sides


def _text(frame, words, at, colour):
    """`words` with its baseline at (x, y); needs cv2. Returns False when cv2 is missing."""
    try:
        import cv2  # noqa: PLC0415
    except ImportError:
        return False
    cv2.putText(frame, words, (int(at[0]), int(at[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1, cv2.LINE_AA)
    return True


def _box_of(detection):
    """[x0, y0, x1, y1] of a detector answer (its bbox is [x, y, width, height])."""
    left, upper, width, height = (float(value) for value in detection.bbox)
    return [left, upper, left + width, upper + height]


def _header(camera, names, ins):
    """(text, colour) of the first line: what was asked and what was found."""
    asked = ', '.join(names)
    if not ins:
        return '%s  NOT FOUND: %s' % (camera, asked), MISSING
    lost = [name for name in names if name not in ins]
    text = '%s  found: %s' % (camera, ', '.join(ins))
    return (text + '  NOT FOUND: ' + ', '.join(lost), MISSING) if lost else (text, TEXT)


def draw(shot, camera, names, detections, ins):
    """The frame with every detection boxed (orange, label and score), each located entry of `ins` over it (green,
    its asked name and score), and the header line. Returns (frame, True when the text could be drawn)."""
    frame = _frame(shot)
    texted = True
    taken = [entry['box'] for entry in ins.values() if entry.get('box') is not None]
    for detection in detections:  # everything the detector returned
        box = _box_of(detection)
        if any(max(abs(a - b) for a, b in zip(box, other)) < 1.0 for other in taken):
            continue  # the located one: drawn green below, with its asked name, not twice
        _rectangle(frame, box, SEEN, THIN)
        texted &= _text(frame, '%s %.2f' % (detection.cls, float(detection.conf)), (box[0] + 2, max(12, box[1] - 4)), SEEN)
    for name, entry in ins.items():  # the located ones, on top
        if entry.get('box') is not None:
            _rectangle(frame, entry['box'], TAKEN, THICK)
            texted &= _text(frame, '%s %.2f' % (name, entry['score']), (entry['box'][0] + 2, max(12, entry['box'][1] - 4)),
                            TAKEN)
    words, colour = _header(camera, names, ins)
    texted &= _text(frame, words, (8, 20), colour)
    return frame, texted


def show(shot, camera, names, detections, ins):
    """Push the annotated shot; on any drawing failure push the raw frame with the reason as `viz_error`."""
    try:
        _sizes[camera] = (int(shot['height']), int(shot['width']))
        frame, texted = draw(shot, camera, names, detections, ins)
        data = {'log_image': frame}
        if not texted:
            data['viz_error'] = 'cv2 is missing: the boxes are drawn without labels'
        _push(data)
    except Exception as err:  # Pillow or cv2 missing, a damaged picture, a box that is not numbers
        try:
            _push({'log_image': shot['rgb_jpeg'], 'viz_error': '%s: %s' % (type(err).__name__, err)})  # the JPEG as sent
        except Exception:  # not even the raw frame: nothing is shown, the find goes on
            pass

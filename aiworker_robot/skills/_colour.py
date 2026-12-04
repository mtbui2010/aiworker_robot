"""Is the seen top of the declared colour? The hue ranges are robot data (FIND_CONFIGS colour_hues_deg)."""
import colorsys
import io

MIN_SATURATION = 0.35  # a greyer pixel has no colour to speak of
MIN_SHARE = 0.6        # share of the top's pixels that must be of the colour


def pixels_of(shot):
    """The picture as rgb8 bytes, row-major; decoded from the JPEG once and kept in the shot."""
    if 'rgb' not in shot:
        from PIL import Image  # noqa: PLC0415  (only a vision find needs it)

        shot['rgb'] = Image.open(io.BytesIO(shot['rgb_jpeg'])).convert('RGB').tobytes()
    return shot['rgb']


def share_of(shot, pixels, hues):
    """The share of the (u, v) `pixels` whose hue is in `hues` = [from, to] degrees (from > to wraps through 0)."""
    picture, low, high = pixels_of(shot), hues[0], hues[1]
    matching = 0
    for u, v in pixels:
        at = 3 * (v * shot['width'] + u)
        hue, saturation, _ = colorsys.rgb_to_hsv(*(value / 255 for value in picture[at:at + 3]))
        degrees = hue * 360
        inside = low <= degrees <= high if low <= high else degrees >= low or degrees <= high
        matching += inside and saturation >= MIN_SATURATION
    return matching / max(1, len(pixels))

"""Decoder of the wrist depth topics (named by configs/site_connections.yaml, run by robot_agent's topic agent).

The wrist RealSense cameras publish `.../depth/image_rect_raw/compressed` (sensor_msgs/CompressedImage, the plain image_transport
`compressed` transport): a 16-bit PNG of the depth in millimetres. robot_agent's decode_imgmsg reads a CompressedImage as a
COLOUR picture unless its format says compressedDepth, so it would crush this PNG to a dark 8-bit image; this decoder reads the
PNG as it is. It returns the depth in millimetres as a 2-D uint16 array under `im`: the dashboard (robot_agent/api/camera.py)
takes such an array for depth, colours it (turbo, with its range control) and also offers the raw millimetres. Nothing is
converted to 8 bit here, so no information is lost on the way to the screen.

Like state_codecs.py it only reads attributes of the message, so it needs no rclpy and is tested with plain objects.
"""
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'  # the first bytes of every PNG file
DEPTH_HEADER_SIZE = 12  # the ConfigHeader that the compressedDepth transport puts before its PNG (not the plain one)


def _payload(data):
    """The message data as bytes, whatever form the client library gives (bytes, bytearray, list of ints, numpy array)."""
    return data if isinstance(data, bytes) else bytes(bytearray(data))


def _png_bytes(data):
    """The PNG inside the data: from byte 0 (plain `compressed`) or after the 12-byte header (compressedDepth); None if absent."""
    for start in (0, DEPTH_HEADER_SIZE):
        if data[start:start + len(PNG_SIGNATURE)] == PNG_SIGNATURE:
            return data[start:]
    return None


def _failed(message):
    """A frame that is not a picture: the dashboard shows nothing for it and the reason stays readable."""
    return {'isdone': False, 'msg': message}


def decode_depth_compressed(msg):
    """sensor_msgs/CompressedImage of a depth topic -> {'im': uint16 array (rows, columns) in mm, 'isdone': True}.

    0 means no measurement, as on the camera. A frame that is damaged or is not a 16-bit grey PNG gives
    {'isdone': False, 'msg': reason} and never an exception (one bad frame must not stop the stream)."""
    import cv2  # noqa: PLC0415  (the agent's own dependency; imported when first used, as codecs.py does)
    import numpy  # noqa: PLC0415

    png = _png_bytes(_payload(msg.data))
    if png is None:
        return _failed('depth frame: no PNG in the data (format %r)' % getattr(msg, 'format', ''))
    try:
        picture = cv2.imdecode(numpy.frombuffer(png, numpy.uint8), cv2.IMREAD_UNCHANGED)  # UNCHANGED keeps the 16 bits
    except cv2.error:  # some builds raise on a cut-off PNG instead of returning None
        picture = None
    if picture is None:
        return _failed('depth frame: the PNG is damaged')
    if picture.ndim != 2 or picture.dtype != numpy.uint16:
        return _failed('depth frame: expected a one-channel 16-bit PNG, got %s %s' % (picture.dtype, picture.shape))
    return {'im': picture, 'isdone': True}

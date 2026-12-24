"""Messages between the sim process and the policy process: one JSON header line, then the raw bytes of its arrays.

Raw bytes and not pickle: the two Pythons have different numpy versions.
"""
import json

import numpy as np


def send(stream, header, arrays=None):
    arrays = arrays or {}
    layout = [{"name": name, "shape": list(a.shape), "dtype": str(a.dtype)} for name, a in arrays.items()]
    stream.write((json.dumps({**header, "arrays": layout}) + "\n").encode())
    for array in arrays.values():
        stream.write(np.ascontiguousarray(array).tobytes())
    stream.flush()


def receive(stream):
    """(header, {name: array}); (None, {}) when the other side closed the pipe."""
    line = stream.readline()
    if not line:
        return None, {}
    header = json.loads(line)
    arrays = {}
    for item in header.pop("arrays"):
        size = int(np.prod(item["shape"])) * np.dtype(item["dtype"]).itemsize
        data = stream.read(size)
        if len(data) != size:
            raise EOFError(f"the pipe ended inside the array {item['name']!r}")
        arrays[item["name"]] = np.frombuffer(data, item["dtype"]).reshape(item["shape"]).copy()
    return header, arrays

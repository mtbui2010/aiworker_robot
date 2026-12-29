#!/usr/bin/env python3
"""Record the replies of a running scene server (the golden recording for the HttpDoor parity test).

  python3 record_replies.py http://127.0.0.1:23021 out.json

Each request gets {"method", "path", "reply": {status, content_type, body | body_magic + png_size_wh}}.
JSON bodies are kept as text; image bodies are summarised by magic bytes (and PNG size) because the pixels vary
with the running physics. Standard library only: it can run inside the sim container next to the server.
"""
import base64
import json
import struct
import sys
import urllib.error
import urllib.request

REQUESTS = [  # every route of the scene server, the happy paths and the 404s
    ("GET", "/health"), ("GET", "/scene"), ("GET", "/snapshot.png"),
    ("GET", "/snapshot.png?camera=overview"), ("GET", "/snapshot.png?camera=head_cam"),
    ("GET", "/snapshot.png?camera=wrist_l_cam"), ("GET", "/snapshot.png?camera=wrist_r_cam"),
    ("GET", "/snapshot.png?camera=nope"), ("GET", "/nothing"),
    ("POST", "/camera/head_cam"), ("POST", "/camera/wrist_l_cam"), ("POST", "/camera/overview"),
    ("POST", "/camera/nope"), ("POST", "/scene"),
]


def ask(base, method, path):
    """Send one request and return the reply as a plain dict (a 404 is a normal reply)."""
    data = b"{}" if method == "POST" else None  # the server ignores the POST body but must read it
    request = urllib.request.Request(base + path, data=data, method=method)
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as err:
        response = err
    body = response.read()
    reply = {"status": response.code, "content_type": response.headers["Content-Type"]}
    if reply["content_type"] == "application/json":
        reply["body"] = summarise_json(body.decode("latin-1"))
    else:
        reply["body_magic"] = body[:8].hex()  # an image: its first bytes name the format
        reply["png_size_wh"] = list(struct.unpack(">II", body[16:24]))  # IHDR width and height
    return reply


def summarise_json(text):
    """The reply text as is, except a base64 JPEG in `rgb`, which varies with the physics: keep its magic."""
    parsed = json.loads(text)
    if "rgb" not in parsed:
        return text  # exact text, key order and spacing included
    parsed["rgb"] = "jpeg:" + base64.b64decode(parsed["rgb"])[:3].hex()  # ffd8ff for a JPEG
    return json.dumps(parsed)


def main():
    base, out = sys.argv[1].rstrip("/"), sys.argv[2]
    cases = [{"method": m, "path": p, "reply": ask(base, m, p)} for m, p in REQUESTS]
    with open(out, "w") as handle:
        json.dump(cases, handle, indent=1)
    print("recorded %d replies from %s into %s" % (len(cases), base, out))


if __name__ == "__main__":
    main()

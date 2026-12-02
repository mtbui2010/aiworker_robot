#!/usr/bin/env python3
"""Minimal scene server: load a scene, step the simulation, serve HTTP on PORT.

  GET /health         -> {"ok": true, "scene": ..., "sim_time": ...}
  GET /scene          -> scene name, robot, camera names, graspable items with positions and masses
  GET /snapshot.png   -> PNG of a camera (?camera=overview|head_cam|wrist_l_cam|wrist_r_cam)
  POST /camera/<name> -> {"rgb": base64 JPEG, "width", "height"} (robot_agent's http camera connection); unknown name -> 404

Background scene only: there is NO ROS bridge yet (no joint states, no commands). Usage:
  SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=9011 python scene_server.py
"""
import base64
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))   # import scene_loader from this folder
os.environ.setdefault("MUJOCO_GL", "egl")                  # headless GL; set before mujoco is imported

import scene_loader  # noqa: E402

SCENE = os.environ.get("SCENE", "workbench_pick_place")
ROBOT = os.environ.get("ROBOT", "ffw_bg2")
PORT = int(os.environ.get("PORT", "9011"))
HOST = os.environ.get("API_HOST", "0.0.0.0")

model, data = scene_loader.load_scene(SCENE)               # the one simulation shared by all requests
lock = threading.Lock()                                    # the physics thread and the handlers both touch `data`


def physics_loop():
    """Step the simulation at about real time (the model timestep is 2 ms)."""
    while True:
        with lock:
            scene_loader.step(model, data, 10)
        time.sleep(10 * model.opt.timestep)


def scene_info():
    items = {}
    for name, mass in scene_loader.graspable_bodies(model).items():
        items[name] = {"mass_kg": round(mass, 3), "pos": [round(float(v), 3) for v in data.body(name).xpos]}
    return {"scene": SCENE, "robot": ROBOT, "cameras": scene_loader.camera_names(model), "items": items,
            "ros_bridge": False}


def snapshot_png(camera):
    from PIL import Image
    rgb = scene_loader.render(model, data, camera, 640, 480)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


def camera_frame(camera, width=640, height=480):
    """Render a camera and return the JSON body robot_agent's camera API reads: a base64 JPEG in `rgb`."""
    from PIL import Image
    rgb = scene_loader.render(model, data, camera, width, height)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="JPEG", quality=85)
    return {"rgb": base64.b64encode(buf.getvalue()).decode("ascii"), "width": width, "height": height}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):
        url = urlparse(self.path)
        with lock:                                          # serialize with the physics thread (and GL use)
            if url.path == "/health":
                self._json({"ok": True, "scene": SCENE, "sim_time": round(float(data.time), 3)})
            elif url.path == "/scene":
                self._json(scene_info())
            elif url.path == "/snapshot.png":
                camera = parse_qs(url.query).get("camera", ["overview"])[0]
                if camera not in scene_loader.camera_names(model):
                    self._json({"error": f"unknown camera {camera!r}"}, 404)
                else:
                    self._send(200, snapshot_png(camera), "image/png")
            else:
                self._json({"error": "not found"}, 404)

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)                         # the body is ignored, but must be read off the socket
        prefix = "/camera/"
        if not url.path.startswith(prefix):
            self._json({"error": "not found"}, 404)
            return
        camera = url.path[len(prefix):]
        with lock:                                          # same lock as GET: one render at a time
            if camera not in scene_loader.camera_names(model):
                self._json({"error": f"unknown camera {camera!r}"}, 404)
            else:
                self._json(camera_frame(camera))

    def log_message(self, fmt, *args):                      # one line per request on stderr (goes to the log file)
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


def main():
    threading.Thread(target=physics_loop, daemon=True).start()
    print(f"scene server ready: scene={SCENE} robot={ROBOT} port={PORT} (no ROS bridge)", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

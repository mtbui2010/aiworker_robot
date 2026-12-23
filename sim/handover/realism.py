"""Image realism and domain randomisation, each its own switch. All ranges are data (config.json), marked assumed.

Switches: photometric, noise, motion_blur, jpeg, camera_pose, light, distractors, table_texture, table_height.
Off means the frame and the scene are untouched by that switch.
"""
import cv2
import numpy as np

IMAGE_SWITCHES = ("photometric", "noise", "motion_blur", "jpeg")
SCENE_SWITCHES = ("camera_pose", "light", "distractors", "table_texture", "table_height")
SWITCHES = IMAGE_SWITCHES + SCENE_SWITCHES
ROBOT_CAMERAS = ("head_cam", "wrist_l_cam", "wrist_r_cam")


def parse(names):
    """The switch set of 'all', '' or 'noise,jpeg'; an unknown name is an error."""
    if not names:
        return set()
    wanted = set(SWITCHES) if names == "all" else set(names.split(","))
    if wanted - set(SWITCHES):
        raise ValueError(f"unknown switches {sorted(wanted - set(SWITCHES))}; have {list(SWITCHES)}")
    return wanted


def _uniform(rng, pair):
    return float(rng.uniform(*pair))


def draw(config, switches, seed):
    """The values of one episode: {switch name: values}; a switch that is off has no entry."""
    ranges, rng = config["randomize"], np.random.default_rng([seed, 7])
    out = {}
    spread = lambda amount, n=None: rng.uniform(-amount, amount, n)  # noqa: E731
    for camera in ROBOT_CAMERAS:  # per camera: exposure and noise differ between the real cameras
        if "photometric" in switches:
            p = ranges["photometric"]
            out.setdefault("photometric", {})[camera] = {
                "brightness": 1 + spread(p["brightness"]), "contrast": 1 + spread(p["contrast"]),
                "saturation": 1 + spread(p["saturation"]), "gamma": 1 + spread(p["gamma"]),
                "gain": (1 + spread(p["channel_gain"], 3)).tolist()}
        if "noise" in switches:
            out.setdefault("noise", {})[camera] = {k: _uniform(rng, v) for k, v in ranges["noise"].items()}
        if "motion_blur" in switches:
            out.setdefault("motion_blur", {})[camera] = _uniform(rng, ranges["motion_blur"]["previous_frame_weight"])
        if "jpeg" in switches:
            out.setdefault("jpeg", {})[camera] = int(_uniform(rng, ranges["jpeg"]["quality"]))
        if "camera_pose" in switches:
            p = ranges["camera_pose"]
            kind = "head" if camera == "head_cam" else "wrist"
            out.setdefault("camera_pose", {})[camera] = {
                "shift": spread(p[f"{kind}_m"], 3).tolist(), "turn": np.radians(spread(p[f"{kind}_deg"], 3)).tolist(),
                "focal": 1 + spread(p["focal_frac"])}
    if "light" in switches:
        p = ranges["light"]
        out["light"] = {"scale": _uniform(rng, p["scale"]), "direction": spread(p["direction"], 2).tolist()}
    if "distractors" in switches:
        p = ranges["distractors"]
        out["distractors"] = {name: [*spread(p["shift_m"], 2).tolist(), float(spread(p["yaw_rad"]))]
                              for name in ("laptop", "water_bottle", "battery", "white_box", "cable_black", "cable_white")}
    if "table_texture" in switches:
        p = ranges["table_texture"]
        out["table_texture"] = {"gain": _uniform(rng, p["gain"]), "hue": float(spread(p["hue_shift"]))}
    if "table_height" in switches:
        out["table_height"] = float(spread(ranges["table_height"]["m"]))
    return out


def scene_config(config, values):
    """config with the camera poses and table height of this episode; the original is not changed."""
    cameras = {name: dict(cam) for name, cam in config["cameras"].items()}
    for name, jitter in values.get("camera_pose", {}).items():
        cam = cameras[name]
        turn, _ = cv2.Rodrigues(np.array(jitter["turn"]))
        cam["pos"] = (np.array(cam["pos"]) + jitter["shift"]).tolist()
        cam["rot_link"] = (np.array(cam["rot_link"]) @ turn).tolist()
        cam["focal_px"] = cam["focal_px"] * jitter["focal"]
    table = dict(config["table"])
    table["height_m"] = table["height_m"] + values.get("table_height", 0.0)
    return {**config, "cameras": cameras, "table": table}


def tune_lights(values):
    """A function for Episode(tune=...) that applies the light values to the compiled model."""
    light = values.get("light")
    if light is None:
        return None

    def apply(model):
        model.light_diffuse[:] *= light["scale"]
        model.vis.headlight.ambient[:] *= light["scale"]
        model.light_dir[:, :2] += light["direction"]
    return apply


def table_pictures(textures, values, folder):
    """The table pictures recoloured for this episode (written into folder)."""
    change = values.get("table_texture")
    if change is None:
        return textures
    out = dict(textures)
    folder = folder.resolve()  # MuJoCo reads a relative texture path from the folder of the scene file
    folder.mkdir(parents=True, exist_ok=True)
    for name, per_camera in textures.items():
        if not name.startswith("table_"):
            continue
        out[name] = {}
        for camera, path in per_camera.items():
            hsv = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[..., 0] = (hsv[..., 0] + change["hue"]) % 180
            hsv[..., 2] = np.clip(hsv[..., 2] * change["gain"], 0, 255)
            out[name][camera] = folder / path.name
            cv2.imwrite(str(out[name][camera]), cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR))
    return out


class ImagePipeline:
    """Turns a clean render (RGB) of one camera into the recorded frame.

    `look` (blur, JPEG, colour gain of the real camera) is always what the real frames have; the switches add on top."""

    def __init__(self, look, exposure, values, camera, seed):
        self.look, self.camera = look, camera
        self.gain = np.array(look.get("gain", [1, 1, 1]), np.float32) * (exposure or 1.0)
        self.values = {name: values[name][camera] for name in IMAGE_SWITCHES if name in values}
        self.rng = np.random.default_rng([seed, ROBOT_CAMERAS.index(camera)])
        self.previous = None

    def __call__(self, image):
        frame = image.astype(np.float32)
        if "motion_blur" in self.values:
            last, self.previous = self.previous, frame
            if last is not None:
                w = self.values["motion_blur"]
                frame = frame * (1 - w) + last * w
        frame = frame * self.gain
        if self.look.get("blur_sigma_px"):
            frame = cv2.GaussianBlur(frame, (0, 0), self.look["blur_sigma_px"])
        p = self.values.get("photometric")
        if p:
            frame = 255 * np.clip(frame * p["brightness"] * np.array(p["gain"], np.float32) / 255, 0, 1) ** p["gamma"]
            frame = (frame - frame.mean()) * p["contrast"] + frame.mean()
            grey = frame @ np.array([0.299, 0.587, 0.114], np.float32)
            frame = grey[..., None] + (frame - grey[..., None]) * p["saturation"]
        n = self.values.get("noise")
        if n:
            sigma = np.sqrt(n["gaussian_sigma"] ** 2 + n["shot_scale"] * np.clip(frame, 0, 255))
            frame = frame + self.rng.standard_normal(frame.shape, dtype=np.float32) * sigma
        out = np.clip(frame, 0, 255).astype(np.uint8)
        quality = self.values.get("jpeg", self.look.get("jpeg_quality"))
        if quality:
            ok, data = cv2.imencode(".jpg", out[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
            out = cv2.imdecode(data, cv2.IMREAD_COLOR)[..., ::-1]
        return out

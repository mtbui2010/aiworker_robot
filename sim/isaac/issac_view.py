"""sim/isaac/issac_view.py: a robot model (URDF) in Isaac Lab on a ground plane, headless (`make run SIM=issac`).

UNVERIFIED: written on a machine without Isaac Lab; every Isaac step follows the Isaac Lab docs page named at it.
Run with the venv python of the container: /sim/.issac_venv/bin/python isaac/issac_view.py --urdf PATH [--gui] [--steps N] [--out PATH]
Headless (default): convert the URDF to USD, spawn it, step N frames, write --out (JSON: module used, USD path, joint names,
limits, positions). Isaac modules are imported only inside main(), so this file imports (and --help works) without Isaac Lab.
"""
import argparse
import importlib
import json
import os
import sys
import time
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
# NVIDIA's module prefix: the current name first, then the older one (as in the Isaac Lab docs of earlier releases)
PREFIXES = ("isaaclab", "omni.isaac.lab")


def parse_args(argv=None, env=None):
    """Read the command line; --urdf may come from the ISSAC_URDF environment variable."""
    env = os.environ if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--gui", action="store_true", help="open a window instead of running headless (needs DISPLAY)")
    p.add_argument("--steps", type=int, default=200, help="frames to step in headless mode (default 200)")
    p.add_argument("--out", type=Path, default=SIM / "out/issac/view.json", help="the JSON result")
    p.add_argument("--urdf", type=Path, default=env.get("ISSAC_URDF"), help="robot model (default: $ISSAC_URDF)")
    p.add_argument("--free-base", action="store_true", help="do not fix the base to the world")
    args = p.parse_args(argv)
    if args.urdf is None:
        p.error("--urdf is required (or set ISSAC_URDF): the robot model comes from the profile / scenes stream")
    if args.steps < 0:
        p.error("--steps must be >= 0")
    if args.gui and not env.get("DISPLAY"):
        p.error("--gui needs a display: DISPLAY is not set (headless is the default)")
    return args


def log(msg):
    """Print a timestamped line (the log file of make logs SIM=issac)."""
    print(f"[issac_view] {time.strftime('%H:%M:%S')} {msg}", flush=True)


def write_result(path, data):
    """Write the JSON result, creating the folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def start_app(headless):
    """docs: tutorials, 'Launching the simulator' (AppLauncher; it must run before any other Isaac import)."""
    for prefix in PREFIXES:
        try:
            app_mod = importlib.import_module(prefix + ".app")
        except ImportError:
            continue
        log(f"AppLauncher from {prefix}.app (headless={headless})")
        return prefix, app_mod.AppLauncher(headless=headless).app
    sys.exit(f"[issac_view] none of {', '.join(p + '.app' for p in PREFIXES)} imports: use /sim/.issac_venv/bin/python")


def convert(prefix, urdf, usd_dir, fix_base):
    """docs: how-to, 'Importing a New Asset' (UrdfConverter / UrdfConverterCfg of <prefix>.sim.converters)."""
    conv = importlib.import_module(prefix + ".sim.converters")
    cfg = conv.UrdfConverterCfg(asset_path=str(urdf), usd_dir=str(usd_dir), usd_file_name=urdf.stem + ".usd",
                                fix_base=fix_base, force_usd_conversion=True)
    return conv.UrdfConverter(cfg).usd_path


def spawn(prefix, usd_path):
    """docs: tutorials, 'Spawning prims' (ground plane, light) and 'Interacting with an articulation'."""
    sim_utils = importlib.import_module(prefix + ".sim")
    assets = importlib.import_module(prefix + ".assets")
    actuators = importlib.import_module(prefix + ".actuators")
    sim = sim_utils.SimulationContext(sim_utils.SimulationCfg(dt=1.0 / 120.0))
    for path, cfg in (("/World/ground", sim_utils.GroundPlaneCfg()), ("/World/light", sim_utils.DomeLightCfg(intensity=2000.0))):
        cfg.func(path, cfg)
    robot = assets.Articulation(assets.ArticulationCfg(
        prim_path="/World/robot", spawn=sim_utils.UsdFileCfg(usd_path=usd_path),
        # stiffness / damping None = the values of the USD (from the URDF)
        actuators={"all": actuators.ImplicitActuatorCfg(joint_names_expr=[".*"], stiffness=None, damping=None)}))
    sim.reset()
    return sim, robot


def joints(robot):
    """Joint names, limits and positions of the first instance (the limits attribute name differs by release)."""
    data = robot.data
    limits = getattr(data, "joint_pos_limits", None)
    limits = getattr(data, "joint_limits", None) if limits is None else limits
    return {"names": list(robot.joint_names), "limits": limits[0].tolist() if limits is not None else None,
            "pos": data.joint_pos[0].tolist()}


def main(argv=None):
    """Convert, spawn and step the robot; the result is written even when a step fails."""
    args = parse_args(argv)
    prefix, app = start_app(not args.gui)
    result = {"module": prefix, "urdf": str(args.urdf), "steps": 0}
    try:
        result["usd"] = convert(prefix, args.urdf, args.out.parent / "usd", fix_base=not args.free_base)
        sim, robot = spawn(prefix, result["usd"])
        result["joints"] = joints(robot)
        write_result(args.out, result)
        while app.is_running() and (args.gui or result["steps"] < args.steps):
            sim.step()
            robot.update(sim.get_physics_dt())
            result["steps"] += 1
        result["joints"] = joints(robot)
        write_result(args.out, result)
        log(f"stepped {result['steps']} frames: done")
        return 0
    except Exception as e:       # keep the error in the result and the log, then close the app
        result["error"] = f"{type(e).__name__}: {e}"
        write_result(args.out, result)
        log(f"failed: {result['error']}")
        raise
    finally:
        app.close()


if __name__ == "__main__":
    sys.exit(main())

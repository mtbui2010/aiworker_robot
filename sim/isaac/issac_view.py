"""sim/isaac/issac_view.py: a robot model or a whole MuJoCo scene in Isaac Lab, headless (`make check SIM=issac`).

Run with the venv python of the container: /venv/issac_venv/bin/python isaac/issac_view.py (--scene NAME | --mjcf FILE | --urdf FILE)
[--gui] [--steps N] [--out PATH]
Source: --scene NAME = sim/scenes/NAME.xml (the file MuJoCo's scene_loader.py loads: robot, shelves, items); --mjcf FILE = any MJCF;
--urdf FILE = a URDF. MJCF goes through Isaac Lab's MjcfConverter, which resolves <include> itself (no flatten step needed).
Headless (default): convert to USD, spawn, step N frames, write --out (JSON: module, USD path, joint names, limits, positions,
drift, and for MJCF a check of the joint and item names against the MJCF). Isaac modules are imported only inside main(),
so this file imports (and --help works) without Isaac Lab.
"""
import argparse
import importlib
import json
import os
import sys
import time
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # scene_source.py sits next to this file
# NVIDIA's module prefix: the current name first, then the older one (as in the Isaac Lab docs of earlier releases)
PREFIXES = ("isaaclab", "omni.isaac.lab")
sys.path.insert(0, str(SIM / "scripts"))                   # scene_loader.py: the one place the ready pose is written
ROBOT_PRIM = "/World/robot"     # where the converted USD is referenced on the stage


def parse_args(argv=None, env=None):
    """Read the command line; --urdf may come from the ISSAC_URDF environment variable."""
    env = os.environ if env is None else env
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--gui", action="store_true", help="open a window instead of running headless (needs DISPLAY)")
    p.add_argument("--steps", type=int, default=200, help="frames to step in headless mode (default 200)")
    p.add_argument("--out", type=Path, default=SIM / "out/issac/view.json", help="the JSON result")
    p.add_argument("--urdf", type=Path, default=env.get("ISSAC_URDF"), help="robot model (default: $ISSAC_URDF)")
    p.add_argument("--mjcf", type=Path, help="an MJCF file (robot or scene): the same source MuJoCo uses")
    p.add_argument("--scene", help="a MuJoCo scene name: the file sim/scenes/NAME.xml")
    p.add_argument("--free-base", action="store_true", help="do not fix the base to the world")
    args = p.parse_args(argv)
    if args.scene:
        args.mjcf = SIM / "scenes" / f"{args.scene}.xml"
        if not args.mjcf.is_file():
            p.error(f"unknown scene {args.scene!r}: no file {args.mjcf}")
    if args.urdf is None and args.mjcf is None:
        p.error("--scene, --mjcf or --urdf is required (or set ISSAC_URDF): the model is the MJCF scene the MuJoCo side loads")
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
    sys.exit(f"[issac_view] none of {', '.join(p + '.app' for p in PREFIXES)} imports: use /venv/issac_venv/bin/python")


def convert(prefix, source, usd_dir, fix_base):
    """docs: how-to, 'Importing a New Asset' (UrdfConverter / MjcfConverter of <prefix>.sim.converters); source is a URDF or MJCF."""
    conv = importlib.import_module(prefix + ".sim.converters")
    if source.suffix == ".xml":     # MJCF: the converter resolves <include> and writes <usd_dir>/<name>/<name>.usda
        cfg = conv.MjcfConverterCfg(asset_path=str(source), usd_dir=str(usd_dir), fix_base=fix_base, force_usd_conversion=True)
        return conv.MjcfConverter(cfg).usd_path
    cfg = conv.UrdfConverterCfg(asset_path=str(source), usd_dir=str(usd_dir), usd_file_name=source.stem + ".usd",
                                fix_base=fix_base, force_usd_conversion=True)
    return conv.UrdfConverter(cfg).usd_path


def mjcf_drives(mjcf):
    """(dof drives, root drives) from the MuJoCo compile of the MJCF: joint name -> (stiffness, damping, armature).

    Root drives are for joints from the world to the root link (lift_joint): PhysX makes them no articulation dof.

    Why: the USD importer cannot read the class-default <position kp= dampratio=> of this model ("Gain and bias prm arrays are not
    in the expected format"), so the USD joints get no drive and the arms would fall. mujoco is in issac_venv; None = not installed.
    """
    try:
        import mujoco
    except ImportError:
        return {}, {}
    model = mujoco.MjModel.from_xml_path(str(mjcf))
    drives, root_drives = {}, {}
    for j in range(model.njnt):
        if model.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE:
            continue                                   # items: not driven
        dof = model.jnt_dofadr[j]
        kp = kv = 0.0
        for a in range(model.nu):                      # a position actuator: gainprm[0] = kp, biasprm[2] = -kv
            if model.actuator_trnid[a, 0] == j:
                kp, kv = float(model.actuator_gainprm[a, 0]), float(-model.actuator_biasprm[a, 2])
        into = root_drives if model.body_parentid[model.jnt_bodyid[j]] == 0 else drives
        into[model.joint(j).name] = (kp, float(model.dof_damping[dof]) + kv, float(model.dof_armature[dof]))
    return drives, root_drives


def drive_root_joints(root_drives, pose):
    """Add a USD linear drive (stiffness, damping, target from the ready pose) to each world->root joint on the stage."""
    import omni.usd
    from pxr import UsdPhysics
    for prim in omni.usd.get_context().get_stage().Traverse():
        if prim.GetName() in root_drives:
            stiffness, damping, _ = root_drives[prim.GetName()]
            drive = UsdPhysics.DriveAPI.Apply(prim, "linear")
            drive.CreateStiffnessAttr(stiffness)
            drive.CreateDampingAttr(damping)
            drive.CreateTargetPositionAttr(pose.get(prim.GetName(), 0.0))


def spawn(prefix, usd_path, drives=None, root_drives=None):
    """docs: tutorials, 'Spawning prims' (ground plane, light) and 'Interacting with an articulation'."""
    sim_utils = importlib.import_module(prefix + ".sim")
    assets = importlib.import_module(prefix + ".assets")
    actuators = importlib.import_module(prefix + ".actuators")
    sim = sim_utils.SimulationContext(sim_utils.SimulationCfg(dt=1.0 / 120.0))
    for path, cfg in (("/World/ground", sim_utils.GroundPlaneCfg()), ("/World/light", sim_utils.DomeLightCfg(intensity=2000.0))):
        cfg.func(path, cfg)
    # no drives: stiffness / damping None = the values of the USD (from the URDF); drives (MJCF): the values MuJoCo compiled
    gains = dict(stiffness=None, damping=None)
    if drives:
        gains = dict(stiffness={n: d[0] for n, d in drives.items()}, damping={n: d[1] for n, d in drives.items()},
                     armature={n: d[2] for n, d in drives.items()})
    robot = assets.Articulation(assets.ArticulationCfg(
        prim_path=ROBOT_PRIM, spawn=sim_utils.UsdFileCfg(usd_path=usd_path),
        actuators={"all": actuators.ImplicitActuatorCfg(joint_names_expr=[".*"], **gains)}))
    if root_drives:
        from scene_loader import READY_POSE         # imported here: it needs mujoco, this file must import without it
        drive_root_joints(root_drives, READY_POSE)
    sim.reset()
    return sim, robot


def joints(robot):
    """Joint names, limits and positions of the first instance (the limits attribute name differs by release)."""
    data = robot.data
    limits = getattr(data, "joint_pos_limits", None)
    limits = getattr(data, "joint_limits", None) if limits is None else limits
    return {"names": list(robot.joint_names), "limits": limits[0].tolist() if limits is not None else None,
            "pos": data.joint_pos[0].tolist()}


def torch_of(array):
    """A torch tensor from an Isaac Lab data field (a ProxyArray in the newer release, a tensor in older ones)."""
    return array.torch if hasattr(array, "torch") else array


def hold_ready_pose(robot):
    """Put the robot in the MuJoCo scene's READY_POSE (sim/scripts/scene_loader.py) and return it as the joint target.

    Why: the drives hold a target; without one the arms would sink to zero. Joints that are no dof here (lift_joint) are skipped.
    """
    from scene_loader import READY_POSE             # imported here: it needs mujoco
    target = torch_of(robot.data.default_joint_pos).clone()
    for index, name in enumerate(robot.joint_names):
        if name in READY_POSE:
            target[:, index] = READY_POSE[name]
    robot.write_joint_state_to_sim(target, target * 0.0)
    return target


def stage_names():
    """(joint names, item names) on the open stage, read with pxr: moving joints (not fixed) and rigid bodies named pick_*."""
    import omni.usd
    from pxr import UsdPhysics
    prims = list(omni.usd.get_context().get_stage().Traverse())
    moving = [p.GetName() for p in prims if p.IsA(UsdPhysics.Joint) and not p.IsA(UsdPhysics.FixedJoint)]
    items = [p.GetName() for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI) and p.GetName().startswith("pick_")]
    return moving, items


def check_against_mjcf(mjcf, stage_joints, dof_names, item_names):
    """Compare the Isaac names with the names the MJCF (MuJoCo's source) promises.

    stage_joints = moving joints in the USD (must equal the MJCF joints); dof_names = the articulation's dofs: a joint from the
    world to the root link (lift_joint here) is in the USD but PhysX does not make it a dof: listed as not_dof, not an error.
    """
    import scene_source
    want_joints, want_items = set(scene_source.robot_joint_names(mjcf)), set(scene_source.item_names(mjcf))
    return {"joints_missing": sorted(want_joints - set(stage_joints)), "joints_extra": sorted(set(stage_joints) - want_joints),
            "items_missing": sorted(want_items - set(item_names)), "items_extra": sorted(set(item_names) - want_items),
            "not_dof": sorted(set(stage_joints) - set(dof_names)), "dofs": len(dof_names),
            "actuated": scene_source.actuated_joint_names(mjcf),
            "ok": want_joints == set(stage_joints) and want_items == set(item_names)}


def drift(first, last, names):
    """Per-joint change of position over the run, largest first, and the largest absolute change."""
    deltas = {n: abs(b - a) for n, a, b in zip(names, first, last)}
    ranked = sorted(deltas.items(), key=lambda kv: -kv[1])
    return {"max_abs": ranked[0][1] if ranked else 0.0, "largest": dict(ranked[:5])}


def main(argv=None):
    """Convert, spawn and step the robot; the result is written even when a step fails."""
    args = parse_args(argv)
    source = args.mjcf or args.urdf     # an explicit MJCF / scene wins over $ISSAC_URDF
    prefix, app = start_app(not args.gui)
    result = {"module": prefix, "source": str(source), "steps": 0}
    try:
        result["usd"] = convert(prefix, source, args.out.parent / "usd", fix_base=not args.free_base)
        drives, root_drives = mjcf_drives(args.mjcf) if args.mjcf else ({}, {})
        sim, robot = spawn(prefix, result["usd"], drives, root_drives)
        target = hold_ready_pose(robot) if args.mjcf else None
        result["joints"] = joints(robot)
        first = target[0].tolist() if target is not None else result["joints"]["pos"]
        if args.mjcf:
            stage_joints, stage_items = stage_names()
            result["check"] = check_against_mjcf(args.mjcf, stage_joints, result["joints"]["names"], stage_items)
            log(f"names vs MJCF: ok={result['check']['ok']}")
        write_result(args.out, result)
        while app.is_running() and (args.gui or result["steps"] < args.steps):
            if target is not None:
                robot.set_joint_position_target(target)     # the drives hold the ready pose
                robot.write_data_to_sim()
            sim.step()
            robot.update(sim.get_physics_dt())
            result["steps"] += 1
        result["joints"] = joints(robot)
        result["drift"] = drift(first, result["joints"]["pos"], result["joints"]["names"])
        result["drift"]["root_pos_w"] = robot.data.root_pos_w[0].tolist()     # the base must stay where it was put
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

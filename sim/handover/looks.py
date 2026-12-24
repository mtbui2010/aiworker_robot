"""What the robot model lacks to look like the real SG2: shiny black paint, silver screws on the finger links, pale pads.

Visual only: no contacts and no mass are added, so the physics is the same with or without it. The pale pad faces are
the colour of the pad boxes (collision geoms of world.py); their shape is untouched.
"""
import mujoco

# name -> (rgba, specular, shininess, reflectance). Assumed: matched by eye to crops of the real frames.
PAINT = {"robot_paint": ([0.17, 0.185, 0.22, 1], 1.0, 0.25, 0.0),      # arm links: bluish black, broad highlights
         "gripper_metal": ([0.07, 0.076, 0.088, 1], 0.45, 0.6, 0.0),  # linkage and finger tips: dark anodised
         "gripper_plate": ([0.055, 0.058, 0.063, 1], 0.05, 0.2, 0.0), # gripper base plate: matte black
         "screw_steel": ([0.70, 0.72, 0.75, 1], 1.0, 0.8, 0.0),
         "bottle_gloss": ([1, 1, 1, 1], 0.9, 0.85, 0.0)}              # glossy sleeve and cap (colour: the geom's own)
PAD_RGBA = [0.34, 0.35, 0.37, 1]
# pivot screws of the linkage, (y, z) in the finger link's frame (m), measured on the mesh's side profile
SCREWS = {"r1": [(0.0, 0.0), (0.0345, -0.0250), (0.0494, 0.0285)], "l1": [(0.0, 0.0), (-0.0345, -0.0250), (-0.0494, 0.0285)],
          "r2": [(0.0, 0.0), (0.0035, 0.030)], "l2": [(0.0, 0.0), (-0.0035, 0.030)]}
FACE_X = 0.0133  # m: the side faces of the finger links are at +-13 mm
ALONG_X = [0.7071068, 0.0, 0.7071068, 0.0]  # turns a cylinder's axis from z to x


def _visual(body, **kwargs):
    body.add_geom(contype=0, conaffinity=0, mass=0, group=2, **kwargs)


def dress(spec):
    """Repaint the robot and add the screw heads to the four fingers of both hands."""
    for name, (rgba, specular, shininess, reflectance) in PAINT.items():
        spec.add_material(name=name, rgba=rgba, specular=specular, shininess=shininess, reflectance=reflectance)
    for body in spec.bodies:
        for geom in body.geoms:
            if geom.type != mujoco.mjtGeom.mjGEOM_MESH and geom.meshname == "":
                continue
            if geom.meshname == "gripper_base":
                geom.material = "gripper_plate"
            elif geom.meshname.startswith("gripper_"):
                geom.material = "gripper_metal"
            elif geom.meshname.startswith("arm_") and geom.material == "black":
                geom.material = "robot_paint"
    for geom in spec.body("pick_bottle").geoms:
        if not geom.material:  # a pictured bottle (room look) keeps its own material
            geom.material = "bottle_gloss"
    for side in "lr":
        for finger, points in SCREWS.items():
            body = spec.body(f"gripper_{side}_{finger}")
            for y, z in points:
                for face in (-FACE_X, FACE_X):
                    _visual(body, type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[0.0043, 0.0007, 0], pos=[face, y, z],
                            quat=ALONG_X, material="screw_steel")
                    _visual(body, type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[0.0016, 0.0009, 0], pos=[face, y, z],
                            quat=ALONG_X, rgba=[0.08, 0.08, 0.09, 1])

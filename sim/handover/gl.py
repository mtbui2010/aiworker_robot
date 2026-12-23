"""How MuJoCo renders: on the CPU by default (Mesa's software device), on the GPU only when asked.

Call setup() before anything imports mujoco. In CPU mode it raises when no software device exists, so a render can
never fall back to the GPU by accident. GPU mode (run.py --gpu) is plain EGL; it is for when the GPU has room.
"""
import os
import sys

MESA_VENDOR = "/usr/share/glvnd/egl_vendor.d/50_mesa.json"  # loads Mesa's EGL only, not the GPU vendor's
MODE = "HANDOVER_GL"                                        # "cpu" | "gpu", inherited by worker processes


def setup(gpu=False):
    """Set the environment so every MuJoCo renderer of this process runs the chosen way."""
    mode = "gpu" if gpu else "cpu"
    if "mujoco" in sys.modules and os.environ.get(MODE) != mode:
        raise RuntimeError("gl.setup() must run before mujoco is imported")
    os.environ.update({"MUJOCO_GL": "egl", "PYOPENGL_PLATFORM": "egl", MODE: mode})
    if mode == "cpu":
        os.environ.update({"LIBGL_ALWAYS_SOFTWARE": "1", "GALLIUM_DRIVER": "llvmpipe", "CUDA_VISIBLE_DEVICES": "",
                           "__EGL_VENDOR_LIBRARY_FILENAMES": MESA_VENDOR, "VK_ICD_FILENAMES": "/nonexistent"})
        os.environ["MUJOCO_EGL_DEVICE_ID"] = str(_software_device())


def _software_device():
    """Index of the EGL device that declares itself software."""
    from mujoco.egl import egl_ext
    from OpenGL import EGL
    from OpenGL.EGL.EXT.device_query import eglQueryDeviceStringEXT

    for index, device in enumerate(egl_ext.eglQueryDevicesEXT()):
        if b"EGL_MESA_device_software" in eglQueryDeviceStringEXT(device, EGL.EGL_EXTENSIONS):
            return index
    raise RuntimeError("no Mesa software EGL device: CPU rendering is not available on this machine")


def renderer_name():
    """GL_RENDERER of the current context (call after a mujoco.Renderer exists)."""
    from OpenGL import GL

    return GL.glGetString(GL.GL_RENDERER).decode()


def check(name):
    """Refuse a renderer that is not what was asked for."""
    if os.environ.get(MODE) == "cpu" and "llvmpipe" not in name and "softpipe" not in name:
        raise RuntimeError(f"refusing to render on {name!r}: CPU mode renders in software only")

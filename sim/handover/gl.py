"""CPU-only rendering: MuJoCo's EGL backend on Mesa's software device (llvmpipe), never on a GPU.

Call use_cpu() before anything imports mujoco. It raises when no software device exists, so a render can never fall
back to the GPU by accident.
"""
import os
import sys

MESA_VENDOR = "/usr/share/glvnd/egl_vendor.d/50_mesa.json"  # loads Mesa's EGL only, not the GPU vendor's


def use_cpu():
    """Set the environment so every MuJoCo renderer of this process runs in software."""
    if "mujoco" in sys.modules and os.environ.get("HANDOVER_CPU_GL") != "1":
        raise RuntimeError("gl.use_cpu() must run before mujoco is imported")
    os.environ.update({"MUJOCO_GL": "egl", "PYOPENGL_PLATFORM": "egl", "LIBGL_ALWAYS_SOFTWARE": "1",
                       "GALLIUM_DRIVER": "llvmpipe", "CUDA_VISIBLE_DEVICES": "",
                       "__EGL_VENDOR_LIBRARY_FILENAMES": MESA_VENDOR, "VK_ICD_FILENAMES": "/nonexistent"})
    os.environ["MUJOCO_EGL_DEVICE_ID"] = str(_software_device())
    os.environ["HANDOVER_CPU_GL"] = "1"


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

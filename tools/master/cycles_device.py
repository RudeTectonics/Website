"""Choose the Cycles device from the command line: CPU (default), OPTIX, CUDA, HIP, METAL or ONEAPI.

A GPU type enables every device of that type and fails loudly if none is found, so a paid GPU instance never
silently renders on its CPU.
"""
import bpy


def use_device(kind="CPU"):
    sc = bpy.context.scene
    kind = (kind or "CPU").upper()
    if kind == "CPU":
        sc.cycles.device = "CPU"
        return []
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = kind
    prefs.get_devices()
    used = []
    for d in prefs.devices:
        d.use = d.type == kind
        if d.use:
            used.append(d.name)
    if not used:
        raise SystemExit(f"[cycles_device] no {kind} device found; refusing to fall back to CPU")
    sc.cycles.device = "GPU"
    print("[cycles_device]", kind, used)
    return used

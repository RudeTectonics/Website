"""Replace the cameras of a saved city .blend with the current plan.VIEWS (no rebuild).

    python recam.py BLEND TERRAIN_DIR
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import city  # noqa: E402

blend, tdir = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=blend)
for ob in list(bpy.data.objects):
    if ob.type == "CAMERA" and ob.name.startswith("cam_"):
        bpy.data.objects.remove(ob, do_unlink=True)
city.build_cameras(tdir)
bpy.ops.wm.save_mainfile()
print("[recam] cameras:", sorted(o.name for o in bpy.data.objects if o.type == "CAMERA"))

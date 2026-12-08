"""
Production base: the Phase 3 city (plaza with the meridian wall, sundial and 40 ft cube; downtown; hillsides) without
the Phase 3 museum concept A (the glass precinct is the museum now), the grey placeholder project sites and the
stand-in street life.

    python strip.py hA.blend OUT.blend
"""
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, out = argv[:2]
bpy.ops.wm.open_mainfile(filepath=src)
gone = []
for cname in ("museum3", "street_life"):
    c = bpy.data.collections.get(cname)
    if c is not None:
        for ob in list(c.all_objects):
            gone.append(ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)
for n in ("project_sites_PLACEHOLDER",):
    ob = bpy.data.objects.get(n)
    if ob is not None:
        gone.append(n)
        bpy.data.objects.remove(ob, do_unlink=True)
bpy.ops.outliner.orphans_purge(do_recursive=True)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=False)
print("[strip] removed", len(gone), "objects; saved", out)

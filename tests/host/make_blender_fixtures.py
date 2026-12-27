"""Generate disposable Blender scenes with known validation outcomes."""
from pathlib import Path
import sys
import bpy

output = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
output.mkdir(parents=True, exist_ok=True)

def scene(name, scale=None, missing_uv=False):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    if scale is not None:
        bpy.ops.mesh.primitive_cube_add(size=1)
        obj = bpy.context.object
        obj.name = name
        obj.scale = scale
        if missing_uv:
            obj.data.uv_layers.remove(obj.data.uv_layers.active)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output / (name + ".blend")))

scene("clean", (1, 1, 1))
scene("warning", (2, 1, 1))
scene("broken", (-1, 1, 1), missing_uv=True)
scene("empty")

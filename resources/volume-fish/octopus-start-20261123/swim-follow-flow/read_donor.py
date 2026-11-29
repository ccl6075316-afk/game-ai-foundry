"""Read existing authored Blender poses and bind data into a disposable working directory."""
from pathlib import Path
import runpy
import sys

import bpy
import numpy as np

here = Path(__file__).resolve().parent
old = here.parent / "swim-follow-23-42"
work = Path(sys.argv[-1])
work.mkdir(parents=True, exist_ok=True)
runpy.run_path(str(old / "sample.py"), run_name="__main__")
bpy.ops.wm.open_mainfile(filepath=str(old / "swim.blend"))
scene = bpy.context.scene
group = bpy.data.collections["GRAY_REVIEW"]
rig = next(obj for obj in group.objects if obj.type == "ARMATURE")
meshes = [obj for obj in group.objects if obj.type == "MESH"]
labels = {"Octopus_gray_skin": "skin", "Paired_sucker_rows_512_cups": "cups"}
poses = {obj.name: [] for obj in meshes}
roots = []
for f in range(scene.frame_start, scene.frame_end + 1):
    scene.frame_set(f)
    deps = bpy.context.evaluated_depsgraph_get()
    roots.append(np.asarray(rig.matrix_world @ rig.pose.bones["Root"].matrix))
    for obj in meshes:
        evaluated = obj.evaluated_get(deps)
        world = np.asarray(evaluated.matrix_world)
        verts = evaluated.data.vertices
        xyz = np.empty(len(verts) * 3, np.float32)
        verts.foreach_get("co", xyz)
        poses[obj.name].append((xyz.reshape(-1, 3) @ world[:3,:3].T + world[:3,3]).astype("f4"))
for name, values in poses.items():
    np.save(work / (labels.get(name, name) + "-target.npy"), values)
np.savez(work / "skeleton.npz", root=np.asarray(roots))

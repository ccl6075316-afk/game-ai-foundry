"""Read the previous whole eight-arm pose in Blender world coordinates."""
from pathlib import Path
import sys
import bpy
import numpy as np

here = Path(__file__).resolve().parent
work = Path(sys.argv[-1])
bpy.ops.wm.open_mainfile(filepath=str(here.parent / "eight-arm-glide/swim.blend"))
bpy.context.scene.frame_set(1)
group = bpy.data.collections["GRAY_REVIEW"]
rig = next(obj for obj in group.objects if obj.type == "ARMATURE")
names = {"Octopus_gray_skin": "skin", "Paired_sucker_rows_512_cups": "cups"}
data = {}
deps = bpy.context.evaluated_depsgraph_get()
for obj in group.objects:
    if obj.type != "MESH":
        continue
    evaluated = obj.evaluated_get(deps)
    xyz = np.empty(3 * len(evaluated.data.vertices), dtype=np.float32)
    evaluated.data.vertices.foreach_get("co", xyz)
    matrix = np.asarray(evaluated.matrix_world)
    data[names.get(obj.name, obj.name)] = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
for tag in ("L_IV", "L_III", "L_II", "L_I", "R_I", "R_II", "R_III", "R_IV"):
    chain = [rig.pose.bones[f"{tag}_{j:02}"] for j in range(64)]
    data[tag + "_head"] = np.asarray([tuple(rig.matrix_world @ b.head) for b in chain] + [tuple(rig.matrix_world @ chain[-1].tail)])
    data[tag + "_matrix"] = np.asarray([np.asarray(rig.matrix_world @ b.matrix) for b in chain])
data["root"] = np.asarray(rig.matrix_world @ rig.pose.bones["Root"].matrix)
skin = group.objects["Octopus_gray_skin"]
skin.data.calc_loop_triangles()
data["skin_edges"] = np.array([tuple(e.vertices) for e in skin.data.edges])
data["skin_faces"] = np.array([tuple(t.vertices) for t in skin.data.loop_triangles])
np.savez(work / "base.npz", **data)
late = {name: [] for name in ["skin", "cups"]}
for tick in range(1, 22):
    bpy.context.scene.frame_set(tick)
    for name, label in names.items():
        evaluated = group.objects[name].evaluated_get(deps)
        xyz = np.empty(3 * len(evaluated.data.vertices), dtype=np.float32)
        evaluated.data.vertices.foreach_get("co", xyz)
        late[label].append(xyz.reshape(-1, 3))
for name, poses in late.items():
    np.save(work / ("late-" + name + ".npy"), np.asarray(poses))
print("Read", list(data), "rig world transform", rig.matrix_world)

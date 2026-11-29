"""Reopen the authored file; test the actual deformed surface and independently export the shot."""
from pathlib import Path
import hashlib
import json
import struct
import sys
import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

here = Path(__file__).resolve().parent
if "--destination" in sys.argv:
    here = Path(sys.argv[sys.argv.index("--destination") + 1])
work = Path(sys.argv[-1])
bpy.ops.wm.open_mainfile(filepath=str(here / "swim.blend"))
group = bpy.data.collections["GRAY_REVIEW"]
skin = group.objects["Octopus_gray_skin"]
rig = next(obj for obj in group.objects if obj.type == "ARMATURE")
material = np.load(here.parent / "glide-r30/material.npz")
want = np.load(work / "skin-target.npy", mmap_mode="r")
skin.data.calc_loop_triangles()
faces = np.asarray([tuple(t.vertices) for t in skin.data.loop_triangles])
indices = faces.tolist()
adjacent = [set(f) for f in indices]
owner = material["skin_weights"][faces].mean(axis=1).argmax(axis=1)
station = np.zeros(len(faces))
for a, rod in enumerate(material["rest_rods"]):
    mask = owner == a
    d = rod[-1] - rod[0]
    station[mask] = (material["skin_rest"][faces[mask]].mean(axis=1) - rod[0]) @ d / (d @ d)
errors, intersections, all_points = [], [], []
for tick in range(115):
    bpy.context.scene.frame_set(1+tick//2, subframe=.5*(tick%2))
    mesh = skin.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    xyz = np.empty(len(mesh.vertices)*3, np.float32)
    mesh.vertices.foreach_get("co", xyz)
    xyz = xyz.reshape(-1, 3)
    if not np.isfinite(xyz).all():
        raise ValueError("nonfinite posed skin")
    if tick % 2 == 0:
        error = np.linalg.norm(xyz - want[tick//2], axis=1)
        errors.append([float(np.mean(error)), float(np.percentile(error, 99)), float(np.max(error))])
    tree = BVHTree.FromPolygons(xyz, indices, all_triangles=True)
    hits = np.array([(i,j) for i,j in tree.overlap(tree) if i<j and adjacent[i].isdisjoint(adjacent[j])], int).reshape(-1,2)
    pairs = (owner[hits[:,0]] != owner[hits[:,1]]) & (station[hits].min(axis=1) > .24)
    intersections.append([len(hits), int(pairs.sum())])
    if tick % 8 == 0:
        all_points.append([tick, hits.tolist()])
np.savez(work / "contacts.npz", frames=json.dumps(all_points))
bpy.context.scene.frame_set(1)
bpy.ops.object.select_all(action="DESELECT")
for o in group.objects:
    o.select_set(True)
bpy.context.view_layer.objects.active = rig
cold = work / "cold.glb"
bpy.ops.export_scene.gltf(filepath=str(cold), export_format="GLB", use_selection=True,
    export_animation_mode="ACTIVE_ACTIONS", export_nla_strips_merged_animation_name="FollowThrough",
    export_frame_range=True, export_force_sampling=True, export_anim_slide_to_zero=True)
result = (here / "swim.glb").read_bytes()
doc = json.loads(result[20:20+struct.unpack_from("<I", result, 12)[0]])
report = {
    "glb_sha256": hashlib.sha256(result).hexdigest(),
    "source_sha256": hashlib.sha256((here / "swim.blend").read_bytes()).hexdigest(),
    "cold_export_identical": result == cold.read_bytes(),
    "triangles": sum(doc["accessors"][p["indices"]]["count"]//3 for m in doc["meshes"] for p in m["primitives"]),
    "joints": len(doc["skins"][0]["joints"]), "animation": [a["name"] for a in doc["animations"]],
    "skin_error_units_over_58_frames_maximum_of_mean_p99_max": np.max(errors, axis=0).tolist(),
    "contact_pairs_count_by_60hz_tick_total_and_interarm_beyond_web": intersections,
}
(here / "source-check.json").write_text(json.dumps(report, indent=2), encoding="utf8")
print("Cold export", report["cold_export_identical"], "skin fit", np.max(errors,axis=0), "contacts max", np.max(intersections,axis=0))
if not report["cold_export_identical"]:
    raise ValueError("cold export differs")

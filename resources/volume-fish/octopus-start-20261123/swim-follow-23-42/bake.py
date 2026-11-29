"""Author a single 1.90-second clip on the existing 513-bone project specimen."""
from pathlib import Path
import json
import sys
import bpy
from mathutils import Matrix
import numpy as np

HERE = Path(__file__).resolve().parent
work = Path(sys.argv[-1])
destination = Path(sys.argv[sys.argv.index("--destination") + 1]) if "--destination" in sys.argv else HERE
tags = json.loads((HERE / "reference_tracks.json").read_text(encoding="utf8"))["tags"]
base = np.load(work / "base.npz")
motion = np.load(work / "skeleton.npz")
bpy.ops.wm.open_mainfile(filepath=str(HERE.parent / "eight-arm-glide/swim.blend"))
scene = bpy.context.scene
scene.frame_set(1)
group = bpy.data.collections["GRAY_REVIEW"]
rig = next(obj for obj in group.objects if obj.type == "ARMATURE")
for obj in group.objects:
    if obj.type == "MESH" and obj.data.shape_keys:
        obj.shape_key_clear()
rig.animation_data_clear()
all_bones = [rig.pose.bones["Root"]] + [rig.pose.bones[f"{tag}_{j:02}"] for tag in tags for j in range(64)]
base_matrices = np.concatenate([base["root"][None]] + [base[tag + "_matrix"] for tag in tags])
rest = np.asarray([np.asarray(b.bone.matrix_local) for b in all_bones])
index = {b.name: i for i, b in enumerate(all_bones)}
parents = np.array([index[b.parent.name] if b.parent else 0 for b in all_bones])
relative = np.linalg.inv(rest[parents]) @ rest
relative[0] = rest[0]
offsets = (np.linalg.inv(base_matrices[parents]) @ base_matrices)[:, :3, 3]
count = len(motion["source_frames"])
scene.frame_start, scene.frame_end, scene.render.fps, scene.render.fps_base = 1, count, 30, 1.
pose = np.broadcast_to(np.eye(4), (count, len(all_bones), 4, 4)).copy()
pose[:, 0] = motion["root"]
pose[:, 1:, :3, :3] = motion["rotation"].reshape(count, -1, 3, 3) @ base_matrices[None, 1:, :3, :3]
for j in range(1, len(all_bones)):
    parent = pose[:, parents[j]]
    pose[:, j, :3, 3] = parent[:, :3, :3] @ offsets[j] + parent[:, :3, 3]
local = np.linalg.inv(relative)[None] @ np.linalg.inv(pose[:, parents]) @ pose
local[:, 0] = np.linalg.inv(rest[0]) @ pose[:, 0]
for j, bone in enumerate(all_bones):
    previous = None
    for f in range(count):
        location, quat, scale = Matrix(local[f, j].tolist()).decompose()
        if previous is not None:
            quat.make_compatible(previous)
        previous = quat.copy()
        bone.rotation_quaternion = quat
        bone.keyframe_insert("rotation_quaternion", frame=f+1, group=bone.name.split("_")[0])
        if j == 0 or f == 0:
            bone.location = location
            bone.scale = scale
            bone.keyframe_insert("location", frame=f+1, group="Attachment")
            bone.keyframe_insert("scale", frame=f+1, group="Attachment")
rig.animation_data.action.name = "FollowThrough"
def linear(action):
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    for key in fc.keyframe_points:
                        key.interpolation = "LINEAR"
linear(rig.animation_data.action)
samples = list(range(count))
skinning = []
for f in samples:
    scene.frame_set(f+1)
    actual = np.asarray([np.asarray(b.matrix) for b in all_bones])
    skinning.append(actual @ np.linalg.inv(rest))
for obj in group.objects:
    if obj.type != "MESH":
        continue
    label = {"Octopus_gray_skin": "skin", "Paired_sucker_rows_512_cups": "cups"}.get(obj.name, obj.name)
    target = np.load(work / (label + "-target.npy"))
    world = np.asarray(obj.matrix_world)
    vertices = obj.data.vertices
    slots = max(len(v.groups) for v in vertices)
    weights = np.zeros((len(vertices), slots))
    joints = np.zeros(weights.shape, int)
    for vertex in vertices:
        for c, group_weight in enumerate(vertex.groups):
            weights[vertex.index, c] = group_weight.weight
            joints[vertex.index, c] = index[obj.vertex_groups[group_weight.group].name]
    weights /= weights.sum(1, keepdims=True)
    obj.shape_key_add(name="Basis")
    for k, f in enumerate(samples):
        transform = np.einsum("nj,njxy->nxy", weights, skinning[k][joints]) @ world
        xyz = np.linalg.solve(transform[:, :3, :3], (target[f] - transform[:, :3, 3])[..., None])[..., 0]
        shape = obj.shape_key_add(name=f"Tissue_{f:02}", from_mix=False)
        shape.data.foreach_set("co", xyz.astype("float32").ravel())
        if k > 0:
            shape.value = 0.
            shape.keyframe_insert("value", frame=samples[k-1]+1)
        shape.value = 1.
        shape.keyframe_insert("value", frame=f+1)
        if k+1 < len(samples):
            shape.value = 0.
            shape.keyframe_insert("value", frame=samples[k+1]+1)
        shape.value = 0.
    linear(obj.data.shape_keys.animation_data.action)
scene.frame_set(1)
bpy.ops.outliner.orphans_purge(do_recursive=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(destination / "swim.blend"), compress=True)
bpy.ops.object.select_all(action="DESELECT")
for obj in group.objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.export_scene.gltf(filepath=str(destination / "swim.glb"), export_format="GLB",
    use_selection=True, export_animation_mode="ACTIVE_ACTIONS",
    export_nla_strips_merged_animation_name="FollowThrough",
    export_frame_range=True, export_force_sampling=True, export_anim_slide_to_zero=True)

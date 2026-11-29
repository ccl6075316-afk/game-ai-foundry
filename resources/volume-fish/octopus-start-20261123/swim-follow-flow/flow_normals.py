"""Recover wrist morph normals from the posed triangles at the baked tissue keys."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
from scipy.spatial.transform import Rotation, Slerp


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1.e-12)


def vertex_normals(vertices, faces):
    tri = vertices[faces]
    face = unit(np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]))
    normals = np.zeros_like(vertices)
    for k in range(3):
        a = unit(tri[:, (k+1)%3]-tri[:, k])
        b = unit(tri[:, (k+2)%3]-tri[:, k])
        angle = np.arccos(np.clip((a*b).sum(1), -1., 1.))
        np.add.at(normals, faces[:, k], face * angle[:, None])
    return unit(normals)


def repair(input_path, output_path):
    blob = bytearray(input_path.read_bytes())
    input_hash = hashlib.sha256(blob).hexdigest()
    size = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(blob[20:20+size])
    widths = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}
    types = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}

    def read(index):
        a = doc["accessors"][index]
        view = doc["bufferViews"][a["bufferView"]]
        if "byteStride" in view or "sparse" in a:
            raise ValueError("Expected this shot's dense, tightly packed attributes")
        return np.frombuffer(blob, types[a["componentType"]], count=a["count"]*widths[a["type"]],
                             offset=28+size+view.get("byteOffset", 0)+a.get("byteOffset", 0)).reshape(a["count"], -1)

    nodes = doc["nodes"]
    skin_node = next(i for i, n in enumerate(nodes) if n["name"] == "Octopus_gray_skin")
    mesh = doc["meshes"][nodes[skin_node]["mesh"]]
    prim = mesh["primitives"][0]
    targets = prim["targets"]
    if mesh["extras"]["targetNames"] != [f"Tissue_{k:02}" for k in range(len(targets))]:
        raise ValueError("Expected one tissue morph per authored sample")
    keys = [t["NORMAL"] for t in targets]
    if len(set(keys)) != len(keys) or any(key in doc["accessors"][i] for i in keys for key in ("min", "max")):
        raise ValueError("Expected independent normal accessors without stored bounds")
    attr = prim["attributes"]
    skin = doc["skins"][nodes[skin_node]["skin"]]
    bind = read(skin["inverseBindMatrices"]).reshape(-1,4,4).transpose(0,2,1)
    faces = read(prim["indices"]).reshape(-1,3)
    position = read(attr["POSITION"]).astype(float)
    basis = read(attr["NORMAL"]).astype(float)
    joints, weights = read(attr["JOINTS_0"]), read(attr["WEIGHTS_0"])
    anim = doc["animations"][0]
    ts = np.arange(len(targets)) / 30.
    trs = {k: np.repeat(np.array([n.get(k, default) for n in nodes], float)[None], len(ts), axis=0)
           for k, default in (("translation", [0,0,0]), ("rotation", [0,0,0,1]), ("scale", [1,1,1]))}
    for channel in anim["channels"]:
        k, node = channel["target"]["path"], channel["target"]["node"]
        if k not in trs and node != skin_node:
            continue
        samp = anim["samplers"][channel["sampler"]]
        times = read(samp["input"]).ravel()
        values = read(samp["output"]).reshape(len(times), -1)
        nearest = abs(times[:, None] - ts).argmin(axis=0)
        sampled = values[nearest]
        if len(times) > 1 and (abs(times[nearest] - ts).max() > 1.e-5):
            if samp["interpolation"] == "STEP":
                sampled = values[np.clip(np.searchsorted(times, ts+1.e-7, side="right")-1, 0, len(times)-1)]
            elif k == "rotation":
                sampled = Slerp(times, Rotation.from_quat(values))(np.clip(ts, times[0], times[-1])).as_quat()
            else:
                sampled = np.stack([np.interp(ts, times, v) for v in values.T], axis=1)
        if k == "weights":
            if not np.allclose(sampled, np.eye(len(ts)), atol=1.e-6):
                raise ValueError("Tissue corrections do not coincide with unit morph keys")
        else:
            trs[k][:, node] = sampled
    local = np.broadcast_to(np.eye(4), (len(ts), len(nodes), 4, 4)).copy()
    local[:, :, :3, :3] = (Rotation.from_quat(trs["rotation"].reshape(-1,4)).as_matrix().reshape(len(ts),-1,3,3)
                           * trs["scale"][:, :, None, :])
    local[:, :, :3, 3] = trs["translation"]
    def visit(i):
        for j in nodes[i].get("children", []):
            local[:, j] = local[:, i] @ local[:, j]
            visit(j)
    for root in doc["scenes"][doc.get("scene",0)]["nodes"]:
        visit(root)
    bone = local[:, skin["joints"]] @ bind
    dominant = joints[np.arange(len(joints)), weights.argmax(1)]
    crown = (dominant > 0) & ((dominant-1) % 64 < 22)
    err, fixed = [], []
    for f, t in enumerate(targets):
        transform = np.einsum("vbij,vb->vij", bone[f, joints], weights)
        linear = transform[:, :3, :3]
        xyz = (linear @ (position+read(t["POSITION"]))[:, :, None])[:, :, 0] + transform[:, :3, 3]
        geometric = vertex_normals(xyz, faces)
        encoded = read(t["NORMAL"])
        def errors(n):
            rendered = unit((linear @ n[:, :, None])[:, :, 0])
            return np.degrees(np.arccos(np.clip((rendered * geometric).sum(1), -1., 1.)))
        err.append(errors(basis+encoded))
        pre = unit(np.linalg.solve(linear, geometric[:, :, None])[:, :, 0])
        encoded[:] = pre - basis
        fixed.append(errors(basis+encoded))
    output_path.write_bytes(blob)
    def summary(a):
        a = np.asarray(a)
        return {k: np.percentile(v, [50, 90, 95, 99]).tolist() for k, v in
                (("all", a), ("wrist_base", a[:, crown]), ("free_arm", a[:, (dominant>0)&~crown]))}
    return {"input_sha256": input_hash, "output_sha256": hashlib.sha256(blob).hexdigest(),
            "skin_normal_targets": len(keys), "stored_bounds": False, "quantiles": [50,90,95,99],
            "degrees_before": summary(err), "degrees_after": summary(fixed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path, help="Also save normal error quantiles and asset hashes as JSON")
    args = parser.parse_args()
    result = json.dumps(repair(args.input, args.output), indent=2)
    if args.report:
        args.report.write_text(result + "\n", encoding="utf8")
    print(result)

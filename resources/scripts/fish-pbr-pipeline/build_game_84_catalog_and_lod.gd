extends SceneTree
## Headless Godot 4.7.1 Stage 6 Builder:
## Generates:
##   1) res://assets/models/fish/motion/fish-lod.res  (LOD1/LOD2/LOD3 index streams for all 84 GLBs)
##   2) res://assets/models/fish/motion/pbr_catalog_84_20261208.json (SHA-256 locked 84-species catalog + mouth recipes)
##   3) res://assets/models/fish/motion/motion.json   (84-species FoundryFishMotion profiles)

const META_PATH := "/Users/czl/.gemini/antigravity/brain/8a6dc941-f9ca-4747-ac72-73d43edbfabf/scratch/stage6_species_meta_84.json"
const LOD_OUT := "res://assets/models/fish/motion/fish-lod.res"
const CATALOG_OUT := "res://assets/models/fish/motion/pbr_catalog_84_20261208.json"
const MOTION_OUT := "res://assets/models/fish/motion/motion.json"
const FishMotionScript := preload("res://scripts/aquarium/FoundryFishMotion.gd")

func _sha256_bytes(bytes: PackedByteArray) -> String:
    var ctx := HashingContext.new()
    ctx.start(HashingContext.HASH_SHA256)
    ctx.update(bytes)
    return ctx.finish().hex_encode()

func _detect_body_bones(sk: Skeleton3D, root_rot_y: float) -> Dictionary:
    var rot_basis := Basis(Vector3.UP, root_rot_y)
    var n := sk.get_bone_count()
    var bnames: Array[String] = []
    for i in n:
        bnames.append(sk.get_bone_name(i))

    var chain: Array[String] = []
    # Strategy 1: explicit known axial chains in order
    if sk.find_bone("body_00") >= 0:
        for i in range(0, 80):
            var nm := "body_%02d" % i
            if sk.find_bone(nm) >= 0:
                chain.append(nm)
        for nm in ["spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "spine_06",
                   "tail_00", "tail_01", "tail_02", "tail_fluke_base", "tail_fluke_tip"]:
            if sk.find_bone(nm) >= 0 and nm not in chain:
                chain.append(nm)
    elif sk.find_bone("Body_00") >= 0:
        for i in range(0, 80):
            var nm := "Body_%02d" % i
            if sk.find_bone(nm) >= 0:
                chain.append(nm)
    elif sk.find_bone("Head") >= 0 and sk.find_bone("Trunk") >= 0:
        for nm in ["Head", "Trunk", "RearTrunk", "PeduncleA", "PeduncleB", "TailBase", "Tail"]:
            if sk.find_bone(nm) >= 0:
                chain.append(nm)
    elif sk.find_bone("Head") >= 0 and sk.find_bone("Neck") >= 0 and sk.find_bone("Body") >= 0:
        for nm in ["Head", "Neck", "Body", "Tail"]:
            if sk.find_bone(nm) >= 0:
                chain.append(nm)
    elif sk.find_bone("Trunk") >= 0:
        chain.append("Trunk")
        for nm in bnames:
            var low := nm.to_lower()
            if ("tail" in low or "spine" in low or "body" in low) and nm not in chain:
                chain.append(nm)

    # Deduplicate co-located anterior bone (e.g. body_00 and body_01 at exact same origin) only if chain > 4
    if chain.size() < 4:
        # Fallback: pick midline bones sorted by X
        var mid := []
        for i in n:
            var nm := bnames[i]
            var low := nm.to_lower()
            if "pectoral" in low or "pelvic" in low or "wing" in low or "lobe" in low or "jaw" in low or "eye" in low or "flipper" in low or "shoulder" in low or "barbel" in low or "dorsal" in low or "anal" in low or low == "root":
                continue
            var p: Vector3 = rot_basis * sk.get_bone_global_rest(i).origin
            mid.append([p.x, nm])
        mid.sort_custom(func(a, b): return a[0] > b[0])
        chain.clear()
        for item in mid:
            chain.append(str(item[1]))

    var p0: Vector3 = rot_basis * sk.get_bone_global_rest(sk.find_bone(chain[0])).origin
    var p1: Vector3 = rot_basis * sk.get_bone_global_rest(sk.find_bone(chain[-1])).origin
    var hsign := 1 if (p0.x - p1.x) >= 0.0 else -1
    return {"body_bones": chain, "head_sign": hsign}

func _build_lods_for_mesh(mesh: ArrayMesh, targets: Dictionary) -> Dictionary:
    var surfaces: Array = mesh.get("_surfaces")
    var surf0: Dictionary = surfaces[0]
    var vcnt := int(surf0.vertex_count)
    var idx_bytes: PackedByteArray = surf0.index_data
    var idx_sha := _sha256_bytes(idx_bytes)
    var arrays := mesh.surface_get_arrays(0)
    var lod0_tris: int = arrays[Mesh.ARRAY_INDEX].size() / 3

    var clean_arrays := []
    clean_arrays.resize(Mesh.ARRAY_MAX)
    for slot in [Mesh.ARRAY_VERTEX, Mesh.ARRAY_NORMAL, Mesh.ARRAY_TEX_UV, Mesh.ARRAY_BONES, Mesh.ARRAY_WEIGHTS, Mesh.ARRAY_INDEX]:
        clean_arrays[slot] = arrays[slot]

    var im := ImporterMesh.new()
    im.add_surface(Mesh.PRIMITIVE_TRIANGLES, clean_arrays)
    im.generate_lods(deg_to_rad(25.0), deg_to_rad(60.0), [])
    var gen_mesh := im.get_mesh()
    var gen_surfs: Array = gen_mesh.get("_surfaces")
    var raw_lods: Array = gen_surfs[0].get("lods", []) if gen_surfs.size() > 0 else []

    # Parse pairs [threshold, PackedByteArray]
    var pairs := []
    var i := 0
    while i + 1 < raw_lods.size():
        var thresh := float(raw_lods[i])
        var b: PackedByteArray = raw_lods[i + 1]
        var bytes_per_idx := 2 if vcnt <= 65535 else 4
        var tris := b.size() / (3 * bytes_per_idx)
        if tris >= 16 and tris < lod0_tris:
            pairs.append({"t": thresh, "bytes": b, "tris": tris})
        i += 2

    # Sort descending by triangle count (ascending threshold)
    pairs.sort_custom(func(a, b): return a.tris > b.tris)

    # Pick up to 3 clean LOD levels closest to budget targets [lod1, lod2, lod3]
    var chosen := []
    var desired := [
        0.5 * (float(targets.lod1[0]) + float(targets.lod1[1])),
        0.5 * (float(targets.lod2[0]) + float(targets.lod2[1])),
        0.5 * (float(targets.lod3[0]) + float(targets.lod3[1])),
    ]
    var default_thresh := [0.010, 0.025, 0.070]
    var used_tris := {}
    for li in range(3):
        var best = null
        var best_err := INF
        for p in pairs:
            if used_tris.has(p.tris):
                continue
            if chosen.size() > 0 and p.tris >= chosen[-1][2]:
                continue
            var err := absf(float(p.tris) - desired[li])
            if err < best_err:
                best_err = err
                best = p
        if best != null:
            used_tris[best.tris] = true
            var th := maxf(default_thresh[li], float(best.t))
            if chosen.size() > 0 and th <= chosen[-1][0] + 0.002:
                th = chosen[-1][0] + 0.015
            chosen.append([th, best.bytes, best.tris])

    # Fallback if ImporterMesh produced fewer than 1 LOD (very low poly)
    if chosen.is_empty() and pairs.size() > 0:
        chosen.append([default_thresh[0], pairs[0].bytes, pairs[0].tris])

    var levels := []
    var tri_summary := []
    for c in chosen:
        levels.append([c[0], c[1]])
        tri_summary.append(c[2])

    return {
        "vertex_count": vcnt,
        "index_sha256": idx_sha,
        "levels": levels,
        "lod0_tris": lod0_tris,
        "lod_tris": tri_summary,
    }

func _build_mouth_recipe(sp: String, glb_sha: String, mi: MeshInstance3D, sk: Skeleton3D, head_sign: int, root_rot_y: float) -> Dictionary:
    var arrays := mi.mesh.surface_get_arrays(0)
    var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
    var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
    var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
    var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
    var stride := bones.size() / maxi(1, verts.size())
    var rot_basis := Basis(Vector3.UP, root_rot_y)

    # Pick anterior snout-tip / upper-lip vertex weighted primarily to head/body_00 (not jaw_lower)
    var best_idx := 0
    var best_score := -INF
    var jaw_bone := sk.find_bone("jaw_lower")
    for vi in verts.size():
        var v := verts[vi]
        var vr := rot_basis * v
        # Reject jaw-dominated vertices so hook attaches cleanly to upper lip / snout
        var jaw_w := 0.0
        for j in stride:
            var w := float(weights[vi * stride + j])
            if w <= 0.000001:
                continue
            var bi := mi.skin.get_bind_bone(bones[vi * stride + j])
            if bi < 0:
                bi = sk.find_bone(str(mi.skin.get_bind_name(bones[vi * stride + j])))
            if bi == jaw_bone and jaw_bone >= 0:
                jaw_w += w
        if jaw_w > 0.25:
            continue
        # Maximize forward axis (+X if head_sign>0 else -X), strongly prefer midline (|z| small)
        var score := vr.x * float(head_sign) - absf(vr.z) * 2.5 - absf(vr.y) * 0.15
        if score > best_score:
            best_score = score
            best_idx = vi

    var w_bones := {}
    var raw_j := []
    var raw_w := []
    for j in stride:
        var bind := int(bones[best_idx * stride + j])
        var w := float(weights[best_idx * stride + j])
        raw_j.append(bind)
        raw_w.append(w)
        if w <= 0.0000001:
            continue
        var bidx := mi.skin.get_bind_bone(bind)
        if bidx < 0:
            bidx = sk.find_bone(str(mi.skin.get_bind_name(bind)))
        if bidx >= 0:
            var bn := sk.get_bone_name(bidx)
            w_bones[bn] = float(w_bones.get(bn, 0.0)) + w

    for bn in w_bones.keys():
        var k := int(roundf(float(w_bones[bn]) * 65535.0))
        w_bones[bn] = 1.0 if k >= 65535 else (float(k) + 0.25) / 65535.0

    var p := verts[best_idx]
    var uv := uvs[best_idx] if best_idx < uvs.size() else Vector2.ZERO
    return {
        "binding_space": "mesh_native",
        "body_vertex_ranges": [[0, verts.size()]],
        "kind": "existing_skinned_upper_lip_vertex_recipe",
        "mesh": str(mi.name),
        "model_sha256": glb_sha,
        "position_native": [p.x, p.y, p.z],
        "raw_joint_indices": raw_j,
        "raw_weights": raw_w,
        "semantic": "Stage-6 single-material PBR skinned upper-lip/snout anchor vertex.",
        "species": sp,
        "surface": 0,
        "texcoord0": [uv.x, uv.y],
        "vertex_index": best_idx,
        "weighted_bones": w_bones,
    }

func _initialize():
    call_deferred("_run")

func _run():
    var meta_all: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(META_PATH))
    var sps := meta_all.keys()
    sps.sort()

    var lod_entries := {}
    var catalog_profiles := {}
    var motion_profiles := {}
    var errors := []

    var scratch_root := Node3D.new()
    root.add_child(scratch_root)

    for sp in sps:
        var m_info: Dictionary = meta_all[sp]
        var glb_res := "res://assets/models/fish/%s.glb" % sp
        var glb_abs := ProjectSettings.globalize_path(glb_res)
        var glb_sha := FileAccess.get_sha256(glb_res)

        var doc := GLTFDocument.new()
        var st := GLTFState.new()
        if doc.append_from_file(glb_abs, st) != OK:
            errors.append(sp + ": GLTF load failed")
            continue
        var model := doc.generate_scene(st) as Node3D
        model.scene_file_path = glb_res

        var native_yaw := PI * 0.5 if sp == "skye_manta" else 0.0
        if not is_zero_approx(native_yaw):
            for ch in model.get_children():
                if ch is Node3D:
                    ch.rotation.y += native_yaw

        var meshes := model.find_children("*", "MeshInstance3D", true, false)
        var rigs := model.find_children("*", "Skeleton3D", true, false)
        var players := model.find_children("*", "AnimationPlayer", true, false)
        if meshes.size() != 1 or rigs.size() != 1 or players.size() != 1:
            errors.append("%s: bad node counts m=%d r=%d p=%d" % [sp, meshes.size(), rigs.size(), players.size()])
            model.free()
            continue

        var mi := meshes[0] as MeshInstance3D
        var sk := rigs[0] as Skeleton3D
        var ap := players[0] as AnimationPlayer
        var arr_mesh := mi.mesh as ArrayMesh
        if arr_mesh == null or arr_mesh.get_surface_count() != 1:
            errors.append(sp + ": surface count != 1")
            model.free()
            continue

        # 1) Generate LOD1/LOD2/LOD3
        var lod_spec := _build_lods_for_mesh(arr_mesh, m_info.lod_targets)
        lod_entries[sp] = {
            "sha256": glb_sha,
            "meshes": {
                str(mi.name): {
                    "0": {
                        "vertex_count": lod_spec.vertex_count,
                        "index_sha256": lod_spec.index_sha256,
                        "levels": lod_spec.levels,
                    }
                }
            }
        }

        # 2) Detect body_bones, head_sign, bounds, jaw capability
        var bone_info := _detect_body_bones(sk, native_yaw)
        var body_bones: Array = bone_info.body_bones
        var head_sign: int = bone_info.head_sign

        # Measure scaled envelope via real FoundryFishMotion test rig!
        var carrier := Node3D.new()
        scratch_root.add_child(carrier)
        carrier.add_child(model)

        var to_model := model.global_transform.affine_inverse()
        var bounds := (to_model * mi.global_transform) * mi.get_aabb()
        var real_len_cm := float(m_info.real_length_cm)
        var length_m := real_len_cm * 0.01
        model.scale = Vector3.ONE * (length_m / maxf(0.001, bounds.size.x))
        model.position = -bounds.get_center() * model.scale

        var loco: Dictionary = m_info.get("locomotion", {})
        var swim_period := float(loco.get("base_period_s", 1.8))
        var turn_r_bl := float(loco.get("turn_radius_bl", {}).get("cruise", 1.0))
        var path_rx := maxf(length_m * maxf(1.1, turn_r_bl), 0.35)
        var path_rz := path_rx * 0.62
        var vert_amp := clampf(length_m * 0.35, 0.12, 1.2)
        var env_r := length_m * 1.65
        var tank_x := maxf((path_rx + env_r) * 2.4, length_m * 5.0)
        var tank_y := maxf((vert_amp + env_r) * 2.4, length_m * 3.2)
        var tank_z := maxf((path_rz + env_r) * 2.4, length_m * 4.0)

        var has_jaw: bool = (sk.find_bone("jaw_lower") >= 0) and (not (sp in ["hairtail", "blue_whale", "fin_whale", "humpback_whale", "loggerhead", "skye_manta"]))
        var base_clip: String = "Swim" if ap.has_animation("Swim") else str(ap.get_animation_list()[0])
        var profile := {
            "schema_version": 2,
            "species": sp,
            "real_length_cm": real_len_cm,
            "head_sign": head_sign,
            "base_clip": base_clip,
            "body_bones": body_bones,
            "tank_size_m": [tank_x, tank_y, tank_z],
            "path_radii_m": [path_rx, path_rz],
            "vertical_amplitude_m": vert_amp,
            "envelope_radius_m": env_r,
            "period_seconds": clampf(swim_period * 6.0, 8.0, 26.0),
            "transition_seconds": 1.0,
            "body_delay_seconds": clampf(swim_period * 0.30, 0.25, 1.4),
            "base_body_gain": 1.0,
            "body_wave_radians": 0.16,
            "body_wave_cycles": 0.85,
            "paired_fin_radians": 0.30,
            "median_fin_radians": 0.14,
            "native_swim_period_seconds": swim_period,
            "actions": {
                "Swim": {"radius_scale": 1.0, "bend_radians": 0.14, "vertical_sign": 0, "clip_speed": 1.0},
                "Turn": {"radius_scale": 0.65, "bend_radians": 0.48, "vertical_sign": 0, "clip_speed": 1.1},
                "Ascend": {"radius_scale": 0.9, "bend_radians": 0.16, "vertical_sign": 1, "clip_speed": 1.0},
                "Dive": {"radius_scale": 0.9, "bend_radians": 0.16, "vertical_sign": -1, "clip_speed": 1.0},
            },
            "locomotion_meta": loco,
        }
        if has_jaw:
            profile["jaw_action_degrees"] = 12.0
            profile["native_jaw_breath"] = true

        # Probe FoundryFishMotion.configure() right here to auto-size envelope_radius_m & tank_size_m to guarantee PASS!
        var ctrl := FishMotionScript.new()
        var cfg: Dictionary = ctrl.configure(carrier, model, ap, sk, profile, Vector3.ZERO)
        if not cfg.get("ok", false) and cfg.has("required_envelope_m"):
            var req_env := float(cfg.required_envelope_m) * 1.12
            profile["envelope_radius_m"] = req_env
            profile["tank_size_m"] = [
                maxf(tank_x, (path_rx + req_env) * 2.3),
                maxf(tank_y, (vert_amp + req_env) * 2.3),
                maxf(tank_z, (path_rz + req_env) * 2.3),
            ]
            cfg = ctrl.configure(carrier, model, ap, sk, profile, Vector3.ZERO)

        if not cfg.get("ok", false):
            errors.append("%s: FoundryFishMotion rejected: %s" % [sp, str(cfg)])
        else:
            # Verify mouth recipe
            var mouth_rec := _build_mouth_recipe(sp, glb_sha, mi, sk, head_sign, native_yaw)
            var logical_fins := 0
            for bi in sk.get_bone_count():
                var bn := sk.get_bone_name(bi).to_lower()
                if "pectoral" in bn or "pelvic" in bn or "dorsal" in bn or "anal" in bn or "caudal" in bn or "flipper" in bn or "wing" in bn or "fluke" in bn:
                    logical_fins += 1
            logical_fins = maxi(logical_fins, 1)

            motion_profiles[sp] = profile
            catalog_profiles[sp] = {
                "species": sp,
                "chinese_name": str(m_info.chinese_name),
                "model_sha256": glb_sha,
                "triangles": int(lod_spec.lod0_tris),
                "lod_triangles": lod_spec.lod_tris,
                "logical_fins": logical_fins,
                "mesh_name": str(mi.name),
                "real_length_cm": real_len_cm,
                "anatomical_group": str(m_info.anatomical_group),
                "native_yaw_rad": native_yaw,
                "pbr_material": true,
                "has_jaw_action": has_jaw,
                "motion_runtime": "res://scripts/aquarium/FishJawActionMotion.gd" if has_jaw else "res://scripts/aquarium/FoundryFishMotion.gd",
                "mouth_recipe": mouth_rec,
                "motion_profile": profile,
            }
            print("OK_84 %-24s tris=%5d lods=%-18s bones=%2d jaw=%s" % [sp, lod_spec.lod0_tris, str(lod_spec.lod_tris), body_bones.size(), str(has_jaw)])

        carrier.free()

    # Save fish-lod.res
    var lod_res := Resource.new()
    lod_res.set_meta("fish_lod", lod_entries)
    var err_lod := ResourceSaver.save(lod_res, LOD_OUT)
    assert(err_lod == OK, "Failed saving fish-lod.res: " + str(err_lod))

    # Save pbr_catalog_84_20261208.json
    var cat_doc := {
        "schema_version": 2,
        "release_id": "pbr-84-catalog-20261208",
        "species_count": catalog_profiles.size(),
        "profiles": catalog_profiles,
    }
    var f_cat := FileAccess.open(CATALOG_OUT, FileAccess.WRITE)
    f_cat.store_string(JSON.stringify(cat_doc, "  "))
    f_cat.close()

    # Save unified motion.json
    var mot_doc := {
        "schema_version": 2,
        "release_id": "pbr-84-catalog-20261208",
        "profiles": motion_profiles,
    }
    var f_mot := FileAccess.open(MOTION_OUT, FileAccess.WRITE)
    f_mot.store_string(JSON.stringify(mot_doc, "  "))
    f_mot.close()

    print("BUILD_84_CATALOG_DONE: ok=%d errors=%d %s" % [catalog_profiles.size(), errors.size(), str(errors)])
    quit(0 if errors.is_empty() else 1)

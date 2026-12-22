extends RefCounted
## Foundry bounded existing-rig motion. No assets, saves or external services are loaded.
## Hall owns visibility/pause; only step() advances. set_action/replay queue until step.

# Independent presentation controls; zero amplitude returns to the local rest pose.
var _motion := {"body_amplitude":1.0,"body_frequency":1.0,"fin_amplitude":1.0,"fin_frequency":1.0}
var _motion_target := _motion.duplicate()
var _maneuver := {"pitch":0.0,"turn":0.0,"glide":0.0}
var _maneuver_target := {"pitch":0.0,"turn":0.0,"glide":0.0}
var _body_clock := 0.0
var _fin_clock := 0.0
var _jaw_clock := 0.0
var _fin_tracks: Array[Dictionary] = []
var _jaw_track: Dictionary = {}

func set_motion_controls(values: Dictionary, immediate: bool = false) -> Dictionary:
    for key in values:
        assert(_motion.has(key), "Unknown motion control: " + str(key))
        assert(is_finite(float(values[key])), "Motion control must be finite")
        var limit := 2.5 if "amplitude" in key else 3.0
        _motion_target[key] = clampf(float(values[key]), 0.0, limit)
        if immediate: _motion[key] = _motion_target[key]
    return _motion_target.duplicate()

func set_maneuver_state(pitch_norm: float, turn_norm: float, glide_norm: float = 0.0) -> void:
    _maneuver_target["pitch"] = clampf(pitch_norm, -1.0, 1.0) if is_finite(pitch_norm) else 0.0
    _maneuver_target["turn"] = clampf(turn_norm, -1.0, 1.0) if is_finite(turn_norm) else 0.0
    _maneuver_target["glide"] = clampf(glide_norm, 0.0, 1.0) if is_finite(glide_norm) else 0.0

func motion_controls() -> Dictionary:
    return _motion_target.duplicate()

func _sample_clip_mean_rotation(anim: Animation, bone_name: String) -> Variant:
    if anim == null:
        return null
    var track := -1
    for t in anim.get_track_count():
        if anim.track_get_type(t) != Animation.TYPE_ROTATION_3D:
            continue
        var path := anim.track_get_path(t)
        if path.get_subname_count() >= 1 and str(path.get_subname(0)) == bone_name:
            track = t
            break
    if track < 0:
        return null
    var ref_q := anim.rotation_track_interpolate(track, 0.0).normalized()
    var sum := Vector4.ZERO
    var samples := 12
    for k in samples:
        var q := anim.rotation_track_interpolate(track, anim.length * float(k) / float(samples)).normalized()
        if q.dot(ref_q) < 0.0:
            q = -q
        sum += Vector4(q.x, q.y, q.z, q.w)
    var len_sq := sum.length_squared()
    if len_sq < 0.000001:
        return ref_q
    sum /= sqrt(len_sq)
    return Quaternion(sum.x, sum.y, sum.z, sum.w).normalized()

func _extract_fin_maneuver_deltas(bone_name: String, swim_anim: Animation) -> Dictionary:
    var out := {}
    var swim_mean: Variant = _sample_clip_mean_rotation(swim_anim, bone_name)
    if swim_mean == null:
        return out
    var inv_swim: Quaternion = (swim_mean as Quaternion).inverse()
    var clip_map := {
        "delta_ascend": "Ascend",
        "delta_descend": "Descend",
        "delta_turn_left": "TurnLeft",
        "delta_turn_right": "TurnRight",
    }
    for key in clip_map:
        var cname: String = clip_map[key]
        if not _player.has_animation(cname):
            continue
        var clip_mean: Variant = _sample_clip_mean_rotation(_player.get_animation(cname), bone_name)
        if clip_mean == null:
            continue
        var dq: Quaternion = (inv_swim * (clip_mean as Quaternion)).normalized()
        if dq.w < 0.0:
            dq = -dq
        var ang := 2.0 * atan2(Vector3(dq.x, dq.y, dq.z).length(), dq.w)
        # Keep genuine authored hydrofoil/rudder deflections (1.5 deg .. 48 deg); guard against outlier wrap flips
        if ang >= 0.025 and ang <= 0.84 and dq.is_finite():
            out[key] = dq
    return out

func _prepare_jaw_track() -> void:
    _jaw_track.clear()
    if not _player.has_animation("JawOpen"):
        return
    var jaw_bone := -1
    var jaw_name := ""
    for bi in _skeleton.get_bone_count():
        var bn := _skeleton.get_bone_name(bi)
        var bl := bn.to_lower()
        if bl == "jaw_lower" or bl == "lowerjaw":
            jaw_bone = bi
            jaw_name = bn
            break
    if jaw_bone < 0:
        # Universal morph-target mouth fallback (e.g. whale shark SuctionIntake / BuccalPump blend shapes in JawOpen)
        var anim_m := _player.get_animation("JawOpen")
        var morph_targets: Array[Dictionary] = []
        var root_node: Node = _player.get_node_or_null(_player.root_node)
        if root_node == null:
            root_node = _model
        for t in anim_m.get_track_count():
            if anim_m.track_get_type(t) != Animation.TYPE_BLEND_SHAPE:
                continue
            var p := anim_m.track_get_path(t)
            var shape_name := str(p.get_subname(0)) if p.get_subname_count() >= 1 else ""
            if shape_name.is_empty() or "seal" in shape_name.to_lower():
                continue
            var node_path := NodePath(p.get_concatenated_names())
            var mi := root_node.get_node_or_null(node_path) as MeshInstance3D
            if mi == null:
                mi = _model.get_node_or_null(node_path) as MeshInstance3D
            if mi == null:
                continue
            var bs_idx := mi.find_blend_shape_by_name(shape_name)
            if bs_idx < 0:
                continue
            var peak_w := 0.0
            for k in 24:
                peak_w = maxf(peak_w, float(anim_m.blend_shape_track_interpolate(t, anim_m.length * float(k) / 24.0)))
            if peak_w > 0.05:
                morph_targets.append({"mesh": mi, "idx": bs_idx, "peak": minf(peak_w, 1.0)})
        if not morph_targets.is_empty():
            var meta_m: Dictionary = _profile.get("locomotion_meta", {})
            var hz_m := clampf(float(meta_m.get("jaw_breath_hz", 0.31)), 0.15, 1.8)
            _jaw_track = {
                "morphs": morph_targets,
                "base_t": 0.07,
                "amp_t": 0.11,
                "hz": hz_m,
            }
        return
    var anim := _player.get_animation("JawOpen")
    var track := -1
    for t in anim.get_track_count():
        if anim.track_get_type(t) != Animation.TYPE_ROTATION_3D:
            continue
        var path := anim.track_get_path(t)
        if path.get_subname_count() >= 1 and str(path.get_subname(0)) == jaw_name:
            track = t
            break
    if track < 0:
        return
    var closed_q := anim.rotation_track_interpolate(track, 0.0).normalized()
    var open_q := closed_q
    var peak_rad := 0.0
    for k in 24:
        var q := anim.rotation_track_interpolate(track, anim.length * float(k) / 24.0).normalized()
        if q.dot(closed_q) < 0.0:
            q = -q
        var a := closed_q.angle_to(q)
        if a > peak_rad:
            peak_rad = a
            open_q = q
    if peak_rad < 0.03:
        return
    var meta: Dictionary = _profile.get("locomotion_meta", {})
    var gape_deg := float(meta.get("jaw_cruise_gape_deg", 1.8))
    var amp_deg := float(meta.get("jaw_breath_amp_deg", 1.2))
    var hz := clampf(float(meta.get("jaw_breath_hz", 0.55)), 0.18, 2.2)
    var base_t := clampf(deg_to_rad(gape_deg) / maxf(peak_rad, 0.10), 0.0, 0.34)
    var amp_t := clampf(deg_to_rad(amp_deg) / maxf(peak_rad, 0.10), 0.015, 0.22)
    _jaw_track = {
        "bone": jaw_bone,
        "closed": closed_q,
        "open": open_q,
        "base_t": base_t,
        "amp_t": amp_t,
        "hz": hz,
    }

func _prepare_fin_tracks() -> bool:
    _fin_tracks.clear()
    var applied_constraints: Array[String]=[]
    var animation := _player.get_animation(_profile.base_clip)
    for track in animation.get_track_count():
        if animation.track_get_type(track) != Animation.TYPE_ROTATION_3D: continue
        var path := animation.track_get_path(track)
        if path.get_subname_count() < 1: continue
        var bone := _skeleton.find_bone(str(path.get_subname(0)))
        if bone < 0 or bone in _bones: continue
        var label := _skeleton.get_bone_name(bone).to_lower()
        if not ("pectoral" in label or "pelvic" in label or "dorsal" in label or "anal" in label or "caudal" in label or label == "tail" or "adipose" in label or "wing" in label or "flipper" in label): continue
        var rest := _skeleton.get_bone_rest(bone).basis.get_rotation_quaternion()
        var peak := 0.0
        for k in 64:
            var q := animation.rotation_track_interpolate(track, animation.length * float(k) / 64.0).normalized()
            if q.dot(rest) < 0.0: q = -q
            peak = maxf(peak, rest.angle_to(q))
        var bone_name := _skeleton.get_bone_name(bone)
        var deltas := _extract_fin_maneuver_deltas(bone_name, animation)
        if peak < 0.0001 and deltas.is_empty(): continue
        var is_wing := "wing" in label or "flipper" in label
        var paired := "pectoral" in label or "pelvic" in label or is_wing
        var desired := peak if is_wing else float(_profile.get("paired_fin_radians",0.26) if paired else _profile.get("median_fin_radians",0.10))
        if "tip" in label: desired *= 0.45
        var entry := {"bone":bone,"track":track,"rest":rest,"peak":maxf(peak, 0.0001),"range":desired,"is_wing":is_wing}
        for dk in deltas:
            entry[dk] = deltas[dk]
        _fin_tracks.append(entry)
        var constraints: Dictionary=_profile.get("fin_motion_constraints",{})
        var name: String=bone_name
        if constraints.has(name):
            applied_constraints.append(name)
            var config: Dictionary=constraints[name]
            var global_rest:=_skeleton.get_bone_global_rest(bone)
            var raw: Array=config.outward_model_axis
            var outward:=Vector3(raw[0],raw[1],raw[2]).normalized()
            var hinge: Vector3=(global_rest.basis.inverse()*global_rest.basis.y.normalized().cross(outward).normalized()).normalized()
            _fin_tracks[-1]["hinge"]=hinge
            if "pectoral" in label and config.get("native_feather", false):
                if float(config.minimum_radians) < 0.12: return false
                _fin_tracks[-1]["native_feather"]=true
            if config.get("native_scull", false):
                if not paired or float(config.minimum_radians) < 0.12: return false
                _fin_tracks[-1]["native_scull"]=true
                _fin_tracks[-1]["maximum_gain"]=float(config.get("maximum_gain", 2.5))
            _fin_tracks[-1]["minimum"]=float(config.minimum_radians)
            _fin_tracks[-1]["neutral"]=(rest*Quaternion(hinge,float(config.minimum_radians))).normalized()
    for constrained_bone in _profile.get("fin_motion_constraints",{}):
        if not applied_constraints.has(str(constrained_bone)):return false
    _prepare_jaw_track()
    return true

func _apply_fin_maneuver_overlay(item: Dictionary, posed: Quaternion) -> Quaternion:
    if not external_pose_mode:
        return posed
    var pitch_w := float(_maneuver.pitch)
    var turn_w := float(_maneuver.turn)
    var overlay := Quaternion.IDENTITY
    if pitch_w > 0.01 and item.has("delta_ascend"):
        overlay = overlay * Quaternion.IDENTITY.slerp(item.delta_ascend, pitch_w)
    elif pitch_w < -0.01 and item.has("delta_descend"):
        overlay = overlay * Quaternion.IDENTITY.slerp(item.delta_descend, -pitch_w)
    if turn_w > 0.01 and item.has("delta_turn_left"):
        overlay = overlay * Quaternion.IDENTITY.slerp(item.delta_turn_left, turn_w)
    elif turn_w < -0.01 and item.has("delta_turn_right"):
        overlay = overlay * Quaternion.IDENTITY.slerp(item.delta_turn_right, -turn_w)
    return (posed * overlay).normalized()

func _pose_jaw() -> void:
    if not external_pose_mode or _jaw_track.is_empty():
        return
    var breath := float(_jaw_track.base_t) + float(_jaw_track.amp_t) * (0.5 + 0.5 * sin(_jaw_clock * TAU * float(_jaw_track.hz)))
    if _jaw_track.has("morphs"):
        var w := clampf(breath, 0.0, 0.24)
        for m in _jaw_track.morphs:
            var mi: MeshInstance3D = m.mesh
            if is_instance_valid(mi):
                mi.set_blend_shape_value(int(m.idx), w * float(m.peak))
        return
    var jaw_q: Quaternion = (_jaw_track.closed as Quaternion).slerp(_jaw_track.open as Quaternion, clampf(breath, 0.0, 0.36)).normalized()
    if jaw_q.is_finite():
        _skeleton.set_bone_pose_rotation(int(_jaw_track.bone), jaw_q)

func _pose_fins() -> void:
    var animation := _player.get_animation(_profile.base_clip)
    for item in _fin_tracks:
        var q := animation.rotation_track_interpolate(item.track, fposmod(_fin_clock, animation.length)).normalized()
        var delta: Quaternion = (item.rest.inverse() * q).normalized()
        if delta.w < 0.0: delta = -delta
        var axis := Vector3(delta.x,delta.y,delta.z)
        var angle := 2.0 * atan2(axis.length(),delta.w)
        var posed: Quaternion = item.rest
        if item.has("hinge"):
            # Abduct/adduct outside the body rather than sweeping a symmetric
            # rotation through the flank. Local pivot and full basal weights stay.
            if item.get("native_scull", false):
                # Scale about the safe outward neutral while keeping all authored axes.
                var floor_angle := float(item.minimum)
                var neutral := Quaternion(item.hinge, floor_angle)
                var gain := minf(float(_motion.fin_amplitude), float(item.maximum_gain))
                var scaled := neutral.slerp(delta, gain).normalized()
                var span := scaled * Vector3.UP
                var sweep := atan2(Vector3.UP.cross(span).dot(item.hinge), Vector3.UP.dot(span))
                var bounded := clampf(sweep, floor_angle, floor_angle + 2.0 * gain * float(item.range))
                posed = item.rest * Quaternion(item.hinge, bounded - sweep) * scaled
                _skeleton.set_bone_pose_rotation(item.bone, _apply_fin_maneuver_overlay(item, posed.normalized()))
                continue
            if item.get("native_feather", false):
                # Authored swing * local-Y twist. Recover the twist before bounding abduction.
                var twist_angle := 2.0 * atan2(delta.y, delta.w)
                var swing := delta * Quaternion(Vector3.UP, -twist_angle)
                var native_sweep := 2.0 * atan2(Vector3(swing.x, swing.y, swing.z).dot(item.hinge), swing.w)
                var gain := float(_motion.fin_amplitude)
                var floor_angle := float(item.minimum)
                var bounded := floor_angle + gain * clampf(native_sweep - floor_angle, 0.0, 2.0 * float(item.range))
                posed = item.rest * Quaternion(item.hinge, bounded) * Quaternion(Vector3.UP, gain * twist_angle)
                _skeleton.set_bone_pose_rotation(item.bone, _apply_fin_maneuver_overlay(item, posed.normalized()))
                continue
            var dominant:=0
            for k in [1,2]:
                if absf(axis[k])>absf(axis[dominant]):dominant=k
            var signed_angle:=angle*signf(axis[dominant])
            var gait_signal:=clampf(signed_angle/float(item.peak),-1.0,1.0)
            var sweep:=float(item.minimum)+float(item.range)*float(_motion.fin_amplitude)*(.5+.5*gait_signal)
            posed=(item.rest*Quaternion(item.hinge,sweep)).normalized()
            _skeleton.set_bone_pose_rotation(item.bone,_apply_fin_maneuver_overlay(item, posed))
            continue
        if angle > 0.00001:
            var fin_amp := float(_motion.fin_amplitude)
            if item.get("is_wing", false) and external_pose_mode:
                # Manta/ray wings glide smoothly with gentler beat amplitude when diving
                fin_amp *= lerpf(1.0, 0.62, float(_maneuver.glide))
            var amplitude := minf(angle / float(item.peak),1.0) * float(item.range) * fin_amp
            posed = (item.rest * Quaternion(axis.normalized(),amplitude)).normalized()
        _skeleton.set_bone_pose_rotation(item.bone,_apply_fin_maneuver_overlay(item, posed))
    _pose_jaw()

var _carrier: Node3D
var _model: Node3D
var _player: AnimationPlayer
var _skeleton: Skeleton3D
var _profile: Dictionary
var _origin := Vector3.ZERO
var _bones: Array[int] = []
var _yaw_axes: Array[Vector3] = []
var _pitch_axes: Array[Vector3] = []
var _rest_rotations: Array[Quaternion] = []
var _base_rotations: Array[Quaternion] = []
var _bend_weights: Array[float] = []
var _body_distances: Array[float] = []
var _head_anchor := Vector3.ZERO
var _time := 0.0
var _clip_time := 0.0
var _action := "Swim"
var _action_epoch := 0.0
var _blend_start := -100.0
var _blend_clip_start := 0.0
var _from: Dictionary = {}
var _to: Dictionary = {}
var _transitions: Array[Dictionary] = []
var _pending_action := ""
var _pending_restart := false
var _ready := false
var external_pose_mode := false
var _computed_envelope := 0.0
var _bend_sum := 0.0
var _joint_max := 0.0
var _head_path := Vector3.ZERO
var _heading := Vector3.RIGHT
var _pitch := 0.0
var _bone_overlay: Array[Dictionary] = []

func configure(carrier: Node3D, model: Node3D, player: AnimationPlayer, skeleton: Skeleton3D, profile: Dictionary, tank_origin: Vector3 = Vector3.ZERO) -> Dictionary:
    _ready = false
    external_pose_mode = false
    _motion = {"body_amplitude": 1.0, "body_frequency": 1.0, "fin_amplitude": 1.0, "fin_frequency": 1.0}
    _motion_target = _motion.duplicate()
    _maneuver = {"pitch": 0.0, "turn": 0.0, "glide": 0.0}
    _maneuver_target = _maneuver.duplicate()
    _jaw_clock = 0.0
    _jaw_track.clear()
    _carrier = carrier
    _model = model
    _player = player
    _skeleton = skeleton
    _profile = profile.duplicate(true)
    _origin = tank_origin
    _bones.clear()
    _yaw_axes.clear()
    _pitch_axes.clear()
    _rest_rotations.clear()
    _base_rotations.clear()
    _bend_weights.clear()
    _body_distances.clear()
    var failures: Array[String] = []
    for key in ["species", "real_length_cm", "head_sign", "base_clip", "body_bones", "tank_size_m", "path_radii_m", "vertical_amplitude_m", "envelope_radius_m", "period_seconds", "transition_seconds", "body_delay_seconds", "base_body_gain", "actions"]:
        if not profile.has(key): failures.append("Missing profile field: " + key)
    if not failures.is_empty(): return {"ok":false,"failures":failures}
    if not _player.has_animation(profile.base_clip): return {"ok":false,"failures":["Base clip missing"]}
    for bone_name in profile.body_bones:
        var index := _skeleton.find_bone(str(bone_name))
        if index < 0: failures.append("Missing bone: " + str(bone_name))
        else: _bones.append(index)
    if not failures.is_empty() or _bones.size() < 4: return {"ok":false,"failures":failures + ["Body chain incomplete"]}
    # Auto-extend serial tail_* spine bones omitted from legacy 8-bone catalog profiles (e.g. 7 sharks' tail_03..05 upper caudal lobe)
    var cur_tail := _bones[-1]
    for _ext in 6:
        var next_tail := -1
        for bi in _skeleton.get_bone_count():
            if _skeleton.get_bone_parent(bi) == cur_tail and not (bi in _bones):
                var bl := _skeleton.get_bone_name(bi).to_lower()
                if bl.begins_with("tail"):
                    next_tail = bi
                    break
        if next_tail < 0:
            break
        _bones.append(next_tail)
        cur_tail = next_tail
    var model_to_skeleton: Basis = (_model.global_basis.inverse() * _skeleton.global_basis).inverse().orthonormalized()
    var weight_total := 0.0
    var chain_length := 0.0
    for i in _bones.size():
        var rest := _skeleton.get_bone_global_rest(_bones[i])
        _yaw_axes.append((rest.basis.inverse() * model_to_skeleton * Vector3.UP).normalized())
        _pitch_axes.append((rest.basis.inverse() * model_to_skeleton * Vector3.BACK).normalized())
        _rest_rotations.append(_skeleton.get_bone_rest(_bones[i]).basis.get_rotation_quaternion())
        _base_rotations.append(_skeleton.get_bone_pose_rotation(_bones[i]))
        if i > 0:
            chain_length += (rest.origin - _skeleton.get_bone_global_rest(_bones[i - 1]).origin).length()
        _body_distances.append(chain_length)
        var weight := 0.0 if i == 0 else pow(float(i) / (_bones.size() - 1), float(profile.get("bend_bias", 0.65)))
        _bend_weights.append(weight)
        weight_total += weight
    for i in _bend_weights.size(): _bend_weights[i] /= weight_total
    for i in _body_distances.size(): _body_distances[i] /= maxf(chain_length, 0.000001)
    var skeleton_to_carrier := _carrier.global_transform.affine_inverse() * _skeleton.global_transform
    _head_anchor = skeleton_to_carrier * _skeleton.get_bone_global_rest(_bones[0]).origin
    var tail_anchor := skeleton_to_carrier * _skeleton.get_bone_global_rest(_bones[-1]).origin
    if signf(_head_anchor.x - tail_anchor.x) != float(profile.head_sign):
        return {"ok":false,"failures":["head_sign disagrees with actual rest head/tail direction"]}
    _computed_envelope = _skin_envelope(skeleton_to_carrier)
    var length_m := float(profile.real_length_cm) / 100.0
    if _computed_envelope <= 0.0 or _computed_envelope * 1.05 + 0.02 * length_m > float(profile.envelope_radius_m):
        return {"ok":false,"failures":["Declared envelope cannot contain computed skin/bone-chain envelope"],"required_envelope_m":_computed_envelope * 1.05 + 0.02 * length_m}
    var tank: Array = profile.tank_size_m
    var radii: Array = profile.path_radii_m
    var envelope := float(profile.envelope_radius_m)
    if float(tank[0]) * .5 < float(radii[0]) + envelope or float(tank[2]) * .5 < float(radii[1]) + envelope or float(tank[1]) * .5 < float(profile.vertical_amplitude_m) + envelope:
        return {"ok":false,"failures":["Tank too small for path plus posed envelope"]}
    _player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
    _player.get_animation(profile.base_clip).loop_mode = Animation.LOOP_LINEAR
    _player.speed_scale = 1.0
    _player.play(profile.base_clip)
    if not _prepare_fin_tracks():return {"ok":false,"failures":["Fin constraint does not match an imported animated bone"]}
    _ready = true
    _action = "Swim"
    _pending_action = ""
    _pending_restart = false
    seek(0.0)
    return {"ok":true,"failures":[],"envelope_radius_m":envelope,"computed_skin_envelope_m":_computed_envelope}

func _tree_distance(first: int, second: int) -> float:
    var ancestors := {}
    var at := first
    var distance := 0.0
    while at >= 0:
        ancestors[at] = distance
        var parent := _skeleton.get_bone_parent(at)
        if parent >= 0: distance += (_skeleton.get_bone_global_rest(at).origin - _skeleton.get_bone_global_rest(parent).origin).length()
        at = parent
    at = second
    distance = 0.0
    while at >= 0:
        if ancestors.has(at): return distance + float(ancestors[at])
        var parent := _skeleton.get_bone_parent(at)
        if parent >= 0: distance += (_skeleton.get_bone_global_rest(at).origin - _skeleton.get_bone_global_rest(parent).origin).length()
        at = parent
    return INF

func _skin_envelope(skeleton_to_carrier: Transform3D) -> float:
    # Triangle inequality bound valid for any rotations: head-to-joint chain length
    # plus the skin bind lever. CLI restricts base animation to rotation-only changes.
    var radius := 0.0
    var scale_max := maxf(skeleton_to_carrier.basis.x.length(), maxf(skeleton_to_carrier.basis.y.length(), skeleton_to_carrier.basis.z.length()))
    var chain_lengths: Array[float] = []
    for i in _skeleton.get_bone_count(): chain_lengths.append(_tree_distance(_bones[0], i))
    for node in _model.find_children("*", "MeshInstance3D", true, false):
        var mesh := node as MeshInstance3D
        var skin := mesh.skin
        if skin == null: return INF
        var mesh_to_skeleton := _skeleton.global_transform.affine_inverse() * mesh.global_transform
        var bind_bones: Array[int] = []
        for bind in skin.get_bind_count():
            var index := skin.get_bind_bone(bind)
            if index < 0: index = _skeleton.find_bone(skin.get_bind_name(bind))
            bind_bones.append(index)
        for surface in mesh.mesh.get_surface_count():
            var arrays := mesh.mesh.surface_get_arrays(surface)
            var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
            var joints: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
            var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
            if vertices.is_empty() or joints.size() == 0: return INF
            var influences: int = joints.size() / vertices.size()
            for v in vertices.size():
                var point := mesh_to_skeleton * vertices[v]
                for j in influences:
                    if weights[v * influences + j] <= 0.000001: continue
                    var bone: int = bind_bones[joints[v * influences + j]]
                    if bone < 0: return INF
                    var lever := (point - _skeleton.get_bone_global_rest(bone).origin).length()
                    radius = maxf(radius, (chain_lengths[bone] + lever) * scale_max)
    return radius

func set_action(action: String, restart: bool = false) -> bool:
    if not _ready or not _profile.actions.has(action): return false
    _pending_action = action
    _pending_restart = restart
    return true

func replay() -> void:
    if _ready:
        _pending_action = _action if _pending_action.is_empty() else _pending_action
        _pending_restart = true

func _target(action: String, epoch: float) -> Dictionary:
    var config: Dictionary = _profile.actions[action]
    var angle := TAU * epoch / float(_profile.period_seconds)
    var amplitude := float(_profile.vertical_amplitude_m) * float(config.vertical_sign)
    return {"radius":float(config.radius_scale),"bend":float(config.bend_radians),"a":amplitude * cos(angle),"b":-amplitude * sin(angle),"clip":float(config.clip_speed)}

func _coefficients(at: float) -> Dictionary:
    var segment := _transitions[0]
    for candidate in _transitions:
        if float(candidate.start) > at: break
        segment = candidate
    var u := clampf((at - float(segment.start)) / float(_profile.transition_seconds), 0.0, 1.0)
    # Continuous acceleration matters: body steering differentiates path heading.
    var weight := u * u * u * (10.0 + u * (-15.0 + 6.0 * u))
    var result := {}
    for key in segment.to: result[key] = lerpf(float(segment.from[key]), float(segment.to[key]), weight)
    return result

func _integrated_clip(at: float) -> float:
    var duration := float(_profile.transition_seconds)
    var elapsed := maxf(0.0, at - _blend_start)
    var u := clampf(elapsed / duration, 0.0, 1.0)
    var integrated_blend := duration * (2.5 * pow(u, 4) - 3.0 * pow(u, 5) + pow(u, 6)) + maxf(0.0, elapsed - duration)
    return _blend_clip_start + float(_from.clip) * elapsed + (float(_to.clip) - float(_from.clip)) * integrated_blend

func seek(seconds: float) -> void:
    if not _ready or not is_finite(seconds): return
    _time = maxf(0.0, seconds)
    _action_epoch = 0.0
    _from = _target(_action, 0.0)
    _to = _from.duplicate()
    _transitions = [{"start":0.0,"from":_from.duplicate(),"to":_to.duplicate()}]
    _blend_start = 0.0
    _blend_clip_start = 0.0
    _clip_time = _time * float(_to.clip)
    _pending_action = ""
    _pending_restart = false
    _body_clock = _clip_time * float(_motion.body_frequency)
    _fin_clock = _clip_time * float(_motion.fin_frequency)
    _jaw_clock = _time
    _restore_base()
    _player.seek(fposmod(_body_clock, _player.get_animation(_profile.base_clip).length), true)
    _player.advance(0.0)
    _capture_base_and_pose()

func step(delta: float) -> void:
    if not _ready or not is_finite(delta) or delta < 0.0: return
    if not _pending_action.is_empty():
        var selected := _pending_action
        var restart := _pending_restart
        _pending_action = ""
        _pending_restart = false
        if restart:
            _action = selected
            seek(0.0)
        elif selected != _action:
            _from = _coefficients(_time)
            _to = _target(selected, _time)
            _blend_start = _time
            _blend_clip_start = _clip_time
            _action_epoch = _time
            _action = selected
            _transitions.append({"start":_time,"from":_from.duplicate(),"to":_to.duplicate()})
    _restore_base()
    var before := _clip_time
    _time += delta
    _clip_time = _integrated_clip(_time)
    var clip_delta := maxf(0.0, _clip_time - before)
    for key in _motion:
        _motion[key] = lerpf(float(_motion[key]),float(_motion_target[key]),1.0-exp(-delta*8.0))
    for mkey in _maneuver:
        # Fast direct tracking (adapter already applies single-stage smooth + pitch-rate anticipation — zero double-LPF lag!)
        _maneuver[mkey] = lerpf(float(_maneuver[mkey]),float(_maneuver_target[mkey]),1.0-exp(-delta*22.0))
    _body_clock += clip_delta * float(_motion.body_frequency)
    _fin_clock += clip_delta * float(_motion.fin_frequency)
    _jaw_clock += delta
    _player.advance(clip_delta * float(_motion.body_frequency))
    _capture_base_and_pose()
    # Keep actual prior paths until the trailing body has finished following them.
    while _transitions.size() > 1 and float(_transitions[1].start) < _time - float(_profile.body_delay_seconds) - 0.20:
        _transitions.pop_front()

func _restore_base() -> void:
    for i in _bones.size(): _skeleton.set_bone_pose_rotation(_bones[i], _base_rotations[i])

func _path(at: float) -> Vector3:
    var coeff := _coefficients(at)
    var angle := TAU * at / float(_profile.period_seconds)
    return _origin + Vector3(float(_profile.path_radii_m[0]) * float(coeff.radius) * sin(angle), float(coeff.a) * sin(angle) + float(coeff.b) * cos(angle), float(_profile.path_radii_m[1]) * float(coeff.radius) * cos(angle))

func _velocity(at: float) -> Vector3:
    return (_path(at + .002) - _path(at - .002)) / .004

func _yaw(at: float) -> float:
    var velocity := _velocity(at)
    return atan2(-velocity.z * float(_profile.head_sign), velocity.x * float(_profile.head_sign))

func _path_pitch(at: float) -> float:
    var velocity := _velocity(at)
    return atan2(velocity.y, Vector2(velocity.x, velocity.z).length())

func _capture_base_and_pose() -> void:
    _bend_sum = 0.0
    _joint_max = 0.0
    _bone_overlay.clear()
    if external_pose_mode:
        # Patrol / adapter mode owns spine bending, carrier transform, and the single final skeleton update.
        # Strip lateral root-bone POSITION_3D sway from authored Swim clips so no fish head slides sideways!
        var root_bone := _bones[0]
        var root_rest_pos: Vector3 = _skeleton.get_bone_rest(root_bone).origin
        var root_cur_pos: Vector3 = _skeleton.get_bone_pose_position(root_bone)
        if (root_cur_pos - root_rest_pos).length_squared() > 1e-8:
            # Preserve subtle vertical heave (Y) for rays/turtles, zero out lateral Z/X sliding
            _skeleton.set_bone_pose_position(root_bone, Vector3(root_rest_pos.x, root_cur_pos.y, root_rest_pos.z))
        # Only sample base clip rotations, travelling wave overlay, and authored fin animations here.
        for i in _bones.size():
            var base := _skeleton.get_bone_pose_rotation(_bones[i])
            _base_rotations[i] = base
            var wave := 0.0
            if i > 0:
                wave = _wave_heading(_body_distances[i]) - _wave_heading(_body_distances[i - 1])
            _bone_overlay.append({"bone":_skeleton.get_bone_name(_bones[i]),"yaw_radians":0.0,"wave_radians":wave,"pitch_radians":0.0,"delay_seconds":0.0})
        _pose_fins()
        return
    var delay := float(_profile.body_delay_seconds)
    var reference_rate := TAU / float(_profile.period_seconds) * float(_profile.path_radii_m[0]) / float(_profile.path_radii_m[1])
    for i in _bones.size():
        var base := _skeleton.get_bone_pose_rotation(_bones[i])
        _base_rotations[i] = base
        var t := _time - delay * _body_distances[i]
        # Average steering over a short interval instead of amplifying a sharp
        # acceleration change into an instantaneous reversal of body curvature.
        var yaw_rate := wrapf(_yaw(t + .15) - _yaw(t - .15), -PI, PI) / .30
        var curve := clampf(absf(yaw_rate) / reference_rate, 0.0, 1.0)
        var delayed_coeff := _coefficients(t)
        var bend := -signf(yaw_rate) * float(delayed_coeff.bend) * curve * _bend_weights[i]
        # Specify an absolute travelling heading wave, then take joint differences.
        # This prevents the angle from multiplying with the number of rig bones.
        var wave := 0.0
        if i > 0:
            wave = _wave_heading(_body_distances[i]) - _wave_heading(_body_distances[i - 1])
        var pitch_bend := 0.0
        if i > 0:
            var previous_t := _time - delay * _body_distances[i - 1]
            pitch_bend = clampf(_path_pitch(t) - _path_pitch(previous_t), -.04, .04) * float(_profile.head_sign)
        var neutral := _rest_rotations[i].slerp(base, float(_profile.base_body_gain) * float(_motion.body_amplitude))
        _skeleton.set_bone_pose_rotation(_bones[i], (neutral * Quaternion(_yaw_axes[i], (bend + wave) * float(_motion.body_amplitude)) * Quaternion(_pitch_axes[i], pitch_bend * float(_motion.body_amplitude))).normalized())
        _bone_overlay.append({"bone":_skeleton.get_bone_name(_bones[i]),"yaw_radians":bend,"wave_radians":wave,"pitch_radians":pitch_bend,"delay_seconds":_time-t})
        _bend_sum += absf(bend)
        _joint_max = maxf(_joint_max, absf(bend + wave))
    _pose_fins()
    _head_path = _path(_time)
    _heading = _velocity(_time).normalized()
    _pitch = _path_pitch(_time)
    var right := _heading * float(_profile.head_sign)
    var back := right.cross(Vector3.UP).normalized()
    var up := back.cross(right).normalized()
    var orientation := Basis(right, up, back)
    _carrier.transform = Transform3D(orientation, _head_path - orientation * _head_anchor)
    _skeleton.force_update_all_bone_transforms()

func _wave_heading(distance_along_body: float) -> float:
    var amplitude := float(_profile.get("body_wave_radians", 0.0))
    var cycles := float(_profile.get("body_wave_cycles", 0.75))
    var phase := TAU * _body_clock / _player.get_animation(_profile.base_clip).length
    return amplitude * pow(distance_along_body, 1.4) * sin(phase - TAU * cycles * distance_along_body)

func snapshot() -> Dictionary:
    if not _ready: return {"ready":false}
    var head_world := _skeleton.global_transform * _skeleton.get_bone_global_pose(_bones[0]).origin
    var tail_world := _skeleton.global_transform * _skeleton.get_bone_global_pose(_bones[-1]).origin
    var remaining := maxf(0.0, float(_profile.transition_seconds) - (_time - _blend_start)) if _from != _to else 0.0
    var half := Vector3(float(_profile.tank_size_m[0]), float(_profile.tank_size_m[1]), float(_profile.tank_size_m[2])) * .5
    var path_local := _head_path - _origin
    var envelope := float(_profile.envelope_radius_m)
    var contained := absf(path_local.x) + envelope <= half.x and absf(path_local.y) + envelope <= half.y and absf(path_local.z) + envelope <= half.z
    var poses := {}
    for i in _bones.size():
        var q := _skeleton.get_bone_pose_rotation(_bones[i])
        poses[_skeleton.get_bone_name(_bones[i])] = [q.x,q.y,q.z,q.w]
    var parent := _carrier.get_parent_node_3d()
    var world_heading := (parent.global_basis * _heading).normalized() if parent != null else _heading
    return {"ready":true,"species":_profile.species,"action":_action,"pending_action":_pending_action,"state":"transition" if remaining > 0.0 else "steady","time":_time,"action_phase":fposmod((_time - _action_epoch) / float(_profile.period_seconds),1.0),"base_clip_time":_player.current_animation_position,"loop_seconds":float(_profile.period_seconds),"position":[_carrier.position.x,_carrier.position.y,_carrier.position.z],"head_path_local":[_head_path.x,_head_path.y,_head_path.z],"heading":[world_heading.x,world_heading.y,world_heading.z],"yaw":_yaw(_time),"pitch":_pitch,"head_world":[head_world.x,head_world.y,head_world.z],"tail_world":[tail_world.x,tail_world.y,tail_world.z],"bend_radians":_bend_sum,"max_bend_rad":_joint_max,"transition_remaining":remaining,"envelope_radius_m":envelope,"computed_skin_envelope_m":_computed_envelope,"inside_envelope":contained,"motion_controls":_motion.duplicate(),"body_clock":_body_clock,"fin_clock":_fin_clock,"fin_tracks":_fin_tracks.size(),"bone_poses":poses,"bone_overlays":_bone_overlay.duplicate(true)}

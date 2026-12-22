extends RefCounted
## Unified route/body locomotion adapter (PZ2 SpineFlex + IKHeadLook + ABZU Arc-Length Spine Trail).
## Wraps FoundryFishMotion to keep native clips, fin constraints and species dispatch intact, while
## driving head-anchored arc-length spine curving, hydrodynamic speed/acceleration coupling, and
## smooth banking/pitching. Legacy 2-argument observe() callers retain exact time-delay behavior.

const MAX_HISTORY := 2048

var native
var error := ""

# Trajectory history (monotonic _times for legacy callers, monotonic _arc_lengths in meters for patrol)
var _time := 0.0
var _arc_s := 0.0
var _times: Array[float] = []
var _arc_lengths: Array[float] = []
var _yaws: Array[float] = []
var _pitches: Array[float] = []
var _history_capped := false

# Rig spine geometry measured once in configure()
var _bone_offsets_m: Array[float] = []
var _bone_midpoints_m: Array[float] = []
var _bone_flex_masks: Array[float] = []
var _bone_max_yaw_rad: Array[float] = []
var _bone_max_pitch_rad: Array[float] = []
var _rigid_anterior_skip_m := 0.0
var _smooth_bends: Array[Vector2] = []
var _spine_length_m := 0.5
var _head_anchor_x := Vector3.ZERO
var _head_is_spine_parent := true
var _head_lead_factor := 1.0
var _is_mobuliform := false

# Orientation & hydrodynamic telemetry
var _direction := Vector3.RIGHT
var _back := Vector3.BACK
var _basis := Basis.IDENTITY
var _yaw_rate := 0.0
var _smooth_yaw_rate := 0.0
var _pitch_rate := 0.0
var _smooth_pitch_rate := 0.0
var _current_pitch := 0.0
var _smooth_pitch := 0.0
var _turn_intensity := 0.0
var _head_lead_yaw := 0.0
var _head_lead_pitch := 0.0
var _bank_roll := 0.0
var _gait_drive := 1.0
var _speed_ratio := 1.0
var _prev_speed := -1.0
var _accel_norm := 0.0
var _rest_factor := 0.0
var _dynamic_cadence := false
var _tail_phase := 0.0
var _steering: Array = []

func configure(controller, initial_velocity: Vector3) -> Dictionary:
    error = ""
    _history_capped = false
    _back = Vector3.BACK
    _yaw_rate = 0.0
    _pitch_rate = 0.0
    _current_pitch = 0.0
    _smooth_pitch = 0.0
    _turn_intensity = 0.0
    _bank_roll = 0.0
    _gait_drive = 1.0
    _speed_ratio = 1.0
    _prev_speed = -1.0
    _accel_norm = 0.0
    _rest_factor = 0.0
    _dynamic_cadence = false
    _tail_phase = 0.0
    _steering.clear()
    native = controller
    if not native._ready or native._bones.size() < 4:
        return _fail("Factory controller/body chain is not ready")
    if not native._profile.actions.has("Turn") or not is_finite(float(native._profile.actions.Turn.bend_radians)) or float(native._profile.actions.Turn.bend_radians) <= 0.0:
        return _fail("A finite positive authored Turn bend limit is required")
    if not initial_velocity.is_finite():
        return _fail("Initial school velocity is nonfinite")

    var lmode := str(native._profile.get("locomotion_meta", {}).get("locomotion_mode", "")).to_lower()
    _is_mobuliform = "mobuliform" in lmode
    if "external_pose_mode" in native:
        native.external_pose_mode = true
    _measure_spine_geometry()

    _direction = initial_velocity.normalized() if initial_velocity.length_squared() > 0.000001 else Vector3.RIGHT
    var yaw := atan2(-_direction.z * float(native._profile.head_sign), _direction.x * float(native._profile.head_sign))
    var pitch := atan2(_direction.y, Vector2(_direction.x, _direction.z).length())
    _time = 0.0
    _arc_s = 0.0
    _head_lead_yaw = 0.0
    _head_lead_pitch = 0.0
    _smooth_yaw_rate = 0.0
    _smooth_pitch_rate = 0.0
    _times = [0.0]
    _arc_lengths = [0.0]
    _yaws = [yaw]
    _pitches = [pitch]
    if not _orient():
        return _fail("Initial school orientation is invalid")
    return {"ok": true}

func orientation() -> Basis:
    return _basis

func carrier_position(path_pos: Vector3) -> Vector3:
    # Anchor body_00 (head) longitudinally onto path_pos while preserving vertical clearance.
    return path_pos - _basis * _head_anchor_x

func measure_axial_extents(length_m: float) -> Vector3:
    # Returns Vector3(nose_m, tail_m, half_width_m) measured directly from the 3D mesh relative to head anchor.
    var min_fwd := INF
    var max_fwd := -INF
    var max_lat := 0.0
    var sign_x := float(native._profile.head_sign)
    var anchor_x := _head_anchor_x.x
    var s2c := _skeleton_to_carrier()
    var skel: Skeleton3D = native._skeleton if native != null else null
    if skel != null:
        for ch in skel.get_children():
            if ch is MeshInstance3D and ch.mesh != null:
                var xform := s2c * (ch as Node3D).transform
                var aabb: AABB = ch.get_aabb()
                for cx in [aabb.position.x, aabb.end.x]:
                    for cy in [aabb.position.y, aabb.end.y]:
                        for cz in [aabb.position.z, aabb.end.z]:
                            var pc: Vector3 = xform * Vector3(cx, cy, cz)
                            var rel := (pc.x - anchor_x) * sign_x
                            min_fwd = minf(min_fwd, rel)
                            max_fwd = maxf(max_fwd, rel)
                            max_lat = maxf(max_lat, absf(pc.z))
    if not is_finite(max_fwd) or not is_finite(min_fwd):
        return Vector3(length_m * 0.10, length_m * 0.88, clampf(0.025 + length_m * 0.125, 0.032, 3.40))
    return Vector3(
        clampf(max_fwd, length_m * 0.04, length_m * 0.45),
        clampf(-min_fwd, length_m * 0.45, length_m * 0.98),
        clampf(max_lat, length_m * 0.04, length_m * 0.65)
    )

func observe(velocity: Vector3, delta: float, bank_roll: float = 0.0, gait_drive: float = 1.0, cruise_speed: float = -1.0, rest_factor: float = 0.0) -> Dictionary:
    if not error.is_empty():
        return _fail(error)
    if not velocity.is_finite() or not is_finite(delta) or delta <= 0.0:
        return _fail("School observation requires finite velocity and positive delta")

    var yaw := _yaws[-1]
    var pitch := _pitches[-1]
    var speed := velocity.length()
    if speed > 0.001:
        _direction = velocity / speed
        if Vector2(_direction.x, _direction.z).length_squared() > 0.000001:
            var raw := atan2(-_direction.z * float(native._profile.head_sign), _direction.x * float(native._profile.head_sign))
            var dyaw := wrapf(raw - yaw, -PI, PI)
            # Frame-1 orientation mismatch guard prevents initial spine whiplash
            if _times.size() == 1 and absf(dyaw) > 0.35:
                _yaws[0] = raw
                yaw = raw
            else:
                yaw += dyaw
        pitch = atan2(_direction.y, Vector2(_direction.x, _direction.z).length())
        if _times.size() == 1 and absf(pitch - _pitches[0]) > 0.25:
            _pitches[0] = pitch

    _yaw_rate = clampf((yaw - _yaws[-1]) / delta, -4.0, 4.0)
    _pitch_rate = clampf((pitch - _pitches[-1]) / delta, -3.0, 3.0)
    _current_pitch = clampf(pitch, -0.85, 0.85)
    _bank_roll = bank_roll if is_finite(bank_roll) else 0.0
    _gait_drive = clampf(gait_drive, 0.0, 1.5) if is_finite(gait_drive) else 1.0
    _rest_factor = clampf(rest_factor, 0.0, 1.0) if is_finite(rest_factor) else 0.0

    if is_finite(cruise_speed) and cruise_speed > 0.0:
        _dynamic_cadence = true
        _update_dynamic_telemetry(speed, cruise_speed, delta)
    else:
        _dynamic_cadence = false

    _record_trajectory_sample(speed, delta, yaw, pitch)
    if not is_finite(_yaw_rate) or not is_finite(_pitch_rate) or not _orient():
        return _fail("School orientation/rate became nonfinite")
    return {"ok": true}

func step(delta: float, steering_floor: float = 0.0) -> Dictionary:
    if not error.is_empty():
        return _fail(error)
    if not is_finite(delta) or delta < 0.0:
        return _fail("Native pose step requires finite nonnegative delta")

    if _dynamic_cadence and native.has_method("set_motion_controls"):
        _apply_hydrodynamic_cadence()

    native.step(delta) # Single native step preserves clips, fin tracks and phases.

    var head_sign := float(native._profile.head_sign)
    var bends_and_total: Array = _compute_arc_length_bends(head_sign) if _dynamic_cadence else _compute_legacy_time_bends(head_sign)
    return _apply_spine_poses(delta, bends_and_total[0], float(bends_and_total[1]), head_sign, steering_floor)

func snapshot() -> Dictionary:
    return {
        "source": "actual school velocity heading history",
        "observed_seconds": _time,
        "yaw_rate_rad_s": _yaw_rate,
        "pitch_rate_rad_s": _pitch_rate,
        "history_samples": _times.size(),
        "history_cap_reached": _history_capped,
        "steering_limit_radians": native._profile.actions.Turn.bend_radians,
        "body_steering": _steering.duplicate(true),
        "error": error,
        "scope": "PZ2+ABZU arc-length head-anchored spine adapter; native base wave/fin phases retained"
    }

# --- Private Helpers ---

func _fail(message: String) -> Dictionary:
    error = message
    return {"ok": false, "error": message}

func _skeleton_to_carrier() -> Transform3D:
    if native._carrier != null and native._skeleton != null and native._carrier.is_inside_tree() and native._skeleton.is_inside_tree():
        return native._carrier.global_transform.affine_inverse() * native._skeleton.global_transform
    var xform := Transform3D.IDENTITY
    var cur: Node = native._skeleton
    while cur != null and cur != native._carrier:
        if cur is Node3D:
            xform = (cur as Node3D).transform * xform
        cur = cur.get_parent()
    return xform

func _measure_spine_geometry() -> void:
    _head_anchor_x = Vector3(native._head_anchor.x, 0.0, 0.0)
    _head_is_spine_parent = (native._bones.size() >= 2 and native._skeleton.get_bone_parent(native._bones[1]) == native._bones[0])
    _bone_offsets_m.clear()
    _bone_midpoints_m.clear()
    _bone_flex_masks.clear()
    _bone_max_yaw_rad.clear()
    _bone_max_pitch_rad.clear()
    _rigid_anterior_skip_m = 0.0
    _smooth_bends.clear()
    _head_lead_factor = 1.0

    var s2c := _skeleton_to_carrier()
    var head_sign := float(native._profile.head_sign)
    var bone_xs: Array[float] = []
    var cum_m := 0.0
    var prev_p := Vector3.ZERO
    for i in native._bones.size():
        var p: Vector3 = s2c * native._skeleton.get_bone_global_rest(native._bones[i]).origin
        if i > 0:
            cum_m += (p - prev_p).length()
        _bone_offsets_m.append(cum_m)
        _bone_flex_masks.append(1.0)
        _bone_max_yaw_rad.append(0.34)
        _bone_max_pitch_rad.append(0.22)
        _smooth_bends.append(Vector2.ZERO)
        bone_xs.append(p.x * head_sign)
        prev_p = p
    _spine_length_m = maxf(cum_m, 0.02)

    # Universal LBS anterior-overhang & long-cranium guard (purely from skeleton + skin geometry, zero species hardcoding):
    # If an anterior spine bone sits far behind the snout (e.g. whale shark Head->Trunk = 36% of spine) and its skin
    # weights extend far ahead of its pivot, bending that single joint 20+ deg causes severe Linear Blend Skinning
    # cheek/forehead volume collapse ("dented/flattened front"). Measure actual anterior skin lever per bone and cap
    # anterior joint bend so the rigid cranium stays full-volume while posterior spine joints carry the graceful turn arc.
    var bone_index_to_chain := {}
    for ci in native._bones.size():
        bone_index_to_chain[native._bones[ci]] = ci
    var anterior_overhang_m: Array[float] = []
    anterior_overhang_m.resize(native._bones.size())
    anterior_overhang_m.fill(0.0)
    var skel_skin: Skeleton3D = native._skeleton
    if skel_skin != null and native._model != null:
        for node in native._model.find_children("*", "MeshInstance3D", true, false):
            var mi := node as MeshInstance3D
            if mi == null or mi.mesh == null or mi.skin == null:
                continue
            var m2c: Transform3D = native._carrier.global_transform.affine_inverse() * mi.global_transform
            var skin: Skin = mi.skin
            var bind_to_chain: Array[int] = []
            for bi in skin.get_bind_count():
                var sk_b := skin.get_bind_bone(bi)
                if sk_b < 0:
                    sk_b = skel_skin.find_bone(skin.get_bind_name(bi))
                bind_to_chain.append(int(bone_index_to_chain.get(sk_b, -1)))
            for surf in mi.mesh.get_surface_count():
                var arrays := mi.mesh.surface_get_arrays(surf)
                if arrays.size() <= Mesh.ARRAY_WEIGHTS:
                    continue
                var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
                var joints: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
                var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
                if verts.is_empty() or joints.is_empty() or weights.is_empty():
                    continue
                var stride := joints.size() / verts.size()
                if stride <= 0:
                    continue
                for vi in verts.size():
                    var vx: float = (m2c * verts[vi]).x * head_sign
                    for k in stride:
                        var w := float(weights[vi * stride + k])
                        if w < 0.08:
                            continue
                        var j_idx := int(joints[vi * stride + k])
                        if j_idx < 0 or j_idx >= bind_to_chain.size():
                            continue
                        var ci := bind_to_chain[j_idx]
                        if ci >= 1:
                            # Positive when vertex sits AHEAD of bone[ci]'s pivot toward the snout
                            var ahead_m := vx - bone_xs[ci]
                            if ahead_m > anterior_overhang_m[ci]:
                                anterior_overhang_m[ci] = ahead_m

    for ci in range(1, native._bones.size()):
        var overhang_ratio := anterior_overhang_m[ci] / _spine_length_m
        if overhang_ratio > 0.14:
            # Bound LBS lever sweep so cheek/forehead vertices ahead of the joint pivot never pinch or collapse
            var yaw_cap := clampf(0.022 / overhang_ratio, 0.055, 0.34)
            var pitch_cap := clampf(0.015 / overhang_ratio, 0.040, 0.22)
            _bone_max_yaw_rad[ci] = minf(_bone_max_yaw_rad[ci], yaw_cap)
            _bone_max_pitch_rad[ci] = minf(_bone_max_pitch_rad[ci], pitch_cap)

    if _bone_offsets_m.size() >= 2:
        var b1_frac := _bone_offsets_m[1] / _spine_length_m
        if b1_frac > 0.22:
            # Anterior rigid cranium/pectoral girdle should NOT dump 35-55% of total turn arc onto joint 1 alone
            var skip_frac := clampf((b1_frac - 0.18) / 0.18, 0.0, 0.85)
            _rigid_anterior_skip_m = _bone_offsets_m[1] * skip_frac
            _bone_max_yaw_rad[1] = minf(_bone_max_yaw_rad[1], clampf(0.030 / b1_frac, 0.060, 0.20))
            _bone_max_pitch_rad[1] = minf(_bone_max_pitch_rad[1], clampf(0.020 / b1_frac, 0.045, 0.14))

    # Universal anatomical rigid-cranium guard (purely from skeleton geometry, zero species hardcoding):
    # On sibling head/spine rigs (body_00 <- root, body_01 <- root), if jaw_lower sits behind body_00's
    # pivot (e.g. long-billed fish), locking head lead and any spine bone ahead of the jaw hinge keeps
    # the bony skull, cheeks, and lower jaw moving as one solid cranium with zero lateral jaw protrusion.
    if not _head_is_spine_parent and native._bones.size() >= 4:
        var skel: Skeleton3D = native._skeleton
        var jaw_idx := -1
        for bi in skel.get_bone_count():
            var bn := skel.get_bone_name(bi).to_lower()
            if bn == "jaw_lower" or bn == "lowerjaw":
                jaw_idx = bi
                break
        if jaw_idx >= 0 and skel.get_bone_parent(jaw_idx) == native._bones[0]:
            var jaw_x: float = (s2c * skel.get_bone_global_rest(jaw_idx).origin).x * head_sign
            var jaw_behind_m := bone_xs[0] - jaw_x
            if jaw_behind_m > _spine_length_m * 0.025:
                _head_lead_factor = 0.0
                _bone_flex_masks[0] = 0.0
                for i in range(1, mini(native._bones.size() - 2, 4)):
                    if i == 1 or bone_xs[i] >= jaw_x - _spine_length_m * 0.015:
                        _bone_flex_masks[i] = 0.0
            else:
                _head_lead_factor = 0.35
        else:
            _head_lead_factor = 0.45

    for i in native._bones.size():
        if i == 0:
            _bone_midpoints_m.append(0.0)
        elif i + 1 < native._bones.size():
            _bone_midpoints_m.append(0.5 * (_bone_offsets_m[i] + _bone_offsets_m[i + 1]))
        else:
            var last_seg := maxf(_bone_offsets_m[i] - _bone_offsets_m[i - 1], _spine_length_m * 0.08)
            _bone_midpoints_m.append(_bone_offsets_m[i] + 0.5 * last_seg)

func _orient() -> bool:
    var right := _direction * float(native._profile.head_sign)
    var back := right.cross(Vector3.UP)
    if back.length_squared() < 0.000001:
        back = _back - right * _back.dot(right)
        if back.length_squared() < 0.000001:
            back = right.cross(Vector3.RIGHT)
    back = back.normalized()
    var up := back.cross(right).normalized()
    var base_basis := Basis(right, up, back)
    if absf(_bank_roll) > 0.0001 and is_finite(_bank_roll):
        base_basis = Basis(right, _bank_roll * float(native._profile.head_sign)) * base_basis
    _basis = base_basis.orthonormalized()
    _back = back
    return _basis.is_finite() and absf(_basis.determinant() - 1.0) < 0.001

func _update_dynamic_telemetry(speed: float, cruise_speed: float, delta: float) -> void:
    var ref_speed := maxf(0.08, cruise_speed)
    _speed_ratio = clampf(speed / ref_speed, 0.0, 2.2)
    if _prev_speed < 0.0:
        _prev_speed = speed
    var raw_accel := (speed - _prev_speed) / maxf(0.004, delta) / ref_speed
    _accel_norm = lerpf(_accel_norm, clampf(raw_accel, -1.6, 2.0), 1.0 - exp(-delta * 6.0))
    _prev_speed = speed
    _smooth_yaw_rate = lerpf(_smooth_yaw_rate, clampf(_yaw_rate, -2.5, 2.5), 1.0 - exp(-delta * 6.5))
    _smooth_pitch_rate = lerpf(_smooth_pitch_rate, clampf(_pitch_rate, -1.8, 1.8), 1.0 - exp(-delta * 8.0))
    _smooth_pitch = lerpf(_smooth_pitch, _current_pitch, 1.0 - exp(-delta * 11.0))
    # Dimensionless body-length turning intensity so 9.5m giants and 15cm reef fish respond proportionally
    # without pinning serene sweeping turns to 100% intensity
    var geom_turn := absf(_smooth_yaw_rate) * _spine_length_m / maxf(0.35, maxf(speed, ref_speed * 0.65) * 2.40)
    _turn_intensity = clampf(maxf(absf(_smooth_yaw_rate) / 0.65, geom_turn), 0.0, 1.0)

    # PZ2-style IKHeadLook anticipation (HalfLife ~0.20s)
    var lead_active := 0.0 if _is_mobuliform else (1.0 - _rest_factor)
    var lead_scale := (0.13 if _head_is_spine_parent else 0.20) * _head_lead_factor
    var target_head_yaw := clampf(_smooth_yaw_rate * lead_scale, -0.13, 0.13) * lead_active
    var target_head_pitch := clampf(_smooth_pitch_rate * 0.12 * _head_lead_factor, -0.07, 0.07) * float(native._profile.head_sign) * lead_active
    var head_alpha := 1.0 - exp(-delta / 0.24)
    _head_lead_yaw = lerpf(_head_lead_yaw, target_head_yaw, head_alpha)
    _head_lead_pitch = lerpf(_head_lead_pitch, target_head_pitch, head_alpha)

func _record_trajectory_sample(speed: float, delta: float, yaw: float, pitch: float) -> void:
    _time += delta
    # Exact physical arc length while swimming; gentle virtual creep while hovering/resting uncoils the spine smoothly
    var low_thresh := maxf(0.06, _spine_length_m * 0.28)
    var low_blend := clampf(1.0 - speed / low_thresh, 0.0, 1.0)
    var relax_speed := _spine_length_m * lerpf(0.32, 0.52, _rest_factor)
    _arc_s += maxf(maxf(speed, relax_speed * low_blend) * delta, 0.000001)

    _times.append(_time)
    _arc_lengths.append(_arc_s)
    _yaws.append(yaw)
    _pitches.append(pitch)

    var retain_t := float(native._profile.body_delay_seconds) + 0.25
    var retain_s := maxf(_spine_length_m * 1.45, 0.25)
    while _times.size() > 2 and _times[1] < _time - retain_t and _arc_lengths[1] < _arc_s - retain_s:
        _times.pop_front(); _arc_lengths.pop_front(); _yaws.pop_front(); _pitches.pop_front()
    if _times.size() > MAX_HISTORY:
        _history_capped = true
        _times.pop_front(); _arc_lengths.pop_front(); _yaws.pop_front(); _pitches.pop_front()

func _sample_series(axis: Array[float], target: float) -> Vector2:
    if target <= axis[0]:
        return Vector2(_yaws[0], _pitches[0])
    if target >= axis[-1]:
        return Vector2(_yaws[-1], _pitches[-1])
    var low := 0
    var high := axis.size() - 1
    while high - low > 1:
        var middle := (low + high) / 2
        if axis[middle] <= target:
            low = middle
        else:
            high = middle
    var span := axis[high] - axis[low]
    var weight := (target - axis[low]) / span if span > 0.0000001 else 1.0
    return Vector2(lerpf(_yaws[low], _yaws[high], weight), lerpf(_pitches[low], _pitches[high], weight))

func _apply_hydrodynamic_cadence() -> void:
    var active := 1.0 - _rest_factor
    var speed_norm := clampf(_speed_ratio / 1.35, 0.0, 1.35)
    var accel_boost := clampf(_accel_norm * 0.45, -0.32, 0.58)
    # Powered turning biomechanics: gentle hydrodynamic boost during turns without mechanical oversized thrashing
    var turn_power := lerpf(1.0, 1.10, _turn_intensity)

    # Gravity-coupled propulsion & negative-buoyancy glide (Wilga & Lauder shark biomechanics):
    # Single-stage responsive hydrofoil control with pitch-rate anticipation (fins deflect slightly BEFORE body pitch follows!)
    var pitch_lead := _smooth_pitch + _smooth_pitch_rate * 0.12
    var pitch_norm := clampf(pitch_lead / 0.22, -1.0, 1.0)
    var turn_norm := clampf(signf(_smooth_yaw_rate) * _turn_intensity, -1.0, 1.0)
    var glide_norm := clampf((-pitch_norm - 0.16) * 1.18, 0.0, 1.0) * clampf(_speed_ratio / 0.45, 0.0, 1.0) * active * (1.0 - _turn_intensity * 0.75)
    var climb_effort := maxf(0.0, pitch_norm - 0.14) * active
    var pitch_amp_mult := (1.0 + climb_effort * 0.20) * (1.0 if _is_mobuliform else lerpf(1.0, 0.64, glide_norm))
    var pitch_freq_mult := (1.0 + climb_effort * 0.14) * (1.0 if _is_mobuliform else lerpf(1.0, 0.74, glide_norm))

    var drive := clampf(0.32 + 0.72 * _gait_drive, 0.25, 1.18)
    var moving_turn_power := lerpf(1.0, turn_power, clampf((_speed_ratio - 0.22) / 0.25, 0.0, 1.0))
    var raw_amp := (lerpf(0.32, 1.04, speed_norm) * drive + accel_boost * 0.65) * moving_turn_power * pitch_amp_mult
    var swim_floor := 0.68 if _speed_ratio >= 0.32 else (0.16 if _speed_ratio < 0.22 else 0.30)
    var body_amp := clampf(raw_amp, swim_floor, 1.15) * active
    # Authored GLB Swim clips ALREADY encode true biological stroke periods (e.g. whale_shark 3.23s vs sardine 0.45s);
    # NEVER double-slow giant fish frequency on top of their native clip!
    var moving_turn_freq := _turn_intensity * 0.10 * clampf((_speed_ratio - 0.22) / 0.25, 0.0, 1.0)
    var raw_freq := (0.64 + 0.40 * speed_norm) * clampf(0.76 + 0.30 * _gait_drive + maxf(0.0, accel_boost * 0.30) + moving_turn_freq, 0.70, 1.32) * pitch_freq_mult
    var freq_floor := 0.74 if _speed_ratio >= 0.32 else 0.30
    var body_freq := lerpf(0.22, clampf(raw_freq, freq_floor, 1.85), active)
    var fin_amp := lerpf(0.02, clampf(lerpf(1.08, 0.78, clampf((_speed_ratio - 0.8) * 0.8, 0.0, 1.0)) + _turn_intensity * 0.28, 0.72, 1.38), active)
    var fin_freq := lerpf(0.20, clampf(0.76 + 0.46 * speed_norm + _turn_intensity * 0.24, 0.45, 1.95), active)
    native.set_motion_controls({
        "body_amplitude": body_amp,
        "body_frequency": body_freq,
        "fin_amplitude": fin_amp,
        "fin_frequency": fin_freq,
    }, false)
    if native.has_method("set_maneuver_state"):
        native.set_maneuver_state(pitch_norm * active, turn_norm * active, glide_norm)

func _compute_arc_length_bends(head_sign: float) -> Array:
    var bends: Array[Vector2] = []
    var total := 0.0
    var n_bones: int = native._bones.size()
    # Cap effective arc-length lookback horizon (~3.6s of travel) on multi-meter giants so tails follow sweeping
    # turns cleanly without freezing into stale banana curves; small/medium fish keep exact 1:1 arc-length!
    var cur_spd := maxf(0.18, _prev_speed)
    var lag_scale := clampf((cur_spd * 3.6) / maxf(0.15, _spine_length_m), 0.54, 1.0)
    var prev_sample := _sample_series(_arc_lengths, _arc_s - _rigid_anterior_skip_m * lag_scale) if _rigid_anterior_skip_m > 0.001 else Vector2(_yaws[-1], _pitches[-1])
    # Steady-state hydrofoil dorsoventral spine arch during climbs/dives so ascending sharks don't look like tilted rigid sticks
    var steady_arch_total := -clampf(_smooth_pitch, -0.32, 0.32) * (0.16 if _is_mobuliform else 0.34) * (1.0 - _rest_factor)
    var arch_denom := maxf(1.0, float(n_bones - 1))
    for i in n_bones:
        var flex: float = _bone_flex_masks[i] if i < _bone_flex_masks.size() else 1.0
        var bend := Vector2.ZERO
        if i == 0:
            bend = Vector2(_head_lead_yaw, _head_lead_pitch) * flex
        elif flex > 0.01:
            var cur_sample := _sample_series(_arc_lengths, _arc_s - _bone_midpoints_m[i] * lag_scale)
            bend.x = (cur_sample.x - prev_sample.x) * flex
            var arch_w := (1.15 - 0.35 * (float(i) / arch_denom)) / arch_denom
            bend.y = ((cur_sample.y - prev_sample.y) + steady_arch_total * arch_w) * head_sign * flex
            if i == 1 and _head_is_spine_parent:
                bend.x -= _head_lead_yaw
                bend.y -= _head_lead_pitch
            prev_sample = cur_sample
        bends.append(bend)
        total += bend.length()
    return [bends, total]

func _compute_legacy_time_bends(head_sign: float) -> Array:
    var bends: Array[Vector2] = []
    var total := 0.0
    var delay := float(native._profile.body_delay_seconds)
    var previous := _sample_series(_times, _time)
    for i in native._bones.size():
        var current := _sample_series(_times, _time - delay * float(native._body_distances[i]))
        var bend := Vector2(current.x - previous.x, (current.y - previous.y) * head_sign) if i > 0 else Vector2.ZERO
        bends.append(bend)
        total += bend.length()
        previous = current
    return [bends, total]

func _apply_spine_poses(delta: float, bends: Array[Vector2], total: float, head_sign: float, steering_floor: float) -> Dictionary:
    var amplitude := float(native._motion.body_amplitude)
    var base_limit := float(native._profile.actions.Turn.bend_radians)
    # Cap static turn curvature to natural biomechanical range (~55-64 deg max) so static C-bend NEVER swallows active tail propulsion!
    var limit := (0.78 if _is_mobuliform else minf(maxf(base_limit * 2.1, 0.92), 1.12)) if _dynamic_cadence else base_limit
    var steering_gain := (1.0 - _rest_factor * 0.92) if _dynamic_cadence else maxf(amplitude, clampf(steering_floor, 0.0, 1.0))
    var scale := minf(1.0, limit / maxf(total * steering_gain, 0.000001))

    if _is_mobuliform and _dynamic_cadence:
        var base_period := maxf(1.2, float(native._profile.get("native_swim_period_seconds", 2.6)))
        var wing_omega := (TAU / base_period) * clampf(0.75 + 0.25 * _speed_ratio, 0.6, 1.35)
        _tail_phase = fposmod(_tail_phase + delta * wing_omega, TAU)

    _steering.clear()
    # Authored GLB Swim clips ALREADY supply the full ~18-22% BL biological travelling wave; keep the extra
    # procedural wave overlay subtle (0.28..0.55x) so turns never amplify into oversized mechanical tail thrashing!
    var turn_wave_boost := lerpf(0.28, 0.55, _turn_intensity) if _dynamic_cadence else 1.0
    var bend_smooth_alpha := 1.0 - exp(-maxf(delta, 0.001) / 0.055)

    for i in native._bones.size():
        var target_bend: Vector2 = bends[i] * scale
        var bend: Vector2 = target_bend
        var max_yaw: float = _bone_max_yaw_rad[i] if i < _bone_max_yaw_rad.size() else 0.34
        var max_pitch: float = _bone_max_pitch_rad[i] if i < _bone_max_pitch_rad.size() else 0.22
        if _dynamic_cadence:
            target_bend.x = clampf(target_bend.x, -max_yaw, max_yaw)
            target_bend.y = clampf(target_bend.y, -max_pitch, max_pitch)
            if i < _smooth_bends.size():
                _smooth_bends[i] = _smooth_bends[i].lerp(target_bend, bend_smooth_alpha)
                bend = _smooth_bends[i]
            else:
                bend = target_bend
        var flex: float = _bone_flex_masks[i] if i < _bone_flex_masks.size() else 1.0
        var clip_w := clampf(float(native._profile.base_body_gain) * amplitude * flex, 0.0, 1.0)
        var neutral: Quaternion = native._rest_rotations[i].slerp(native._base_rotations[i], clip_w)
        var wave: float = native._bone_overlay[i].wave_radians
        var pitch_extra := 0.0
        var wave_gain := amplitude * turn_wave_boost * flex
        if _is_mobuliform and _dynamic_cadence:
            wave_gain = amplitude * 0.06
            if i > 1:
                var tail_frac := float(native._body_distances[i])
                pitch_extra = sin(_tail_phase - tail_frac * 2.2) * 0.045 * (tail_frac * tail_frac) * head_sign
        var yaw_overlay := bend.x * steering_gain + wave * wave_gain
        if _dynamic_cadence and max_yaw < 0.25:
            # Keep total combined turn + wave rotation on high-overhang anterior joints strictly within safe LBS volume bounds
            yaw_overlay = clampf(yaw_overlay, -(max_yaw + 0.02), max_yaw + 0.02)
        var pose: Quaternion = (neutral * Quaternion(native._yaw_axes[i], yaw_overlay) * Quaternion(native._pitch_axes[i], bend.y * steering_gain + pitch_extra)).normalized()
        if not pose.is_finite():
            return _fail("School body pose became nonfinite")
        native._skeleton.set_bone_pose_rotation(native._bones[i], pose)
        _steering.append({"bone": native._skeleton.get_bone_name(native._bones[i]), "yaw_radians": bend.x * steering_gain, "pitch_radians": bend.y * steering_gain})

    native._skeleton.force_update_all_bone_transforms()
    return {"ok": true}

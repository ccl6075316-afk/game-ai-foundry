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
    native = controller
    if not native._ready or native._bones.size() < 4:
        return _fail("Factory controller/body chain is not ready")
    if not native._profile.actions.has("Turn") or not is_finite(float(native._profile.actions.Turn.bend_radians)) or float(native._profile.actions.Turn.bend_radians) <= 0.0:
        return _fail("A finite positive authored Turn bend limit is required")
    if not initial_velocity.is_finite():
        return _fail("Initial school velocity is nonfinite")

    var lmode := str(native._profile.get("locomotion_meta", {}).get("locomotion_mode", "")).to_lower()
    _is_mobuliform = "mobuliform" in lmode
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
        _smooth_bends.append(Vector2.ZERO)
        bone_xs.append(p.x * head_sign)
        prev_p = p
    _spine_length_m = maxf(cum_m, 0.02)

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
    _smooth_pitch_rate = lerpf(_smooth_pitch_rate, clampf(_pitch_rate, -1.8, 1.8), 1.0 - exp(-delta * 6.0))
    _turn_intensity = clampf(absf(_smooth_yaw_rate) / 0.55, 0.0, 1.0)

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
    var speed_norm := clampf(_speed_ratio / 1.45, 0.0, 1.35)
    var accel_boost := clampf(_accel_norm * 0.48, -0.38, 0.62)
    var turn_wag_suppress := lerpf(1.0, 0.34, _turn_intensity * _turn_intensity)
    var drive := clampf(0.10 + 0.96 * _gait_drive, 0.08, 1.45)
    var raw_amp := (lerpf(0.14, 1.15, speed_norm) * drive + accel_boost) * turn_wag_suppress
    var hover_floor := 0.16 if _speed_ratio < 0.22 else 0.09
    var body_amp := clampf(raw_amp, hover_floor, 1.50) * active
    # Square-cube inertial tempo scaling from measured 3D spine length:
    # 4cm~4m fish retain 1.0x crisp cadence, while 9.5m~25m ocean giants slow smoothly to hypnotic multi-ton strokes!
    var giant_weight := clampf((_spine_length_m - 4.0) / 14.0, 0.0, 1.0)
    var tempo_scale := lerpf(1.0, 0.48, giant_weight)
    var raw_freq := (0.34 + 0.88 * speed_norm) * clampf(0.42 + 0.68 * _gait_drive + maxf(0.0, accel_boost * 0.55), 0.36, 1.55) * tempo_scale
    var body_freq := lerpf(0.20, clampf(raw_freq, 0.24, 2.25), active)
    var fin_amp := lerpf(0.02, clampf(lerpf(1.08, 0.72, clampf((_speed_ratio - 0.8) * 0.8, 0.0, 1.0)) + _turn_intensity * 0.25, 0.68, 1.35), active)
    var fin_freq := lerpf(0.20, clampf((0.68 + 0.55 * speed_norm + _turn_intensity * 0.25) * lerpf(1.0, 0.52, giant_weight), 0.28, 1.95), active)
    native.set_motion_controls({
        "body_amplitude": body_amp,
        "body_frequency": body_freq,
        "fin_amplitude": fin_amp,
        "fin_frequency": fin_freq,
    }, false)

func _compute_arc_length_bends(head_sign: float) -> Array:
    var bends: Array[Vector2] = []
    var total := 0.0
    var prev_sample := Vector2(_yaws[-1], _pitches[-1])
    for i in native._bones.size():
        var flex: float = _bone_flex_masks[i] if i < _bone_flex_masks.size() else 1.0
        var bend := Vector2.ZERO
        if i == 0:
            bend = Vector2(_head_lead_yaw, _head_lead_pitch) * flex
        elif flex > 0.01:
            var cur_sample := _sample_series(_arc_lengths, _arc_s - _bone_midpoints_m[i])
            bend.x = (cur_sample.x - prev_sample.x) * flex
            bend.y = (cur_sample.y - prev_sample.y) * head_sign * flex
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
    var limit := (0.78 if _is_mobuliform else maxf(base_limit * 3.4, 1.95)) if _dynamic_cadence else base_limit
    var steering_gain := (1.0 - _rest_factor * 0.92) if _dynamic_cadence else maxf(amplitude, clampf(steering_floor, 0.0, 1.0))
    var scale := minf(1.0, limit / maxf(total * steering_gain, 0.000001))

    if _is_mobuliform and _dynamic_cadence:
        var base_period := maxf(1.2, float(native._profile.get("native_swim_period_seconds", 2.6)))
        var wing_omega := (TAU / base_period) * clampf(0.75 + 0.25 * _speed_ratio, 0.6, 1.35)
        _tail_phase = fposmod(_tail_phase + delta * wing_omega, TAU)

    _steering.clear()
    var turn_clip_damp := lerpf(1.0, 0.35, _turn_intensity) if _dynamic_cadence else 1.0
    var turn_wave_damp := lerpf(1.0, 0.28, _turn_intensity * _turn_intensity) if _dynamic_cadence else 1.0
    var bend_smooth_alpha := 1.0 - exp(-maxf(delta, 0.001) / 0.055)

    for i in native._bones.size():
        var target_bend: Vector2 = bends[i] * scale
        var bend: Vector2 = target_bend
        if _dynamic_cadence:
            target_bend.x = clampf(target_bend.x, -0.34, 0.34)
            target_bend.y = clampf(target_bend.y, -0.22, 0.22)
            if i < _smooth_bends.size():
                _smooth_bends[i] = _smooth_bends[i].lerp(target_bend, bend_smooth_alpha)
                bend = _smooth_bends[i]
            else:
                bend = target_bend
        var flex: float = _bone_flex_masks[i] if i < _bone_flex_masks.size() else 1.0
        var neutral: Quaternion = native._rest_rotations[i].slerp(native._base_rotations[i], float(native._profile.base_body_gain) * amplitude * turn_clip_damp * flex)
        var wave: float = native._bone_overlay[i].wave_radians
        var pitch_extra := 0.0
        var wave_gain := amplitude * turn_wave_damp * flex
        if _is_mobuliform and _dynamic_cadence:
            wave_gain = amplitude * 0.06
            if i > 1:
                var tail_frac := float(native._body_distances[i])
                pitch_extra = sin(_tail_phase - tail_frac * 2.2) * 0.045 * (tail_frac * tail_frac) * head_sign
        var pose: Quaternion = (neutral * Quaternion(native._yaw_axes[i], bend.x * steering_gain + wave * wave_gain) * Quaternion(native._pitch_axes[i], bend.y * steering_gain + pitch_extra)).normalized()
        if not pose.is_finite():
            return _fail("School body pose became nonfinite")
        native._skeleton.set_bone_pose_rotation(native._bones[i], pose)
        _steering.append({"bone": native._skeleton.get_bone_name(native._bones[i]), "yaw_radians": bend.x * steering_gain, "pitch_radians": bend.y * steering_gain})

    native._skeleton.force_update_all_bone_transforms()
    return {"ok": true}

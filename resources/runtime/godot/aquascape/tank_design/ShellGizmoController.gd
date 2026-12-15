extends RefCounted
## Unified 3D interactive gizmo picker & dragger for Shell Interior editing:
## handles both custom lamps (XZ orb move + 360-degree golden aim-line handle drag)
## and bubble emitters (XZ air-stone/air-bar drag) via shared ray-plane helpers.
## Uses WeakRef to avoid any RefCounted cycle with HallShellSession.

const Interior := preload("ShellInterior.gd")
const Finished := preload("FinishedShell.gd")
const LightingRig := preload("ShellLightingRig.gd")

var _session_ref: WeakRef
var dragging := false
var drag_remembered := false
var drag_mode := ""
var aim_drag_origin := Vector3.ZERO
var aim_drag_normal := Vector3.BACK

func _init(owner_session: RefCounted) -> void:
	_session_ref = weakref(owner_session)

func _s() -> RefCounted:
	return _session_ref.get_ref() as RefCounted if _session_ref != null else null

func reset() -> void:
	dragging = false
	drag_remembered = false
	drag_mode = ""

func _screen_point(s: RefCounted, pos: Vector2) -> Vector2:
	return pos * Vector2(s.hall.viewport.size) / s.hall.canvas.size

func _pick_holder(s: RefCounted, entries: Array, screen: Vector2, max_px: float) -> int:
	if entries.is_empty():
		return -1
	var camera: Camera3D = s.hall.editor_camera
	var best := max_px
	var nearest := -1
	for i in entries.size():
		var holder: Node3D = entries[i].get("holder")
		if holder == null or not is_instance_valid(holder):
			continue
		var d := screen.distance_to(camera.unproject_position(holder.global_position))
		if d < best:
			best = d
			nearest = i
	return nearest

func _ray_plane_uv(s: RefCounted, screen: Vector2, plane_y: float) -> Variant:
	var camera: Camera3D = s.hall.editor_camera
	var local_inverse: Transform3D = s.preview.global_transform.affine_inverse()
	var eye := local_inverse * camera.project_ray_origin(screen)
	var direction := local_inverse.basis * camera.project_ray_normal(screen)
	if absf(direction.y) < 0.0001:
		return null
	var t := (plane_y - eye.y) / direction.y
	if t < 0.0:
		return null
	var hit := eye + direction * t
	var box := Interior.bounds(s.draft.design)
	if box.size.x < 0.01 or box.size.y < 0.01:
		return null
	return Vector2((hit.x - box.position.x) / box.size.x, (hit.z - box.position.y) / box.size.y)

func _pick_aim_handle(s: RefCounted, screen: Vector2, selected_idx: int) -> bool:
	if s.contents == null:
		return false
	var entries: Array = s.contents.custom_light_entries
	if selected_idx < 0 or selected_idx >= entries.size():
		return false
	var ah: Node3D = entries[selected_idx].get("aim_handle")
	if ah == null or not is_instance_valid(ah) or not ah.is_visible_in_tree():
		return false
	var camera: Camera3D = s.hall.editor_camera
	return screen.distance_to(camera.unproject_position(ah.global_position)) <= 30.0

func _apply_aim_drag(s: RefCounted, screen: Vector2, lp: VBoxContainer, lights: Array) -> void:
	var idx: int = lp.selected_index
	var entries: Array = s.contents.custom_light_entries if s.contents != null else []
	if idx < 0 or idx >= lights.size() or idx >= entries.size():
		return
	var camera: Camera3D = s.hall.editor_camera
	var local_inverse: Transform3D = s.preview.global_transform.affine_inverse()
	var eye := local_inverse * camera.project_ray_origin(screen)
	var direction := local_inverse.basis * camera.project_ray_normal(screen)
	var denom := direction.dot(aim_drag_normal)
	if absf(denom) < 0.0001:
		return
	var t := (aim_drag_origin - eye).dot(aim_drag_normal) / denom
	if t < 0.0:
		return
	var holder: Node3D = entries[idx].holder
	if not is_instance_valid(holder):
		return
	var delta: Vector3 = (eye + direction * t) - holder.position
	if delta.length() < 0.08:
		return
	var dir := delta.normalized()
	var pitch_deg := rad_to_deg(asin(clampf(dir.y, -1.0, 1.0)))
	var yaw_deg := float(lights[idx].get("yaw", 0.0))
	if Vector2(dir.x, dir.z).length() > 0.015:
		yaw_deg = rad_to_deg(atan2(-dir.x, -dir.z))
	lp.aim_selected(pitch_deg, yaw_deg, not drag_remembered)
	drag_remembered = true

func handle_light_input(event: InputEvent, panel: Control) -> bool:
	var s := _s()
	var lp: VBoxContainer = panel.light_panel
	if s == null or not is_instance_valid(lp) or s.contents == null:
		return false
	var entries: Array = s.contents.custom_light_entries
	if event is InputEventMouseButton:
		if event.button_index != MOUSE_BUTTON_LEFT:
			return false
		if not event.pressed:
			reset()
			return true
		var screen := _screen_point(s, event.position)
		var lights: Array = lp._current_lights()
		if _pick_aim_handle(s, screen, lp.selected_index):
			var local_inverse: Transform3D = s.preview.global_transform.affine_inverse()
			aim_drag_origin = local_inverse * (entries[lp.selected_index].aim_handle as Node3D).global_position
			aim_drag_normal = (local_inverse.basis * s.hall.editor_camera.global_basis.z).normalized()
			dragging = true
			drag_remembered = false
			drag_mode = "aim"
			return true
		var picked := _pick_holder(s, entries, screen, 32.0)
		if picked >= 0:
			lp.select_light(picked)
			dragging = true
			drag_remembered = false
			drag_mode = "light_move"
			return true
		if lp.selected_index >= 0 and lp.selected_index < lights.size() and str(lights[lp.selected_index].get("kind", "spot")) != "directional":
			var py := LightingRig.local_y(float(lights[lp.selected_index].get("y_frac", 1.24)), float(s.draft.design.height))
			var uv: Variant = _ray_plane_uv(s, screen, py)
			if uv != null and uv.x >= -0.05 and uv.x <= 1.05 and uv.y >= -0.05 and uv.y <= 1.05:
				lp.move_selected_uv(uv.x, uv.y, true)
				dragging = true
				drag_remembered = true
				drag_mode = "light_move"
				return true
		return false
	if event is InputEventMouseMotion and dragging and drag_mode in ["aim", "light_move"]:
		if not (event.button_mask & MOUSE_BUTTON_MASK_LEFT):
			reset()
			return false
		var lights: Array = lp._current_lights()
		if lp.selected_index < 0 or lp.selected_index >= lights.size():
			return false
		var screen := _screen_point(s, event.position)
		if drag_mode == "aim":
			_apply_aim_drag(s, screen, lp, lights)
			return true
		if str(lights[lp.selected_index].get("kind", "spot")) == "directional":
			return false
		var py := LightingRig.local_y(float(lights[lp.selected_index].get("y_frac", 1.24)), float(s.draft.design.height))
		var uv: Variant = _ray_plane_uv(s, screen, py)
		if uv != null:
			lp.move_selected_uv(uv.x, uv.y, not drag_remembered)
			drag_remembered = true
		return true
	return false

func _bubble_plane_y(s: RefCounted, y_frac: float) -> float:
	var bed: Dictionary = s.draft.get("interior", Finished.DEFAULT_BED)
	var wl := Interior.waterline(float(s.draft.design.height))
	var sand_y := float(bed.get("depth_cm", 5.0)) * 0.01
	return sand_y + 0.03 + clampf(y_frac, 0.0, 0.85) * maxf(wl - sand_y - 0.12, 0.15)

func handle_bubble_input(event: InputEvent, panel: Control) -> bool:
	var s := _s()
	var bp: VBoxContainer = panel.bubble_panel
	if s == null or not is_instance_valid(bp) or s.contents == null:
		return false
	var entries: Array = s.contents.bubble_gizmo_entries
	if event is InputEventMouseButton:
		if event.button_index != MOUSE_BUTTON_LEFT:
			return false
		if not event.pressed:
			reset()
			return true
		var screen := _screen_point(s, event.position)
		var picked := _pick_holder(s, entries, screen, 34.0)
		if picked >= 0:
			bp.select_emitter(picked)
			dragging = true
			drag_remembered = false
			drag_mode = "bubble"
			return true
		var bubbles: Array = bp._current_bubbles()
		if bp.selected_index >= 0 and bp.selected_index < bubbles.size():
			var uv: Variant = _ray_plane_uv(s, screen, _bubble_plane_y(s, float(bubbles[bp.selected_index].get("y_frac", 0.03))))
			if uv != null and uv.x >= -0.05 and uv.x <= 1.05 and uv.y >= -0.05 and uv.y <= 1.05:
				bp.move_selected_uv(uv.x, uv.y, true)
				dragging = true
				drag_remembered = true
				drag_mode = "bubble"
				return true
		return false
	if event is InputEventMouseMotion and dragging and drag_mode == "bubble":
		if not (event.button_mask & MOUSE_BUTTON_MASK_LEFT):
			reset()
			return false
		var bubbles: Array = bp._current_bubbles()
		if bp.selected_index < 0 or bp.selected_index >= bubbles.size():
			return false
		var uv: Variant = _ray_plane_uv(s, _screen_point(s, event.position), _bubble_plane_y(s, float(bubbles[bp.selected_index].get("y_frac", 0.03))))
		if uv != null:
			bp.move_selected_uv(uv.x, uv.y, not drag_remembered)
			drag_remembered = true
		return true
	return false

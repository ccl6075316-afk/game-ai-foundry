extends VBoxContainer
## Clean, zero-duplication Unity-style per-tank multi-light editor inside ShellInteriorPanel's 水光 tab.
## Supports 6 one-click lighting presets + up to 6 independent lights (Spot / Point / Area / Directional)
## with 3D viewport click-drag positioning and full -180..+180 pitch/yaw aiming.

const LightingRig = preload("ShellLightingRig.gd")
const Finished = preload("FinishedShell.gd")
const Style = preload("../hall/HallInterfaceStyle.gd")

var session: RefCounted
var parent_panel: Control
var base_light_box := CheckBox.new()
var preset_buttons: Array[Button] = []
var light_list := ItemList.new()
var light_heading := Label.new()
var editor_box := VBoxContainer.new()
var kind_picker := OptionButton.new()
var enabled_box := CheckBox.new()
var shadow_box := CheckBox.new()
var color_picker := ColorPickerButton.new()
var sliders: Dictionary = {}
var slider_labels: Dictionary = {}
var pos_heading := Label.new()
var aim_heading := Label.new()
var add_buttons: Array[Button] = []
var dup_btn := Button.new()
var del_btn := Button.new()

var selected_index := -1
var syncing := false
var dragging_slider := false
var drag_remembered := false

const SLIDER_SPECS := [
	["energy", "亮度", 0.1, "pct10", "main"],
	["u", "左右 X", 0.01, "pct", "pos"],
	["v", "前后 Z", 0.01, "pct", "pos"],
	["y_frac", "高度 Y", 0.02, "pct", "pos"],
	["pitch", "上下倾角（-90°垂直向下）", 2.0, "deg", "aim"],
	["yaw", "水平旋转", 2.0, "deg", "aim"],
	["angle", "光束张角", 1.0, "deg", "aim"],
]

func setup(owner_session: RefCounted, owner_panel: Control = null) -> void:
	session = owner_session
	parent_panel = owner_panel
	add_theme_constant_override("separation", 6)

	var heading := Label.new()
	heading.text = "一、灯光布置（拖灯球移位置 · 拖金球调照向）"
	heading.add_theme_font_size_override("font_size", 13)
	add_child(heading)

	base_light_box.text = "环境底光（大厅漫反射 / 微光保底）"
	base_light_box.tooltip_text = "关闭后，缸内 100% 仅由下方独立灯具照明；删光或全关灯时缸内全黑。"
	base_light_box.focus_mode = Control.FOCUS_NONE
	base_light_box.add_theme_font_size_override("font_size", 12)
	base_light_box.toggled.connect(func(on: bool):
		if not syncing and session != null and session.mode == "interior":
			session.update_bed({"base_light": on}, true))
	add_child(base_light_box)

	# 1. Clean 2x3 preset grid (no redundant dropdown)
	var preset_grid := GridContainer.new()
	preset_grid.columns = 2
	preset_grid.add_theme_constant_override("h_separation", 4)
	preset_grid.add_theme_constant_override("v_separation", 4)
	add_child(preset_grid)
	preset_buttons.clear()
	for i in LightingRig.PRESETS.size():
		var p: Dictionary = LightingRig.PRESETS[i]
		var b := Button.new()
		b.text = p.name
		b.tooltip_text = p.summary
		b.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		b.clip_text = true
		b.toggle_mode = true
		b.focus_mode = Control.FOCUS_NONE
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.add_theme_font_size_override("font_size", 11)
		b.pressed.connect(func():
			if not syncing:
				apply_preset(i))
		preset_grid.add_child(b)
		preset_buttons.append(b)

	# 2. Unity 4-type quick-add bar
	var add_row := HBoxContainer.new()
	add_row.add_theme_constant_override("separation", 4)
	add_child(add_row)
	for spec in [["+聚光灯", "spot"], ["+点光源", "point"], ["+面光源", "area"], ["+平行光", "directional"]]:
		var ab := Button.new()
		ab.text = spec[0]
		ab.tooltip_text = "添加一盏%s" % LightingRig.KIND_LABELS[spec[1]]
		ab.focus_mode = Control.FOCUS_NONE
		ab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		ab.add_theme_font_size_override("font_size", 11)
		var kind_id: String = spec[1]
		ab.pressed.connect(func(): add_light(kind_id))
		add_row.add_child(ab)
		add_buttons.append(ab)

	# 3. Active lamp list + duplicate/delete
	light_heading.text = "当前灯具（0/%d）" % LightingRig.MAX_LIGHTS
	light_heading.add_theme_font_size_override("font_size", 12)
	light_heading.add_theme_color_override("font_color", Style.MUTED)
	add_child(light_heading)

	light_list.custom_minimum_size = Vector2(0, 74)
	light_list.add_theme_font_size_override("font_size", 12)
	light_list.add_theme_color_override("font_color", Style.INK)
	light_list.add_theme_color_override("font_selected_color", Style.INK)
	light_list.add_theme_stylebox_override("panel", Style.box(Color("#fafbf3"), Color("#c2d1c7"), 6, 4, 4))
	for sm in ["selected", "selected_focus"]:
		light_list.add_theme_stylebox_override(sm, Style.box(Color("#d6e9d8"), Color("#87b9a7"), 4, 4, 2))
	light_list.item_selected.connect(func(idx: int):
		if not syncing:
			select_light(idx))
	add_child(light_list)

	var op_row := HBoxContainer.new()
	op_row.add_theme_constant_override("separation", 6)
	add_child(op_row)
	dup_btn.text = "复制此灯"
	dup_btn.focus_mode = Control.FOCUS_NONE
	dup_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	dup_btn.pressed.connect(duplicate_selected)
	op_row.add_child(dup_btn)
	del_btn.text = "删除此灯"
	del_btn.focus_mode = Control.FOCUS_NONE
	del_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	del_btn.pressed.connect(delete_selected)
	op_row.add_child(del_btn)

	# 4. Selected lamp inspector (clearly grouped: Basic -> Position -> Direction)
	editor_box.add_theme_constant_override("separation", 4)
	editor_box.hide()
	add_child(editor_box)

	var top_row := HBoxContainer.new()
	top_row.add_theme_constant_override("separation", 6)
	editor_box.add_child(top_row)
	for k in LightingRig.KINDS:
		kind_picker.add_item(LightingRig.KIND_LABELS[k])
	kind_picker.focus_mode = Control.FOCUS_NONE
	kind_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	kind_picker.item_selected.connect(func(i: int):
		if not syncing:
			_patch_selected({"kind": LightingRig.KINDS[i]}, true))
	top_row.add_child(kind_picker)

	color_picker.custom_minimum_size = Vector2(68, 26)
	color_picker.edit_alpha = false
	color_picker.focus_mode = Control.FOCUS_NONE
	color_picker.pressed.connect(func(): dragging_slider = true; drag_remembered = false)
	color_picker.popup_closed.connect(func(): dragging_slider = false; drag_remembered = false)
	color_picker.color_changed.connect(func(c: Color):
		if not syncing:
			var rem := not dragging_slider or not drag_remembered
			if dragging_slider: drag_remembered = true
			_patch_selected({"color": c.to_html(false)}, rem))
	top_row.add_child(color_picker)

	var flag_row := HBoxContainer.new()
	flag_row.add_theme_constant_override("separation", 8)
	editor_box.add_child(flag_row)
	enabled_box.text = "开启"
	enabled_box.focus_mode = Control.FOCUS_NONE
	enabled_box.add_theme_color_override("font_pressed_color", Style.TEAL_DARK)
	enabled_box.add_theme_color_override("font_hover_pressed_color", Style.TEAL)
	enabled_box.toggled.connect(func(v: bool):
		if not syncing:
			_patch_selected({"enabled": v}, true))
	flag_row.add_child(enabled_box)

	shadow_box.text = "投射阴影（最多 2 盏）"
	shadow_box.focus_mode = Control.FOCUS_NONE
	shadow_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	shadow_box.add_theme_color_override("font_pressed_color", Style.TEAL_DARK)
	shadow_box.add_theme_color_override("font_hover_pressed_color", Style.TEAL)
	shadow_box.toggled.connect(func(v: bool):
		if not syncing:
			_patch_selected({"shadow": v}, true))
	flag_row.add_child(shadow_box)

	pos_heading.text = "位置（可直接拖 3D 灯球）"
	pos_heading.add_theme_font_size_override("font_size", 12)
	pos_heading.add_theme_color_override("font_color", Style.MUTED)
	aim_heading.text = "方向与范围（也可直接拖 3D 金色靶球）"
	aim_heading.add_theme_font_size_override("font_size", 12)
	aim_heading.add_theme_color_override("font_color", Style.MUTED)

	var inserted_pos := false
	var inserted_aim := false
	for spec in SLIDER_SPECS:
		var key: String = spec[0]
		var cap: String = spec[1]
		var step: float = spec[2]
		var fmt: String = spec[3]
		var group: String = spec[4]
		if group == "pos" and not inserted_pos:
			editor_box.add_child(pos_heading)
			inserted_pos = true
		elif group == "aim" and not inserted_aim:
			editor_box.add_child(aim_heading)
			inserted_aim = true

		var lbl := Label.new()
		lbl.add_theme_font_size_override("font_size", 12)
		lbl.set_meta("cap", cap)
		lbl.set_meta("fmt", fmt)
		slider_labels[key] = lbl
		editor_box.add_child(lbl)

		var sl := HSlider.new()
		sl.min_value = LightingRig.LIMITS[key][0]
		sl.max_value = LightingRig.LIMITS[key][1]
		sl.step = step
		sl.custom_minimum_size.y = 18
		sl.focus_mode = Control.FOCUS_NONE
		sl.drag_started.connect(func(): dragging_slider = true; drag_remembered = false)
		sl.drag_ended.connect(func(_v): dragging_slider = false; drag_remembered = false)
		sl.value_changed.connect(func(v: float):
			_update_slider_label(key, v)
			if not syncing:
				var rem := not dragging_slider or not drag_remembered
				if dragging_slider: drag_remembered = true
				_patch_selected({key: v}, rem))
		sliders[key] = sl
		editor_box.add_child(sl)

func _current_lights() -> Array:
	if session == null or session.mode != "interior":
		return []
	var bed: Dictionary = session.draft.get("interior", Finished.DEFAULT_BED)
	return LightingRig.resolved_lights(bed)

func _commit_lights(lights: Array, remember: bool = true) -> void:
	if session == null or session.mode != "interior":
		return
	session.update_bed({"lights": lights}, remember)

func apply_preset(index: int) -> void:
	var idx := clampi(index, 0, LightingRig.PRESETS.size() - 1)
	var lights := LightingRig.preset_lights(idx)
	selected_index = 0 if not lights.is_empty() else -1
	_commit_lights(lights, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))
	if is_instance_valid(parent_panel):
		parent_panel.status.text = "已应用灯效预设「%s」。" % str(LightingRig.PRESETS[idx].name)

func add_light(kind: String) -> void:
	var lights := _current_lights()
	if lights.size() >= LightingRig.MAX_LIGHTS:
		if is_instance_valid(parent_panel):
			parent_panel.status.text = "每口缸最多放置 %d 盏灯具。" % LightingRig.MAX_LIGHTS
		return
	var offset := (lights.size() % 3 - 1) * 0.22
	var u := clampf(0.50 + offset, 0.12, 0.88)
	var v := clampf(0.48 + (0.14 if lights.size() >= 3 else 0.0), 0.14, 0.86)
	var item := LightingRig.make_default(kind, u, v)
	var sh_count := 0
	for existing in lights:
		if bool(existing.get("shadow", false)):
			sh_count += 1
	if sh_count >= LightingRig.MAX_SHADOW_LIGHTS:
		item["shadow"] = false
	lights.append(item)
	selected_index = lights.size() - 1
	_commit_lights(lights, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))
	if is_instance_valid(parent_panel):
		parent_panel.status.text = "已添加「%s」。" % LightingRig.KIND_LABELS[kind]

func duplicate_selected() -> void:
	var lights := _current_lights()
	if selected_index < 0 or selected_index >= lights.size() or lights.size() >= LightingRig.MAX_LIGHTS:
		return
	var copy: Dictionary = lights[selected_index].duplicate(true)
	copy["u"] = clampf(float(copy.u) + 0.12, 0.06, 0.94)
	copy["shadow"] = false
	lights.append(copy)
	selected_index = lights.size() - 1
	_commit_lights(lights, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))

func delete_selected() -> void:
	var lights := _current_lights()
	if selected_index < 0 or selected_index >= lights.size():
		return
	lights.remove_at(selected_index)
	selected_index = mini(selected_index, lights.size() - 1)
	_commit_lights(lights, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))

func select_light(idx: int) -> void:
	var lights := _current_lights()
	selected_index = idx if (idx >= 0 and idx < lights.size()) else -1
	if session != null and is_instance_valid(session.contents):
		session.contents.set_selected_light(selected_index)
	_bind_selected_controls(lights)

func move_selected_uv(u: float, v: float, remember: bool) -> void:
	var lights := _current_lights()
	if selected_index < 0 or selected_index >= lights.size():
		return
	lights[selected_index]["u"] = clampf(u, LightingRig.LIMITS["u"][0], LightingRig.LIMITS["u"][1])
	lights[selected_index]["v"] = clampf(v, LightingRig.LIMITS["v"][0], LightingRig.LIMITS["v"][1])
	_commit_lights(lights, remember)
	_bind_selected_controls(lights)

func aim_selected(pitch_deg: float, yaw_deg: float, remember: bool) -> void:
	var lights := _current_lights()
	if selected_index < 0 or selected_index >= lights.size():
		return
	lights[selected_index]["pitch"] = clampf(pitch_deg, LightingRig.LIMITS["pitch"][0], LightingRig.LIMITS["pitch"][1])
	lights[selected_index]["yaw"] = clampf(yaw_deg, LightingRig.LIMITS["yaw"][0], LightingRig.LIMITS["yaw"][1])
	_commit_lights(lights, remember)
	_bind_selected_controls(lights)

func _patch_selected(patch: Dictionary, remember: bool) -> void:
	var lights := _current_lights()
	if selected_index < 0 or selected_index >= lights.size():
		return
	lights[selected_index].merge(patch, true)
	_commit_lights(lights, remember)
	_refresh_list_items(lights)
	_update_kind_visibility(str(lights[selected_index].kind))

func _update_slider_label(key: String, value: float) -> void:
	var lbl: Label = slider_labels[key]
	var cap: String = str(lbl.get_meta("cap"))
	var fmt: String = str(lbl.get_meta("fmt"))
	var s := ""
	match fmt:
		"deg":
			s = "%d°" % roundi(value)
		"pct10":
			s = "%d%%" % roundi(value * 10.0)
		"f2":
			s = "%.2f" % value
		_:
			s = "%d%%" % roundi(value * 100.0)
	lbl.text = "%s  %s" % [cap, s]

func _update_kind_visibility(kind: String) -> void:
	var is_point := (kind == "point")
	var is_dir := (kind == "directional")
	pos_heading.visible = not is_dir
	for k in ["u", "v", "y_frac"]:
		slider_labels[k].visible = not is_dir
		sliders[k].visible = not is_dir
	aim_heading.visible = not is_point
	slider_labels["angle"].visible = (kind in ["spot", "area"])
	sliders["angle"].visible = (kind in ["spot", "area"])
	for k in ["pitch", "yaw"]:
		slider_labels[k].visible = not is_point
		sliders[k].visible = not is_point
	shadow_box.visible = not is_point

func _refresh_list_items(lights: Array) -> void:
	light_list.clear()
	for i in lights.size():
		var item: Dictionary = lights[i]
		var kind := str(item.kind)
		var kname: String = LightingRig.KIND_LABELS.get(kind, kind)
		var tag := "" if bool(item.enabled) else " [关]"
		var sh := " ★影" if (bool(item.shadow) and kind != "point") else ""
		var pos_str := "全局日光" if kind == "directional" else "X%d%% Z%d%%" % [roundi(float(item.u) * 100.0), roundi(float(item.v) * 100.0)]
		light_list.add_item("#%d %s (%s) %d%%%s%s" % [i + 1, kname, pos_str, roundi(float(item.energy) * 10.0), sh, tag])
	if selected_index >= 0 and selected_index < light_list.item_count:
		light_list.select(selected_index)
	light_heading.text = "当前灯具（%d/%d）" % [lights.size(), LightingRig.MAX_LIGHTS]

func _bind_selected_controls(lights: Array) -> void:
	syncing = true
	var has_sel := selected_index >= 0 and selected_index < lights.size()
	editor_box.visible = has_sel
	light_list.visible = not lights.is_empty()
	dup_btn.visible = not lights.is_empty()
	del_btn.visible = not lights.is_empty()
	dup_btn.disabled = (not has_sel) or (lights.size() >= LightingRig.MAX_LIGHTS)
	del_btn.disabled = not has_sel
	for ab in add_buttons:
		ab.disabled = lights.size() >= LightingRig.MAX_LIGHTS
	if has_sel:
		var item: Dictionary = lights[selected_index]
		kind_picker.select(maxi(0, LightingRig.KINDS.find(str(item.kind))))
		color_picker.color = Color(str(item.color))
		enabled_box.set_pressed_no_signal(bool(item.enabled))
		shadow_box.set_pressed_no_signal(bool(item.shadow))
		for spec in SLIDER_SPECS:
			var key: String = spec[0]
			var v := float(item.get(key, LightingRig.DEFAULT_LIGHT[key]))
			(sliders[key] as HSlider).set_value_no_signal(v)
			_update_slider_label(key, v)
		_update_kind_visibility(str(item.kind))
	_refresh_list_items(lights)
	syncing = false

func _match_preset(lights: Array) -> int:
	if lights.is_empty():
		return 0
	for i in range(1, LightingRig.PRESETS.size()):
		var p_lights := LightingRig.preset_lights(i)
		if p_lights.size() != lights.size():
			continue
		var same := true
		for j in p_lights.size():
			if str(p_lights[j].kind) != str(lights[j].kind) or absf(float(p_lights[j].u) - float(lights[j].u)) > 0.03 or absf(float(p_lights[j].v) - float(lights[j].v)) > 0.03 or str(p_lights[j].color).to_lower() != str(lights[j].color).to_lower():
				same = false
				break
		if same:
			return i
	return -1

func sync(bed: Dictionary) -> void:
	var lights := LightingRig.resolved_lights(bed)
	if selected_index >= lights.size():
		selected_index = lights.size() - 1
	elif selected_index < 0 and not lights.is_empty():
		selected_index = 0
	if session != null and is_instance_valid(session.contents):
		var in_light: bool = is_instance_valid(parent_panel) and str(parent_panel.get("tool")) == "light_edit"
		session.contents.set_selected_light(selected_index if in_light else -1, in_light)
	syncing = true
	base_light_box.set_pressed_no_signal(LightingRig.base_light_enabled(bed))
	var mp := _match_preset(lights)
	for i in preset_buttons.size():
		preset_buttons[i].set_pressed_no_signal(i == mp)
	syncing = false
	_bind_selected_controls(lights)

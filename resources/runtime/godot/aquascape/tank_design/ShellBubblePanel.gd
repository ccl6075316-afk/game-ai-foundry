extends VBoxContainer
## Clean per-tank 3D bubble emitter editor inside ShellInteriorPanel's 水光 tab.
## Supports 6 one-click presets + up to 6 customizable emitters (Column / Curtain / Mist / Plume)
## with direct 3D floor-disc click-drag positioning and full Undo/Redo & JSON persistence.

const BubbleRig = preload("ShellBubbleRig.gd")
const Finished = preload("FinishedShell.gd")
const Style = preload("../hall/HallInterfaceStyle.gd")

var session: RefCounted
var parent_panel: TabContainer
var preset_buttons: Array[Button] = []
var emitter_list := ItemList.new()
var emitter_heading := Label.new()
var editor_box := VBoxContainer.new()
var kind_picker := OptionButton.new()
var model_picker := OptionButton.new()
var enabled_box := CheckBox.new()
var color_picker := ColorPickerButton.new()
var sliders: Dictionary = {}
var slider_labels: Dictionary = {}
var fx_sliders: Dictionary = {}
var fx_labels: Dictionary = {}
var add_buttons: Array[Button] = []
var dup_btn := Button.new()
var del_btn := Button.new()

const FX_SLIDER_SPECS := [
	["fish_wake", "鱼群游动尾迹微泡", 0.05],
	["surface_ripples", "气泡顶破水面涟漪", 0.05],
	["iridescence", "气泡彩虹薄膜折光", 0.05],
]

var selected_index := -1
var syncing := false
var dragging_slider := false
var drag_remembered := false

const SLIDER_SPECS := [
	["density", "气泡密度", 0.02, "pct"],
	["size", "气泡大小", 0.05, "x"],
	["speed", "上升速度", 0.05, "x"],
	["width", "幕宽 / 扩散范围", 0.02, "pct"],
	["yaw", "幕墙旋转角", 5.0, "deg"],
	["u", "左右位置 X", 0.01, "pct"],
	["v", "前后位置 Z", 0.01, "pct"],
	["y_frac", "出气高度 Y", 0.02, "pct"],
]

func setup(owner_session: RefCounted, owner_panel: TabContainer) -> void:
	session = owner_session
	parent_panel = owner_panel
	add_theme_constant_override("separation", 6)

	var heading := Label.new()
	heading.text = "泡泡系统（最多 %d 组 · 3D 缸底可拖气盘）" % BubbleRig.MAX_EMITTERS
	heading.add_theme_font_size_override("font_size", 13)
	add_child(heading)

	var preset_grid := GridContainer.new()
	preset_grid.columns = 2
	preset_grid.add_theme_constant_override("h_separation", 4)
	preset_grid.add_theme_constant_override("v_separation", 4)
	add_child(preset_grid)
	preset_buttons.clear()
	for i in BubbleRig.PRESETS.size():
		var p: Dictionary = BubbleRig.PRESETS[i]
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

	var add_row := HBoxContainer.new()
	add_row.add_theme_constant_override("separation", 4)
	add_child(add_row)
	for spec in [["+泡柱", "column"], ["+幕墙", "curtain"], ["+微泡", "mist"], ["+喷涌", "plume"]]:
		var ab := Button.new()
		ab.text = spec[0]
		ab.tooltip_text = "添加一组%s" % BubbleRig.KIND_LABELS[spec[1]]
		ab.focus_mode = Control.FOCUS_NONE
		ab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		ab.add_theme_font_size_override("font_size", 11)
		var kind_id: String = spec[1]
		ab.pressed.connect(func(): add_emitter(kind_id))
		add_row.add_child(ab)
		add_buttons.append(ab)

	emitter_heading.text = "当前气泡发生器（0/%d）" % BubbleRig.MAX_EMITTERS
	emitter_heading.add_theme_font_size_override("font_size", 12)
	emitter_heading.add_theme_color_override("font_color", Style.MUTED)
	add_child(emitter_heading)

	emitter_list.custom_minimum_size = Vector2(0, 74)
	emitter_list.add_theme_font_size_override("font_size", 12)
	emitter_list.add_theme_color_override("font_color", Style.INK)
	emitter_list.add_theme_color_override("font_selected_color", Style.INK)
	emitter_list.add_theme_stylebox_override("panel", Style.box(Color("#fafbf3"), Color("#c2d1c7"), 6, 4, 4))
	for sm in ["selected", "selected_focus"]:
		emitter_list.add_theme_stylebox_override(sm, Style.box(Color("#d6e9d8"), Color("#87b9a7"), 4, 4, 2))
	emitter_list.item_selected.connect(func(idx: int):
		if not syncing:
			select_emitter(idx))
	add_child(emitter_list)

	var op_row := HBoxContainer.new()
	op_row.add_theme_constant_override("separation", 6)
	add_child(op_row)
	dup_btn.text = "复制此组"
	dup_btn.focus_mode = Control.FOCUS_NONE
	dup_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	dup_btn.pressed.connect(duplicate_selected)
	op_row.add_child(dup_btn)
	del_btn.text = "删除此组"
	del_btn.focus_mode = Control.FOCUS_NONE
	del_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	del_btn.pressed.connect(delete_selected)
	op_row.add_child(del_btn)

	editor_box.add_theme_constant_override("separation", 4)
	editor_box.hide()
	add_child(editor_box)

	var top_row := HBoxContainer.new()
	top_row.add_theme_constant_override("separation", 6)
	editor_box.add_child(top_row)
	for k in BubbleRig.KINDS:
		kind_picker.add_item(BubbleRig.KIND_LABELS[k])
	kind_picker.focus_mode = Control.FOCUS_NONE
	kind_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	kind_picker.item_selected.connect(func(i: int):
		if not syncing:
			var k: String = BubbleRig.KINDS[i]
			_patch_selected({"kind": k, "model": BubbleRig.default_model_for_kind(k)}, true))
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

	enabled_box.text = "开启"
	enabled_box.focus_mode = Control.FOCUS_NONE
	enabled_box.add_theme_color_override("font_pressed_color", Style.TEAL_DARK)
	enabled_box.add_theme_color_override("font_hover_pressed_color", Style.TEAL)
	enabled_box.toggled.connect(func(v: bool):
		if not syncing:
			_patch_selected({"enabled": v}, true))
	top_row.add_child(enabled_box)

	var model_row := HBoxContainer.new()
	model_row.add_theme_constant_override("separation", 6)
	editor_box.add_child(model_row)
	var model_lbl := Label.new()
	model_lbl.text = "水底喷口模型"
	model_lbl.add_theme_font_size_override("font_size", 12)
	model_row.add_child(model_lbl)
	for m in BubbleRig.MODELS:
		model_picker.add_item(BubbleRig.MODEL_LABELS[m])
	model_picker.focus_mode = Control.FOCUS_NONE
	model_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	model_picker.item_selected.connect(func(i: int):
		if not syncing:
			_patch_selected({"model": BubbleRig.MODELS[i]}, true))
	model_row.add_child(model_picker)

	for spec in SLIDER_SPECS:
		var key: String = spec[0]
		var cap: String = spec[1]
		var step: float = spec[2]
		var fmt: String = spec[3]
		var lbl := Label.new()
		lbl.add_theme_font_size_override("font_size", 12)
		lbl.set_meta("cap", cap)
		lbl.set_meta("fmt", fmt)
		slider_labels[key] = lbl
		editor_box.add_child(lbl)

		var sl := HSlider.new()
		sl.min_value = BubbleRig.LIMITS[key][0]
		sl.max_value = BubbleRig.LIMITS[key][1]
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

	add_child(HSeparator.new())
	var fx_heading := Label.new()
	fx_heading.text = "全局气泡生态与水下光学"
	fx_heading.add_theme_font_size_override("font_size", 12)
	fx_heading.add_theme_color_override("font_color", Style.MUTED)
	add_child(fx_heading)
	for fspec in FX_SLIDER_SPECS:
		var fkey: String = fspec[0]
		var fcap: String = fspec[1]
		var fstep: float = fspec[2]
		var flbl := Label.new()
		flbl.add_theme_font_size_override("font_size", 12)
		flbl.set_meta("cap", fcap)
		fx_labels[fkey] = flbl
		add_child(flbl)

		var fsl := HSlider.new()
		fsl.min_value = BubbleRig.FX_LIMITS[fkey][0]
		fsl.max_value = BubbleRig.FX_LIMITS[fkey][1]
		fsl.step = fstep
		fsl.custom_minimum_size.y = 18
		fsl.focus_mode = Control.FOCUS_NONE
		fsl.drag_started.connect(func(): dragging_slider = true; drag_remembered = false)
		fsl.drag_ended.connect(func(_v): dragging_slider = false; drag_remembered = false)
		fsl.value_changed.connect(func(v: float):
			_update_fx_label(fkey, v)
			if not syncing:
				var rem := not dragging_slider or not drag_remembered
				if dragging_slider: drag_remembered = true
				_patch_fx({fkey: v}, rem))
		fx_sliders[fkey] = fsl
		add_child(fsl)

func _current_bubbles() -> Array:
	if session == null or session.mode != "interior":
		return []
	var bed: Dictionary = session.draft.get("interior", Finished.DEFAULT_BED)
	return BubbleRig.normalized_list(bed.get("bubbles", []))

func _commit_bubbles(bubbles: Array, remember: bool = true) -> void:
	if session == null or session.mode != "interior":
		return
	session.update_bed({"bubbles": bubbles}, remember)

func apply_preset(index: int) -> void:
	var idx := clampi(index, 0, BubbleRig.PRESETS.size() - 1)
	var bubbles := BubbleRig.preset_bubbles(idx)
	selected_index = 0 if not bubbles.is_empty() else -1
	_commit_bubbles(bubbles, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))
	if is_instance_valid(parent_panel):
		parent_panel.status.text = "已应用泡泡预设「%s」。" % str(BubbleRig.PRESETS[idx].name)

func add_emitter(kind: String) -> void:
	var bubbles := _current_bubbles()
	if bubbles.size() >= BubbleRig.MAX_EMITTERS:
		if is_instance_valid(parent_panel):
			parent_panel.status.text = "每口缸最多放置 %d 组气泡发生器。" % BubbleRig.MAX_EMITTERS
		return
	var offset := (bubbles.size() % 3 - 1) * 0.26
	var u := clampf(0.50 + offset, 0.14, 0.86)
	var v := 0.16 if kind == "curtain" else clampf(0.36 + (0.14 if bubbles.size() >= 3 else 0.0), 0.14, 0.84)
	bubbles.append(BubbleRig.make_default(kind, u, v))
	selected_index = bubbles.size() - 1
	_commit_bubbles(bubbles, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))
	if is_instance_valid(parent_panel):
		parent_panel.status.text = "已添加「%s」，可在 3D 缸底直接拖拽气盘移动位置。" % BubbleRig.KIND_LABELS[kind]

func duplicate_selected() -> void:
	var bubbles := _current_bubbles()
	if selected_index < 0 or selected_index >= bubbles.size() or bubbles.size() >= BubbleRig.MAX_EMITTERS:
		return
	var copy: Dictionary = bubbles[selected_index].duplicate(true)
	copy["u"] = clampf(float(copy.u) + 0.14, 0.08, 0.92)
	bubbles.append(copy)
	selected_index = bubbles.size() - 1
	_commit_bubbles(bubbles, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))

func delete_selected() -> void:
	var bubbles := _current_bubbles()
	if selected_index < 0 or selected_index >= bubbles.size():
		return
	bubbles.remove_at(selected_index)
	selected_index = mini(selected_index, bubbles.size() - 1)
	_commit_bubbles(bubbles, true)
	sync(session.draft.get("interior", Finished.DEFAULT_BED))

func select_emitter(idx: int) -> void:
	var bubbles := _current_bubbles()
	selected_index = idx if (idx >= 0 and idx < bubbles.size()) else -1
	if session != null and is_instance_valid(session.contents):
		session.contents.set_selected_bubble(selected_index)
	_bind_selected_controls(bubbles)

func move_selected_uv(u: float, v: float, remember: bool) -> void:
	var bubbles := _current_bubbles()
	if selected_index < 0 or selected_index >= bubbles.size():
		return
	bubbles[selected_index]["u"] = clampf(u, BubbleRig.LIMITS["u"][0], BubbleRig.LIMITS["u"][1])
	bubbles[selected_index]["v"] = clampf(v, BubbleRig.LIMITS["v"][0], BubbleRig.LIMITS["v"][1])
	_commit_bubbles(bubbles, remember)
	_bind_selected_controls(bubbles)

func _current_fx() -> Dictionary:
	if session == null or session.mode != "interior":
		return BubbleRig.DEFAULT_FX.duplicate(true)
	var bed: Dictionary = session.draft.get("interior", Finished.DEFAULT_BED)
	return BubbleRig.normalized_fx(bed.get("bubble_fx", {}))

func _patch_fx(patch: Dictionary, remember: bool) -> void:
	if session == null or session.mode != "interior":
		return
	var fx := _current_fx()
	fx.merge(patch, true)
	session.update_bed({"bubble_fx": fx}, remember)

func _update_fx_label(key: String, value: float) -> void:
	var lbl: Label = fx_labels[key]
	lbl.text = "%s  %d%%" % [str(lbl.get_meta("cap")), roundi(value * 100.0)]

func _patch_selected(patch: Dictionary, remember: bool) -> void:
	var bubbles := _current_bubbles()
	if selected_index < 0 or selected_index >= bubbles.size():
		return
	bubbles[selected_index].merge(patch, true)
	_commit_bubbles(bubbles, remember)
	_bind_selected_controls(bubbles)

func _update_slider_label(key: String, value: float) -> void:
	var lbl: Label = slider_labels[key]
	var cap: String = str(lbl.get_meta("cap"))
	var fmt: String = str(lbl.get_meta("fmt"))
	var s := ""
	match fmt:
		"deg":
			s = "%d°" % roundi(value)
		"x":
			s = "%.2f×" % value
		_:
			s = "%d%%" % roundi(value * 100.0)
	lbl.text = "%s  %s" % [cap, s]

func _update_kind_visibility(kind: String) -> void:
	var show_yaw := (kind in ["curtain", "mist"])
	slider_labels["yaw"].visible = show_yaw
	sliders["yaw"].visible = show_yaw

func _refresh_list_items(bubbles: Array) -> void:
	emitter_list.clear()
	for i in bubbles.size():
		var item: Dictionary = bubbles[i]
		var kind := str(item.kind)
		var kname: String = BubbleRig.KIND_LABELS.get(kind, kind)
		var tag := "" if bool(item.enabled) else " [关]"
		emitter_list.add_item("#%d %s (X%d%% Z%d%%) %d%%%s" % [i + 1, kname, roundi(float(item.u) * 100.0), roundi(float(item.v) * 100.0), roundi(float(item.density) * 100.0), tag])
	if selected_index >= 0 and selected_index < emitter_list.item_count:
		emitter_list.select(selected_index)
	emitter_heading.text = "当前气泡发生器（%d/%d）" % [bubbles.size(), BubbleRig.MAX_EMITTERS]

func _bind_selected_controls(bubbles: Array) -> void:
	syncing = true
	var has_sel := selected_index >= 0 and selected_index < bubbles.size()
	editor_box.visible = has_sel
	emitter_list.visible = not bubbles.is_empty()
	dup_btn.visible = not bubbles.is_empty()
	del_btn.visible = not bubbles.is_empty()
	dup_btn.disabled = (not has_sel) or (bubbles.size() >= BubbleRig.MAX_EMITTERS)
	del_btn.disabled = not has_sel
	for ab in add_buttons:
		ab.disabled = bubbles.size() >= BubbleRig.MAX_EMITTERS
	if has_sel:
		var item: Dictionary = bubbles[selected_index]
		kind_picker.select(maxi(0, BubbleRig.KINDS.find(str(item.kind))))
		model_picker.select(maxi(0, BubbleRig.MODELS.find(str(item.get("model", BubbleRig.default_model_for_kind(str(item.kind)))))))
		color_picker.color = Color(str(item.color))
		enabled_box.set_pressed_no_signal(bool(item.enabled))
		for spec in SLIDER_SPECS:
			var key: String = spec[0]
			var v := float(item.get(key, BubbleRig.DEFAULT_EMITTER[key]))
			(sliders[key] as HSlider).set_value_no_signal(v)
			_update_slider_label(key, v)
		_update_kind_visibility(str(item.kind))
	_refresh_list_items(bubbles)
	syncing = false

func _match_preset(bubbles: Array) -> int:
	if bubbles.is_empty():
		return 0
	for i in range(1, BubbleRig.PRESETS.size()):
		var p_list := BubbleRig.preset_bubbles(i)
		if p_list.size() != bubbles.size():
			continue
		var same := true
		for j in p_list.size():
			if str(p_list[j].kind) != str(bubbles[j].kind) or absf(float(p_list[j].u) - float(bubbles[j].u)) > 0.03 or absf(float(p_list[j].v) - float(bubbles[j].v)) > 0.03:
				same = false
				break
		if same:
			return i
	return -1

func sync(bed: Dictionary) -> void:
	var bubbles := BubbleRig.normalized_list(bed.get("bubbles", []))
	if selected_index >= bubbles.size():
		selected_index = bubbles.size() - 1
	elif selected_index < 0 and not bubbles.is_empty():
		selected_index = 0
	if session != null and is_instance_valid(session.contents):
		var in_bub: bool = is_instance_valid(parent_panel) and str(parent_panel.get("tool")) == "bubble_edit"
		session.contents.set_selected_bubble(selected_index if in_bub else -1, in_bub)
	syncing = true
	var mp := _match_preset(bubbles)
	for i in preset_buttons.size():
		preset_buttons[i].set_pressed_no_signal(i == mp)
	var fx := BubbleRig.normalized_fx(bed.get("bubble_fx", {}))
	for fspec in FX_SLIDER_SPECS:
		var fkey: String = fspec[0]
		var fv := float(fx.get(fkey, BubbleRig.DEFAULT_FX[fkey]))
		(fx_sliders[fkey] as HSlider).set_value_no_signal(fv)
		_update_fx_label(fkey, fv)
	syncing = false
	_bind_selected_controls(bubbles)

extends PanelContainer
## Tank-instance properties. Only JSON patches enter the hall's edit history.
var hall: Control
var bound_data: Dictionary={}
const Design = preload("ShellDesign.gd")
var height_field: SpinBox
var title := Label.new()
var dimensions := Label.new()
var status_strip_lbl := Label.new()
var metric_vol_lbl := Label.new()
var metric_fish_lbl := Label.new()
var metric_prop_lbl := Label.new()
var ear_rail: VBoxContainer
var ear_buttons: Dictionary = {}
var _banner_panel: PanelContainer
var _status_strip_panel: PanelContainer
var _metric_cards: Array[PanelContainer] = []
var _metric_caps: Array[Label] = []
var _overview_btns: Array[Dictionary] = []
var _remove_btn: Button
var diagram := Control.new()
var outline := PackedVector2Array()
var hint := Label.new()
var corners := VBoxContainer.new()
var radius_fields: Array[SpinBox]=[]
var sliders: Array[HSlider]=[]
var shape_tools := VBoxContainer.new()
var placement_tools := VBoxContainer.new()
var interior_tools := preload("ShellInteriorPanel.gd").new()
var interior_cladding_toggle := CheckBox.new()
var cladding_tools := preload("ShellCladdingPanel.gd").new()
var edits := HBoxContainer.new()
var overview := GridContainer.new()
var apply_button := Button.new()
var draft_undo_button := Button.new()
var draft_redo_button := Button.new()
var water_button := Button.new()
var passage_button := Button.new()
var observe_button := Button.new()
var substrate := OptionButton.new()
var depth: SpinBox
var bound_mode := "none"
var session: RefCounted
const Finished=preload("FinishedShell.gd")
var coordinates: Array[SpinBox]=[]
var syncing := false
var radius_dragging := false
var radius_remembered := false
var scroll_area := ScrollContainer.new()

func setup(owner_hall: Control) -> void:
    hall=owner_hall
    session=hall.build_editor.shells.session
    var body := VBoxContainer.new()
    body.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    body.add_theme_constant_override("separation",10)
    add_child(body)
    var banner := PanelContainer.new()
    _banner_panel = banner
    var style := preload("../hall/HallInterfaceStyle.gd")
    var icons := preload("../hall/HallPixelIcons.gd")
    var p := style.pal()
    banner.add_theme_stylebox_override("panel",style.ribbon(p.curator_head,12))
    body.add_child(banner)
    var header := HBoxContainer.new()
    header.add_theme_constant_override("separation",10)
    banner.add_child(header)
    var diagram_frame := PanelContainer.new()
    diagram_frame.add_theme_stylebox_override("panel",style.box(Color("#0c2430"),style.GOLD,8,4,4))
    header.add_child(diagram_frame)
    diagram.custom_minimum_size=Vector2(62,46)
    diagram.draw.connect(_draw_plan)
    diagram_frame.add_child(diagram)
    var text := VBoxContainer.new()
    text.add_theme_constant_override("separation",2)
    text.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    text.clip_contents=true
    header.add_child(text)
    title.add_theme_font_size_override("font_size",18)
    title.add_theme_color_override("font_color",Color("#fffbf0"))
    title.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    title.clip_text=true
    text.add_child(title)
    dimensions.add_theme_font_size_override("font_size",12)
    dimensions.add_theme_color_override("font_color",Color("#cdebe4"))
    dimensions.text_overrun_behavior=TextServer.OVERRUN_TRIM_ELLIPSIS
    dimensions.clip_text=true
    text.add_child(dimensions)

    # Genre-aware Status Sub-Strip right below header banner
    var st_strip := PanelContainer.new()
    _status_strip_panel = st_strip
    st_strip.add_theme_stylebox_override("panel",style.box(p.status_bg,p.status_border,9,10,4,2))
    body.add_child(st_strip)
    status_strip_lbl.text="● 展缸运行良好 · 右侧彩色书签一键切页"
    status_strip_lbl.add_theme_font_size_override("font_size",12)
    status_strip_lbl.add_theme_color_override("font_color",p.status_text)
    st_strip.add_child(status_strip_lbl)

    # Two Point Museum Right-Edge Protruding Colored Bookmark Ear-Tabs (tucked flush into right border!)
    ear_rail = VBoxContainer.new()
    ear_rail.name = "MuseumBookmarkEars"
    ear_rail.anchor_left = 1.0
    ear_rail.anchor_right = 1.0
    ear_rail.offset_left = -56
    ear_rail.offset_right = -2
    ear_rail.offset_top = 100
    ear_rail.add_theme_constant_override("separation", 6)
    ear_rail.z_index = 5
    ear_rail.hide()
    hall.add_child(ear_rail)
    ear_buttons.clear()
    for espec in [
        ["shape",    "缸形", style.OCEAN_BLUE, "编辑展缸轮廓、高度与圆角"],
        ["interior", "内部", style.TEAL,       "编辑底床、202件布景、鱼群与通道"],
        ["cladding", "外观", style.GOLD,       "编辑底座、口沿边框与外包岩石"],
        ["water",    "水光", Color("#1aa4c2"), "直达 3D 灯光 / 泡泡 / 12套水体预设"],
        ["passage",  "通道", style.VIOLET,     "新建或调整缸底观景通道与圆顶"],
        ["observe",  "观察", style.CORAL,      "进入巨幕全景 / 水下仰视 / 跟拍鱼"],
    ]:
        var eid: String = str(espec[0])
        var eb := Button.new()
        eb.text = str(espec[1])
        eb.tooltip_text = str(espec[3])
        eb.focus_mode = Control.FOCUS_NONE
        eb.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
        eb.custom_minimum_size = Vector2(46, 36)
        eb.add_theme_font_size_override("font_size", 12)
        style.style_ear_bookmark(eb, espec[2] as Color, false)
        eb.set_meta("accent", espec[2])
        eb.pressed.connect(_on_ear_bookmark.bind(eid))
        ear_rail.add_child(eb)
        ear_buttons[eid] = eb

    # Planet Zoo 3-Card Metric Strip (Volume / Fish / Props)
    var mrow := HBoxContainer.new()
    mrow.add_theme_constant_override("separation",6)
    body.add_child(mrow)
    for mspec in [["有效水体", metric_vol_lbl, style.OCEAN_BLUE], ["在展鱼只", metric_fish_lbl, style.TEAL], ["缸内布景", metric_prop_lbl, style.GOLD_DARK]]:
        var card := PanelContainer.new()
        card.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        card.add_theme_stylebox_override("panel",style.metric_tile(9,6,5))
        _metric_cards.append(card)
        mrow.add_child(card)
        var mv := VBoxContainer.new()
        mv.add_theme_constant_override("separation",1)
        card.add_child(mv)
        var cap := Label.new()
        cap.text=mspec[0]
        cap.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
        cap.add_theme_font_size_override("font_size",11)
        cap.add_theme_color_override("font_color",p.muted)
        _metric_caps.append(cap)
        mv.add_child(cap)
        var val_lbl: Label = mspec[1]
        val_lbl.horizontal_alignment=HORIZONTAL_ALIGNMENT_CENTER
        val_lbl.add_theme_font_size_override("font_size",14)
        val_lbl.add_theme_color_override("font_color",p.glow if p.dark else mspec[2])
        mv.add_child(val_lbl)

    hint.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    hint.add_theme_font_size_override("font_size",13)
    hint.add_theme_color_override("font_color",style.MUTED)
    body.add_child(hint)
    scroll_area.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    scroll_area.size_flags_vertical=Control.SIZE_EXPAND_FILL
    body.add_child(scroll_area)
    var middle := VBoxContainer.new()
    middle.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    middle.add_theme_constant_override("separation",10)
    scroll_area.add_child(middle)
    middle.add_child(shape_tools)
    shape_tools.add_theme_constant_override("separation",9)
    height_field=add_field(shape_tools,"缸高（米）",Design.MIN_HEIGHT,100,.05)
    height_field.allow_greater=true
    height_field.value_changed.connect(change_height)
    shape_tools.add_child(corners)
    corners.add_theme_constant_override("separation",7)
    var heading := Label.new()
    heading.text="圆角半径（米）"
    heading.add_theme_font_size_override("font_size",19)
    corners.add_child(heading)
    for corner in ["左上","右上","右下","左下"]:
        var index := radius_fields.size()
        var field := add_field(corners,corner,0,8,.01)
        var line := field.get_parent()
        var slider := HSlider.new()
        slider.min_value=0
        slider.step=.01
        slider.custom_minimum_size=Vector2(115,30)
        slider.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        line.add_child(slider);line.move_child(slider,1)
        sliders.append(slider)
        slider.drag_started.connect(func():radius_dragging=true;radius_remembered=false)
        slider.drag_ended.connect(func(_c):radius_dragging=false;radius_remembered=false)
        slider.value_changed.connect(change_radius.bind(index))
        radius_fields.append(field)
        field.value_changed.connect(change_radius.bind(index))
    interior_cladding_toggle.text="编辑内部时显示外部外框与岩石"
    interior_cladding_toggle.focus_mode=Control.FOCUS_NONE
    interior_cladding_toggle.button_pressed=true
    interior_cladding_toggle.add_theme_color_override("font_color",style.INK)
    interior_cladding_toggle.add_theme_color_override("font_pressed_color",style.TEAL_DARK)
    interior_cladding_toggle.add_theme_color_override("font_hover_color",style.INK)
    interior_cladding_toggle.add_theme_color_override("font_hover_pressed_color",style.TEAL)
    interior_cladding_toggle.toggled.connect(func(on: bool):
        session.show_cladding_in_interior=on
        if session.mode=="interior":session.refresh())
    interior_cladding_toggle.hide()
    middle.add_child(interior_cladding_toggle)
    middle.add_child(interior_tools)
    var bed_page:=VBoxContainer.new()
    interior_tools.setup(session,bed_page)
    middle.add_child(cladding_tools)
    cladding_tools.setup(session)
    cladding_tools.hide()
    body.add_child(interior_tools.status)
    body.add_child(cladding_tools.status)
    var substrate_title:=Label.new();substrate_title.text="底床材料";bed_page.add_child(substrate_title)
    bed_page.add_child(substrate)
    for id in Finished.BEDS:substrate.add_item(Finished.BEDS[id][0])
    substrate.item_selected.connect(func(_index):change_interior())
    depth=add_field(bed_page,"厚度（厘米）",0,20,.5)
    depth.value_changed.connect(func(_v):change_interior())
    body.add_child(edits)
    edits.add_child(apply_button)
    style.primary(apply_button)
    apply_button.pressed.connect(session.save)
    var discard:=Button.new();discard.text="取消";edits.add_child(discard);discard.pressed.connect(session.cancel)
    draft_undo_button.text="撤销";draft_undo_button.icon=icons.get_icon("undo",1);draft_undo_button.focus_mode=Control.FOCUS_NONE;draft_undo_button.pressed.connect(session.undo_draft);edits.add_child(draft_undo_button)
    draft_redo_button.text="重做";draft_redo_button.icon=icons.get_icon("redo",1);draft_redo_button.focus_mode=Control.FOCUS_NONE;draft_redo_button.pressed.connect(session.redo_draft);edits.add_child(draft_redo_button)
    overview.columns=3
    overview.add_theme_constant_override("h_separation",6)
    overview.add_theme_constant_override("v_separation",6)
    body.add_child(overview)
    var overview_accents := {"shape": style.OCEAN_BLUE, "interior": style.TEAL, "cladding": style.GOLD}
    for kind in ["shape","interior","cladding"]:
        var edit:=Button.new()
        edit.text={"shape":"编辑缸形","interior":"编辑内部","cladding":"编辑外观"}[kind]
        edit.focus_mode=Control.FOCUS_NONE
        edit.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        edit.add_theme_font_size_override("font_size",14)
        if kind=="interior":
            style.primary(edit)
            _overview_btns.append({"btn": edit, "role": "primary", "accent": overview_accents[kind]})
        else:
            style.style_bookmark_button(edit, overview_accents[kind], false)
            _overview_btns.append({"btn": edit, "role": "bookmark", "accent": overview_accents[kind]})
        overview.add_child(edit)
        edit.pressed.connect(func():
            if hall.selected>=0:
                var row:Dictionary=hall.objects[hall.selected]
                session.begin(kind,row.data,row))
    water_button.text="水体灯光"
    water_button.focus_mode=Control.FOCUS_NONE
    water_button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    water_button.add_theme_font_size_override("font_size",14)
    style.style_bookmark_button(water_button, style.OCEAN_BLUE, false)
    overview.add_child(water_button)
    water_button.pressed.connect(edit_water)
    passage_button.text="观景通道"
    passage_button.focus_mode=Control.FOCUS_NONE
    passage_button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    passage_button.add_theme_font_size_override("font_size",14)
    style.style_bookmark_button(passage_button, style.VIOLET, false)
    overview.add_child(passage_button)
    passage_button.pressed.connect(edit_passage)
    observe_button.text="近景观察"
    observe_button.icon=icons.get_icon("eye",1)
    observe_button.focus_mode=Control.FOCUS_NONE
    observe_button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    observe_button.add_theme_font_size_override("font_size",14)
    style.cta_gold(observe_button)
    overview.add_child(observe_button)
    observe_button.pressed.connect(func():hall.tank_session._start_inspection())
    middle.add_child(placement_tools)
    placement_tools.add_theme_constant_override("separation",8)
    var placement := Label.new()
    placement_tools.add_child(HSeparator.new())
    placement.text="摆放位置（米）"
    placement_tools.add_child(placement)
    for axis in ["X","Z"]:
        var index := coordinates.size()
        var field := add_field(placement_tools,axis,-100,100,.05)
        field.allow_greater=true;field.allow_lesser=true
        coordinates.append(field)
        field.value_changed.connect(change_position.bind(index))

    var actions := HBoxContainer.new()
    placement_tools.add_child(actions)
    for direction in [-1,1]:
        var turn := Button.new()
        turn.text="左转" if direction<0 else "右转"
        turn.focus_mode=Control.FOCUS_NONE
        turn.pressed.connect(hall.editor._rotate_selected.bind(direction))
        actions.add_child(turn)
    var dup := Button.new()
    dup.text="复制"
    dup.icon=icons.get_icon("duplicate",1)
    dup.focus_mode=Control.FOCUS_NONE
    dup.pressed.connect(hall.editor._duplicate_selected)
    actions.add_child(dup)
    var remove := Button.new()
    _remove_btn = remove
    remove.text="删除"
    remove.focus_mode=Control.FOCUS_NONE
    style.danger(remove)
    remove.pressed.connect(hall.editor._delete_selected)
    actions.add_child(remove)
    hide()

func _draw_plan() -> void:
    if outline.size()<3:return
    var bounds := preload("Footprint.gd").bounds(outline)
    var factor := minf((diagram.size.x-8)/bounds.size.x,(diagram.size.y-8)/bounds.size.y)
    var points := PackedVector2Array()
    for point in outline:points.append((point-bounds.get_center())*factor+diagram.size*.5)
    diagram.draw_colored_polygon(points,Color("#458d85"))
    points.append(points[0])
    diagram.draw_polyline(points,Color("#b4eed9"),2,true)

func add_field(parent: Control,caption: String,minimum: float,maximum: float,step_value: float) -> SpinBox:
    var line := HBoxContainer.new()
    parent.add_child(line)
    var label := Label.new()
    label.text=caption
    label.custom_minimum_size.x=72
    line.add_child(label)
    var field := SpinBox.new()
    field.min_value=minimum
    field.max_value=maximum
    field.step=step_value
    field.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    line.add_child(field)
    return field

static func _contour_area(points: PackedVector2Array) -> float:
    if points.size() < 3: return 0.0
    var total := 0.0
    for i in points.size():
        var a := points[i]
        var b := points[(i + 1) % points.size()]
        total += a.x * b.y - b.x * a.y
    return absf(total) * 0.5

func sync_history_buttons() -> void:
    draft_undo_button.disabled = not session.can_undo()
    draft_redo_button.disabled = not session.can_redo()

func _fit_scroll_height() -> void:
    var vp_h := hall.size.y if is_instance_valid(hall) and hall.size.y > 100 else 1080.0
    var max_mid := clampf(vp_h - 330.0, 220.0, 620.0)
    var want := 0.0
    if bound_mode == "shape": want = 310.0
    elif bound_mode == "interior": want = 480.0
    elif bound_mode == "cladding": want = 510.0
    else: want = 195.0
    scroll_area.custom_minimum_size.y = minf(want, max_mid)

func bind_row(row: Dictionary) -> void:
    visible=not row.is_empty()
    if is_instance_valid(ear_rail):
        ear_rail.visible = visible
    if row.is_empty():
        bound_data={}
        bound_mode="none"
        interior_tools.sync_palette_visibility()
        cladding_tools.sync_palette_visibility()
        return
    sync_history_buttons()
    _sync_ear_bookmarks()
    var data: Dictionary=row.data
    if bound_data==data and bound_mode==session.mode:
        interior_tools.sync_palette_visibility()
        cladding_tools.sync_palette_visibility()
        return
    var entering:bool=bound_mode!=session.mode
    bound_mode=session.mode
    shape_tools.visible=bound_mode=="shape"
    interior_tools.visible=bound_mode=="interior"
    interior_cladding_toggle.visible=bound_mode=="interior" and preload("ShellCladdingView.gd").has_visible_cladding(data.get("cladding",{}))
    interior_cladding_toggle.set_pressed_no_signal(session.show_cladding_in_interior)
    interior_tools.status.visible=interior_tools.visible
    cladding_tools.visible=bound_mode=="cladding"
    cladding_tools.status.visible=cladding_tools.visible
    edits.visible=bound_mode!=""
    overview.visible=bound_mode==""
    placement_tools.visible=bound_mode==""
    _fit_scroll_height()
    apply_button.text="保存缸形" if bound_mode=="shape" else ("保存外观" if bound_mode=="cladding" else "保存内部")
    syncing=true
    bound_data=data
    passage_button.text="新建通道" if data.get("interior",{}).get("passage",{}).is_empty() else "编辑通道"
    title.text=data.name+"缸" if data.design.kind in ["rect","ellipse"] and not data.name.ends_with("缸") else data.name
    outline=Design.contour(data.design)
    diagram.queue_redraw()
    var extent: Vector3=hall._bounds(data).size*float(data.scale)
    var wl := preload("ShellInterior.gd").waterline(float(data.design.height))
    var volume_m3 := _contour_area(outline) * wl * pow(float(data.scale), 3.0)
    var interior_info: Dictionary = data.get("interior", {})
    var fish_n: int = interior_info.get("fish", []).size()
    var prop_n: int = interior_info.get("props", []).size()
    dimensions.text="%.1f × %.1f × %.1f m · %.1f m³" % [extent.x,extent.z,extent.y,volume_m3]
    metric_vol_lbl.text="%.1f m³" % volume_m3
    metric_fish_lbl.text="%d 条" % fish_n
    metric_prop_lbl.text="%d 件" % prop_n
    hint.text="拖外框边线或顶点等比缩放，拖蓝点调高。" if data.design.kind=="custom" else "拖边线调长或宽，拖顶点同时调长宽。拖蓝点调高。"
    if bound_mode=="interior":
        hint.text="调整这个展缸的底床。"
        var interior:Dictionary=data.get("interior",Finished.DEFAULT_BED)
        substrate.select(Finished.BEDS.keys().find(interior.substrate))
        depth.set_value_no_signal(interior.depth_cm)
        interior_tools.sync(interior,entering)
    elif bound_mode=="cladding":
        cladding_tools.sync_from_draft()
    hint.visible=bound_mode=="shape"
    height_field.min_value=Design.MIN_HEIGHT*data.scale
    height_field.set_value_no_signal(extent.y)
    corners.visible=data.design.kind=="rect"
    if corners.visible:
        for i in radius_fields.size():
            var field := radius_fields[i]
            field.max_value=minf(extent.x,extent.z)*.5
            sliders[i].max_value=field.max_value
            sliders[i].set_value_no_signal(data.design.radii[i]*data.scale)
            field.set_value_no_signal(data.design.radii[i]*data.scale)
    for i in coordinates.size(): coordinates[i].set_value_no_signal(data.at[i])
    syncing=false
    interior_tools.sync_palette_visibility()
    cladding_tools.sync_palette_visibility()

func current() -> Dictionary:
    if syncing or not visible:return {}
    if session.mode!="":return session.draft
    if hall.selected<0:return {}
    var data: Dictionary=hall.objects[hall.selected].data
    return data if data.id==bound_data.get("id","") and data.kind=="shell" else {}

func change_height(value: float) -> void:
    var data := current()
    if data.is_empty(): return
    var design: Dictionary=data.design.duplicate(true)
    design.height=value/data.scale
    if session.mode=="shape" and session.change({"design":design}):
        session.frame_height()
    else:
        bound_data={}

func change_radius(value: float,index: int) -> void:
    var data := current()
    if data.is_empty() or data.design.kind!="rect": return
    var design: Dictionary=data.design.duplicate(true)
    design.radii[index]=minf(value/data.scale,minf(design.width,design.depth)*.5)
    if is_equal_approx(design.radii[index],data.design.radii[index]):return
    var remember := not radius_dragging or not radius_remembered
    if radius_dragging:radius_remembered=true
    if session.mode=="shape" and not session.change({"design":design}, remember):bound_data={}

func change_interior() -> void:
    if syncing or session.mode!="interior":return
    var id: String=Finished.BEDS.keys()[substrate.selected]
    var fields: Dictionary={"substrate":id,"depth_cm":depth.value}
    if id=="bare":fields.merge({"depth_cm":0,"heights":[]},true)
    session.update_bed(fields)

func change_position(value: float,index: int) -> void:
    var data := current()
    if data.is_empty(): return
    var at: Array=data.at.duplicate()
    at[index]=value
    if not hall._execute_build("patch",{"id":data.id,"patch":{"at":at}}):
        bound_data={}

func edit_water() -> void:
    if session.mode!="" or hall.selected<0 or hall.selected>=hall.objects.size():return
    var row:Dictionary=hall.objects[hall.selected]
    if row.data.kind!="shell" or row.data.id!=bound_data.get("id"):return
    var id:String=row.data.id
    if not session.begin("interior",row.data,row):return
    await get_tree().process_frame
    await get_tree().process_frame
    if session.mode!="interior" or session.draft.get("id")!=id:return
    interior_tools.current_tab=3
    interior_tools.set_water_light_submode("lights")
    interior_tools.status.text="顶部可一键切换「灯光 / 泡泡 / 水体」，3D 缸内可直接拖拽灯球、靶球与气泡盘！"

func edit_passage() -> void:
    if session.mode!="" or hall.selected<0 or hall.selected>=hall.objects.size():return
    var row:Dictionary=hall.objects[hall.selected]
    if row.data.kind!="shell" or row.data.id!=bound_data.get("id"):return
    var id:String=row.data.id
    if not session.begin("interior",row.data,row):return
    await get_tree().process_frame
    await get_tree().process_frame
    if session.mode!="interior" or session.draft.get("id")!=id:return
    interior_tools.current_tab=4
    interior_tools.set_tool("passage")
    interior_tools.status.text="编辑当前选中展缸的通道。点击节点选中后调整，完成后保存内部。"

func _sync_ear_bookmarks() -> void:
    if ear_buttons.is_empty(): return
    var style := preload("../hall/HallInterfaceStyle.gd")
    var active_ear := ""
    if session.mode == "shape": active_ear = "shape"
    elif session.mode == "cladding": active_ear = "cladding"
    elif session.mode == "interior":
        if interior_tools.current_tab == 3: active_ear = "water"
        elif interior_tools.current_tab == 4: active_ear = "passage"
        else: active_ear = "interior"
    if is_instance_valid(status_strip_lbl):
        status_strip_lbl.text = {
            "": "● 展缸运行良好 · 点击右侧彩色书签一键进入编辑",
            "shape": "● 正在编辑缸形 · 拖边线调长宽，拖蓝点调高",
            "interior": "● 正在编辑内部 · 底床 / 202造景 / 鱼群 / 水光",
            "cladding": "● 正在编辑外观 · 底座 / 口沿 / 外包岩石散件",
            "water": "● 正在调试水光 · 3D多灯 / 泡泡 / 12套水体",
            "passage": "● 正在规划观景通道 · 移动鼠标预览落点",
        }.get(active_ear, "● 展缸运行良好")
    for eid in ear_buttons:
        var eb: Button = ear_buttons[eid]
        var acc: Color = eb.get_meta("accent", style.TEAL)
        var is_on := str(eid) == active_ear
        eb.custom_minimum_size = Vector2(54, 38) if is_on else Vector2(46, 36)
        style.style_ear_bookmark(eb, acc, is_on)

func apply_theme_style() -> void:
    var style := preload("../hall/HallInterfaceStyle.gd")
    var p := style.pal()
    theme = style.create()
    add_theme_stylebox_override("panel", theme.get_stylebox("panel", "PanelContainer"))
    if is_instance_valid(_banner_panel):
        _banner_panel.add_theme_stylebox_override("panel", style.ribbon(p.curator_head, 12))
    if is_instance_valid(_status_strip_panel):
        _status_strip_panel.add_theme_stylebox_override("panel", style.box(p.status_bg, p.status_border, 9, 10, 4, 2))
    if is_instance_valid(status_strip_lbl):
        status_strip_lbl.add_theme_color_override("font_color", p.status_text)
    for card in _metric_cards:
        if is_instance_valid(card):
            card.add_theme_stylebox_override("panel", style.metric_tile(9, 6, 5))
    for cap in _metric_caps:
        if is_instance_valid(cap):
            cap.add_theme_color_override("font_color", p.muted)
    metric_vol_lbl.add_theme_color_override("font_color", p.glow if p.dark else style.OCEAN_BLUE)
    metric_fish_lbl.add_theme_color_override("font_color", p.primary if p.dark else style.TEAL)
    metric_prop_lbl.add_theme_color_override("font_color", p.cta if p.dark else style.GOLD_DARK)
    hint.add_theme_color_override("font_color", p.muted)
    interior_cladding_toggle.add_theme_color_override("font_color", p.ink)
    interior_cladding_toggle.add_theme_color_override("font_pressed_color", p.glow if p.dark else p.primary_dark)
    interior_cladding_toggle.add_theme_color_override("font_hover_color", p.ink)
    interior_cladding_toggle.add_theme_color_override("font_hover_pressed_color", p.primary)
    for row in _overview_btns:
        if is_instance_valid(row.btn):
            if row.role == "primary":
                style.primary(row.btn)
            else:
                style.style_bookmark_button(row.btn, row.accent, false)
    style.style_bookmark_button(water_button, style.OCEAN_BLUE, false)
    style.style_bookmark_button(passage_button, style.VIOLET, false)
    style.cta_gold(observe_button)
    style.primary(apply_button)
    if is_instance_valid(_remove_btn):
        style.danger(_remove_btn)
    _sync_ear_bookmarks()

func _exit_tree() -> void:
    if is_instance_valid(ear_rail):
        ear_rail.queue_free()

func _on_ear_bookmark(eid: String) -> void:
    if eid == "observe":
        if session.mode != "":
            if not session.save(): return
        hall.tank_session._start_inspection()
        return
    if session.mode == "interior" and eid in ["interior", "water", "passage"]:
        if eid == "water":
            interior_tools.current_tab = 3
            interior_tools.set_water_light_submode("lights")
        elif eid == "passage":
            interior_tools.current_tab = 4
            interior_tools.set_tool("passage")
        else:
            if interior_tools.current_tab >= 3:
                interior_tools.current_tab = 1
        _sync_ear_bookmarks()
        return
    if session.mode != "":
        if not session.save(): return
    if hall.selected < 0 or hall.selected >= hall.objects.size(): return
    var row: Dictionary = hall.objects[hall.selected]
    if row.data.kind != "shell": return
    if eid == "water":
        edit_water()
    elif eid == "passage":
        edit_passage()
    elif eid in ["shape", "interior", "cladding"]:
        session.begin(eid, row.data, row)
        _sync_ear_bookmarks()

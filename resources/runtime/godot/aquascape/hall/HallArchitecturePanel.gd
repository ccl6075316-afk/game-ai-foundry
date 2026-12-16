extends RefCounted
const Architecture=preload("HallArchitecture.gd")
var host: Control
var object_fields: VBoxContainer
var object_scroll: ScrollContainer
var rock_controls := {}
var rock_labels := {}
var region_panel: PanelContainer
var region_title: Label
var paint_mode_row: HBoxContainer
var paint_mode_btns := {}
var brush_size_row: HBoxContainer
var brush_size_btns := {}
var quick_grid: GridContainer
var quick_swatch_btns: Array[Dictionary] = []
var paint_action_row: HBoxContainer
var tool_panel: PanelContainer
var tool_title: Label
var parcel_box: VBoxContainer
var parcel_mode_btns := {}
var height_box: VBoxContainer
var height_mode_btns := {}
var height_preset_btns := {}
var wall_draw_box: VBoxContainer
var wall_draw_btns := {}
var finish: OptionButton
var ceiling: SpinBox
var controls := {}
var labels := {}
var opening: OptionButton
var wall_finish: OptionButton
var trim_finish: OptionButton
var wall_profile: OptionButton
var round_column: CheckBox
var region_help: Label
var syncing := false
var sculpt_dragging := false
var sculpt_remembered := false

func setup(owner: Control) -> void:
    host=owner
    object_scroll=ScrollContainer.new();object_scroll.custom_minimum_size=Vector2(0,340);object_scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
    host.panel.side.get_child(0).add_child(object_scroll)
    object_fields=VBoxContainer.new();object_fields.size_flags_horizontal=Control.SIZE_EXPAND_FILL;object_scroll.add_child(object_fields)
    for spec in [["height","高度（米）",.8,20,.1],["thickness","墙体厚度（米）",.12,1.2,.02],["width","柱宽 / 直径",.3,2,.1],
        ["opening_width","洞口宽度",.8,12,.1],["opening_height","洞口高度",.6,15,.1],
        ["opening_offset","洞口左右偏移",-9,9,.1],["sill","窗台高度",.3,5,.1]]:
        var row := HBoxContainer.new();object_fields.add_child(row)
        var label := Label.new();label.text=spec[1];label.size_flags_horizontal=Control.SIZE_EXPAND_FILL;row.add_child(label)
        var spin := SpinBox.new();spin.min_value=spec[2];spin.max_value=spec[3];spin.step=spec[4];row.add_child(spin)
        controls[spec[0]]=spin;labels[spec[0]]=row
        spin.value_changed.connect(func(v):patch({spec[0]:v}))
    wall_profile=_choice("墙体造型",Architecture.WALL_PROFILE_NAMES)
    object_fields.move_child(wall_profile.get_parent(),0)
    wall_profile.item_selected.connect(func(index):
        var values := {"wall_profile":Architecture.WALL_PROFILES[index]}
        if Architecture.WALL_PROFILES[index]=="rock":values.wall_finish=5
        patch(values))
    for spec in [["rock_depth","单侧凸出",.1,1.2,.05],["rock_relief","起伏程度",0,1,.05],["rock_size","岩块大小",.6,2,.1]]:
        var row := VBoxContainer.new();object_fields.add_child(row);object_fields.move_child(row,rock_controls.size()+1)
        var label := Label.new();row.add_child(label);rock_labels[spec[0]]=label
        var slider := HSlider.new();slider.min_value=spec[2];slider.max_value=spec[3];slider.step=spec[4];slider.custom_minimum_size.y=24;row.add_child(slider)
        rock_controls[spec[0]]=slider
        slider.drag_started.connect(func():sculpt_dragging=true;sculpt_remembered=false)
        slider.drag_ended.connect(func(_changed):sculpt_dragging=false;sculpt_remembered=false)
        slider.value_changed.connect(func(value):_sculpt(spec[0],value))
    wall_finish=_choice("墙面材质",["跟随全馆墙面"]+Architecture.WALL_NAMES)
    wall_finish.item_selected.connect(func(index):patch({"wall_finish":index-1}))
    trim_finish=_choice("墙裙 / 饰边",["同墙面材质"]+Architecture.WALL_NAMES)
    trim_finish.item_selected.connect(func(index):patch({"trim_finish":index-1}))
    opening=OptionButton.new();object_fields.add_child(opening)
    for title in ["实心墙","通行门洞","观景窗洞"]:opening.add_item(title)
    opening.item_selected.connect(func(index):patch({"opening":["none","door","window"][index],"door":index==1}))
    round_column=CheckBox.new();round_column.text="圆柱";object_fields.add_child(round_column)
    round_column.toggled.connect(func(v):patch({"round":v}))
    region_panel=PanelContainer.new();region_panel.position=Vector2(18,92);region_panel.z_index=5;host.add_child(region_panel)
    region_panel.theme=host.panel.theme
    var box := VBoxContainer.new();box.add_theme_constant_override("separation",8);region_panel.add_child(box)
    var rhead := PanelContainer.new();rhead.add_theme_stylebox_override("panel",preload("HallInterfaceStyle.gd").ribbon(Color("#1f7a8c"),10));box.add_child(rhead)
    var rhrow := HBoxContainer.new();rhrow.add_theme_constant_override("separation",8);rhead.add_child(rhrow)
    var ricon := TextureRect.new();ricon.texture=preload("HallPixelIcons.gd").get_icon("floor",1);ricon.custom_minimum_size=Vector2(20,20);ricon.stretch_mode=TextureRect.STRETCH_KEEP_ASPECT_CENTERED;ricon.texture_filter=CanvasItem.TEXTURE_FILTER_NEAREST;rhrow.add_child(ricon)
    region_title=Label.new();region_title.text="地板涂装 · 按住左键自由刷涂";region_title.size_flags_horizontal=Control.SIZE_EXPAND_FILL;region_title.add_theme_color_override("font_color",Color.WHITE);rhrow.add_child(region_title)
    var close_btn := Button.new();close_btn.text="完成";close_btn.focus_mode=Control.FOCUS_NONE;close_btn.add_theme_font_size_override("font_size",12);close_btn.pressed.connect(func():host.editor._set_tool(""));rhrow.add_child(close_btn)

    paint_mode_row = HBoxContainer.new()
    paint_mode_row.add_theme_constant_override("separation", 4)
    box.add_child(paint_mode_row)
    for mspec in [["finish_brush", "自由画笔"], ["finish", "矩形拉框"], ["finish_brush_erase", "橡皮擦"]]:
        var mid: String = str(mspec[0])
        var mb := Button.new()
        mb.text = str(mspec[1])
        mb.toggle_mode = true
        mb.focus_mode = Control.FOCUS_NONE
        mb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        mb.add_theme_font_size_override("font_size", 12)
        mb.pressed.connect(func():
            if syncing: return
            host.editor._set_tool(mid))
        paint_mode_row.add_child(mb)
        paint_mode_btns[mid] = mb

    brush_size_row = HBoxContainer.new()
    brush_size_row.add_theme_constant_override("separation", 4)
    box.add_child(brush_size_row)
    var bslbl := Label.new()
    bslbl.text = "笔刷大小"
    bslbl.add_theme_font_size_override("font_size", 12)
    brush_size_row.add_child(bslbl)
    for bsz in [1, 2, 3]:
        var sz_val: int = bsz
        var sb := Button.new()
        sb.text = "%d×%d" % [sz_val, sz_val]
        sb.toggle_mode = true
        sb.focus_mode = Control.FOCUS_NONE
        sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        sb.add_theme_font_size_override("font_size", 12)
        sb.pressed.connect(func():
            if syncing: return
            host.editor.brush_size = sz_val
            host.editor.floor_preview_key = []
            sync())
        brush_size_row.add_child(sb)
        brush_size_btns[sz_val] = sb

    quick_grid = GridContainer.new()
    quick_grid.columns = 3
    quick_grid.add_theme_constant_override("h_separation", 4)
    quick_grid.add_theme_constant_override("v_separation", 4)
    box.add_child(quick_grid)
    quick_swatch_btns.clear()
    var quick_swatches := [
        ["美术馆淡灰石", 24, "res://assets/hall-pbr-v1/textures/smooth_gal_terrazzo.png"],
        ["墨田暖灰石", 27, "res://assets/hall-pbr-v1/textures/smooth_sumida_stone.png"],
        ["深海丝滑板岩", 28, "res://assets/hall-pbr-v1/textures/smooth_abyss_slate.png"],
        ["珊瑚暖米洞石", 30, "res://assets/hall-pbr-v1/textures/smooth_coral_limestone.png"],
        ["热带柚木甲板", 29, "res://assets/hall-pbr-v1/textures/smooth_trop_teak.png"],
        ["北欧白水磨石", 31, "res://assets/hall-pbr-v1/textures/smooth_nordic_terrazzo.png"],
        ["玄武岩火山石", 32, "res://assets/hall-pbr-v1/textures/smooth_basalt_hex.png"],
        ["美术馆白蜡木", 26, "res://assets/hall-pbr-v1/textures/smooth_gal_oak.png"],
        ["丝滑焦糖橡木", 23, "res://assets/hall-pbr-v1/textures/smooth_aq_warm_wood.png"],
        ["美术馆静雾带", 25, "res://assets/hall-pbr-v1/textures/smooth_gal_runner.png"],
        ["深海蓝走道", 22, "res://assets/hall-pbr-v1/textures/smooth_aq_indigo_runner.png"],
        ["丝滑冰蓝石板", 21, "res://assets/hall-pbr-v1/textures/smooth_aq_ice_stone.png"],
    ]
    for qs in quick_swatches:
        var fid: int = int(qs[1])
        var qbtn: Button = host.panel._make_swatch_card(quick_grid, str(qs[0]), str(qs[2]), Vector2(98, 52), func():
            host.editor.region_finish = fid
            host.editor.floor_preview_key = []
            finish.select(fid)
            if host.editor.pending_kind in ["finish_brush_erase", "finish_erase"]:
                host.editor._set_tool("finish_brush")
            else:
                sync())
        quick_swatch_btns.append({"btn": qbtn, "finish": fid})

    paint_action_row = HBoxContainer.new()
    paint_action_row.add_theme_constant_override("separation", 6)
    box.add_child(paint_action_row)
    var fill_base_btn := Button.new()
    fill_base_btn.text = "设为全馆底板"
    fill_base_btn.focus_mode = Control.FOCUS_NONE
    fill_base_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fill_base_btn.add_theme_font_size_override("font_size", 12)
    fill_base_btn.pressed.connect(func():
        host._execute_build("style", {"key": "base_floor_finish", "value": host.editor.region_finish})
        host.notice = "已将「%s」设为全馆底板。" % Architecture.FINISH_NAMES[host.editor.region_finish])
    paint_action_row.add_child(fill_base_btn)
    var clear_paint_btn := Button.new()
    clear_paint_btn.text = "清空局部涂装"
    clear_paint_btn.focus_mode = Control.FOCUS_NONE
    clear_paint_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    clear_paint_btn.add_theme_font_size_override("font_size", 12)
    clear_paint_btn.pressed.connect(func():
        if host._execute_build("clear_floor_finishes", {"level": host.active_level}):
            host.notice = "已清空当前楼层的局部地板涂装（可撤销）。")
    paint_action_row.add_child(clear_paint_btn)

    finish=OptionButton.new();box.add_child(finish)
    for name in Architecture.FINISH_NAMES:finish.add_item(name)
    finish.item_selected.connect(func(index):
        host.editor.region_finish=index
        host.editor.floor_preview_key=[]
        sync())
    var row := HBoxContainer.new();box.add_child(row)
    var label := Label.new();label.text="天花净高（米）";row.add_child(label)
    ceiling=SpinBox.new();ceiling.min_value=2.4;ceiling.max_value=20;ceiling.step=.1;ceiling.value=6.6;row.add_child(ceiling)
    ceiling.value_changed.connect(func(v):host.editor.ceiling_height=v;host.editor.floor_preview_key=[])
    region_help=Label.new();region_help.text="天花在布展时隐藏，逛馆时显示。\n上层楼板已作为天花的区域无需另铺。";box.add_child(region_help)
    _build_tool_studio()
    sync()

func _build_tool_studio() -> void:
    var style := preload("HallInterfaceStyle.gd")
    tool_panel = PanelContainer.new()
    tool_panel.position = Vector2(18, 92)
    tool_panel.custom_minimum_size = Vector2(332, 0)
    tool_panel.z_index = 5
    tool_panel.theme = host.panel.theme
    tool_panel.visible = false
    host.add_child(tool_panel)
    var box := VBoxContainer.new()
    box.add_theme_constant_override("separation", 8)
    tool_panel.add_child(box)
    var thead := PanelContainer.new()
    thead.add_theme_stylebox_override("panel", style.ribbon(style.CURATOR_HEAD, 10))
    box.add_child(thead)
    var th_row := HBoxContainer.new()
    th_row.add_theme_constant_override("separation", 8)
    thead.add_child(th_row)
    tool_title = Label.new()
    tool_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    tool_title.add_theme_font_size_override("font_size", 15)
    tool_title.add_theme_color_override("font_color", Color("#fffbf0"))
    th_row.add_child(tool_title)
    var done_btn := Button.new()
    done_btn.text = "完成"
    done_btn.focus_mode = Control.FOCUS_NONE
    done_btn.add_theme_font_size_override("font_size", 12)
    style.cta_gold(done_btn)
    done_btn.pressed.connect(func(): host.editor._set_tool(""))
    th_row.add_child(done_btn)

    # 1. Parcel Expand / Shrink Studio
    parcel_box = VBoxContainer.new()
    parcel_box.add_theme_constant_override("separation", 6)
    box.add_child(parcel_box)
    var p_row := HBoxContainer.new()
    p_row.add_theme_constant_override("separation", 6)
    parcel_box.add_child(p_row)
    parcel_mode_btns.clear()
    for pm in [["parcel", "＋ 扩建地块 (6×7m)"], ["parcel_erase", "✕ 拆除空地块"]]:
        var b := Button.new()
        b.text = pm[1]
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        b.add_theme_font_size_override("font_size", 12)
        var pid: String = pm[0]
        b.pressed.connect(func():
            host.editor._set_tool(pid)
            sync())
        p_row.add_child(b)
        parcel_mode_btns[pid] = b
    var p_tip := Label.new()
    p_tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    p_tip.add_theme_font_size_override("font_size", 12)
    p_tip.text = "点击发光绿框即可向外扩建 6×7 米新地板，外墙会自动跟着外扩合拢，新地块自动沿用相邻层高。切换到「拆除空地块」可回收无物件的扩建区块。"
    parcel_box.add_child(p_tip)

    # 2. Per-Parcel 1–10 Storey Height Studio
    height_box = VBoxContainer.new()
    height_box.add_theme_constant_override("separation", 6)
    box.add_child(height_box)
    var h_mode_row := HBoxContainer.new()
    h_mode_row.add_theme_constant_override("separation", 4)
    height_box.add_child(h_mode_row)
    height_mode_btns.clear()
    for hm in [["raise", "＋ 升 1 层"], ["lower", "－ 降 1 层"], ["set", "直设层数"]]:
        var b := Button.new()
        b.text = hm[1]
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        b.add_theme_font_size_override("font_size", 12)
        var hid: String = hm[0]
        b.pressed.connect(func():
            host.editor.parcel_height_mode = hid
            host.editor._refresh_parcel_hints()
            sync())
        h_mode_row.add_child(b)
        height_mode_btns[hid] = b
    var h_grid := GridContainer.new()
    h_grid.columns = 5
    h_grid.add_theme_constant_override("h_separation", 4)
    h_grid.add_theme_constant_override("v_separation", 4)
    height_box.add_child(h_grid)
    height_preset_btns.clear()
    for lv in range(1, 11):
        var b := Button.new()
        b.text = "%d层" % lv
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        b.add_theme_font_size_override("font_size", 12)
        var target_lv: int = lv
        b.pressed.connect(func():
            host.editor.parcel_height_mode = "set"
            host.editor.parcel_height_target = target_lv
            host.editor._refresh_parcel_hints()
            sync())
        h_grid.add_child(b)
        height_preset_btns[lv] = b
    var h_tip := Label.new()
    h_tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    h_tip.add_theme_font_size_override("font_size", 12)
    h_tip.text = "点击地面任意分区即可独立升降层高（1–10层，每层 3.6 米）。高低区交界上方会自动封出挑高垂壁，下方保持畅通。"
    height_box.add_child(h_tip)

    # 3. Interior Partition Wall & Column Quick Studio
    wall_draw_box = VBoxContainer.new()
    wall_draw_box.add_theme_constant_override("separation", 6)
    box.add_child(wall_draw_box)
    var w_grid := GridContainer.new()
    w_grid.columns = 2
    w_grid.add_theme_constant_override("h_separation", 6)
    w_grid.add_theme_constant_override("v_separation", 6)
    wall_draw_box.add_child(w_grid)
    wall_draw_btns.clear()
    for ws in [
        ["wall", "实心隔墙"],
        ["door", "带门洞隔墙"],
        ["window", "带窗洞隔墙"],
        ["half_wall", "半高矮墙"],
        ["wall_wainscot", "墙裙压顶墙"],
        ["column", "建筑立柱"],
    ]:
        var b := Button.new()
        b.text = ws[1]
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        b.add_theme_font_size_override("font_size", 12)
        var wid: String = ws[0]
        b.pressed.connect(func():
            host.editor.wall_custom_preset.clear()
            host.editor.wall_with_door = (wid == "door")
            host.editor.wall_with_window = (wid == "window")
            host.editor.wall_half_height = (wid == "half_wall")
            host.editor.wall_profile_choice = "wainscot" if wid == "wall_wainscot" else "plain"
            host.editor._set_tool("column" if wid == "column" else "wall")
            sync())
        w_grid.add_child(b)
        wall_draw_btns[wid] = b
    var w_tip := Label.new()
    w_tip.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    w_tip.add_theme_font_size_override("font_size", 12)
    w_tip.text = "在当前楼层拖拽画隔墙（起点拖到终点松手即可建成）；右键取消，选中已建墙体后可在右侧调高、换色或开洞。"
    wall_draw_box.add_child(w_tip)

func _choice(title: String,names: Array) -> OptionButton:
    var row := HBoxContainer.new();object_fields.add_child(row)
    var label := Label.new();label.text=title;label.size_flags_horizontal=Control.SIZE_EXPAND_FILL;row.add_child(label)
    var choice := OptionButton.new();row.add_child(choice)
    for entry in names:choice.add_item(entry)
    return choice

func patch(fields: Dictionary) -> void:
    if syncing or host.selected<0:return
    var data: Dictionary=host.objects[host.selected].data
    if not host._execute_build("patch",{"id":data.id,"patch":fields}):host._sync_panel()

func _sculpt(key: String,value: float) -> void:
    if syncing or host.selected<0:return
    var data: Dictionary=host.objects[host.selected].data
    var remember := not sculpt_dragging or not sculpt_remembered
    if host._execute_build("patch",{"id":data.id,"patch":{key:value}},remember):
        if sculpt_dragging:sculpt_remembered=true
    else:host._sync_panel()

func sync() -> void:
    syncing=true
    var tool: String=host.editor.pending_kind
    region_panel.visible=host.editing and tool in Architecture.REGION_TOOLS
    if is_instance_valid(tool_panel):
        var show_tool_studio: bool = host.editing and tool in ["parcel", "parcel_erase", "parcel_height", "wall", "column"]
        tool_panel.visible = show_tool_studio
        if show_tool_studio:
            if is_instance_valid(host.panel.settings): host.panel.settings.hide()
            parcel_box.visible = tool in ["parcel", "parcel_erase"]
            height_box.visible = tool == "parcel_height"
            wall_draw_box.visible = tool in ["wall", "column"]
            if parcel_box.visible:
                tool_title.text = "扩建与拆除地板地块"
                for pid in parcel_mode_btns:
                    (parcel_mode_btns[pid] as Button).set_pressed_no_signal(pid == tool)
            elif height_box.visible:
                tool_title.text = "调节分区层高（1–10层）"
                for hid in height_mode_btns:
                    (height_mode_btns[hid] as Button).set_pressed_no_signal(hid == host.editor.parcel_height_mode)
                for hv in height_preset_btns:
                    (height_preset_btns[hv] as Button).set_pressed_no_signal(host.editor.parcel_height_mode == "set" and int(hv) == host.editor.parcel_height_target)
            elif wall_draw_box.visible:
                tool_title.text = "馆内隔墙与立柱建造"
                var active_w := "column" if tool == "column" else (
                    "door" if host.editor.wall_with_door else (
                    "window" if host.editor.wall_with_window else (
                    "half_wall" if host.editor.wall_half_height else (
                    "wall_wainscot" if host.editor.wall_profile_choice == "wainscot" else "wall"))))
                for wid in wall_draw_btns:
                    (wall_draw_btns[wid] as Button).set_pressed_no_signal(wid == active_w)
    if region_panel.visible and is_instance_valid(host.panel.settings):host.panel.settings.hide()
    var is_floor_paint: bool = tool in ["finish", "finish_brush", "finish_brush_erase", "finish_erase"]
    var is_brush_mode: bool = tool in ["finish_brush", "finish_brush_erase"]
    if is_instance_valid(region_title):
        if tool == "finish_brush": region_title.text = "地板涂装 · 按住左键自由刷涂"
        elif tool == "finish": region_title.text = "地板涂装 · 拖拽矩形大片铺装"
        elif tool in ["finish_brush_erase", "finish_erase"]: region_title.text = "地板橡皮擦 · 还原全馆底板"
        else: region_title.text = "天花板区域 · 拖拽矩形覆盖"
    if is_instance_valid(paint_mode_row):
        paint_mode_row.visible = is_floor_paint
        for mid in paint_mode_btns:
            var active_m: bool = (mid == tool) or (mid == "finish_brush_erase" and tool == "finish_erase")
            (paint_mode_btns[mid] as Button).set_pressed_no_signal(active_m)
    if is_instance_valid(brush_size_row):
        brush_size_row.visible = is_brush_mode
        for bsz in brush_size_btns:
            (brush_size_btns[bsz] as Button).set_pressed_no_signal(int(bsz) == host.editor.brush_size)
    if is_instance_valid(quick_grid):
        quick_grid.visible = is_floor_paint
        var style_ref := preload("HallInterfaceStyle.gd")
        for item in quick_swatch_btns:
            var qbtn: Button = item.btn
            var q_on: bool = int(item.finish) == host.editor.region_finish and not tool.ends_with("erase")
            qbtn.set_pressed_no_signal(q_on)
            if qbtn.has_meta("swatch_txt"):
                (qbtn.get_meta("swatch_txt") as Label).add_theme_color_override("font_color", Color.WHITE if q_on else style_ref.INK)
    if is_instance_valid(paint_action_row):
        paint_action_row.visible = is_floor_paint
    region_help.visible=tool.begins_with("ceiling")
    finish.visible = tool in ["finish", "finish_brush"]
    finish.select(host.editor.region_finish)
    ceiling.get_parent().visible=tool=="ceiling"
    var data: Dictionary={}
    if host.selected>=0 and host.selected<host.objects.size():data=host.objects[host.selected].data
    object_fields.visible=host.editing and tool=="" and data.get("kind","") in ["wall","column"]
    object_scroll.visible=object_fields.visible
    if object_fields.visible:
        var wall: bool=data.kind=="wall"
        for key in rock_controls:
            rock_controls[key].get_parent().visible=wall and data.get("wall_profile", "plain")=="rock"
            var value := float(data.get(key,{"rock_depth":.65,"rock_relief":.75,"rock_size":1.1}[key]))
            rock_controls[key].set_value_no_signal(value)
            rock_labels[key].text={"rock_depth":"单侧凸出上限  %.2f 米","rock_relief":"起伏程度  %.2f","rock_size":"岩块大小  %.2f 米"}[key] % value
        var hole := Architecture.aperture(data)
        var defaults := {"height":Architecture.height(data),"thickness":.18,"width":.6,"opening_width":hole.size.x,"opening_height":hole.size.y,"opening_offset":hole.get_center().x,"sill":1.0}
        controls.height.min_value=.8 if wall else 2.4
        for key in controls:
            controls[key].set_value_no_signal(float(data.get(key,defaults[key])))
            labels[key].visible=key=="height" or (key=="thickness" and wall) or (key=="width" and not wall) or (wall and key.begins_with("opening_") and Architecture.opening(data)!="none") or (wall and key=="sill" and Architecture.opening(data)=="window")
        wall_profile.get_parent().visible=wall;wall_finish.get_parent().visible=wall
        trim_finish.get_parent().visible=wall and data.get("wall_profile", "plain")!="rock"
        wall_profile.select(Architecture.WALL_PROFILES.find(data.get("wall_profile","plain")))
        wall_finish.select(int(data.get("wall_finish",-1))+1);trim_finish.select(int(data.get("trim_finish",-1))+1)
        opening.visible=wall;opening.select(["none","door","window"].find(Architecture.opening(data)))
        round_column.visible=not wall;round_column.set_pressed_no_signal(data.get("round",false))
    syncing=false

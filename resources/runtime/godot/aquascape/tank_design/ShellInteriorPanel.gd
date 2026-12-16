extends TabContainer
const Interior=preload("ShellInterior.gd")
const Fish=preload("../FishDisplayCatalog.gd")
const Style=preload("../hall/HallInterfaceStyle.gd")
const Icons=preload("../hall/HallPixelIcons.gd")
const WaterProfile=preload("../TankWaterProfile.gd")
const WaterPanelScript=preload("../TankWaterPanel.gd")
const LightPanelScript=preload("ShellLightPanel.gd")
const BubblePanelScript=preload("ShellBubblePanel.gd")
var session: RefCounted
var decor:=OptionButton.new()
var prop_palette: PanelContainer
var active_decor_label:=Label.new()
var prop_tool_buttons: Dictionary={}
var prop_modes:=HBoxContainer.new()
var prop_mode_buttons: Dictionary={}
var prop_label:=Label.new()
var prop_dup_button:=Button.new()
var algae_toggle:=CheckButton.new()
var prop_list:=ItemList.new()
var prop_list_heading:=Label.new()
var species:=OptionButton.new()
var stock_button:=Button.new()
var retrieve_button:=Button.new()
var fish_summary:=Label.new()
var fish_tree:=Tree.new()
var fish_actions_box:=VBoxContainer.new()
var fish_retrieve_selected:=Button.new()
var fish_new_school:=Button.new()
var fish_join_school:=OptionButton.new()
var fish_ungroup:=Button.new()
var chosen_fish_indices: Array[int]=[]
var fish_tree_syncing:=false
var fish_expanded: Dictionary={}
var brightness:=HSlider.new()
var brightness_dragging:=false
var brightness_remembered:=false
var tint:=OptionButton.new()
var water_panel: PanelContainer
var light_panel: VBoxContainer
var bubble_panel: VBoxContainer
var legacy_light_box := VBoxContainer.new()
var light_sub_buttons: Array[Button] = []
var light_sub_mode := "lights"
var water_dragging:=false
var water_remembered:=false
var brush:=HSlider.new()
var status:=Label.new()
var tool:="raise"
var modes:=["raise","place","fish_idle","light_edit","passage"]
var passage_tools: VBoxContainer
var last_stock: Dictionary={}
var last_fish_rows: Array=[]
var last_prop_rows: Array=[]

func setup(owner_session: RefCounted,bed_page: VBoxContainer) -> void:
    session=owner_session
    add_theme_stylebox_override("panel",Style.box(Style.PAPER,Style.SAND_BORDER,8,4,8))
    add_theme_stylebox_override("tab_selected",Style.tactile_box(Style.GOLD,Color("#ffe394"),Style.GOLD_DARK,9,6,5,3))
    add_theme_stylebox_override("tab_unselected",Style.tactile_box(Style.SANDSTONE,Style.SAND_BORDER,Style.SAND_LIP,9,6,5,2))
    add_theme_font_size_override("font_size",13)
    add_theme_constant_override("icon_separation",3)
    add_theme_color_override("font_selected_color",Color("#1a2226"))
    add_theme_color_override("font_unselected_color",Style.MUTED)
    add_theme_color_override("font_hovered_color",Style.INK)
    var tab_specs := [["底床","bed"],["布景","plant"],["鱼只","fish"],["水光","light"],["观景","tunnel"]]
    for idx in tab_specs.size():
        var page:=bed_page if get_child_count()==0 else VBoxContainer.new()
        page.name=tab_specs[idx][0]
        page.add_theme_constant_override("separation",6)
        add_child(page)
        set_tab_icon(idx, Icons.get_icon(tab_specs[idx][1], 1))
    add_modes(bed_page,{"堆沙":"raise","挖沙":"lower"},0)
    slider(bed_page,"笔刷半径（米）",brush,.1,1.5,.05)
    brush.value=.4

    var props:=get_child(1)
    # Keep OptionButton synchronized for QA/API compatibility; visual selection uses ShellPropPalette.
    props.add_child(decor)
    decor.hide()
    for id in Interior.assets():
        decor.add_item(Interior.assets()[id].name_zh)
        decor.set_item_metadata(decor.item_count-1,id)
    decor.item_selected.connect(func(_idx):
        var id := selected_decor_id()
        if is_instance_valid(prop_palette):prop_palette.set_selected(id)
        _refresh_decor_caption())

    prop_palette=preload("ShellPropPalette.gd").new()
    session.hall.add_child(prop_palette)
    prop_palette.prop_chosen.connect(func(id: String):
        select_decor_id(id)
        if tool!="place":choose_prop_tool("place")
        status.text="已选「%s」，点击缸底即可摆放。" % Interior.assets().get(id,{}).get("name_zh",id))

    active_decor_label.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
    active_decor_label.add_theme_font_size_override("font_size",14)
    active_decor_label.add_theme_color_override("font_color",Style.MUTED)
    props.add_child(active_decor_label)
    _refresh_decor_caption()

    prop_tool_buttons=add_modes(props,{"摆放":"place","变换":"move_prop","移除":"remove_prop","吸管":"eyedrop_prop"},1)
    props.add_child(prop_label)
    props.add_child(prop_modes)
    var prop_extra:=HBoxContainer.new()
    props.add_child(prop_extra)
    prop_dup_button.text="复制 (Ctrl+D)"
    prop_dup_button.focus_mode=Control.FOCUS_NONE
    prop_dup_button.hide()
    prop_dup_button.pressed.connect(func():session.prop_editor.duplicate_selected())
    prop_extra.add_child(prop_dup_button)
    algae_toggle.text="藻覆盖"
    algae_toggle.hide()
    algae_toggle.toggled.connect(func(enabled: bool):
        if not session.prop_editor.set_selected_algae(enabled):
            algae_toggle.set_pressed_no_signal(not enabled))
    prop_extra.add_child(algae_toggle)

    var group:=ButtonGroup.new()
    for spec in [["move","移动 W"],["rotate","旋转 E"],["scale","缩放 R"]]:
        var mode:String=spec[0]
        var button:=Button.new()
        button.text=spec[1]
        button.toggle_mode=true
        button.button_group=group
        button.focus_mode=Control.FOCUS_NONE
        button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        button.pressed.connect(func():set_prop_mode(mode))
        prop_modes.add_child(button)
        prop_mode_buttons[mode]=button
    prop_label.hide()
    prop_modes.hide()

    prop_list_heading.text="已放布景（0）"
    prop_list_heading.add_theme_font_size_override("font_size",14)
    prop_list_heading.add_theme_color_override("font_color",Style.MUTED)
    props.add_child(prop_list_heading)
    prop_list.custom_minimum_size=Vector2(0,92)
    prop_list.add_theme_font_size_override("font_size",14)
    prop_list.add_theme_color_override("font_color",Style.INK)
    prop_list.add_theme_color_override("font_selected_color",Style.INK)
    prop_list.add_theme_stylebox_override("panel",Style.box(Color("#fafbf3"),Color("#c2d1c7"),6,6,4))
    for sm in ["selected","selected_focus"]:
        prop_list.add_theme_stylebox_override(sm,Style.box(Color("#d6e9d8"),Color("#87b9a7"),4,4,2))
    prop_list.item_selected.connect(func(idx: int):
        if tool!="move_prop":choose_prop_tool("move_prop")
        if idx>=0 and idx<session.contents.props.size():
            session.prop_editor.select(idx))
    props.add_child(prop_list)

    # Tab 2: Fish stocking + adapted in-tank roster & school management (from FishManagement/FishRegister)
    var fish:=get_child(2)
    fish.add_child(species)
    var actions:=HBoxContainer.new()
    fish.add_child(actions)
    actions.add_child(stock_button)
    stock_button.text="放鱼"
    stock_button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    Style.primary(stock_button)
    stock_button.pressed.connect(stock_fish)
    actions.add_child(retrieve_button)
    retrieve_button.text="收回"
    retrieve_button.tooltip_text="开启后可直接点击游动中的鱼收回"
    retrieve_button.toggle_mode=true
    retrieve_button.toggled.connect(func(active):
        modes[2]="remove_fish" if active else "fish_idle"
        set_tool(modes[2]))

    fish_summary.text="缸内鱼只 · 0 条"
    fish_summary.add_theme_font_size_override("font_size",14)
    fish_summary.add_theme_color_override("font_color",Style.MUTED)
    fish.add_child(fish_summary)

    fish_tree.columns=2
    fish_tree.hide_root=true
    fish_tree.select_mode=Tree.SELECT_MULTI
    fish_tree.set_column_expand_ratio(0,2)
    fish_tree.custom_minimum_size=Vector2(0,148)
    fish_tree.add_theme_font_size_override("font_size",14)
    fish_tree.add_theme_color_override("font_color",Style.INK)
    fish_tree.add_theme_color_override("font_selected_color",Style.INK)
    fish_tree.add_theme_stylebox_override("panel",Style.box(Color("#fafbf3"),Color("#c2d1c7"),6,4,4))
    for sm in ["selected","selected_focus"]:
        fish_tree.add_theme_stylebox_override(sm,Style.box(Color("#d6e9d8"),Color("#87b9a7"),4,4,2))
    fish_tree.multi_selected.connect(func(_it,_col,_sel):
        if not fish_tree_syncing:_sync_fish_tree_selection.call_deferred())
    fish_tree.item_collapsed.connect(func(item):
        if not fish_tree_syncing:fish_expanded[item.get_meta("key","")]=not item.collapsed)
    fish.add_child(fish_tree)

    fish_actions_box.add_theme_constant_override("separation",5)
    fish.add_child(fish_actions_box)
    var row_a:=HBoxContainer.new()
    fish_actions_box.add_child(row_a)
    fish_retrieve_selected.text="收回所选"
    fish_retrieve_selected.focus_mode=Control.FOCUS_NONE
    fish_retrieve_selected.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    fish_retrieve_selected.pressed.connect(retrieve_selected_fish)
    row_a.add_child(fish_retrieve_selected)
    fish_new_school.text="新建鱼群"
    fish_new_school.focus_mode=Control.FOCUS_NONE
    fish_new_school.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    fish_new_school.pressed.connect(func():apply_school_action(next_school_name()))
    row_a.add_child(fish_new_school)

    var row_b:=HBoxContainer.new()
    fish_actions_box.add_child(row_b)
    fish_join_school.size_flags_horizontal=Control.SIZE_EXPAND_FILL
    fish_join_school.add_theme_font_size_override("font_size",14)
    fish_join_school.item_selected.connect(func(idx: int):
        if idx>0:
            var target_school: String = str(fish_join_school.get_item_metadata(idx))
            apply_school_action(target_school))
    row_b.add_child(fish_join_school)
    fish_ungroup.text="解除编群"
    fish_ungroup.focus_mode=Control.FOCUS_NONE
    fish_ungroup.pressed.connect(func():apply_school_action(""))
    row_b.add_child(fish_ungroup)

    var full_roster:=Button.new()
    full_roster.text="打开全馆鱼类清单…"
    full_roster.focus_mode=Control.FOCUS_NONE
    full_roster.pressed.connect(func():
        if session.mode=="interior" and session.save():
            session.hall.open_fish_management(session.hall.objects[session.hall.selected].data.id if session.hall.selected>=0 else ""))
    fish.add_child(full_roster)

    var lights:=get_child(3)
    # Clean 3-way sub-switcher inside 水光 tab: [灯光] [泡泡] [水体] — zero clutter, zero endless scrolling!
    var sub_row:=HBoxContainer.new()
    sub_row.add_theme_constant_override("separation", 4)
    lights.add_child(sub_row)
    var sub_group:=ButtonGroup.new()
    light_sub_buttons.clear()
    for spec in [["灯光", "lights"], ["泡泡", "bubbles"], ["水体", "water"]]:
        var sb:=Button.new()
        sb.text=spec[0]
        sb.toggle_mode=true
        sb.button_group=sub_group
        sb.focus_mode=Control.FOCUS_NONE
        sb.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        sb.add_theme_font_size_override("font_size", 13)
        var smode: String = spec[1]
        sb.button_pressed=(smode=="lights")
        sb.pressed.connect(func(): set_water_light_submode(smode))
        sub_row.add_child(sb)
        light_sub_buttons.append(sb)

    light_panel=LightPanelScript.new()
    lights.add_child(light_panel)
    light_panel.setup(session,self)

    # Legacy auto-light fallback controls: ONLY shown when using "跟随水体默认" (0 custom lights) in 灯光 sub-view
    legacy_light_box.add_theme_constant_override("separation", 5)
    lights.add_child(legacy_light_box)
    var lamp_heading:=Label.new()
    lamp_heading.text="默认顶灯（未放自定义灯时生效）"
    lamp_heading.add_theme_font_size_override("font_size",12)
    lamp_heading.add_theme_color_override("font_color",Style.MUTED)
    legacy_light_box.add_child(lamp_heading)
    for color in ["自然白","暖光","冷光"]:tint.add_item(color)
    legacy_light_box.add_child(tint)
    slider(legacy_light_box,"默认顶灯亮度",brightness,0,3,.05)
    brightness.drag_started.connect(func():brightness_dragging=true;brightness_remembered=false)
    brightness.drag_ended.connect(func(_c):brightness_dragging=false;brightness_remembered=false)
    brightness.value_changed.connect(func(v):
        var remember := not brightness_dragging or not brightness_remembered
        if brightness_dragging:brightness_remembered=true
        session.update_bed({"brightness":v}, remember))
    tint.item_selected.connect(func(i):session.update_bed({"tint":["neutral","warm","cool"][i]}))

    bubble_panel=BubblePanelScript.new()
    bubble_panel.hide()
    lights.add_child(bubble_panel)
    bubble_panel.setup(session,self)

    water_panel=WaterPanelScript.new()
    water_panel.embedded=true
    water_panel.hide()
    lights.add_child(water_panel)
    water_panel.interaction_started.connect(func():water_dragging=true;water_remembered=false)
    water_panel.interaction_ended.connect(func():water_dragging=false;water_remembered=false)
    water_panel.changed.connect(_on_shell_water_changed)
    water_panel.preset_selected.connect(_on_shell_water_preset)

    passage_tools=preload("ShellPassagePanel.gd").new()
    get_child(4).add_child(passage_tools)
    passage_tools.setup(session,self)
    tab_changed.connect(func(i):
        set_tool(modes[i])
        sync_palette_visibility())
    status.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART

func sync_palette_visibility() -> void:
    if is_instance_valid(prop_palette):
        prop_palette.visible=visible and session.mode=="interior" and current_tab==1

func selected_decor_id() -> String:
    if decor.selected>=0:
        return str(decor.get_item_metadata(decor.selected))
    return prop_palette.selected_id if is_instance_valid(prop_palette) else ""

func select_decor_id(id: String) -> void:
    for i in decor.item_count:
        if str(decor.get_item_metadata(i))==id:
            decor.select(i)
            break
    if is_instance_valid(prop_palette):
        prop_palette.set_selected(id)
    _refresh_decor_caption()

func choose_prop_tool(id: String) -> void:
    modes[1]=id
    for key in prop_tool_buttons:
        prop_tool_buttons[key].set_pressed_no_signal(key==id)
    set_tool(id)

func _refresh_decor_caption() -> void:
    var id := selected_decor_id()
    var info: Dictionary = Interior.assets().get(id, {})
    active_decor_label.text="当前造景：%s（底部目录按分类 / 搜索挑选）" % str(info.get("name_zh", id))

func slider(page: Control,label: String,control: HSlider,low: float,high: float,step: float) -> void:
    var text:=Label.new()
    text.text=label
    page.add_child(text)
    control.min_value=low;control.max_value=high;control.step=step
    page.add_child(control)

func add_modes(page: Control,options: Dictionary,index: int) -> Dictionary:
    var line:=HBoxContainer.new()
    page.add_child(line)
    var group:=ButtonGroup.new()
    var buttons: Dictionary={}
    for label in options:
        var button:=Button.new()
        var id:String=options[label]
        button.text=label;button.toggle_mode=true;button.button_group=group
        button.focus_mode=Control.FOCUS_NONE
        button.size_flags_horizontal=Control.SIZE_EXPAND_FILL
        button.button_pressed=id==modes[index]
        button.pressed.connect(func():modes[index]=id;set_tool(id))
        line.add_child(button)
        buttons[id]=button
    return buttons

func set_water_light_submode(sub: String) -> void:
    light_sub_mode = sub
    var names := ["lights", "bubbles", "water"]
    for i in light_sub_buttons.size():
        light_sub_buttons[i].set_pressed_no_signal(names[i] == sub)
    var has_custom_lights: bool = is_instance_valid(light_panel) and not light_panel._current_lights().is_empty()
    if is_instance_valid(light_panel):
        light_panel.visible = (sub == "lights")
    legacy_light_box.visible = (sub == "lights") and (not has_custom_lights)
    if is_instance_valid(bubble_panel):
        bubble_panel.visible = (sub == "bubbles")
    if is_instance_valid(water_panel):
        water_panel.visible = (sub == "water")
    modes[3] = "light_edit" if sub == "lights" else ("bubble_edit" if sub == "bubbles" else "")
    if current_tab == 3:
        set_tool(modes[3])

func set_tool(id: String) -> void:
    if tool=="passage" and id!=tool:passage_tools.clear_hover()
    if tool=="move_prop" and id!=tool:session.prop_editor.clear_selection()
    tool=id
    if is_instance_valid(session.contents):
        session.contents.set_selected_light(light_panel.selected_index if (id=="light_edit" and is_instance_valid(light_panel)) else -1, id=="light_edit")
        session.contents.set_selected_bubble(bubble_panel.selected_index if (id=="bubble_edit" and is_instance_valid(bubble_panel)) else -1, id=="bubble_edit")
    status.text={
        "passage":"先点缸壁设入口，移动鼠标预览，再点击延伸。绿色可建，红色不可建。点已有节点可调整。",
        "raise":"按住左键在缸底堆沙。Ctrl/Cmd+Z 可撤销。",
        "lower":"按住左键挖低底床。Ctrl/Cmd+Z 可撤销。",
        "place":"在底部造景目录选素材，再点缸底摆放。按 I 可吸取已有布景。",
        "move_prop":"点击缸内布景或下方清单选中，用 W/E/R 变换或 Ctrl/Cmd+D 复制。",
        "remove_prop":"点击要移除的布景。",
        "eyedrop_prop":"点击缸内已有布景，吸取同款继续摆放。",
        "fish_idle":"选择鱼种点「放鱼」；在名册里可多选编群或批量收回。",
        "remove_fish":"点击正在游动的鱼即可收回。",
        "light_edit":"3D 缸内：拖灯球改位置，拖指向线末端的金色靶球直接调照射方向！",
        "bubble_edit":"3D 缸底：直接点击或拖拽气石盘 / 气泡条移动位置，可一键切换 6 套泡泡预设！",
        "":"调节水体预设、波浪形态、能见度、丁达尔光柱、焦散与背板。"
    }[id]
    if id=="fish_idle" and species.item_count==0:status.text="仓库里暂无可放入的鱼。"
    sync_palette_visibility()

func select_prop(item: Dictionary) -> void:
    prop_label.text=Interior.assets()[item.id].name_zh if not item.is_empty() else ""
    prop_label.visible=not item.is_empty()
    prop_dup_button.visible=prop_label.visible
    algae_toggle.visible=not item.is_empty() and Interior.supports_algae(item.id)
    algae_toggle.set_pressed_no_signal(item.get("algae",false))
    prop_modes.visible=prop_label.visible
    if prop_label.visible:
        set_prop_mode(session.prop_editor.gizmo.mode)
        if session.prop_editor.selected_prop>=0 and session.prop_editor.selected_prop<prop_list.item_count:
            prop_list.select(session.prop_editor.selected_prop)
    else:
        prop_list.deselect_all()
        status.text="点击选中要调整的布景或水草。"

func set_prop_mode(mode: String) -> void:
    session.prop_editor.set_mode(mode)
    for key in prop_mode_buttons:
        prop_mode_buttons[key].set_pressed_no_signal(key==mode)
    status.text={
        "move":"拖动轴箭头沿指定方向移动，也可直接拖物件贴着底床移动。",
        "rotate":"拖动圆环绕对应轴旋转。",
        "scale":"拖动轴端方块按轴缩放，拖动中心方块等比缩放。"
    }[mode]

func _on_shell_water_changed(key: String, value: Variant) -> void:
    if session.mode != "interior": return
    var bed: Dictionary = session.draft.get("interior", preload("FinishedShell.gd").DEFAULT_BED)
    var cfg: Dictionary = WaterProfile.from_shell_interior(bed)
    cfg[key] = value
    var remember := not water_dragging or not water_remembered
    if water_dragging: water_remembered = true
    session.update_bed({"water": cfg}, remember)

func _on_shell_water_preset(index: int) -> void:
    if session.mode != "interior": return
    var cfg: Dictionary = WaterProfile.preset(index)
    session.update_bed({"water": cfg}, true)
    if is_instance_valid(water_panel):
        water_panel.bind(cfg, "")
    status.text = "已应用水体预设「%s」。" % str(WaterProfile.PRESETS[clampi(index, 0, WaterProfile.PRESETS.size() - 1)].name)

func sync(bed: Dictionary, entering: bool) -> void:
    brightness.set_value_no_signal(bed.get("brightness",1.0))
    tint.select(["neutral","warm","cool"].find(bed.get("tint","neutral")))
    if is_instance_valid(light_panel):
        light_panel.sync(bed)
    if is_instance_valid(bubble_panel):
        bubble_panel.sync(bed)
    if is_instance_valid(water_panel):
        water_panel.bind(WaterProfile.from_shell_interior(bed), "")
    legacy_light_box.visible = (light_sub_mode == "lights") and (bed.get("lights", []).is_empty())
    var available:Dictionary=session.available_fish()
    if available!=last_stock or entering:
        var previous = species.get_selected_metadata() if species.selected>=0 else ""
        species.clear()
        for id in Fish.SPECIES:
            if not available.has(id):continue
            var count:int=available[id].size()
            species.add_item(Fish.LABELS[id]+(" × %d"%count if session.hall.warehouse_linked else ""))
            species.set_item_metadata(species.item_count-1,id)
            if previous==id:species.select(species.item_count-1)
        last_stock=available
        stock_button.disabled=species.selected<0
    var fish_rows: Array = bed.get("fish", [])
    if fish_rows != last_fish_rows or entering:
        last_fish_rows = fish_rows.duplicate(true)
        _rebuild_fish_tree(fish_rows)
    var prop_rows: Array = bed.get("props", [])
    if prop_rows != last_prop_rows or entering:
        last_prop_rows = prop_rows.duplicate(true)
        _rebuild_prop_list(prop_rows)
    if entering:
        passage_tools.entrance=null
        passage_tools.selected=-1
        passage_tools.width_segment=-1
        passage_tools.moving=false
        passage_tools.sync_controls(bed.get("passage",{}))
        current_tab=0
        set_tool(modes[0])
    sync_palette_visibility()

func _rebuild_prop_list(rows: Array) -> void:
    prop_list.clear()
    prop_list_heading.text="已放布景（%d）" % rows.size()
    var catalog := Interior.assets()
    for i in rows.size():
        var item: Dictionary = rows[i]
        var label_zh := str(catalog.get(item.id, {}).get("name_zh", item.id))
        var suffix := " · 藻" if item.get("algae", false) else ""
        prop_list.add_item("%d. %s%s" % [i + 1, label_zh, suffix])
    if session.prop_editor.selected_prop>=0 and session.prop_editor.selected_prop<prop_list.item_count:
        prop_list.select(session.prop_editor.selected_prop)

func _rebuild_fish_tree(rows: Array) -> void:
    fish_tree_syncing=true
    fish_tree.clear()
    chosen_fish_indices.clear()
    var root := fish_tree.create_item()
    var species_set := {}
    var buckets := {}
    for i in rows.size():
        var f: Dictionary = rows[i]
        var sp := str(f.id)
        species_set[sp]=true
        var school := str(f.get("school", ""))
        var key := sp + "|" + school
        if not buckets.has(key):buckets[key]=[]
        buckets[key].append(i)
    fish_summary.text="缸内鱼只 · %d 条 / %d 种（Ctrl 或 Shift 可多选）" % [rows.size(), species_set.size()]
    if rows.is_empty():
        var empty := fish_tree.create_item(root)
        empty.set_text(0,"缸内暂无鱼只")
        empty.set_selectable(0,false)
        empty.set_selectable(1,false)
    else:
        for key in buckets:
            var indices: Array = buckets[key]
            var first: Dictionary = rows[indices[0]]
            var title := str(Fish.LABELS.get(first.id, first.id))
            var school := str(first.get("school", ""))
            var group_item := fish_tree.create_item(root)
            group_item.set_text(0,title)
            group_item.set_text(1,"%s · %d 条" % [school if not school.is_empty() else "散养", indices.size()])
            group_item.set_metadata(0,indices)
            group_item.set_meta("key",key)
            for idx in indices:
                var f: Dictionary = rows[idx]
                var leaf := fish_tree.create_item(group_item)
                var tag := str(f.get("stock", "")).right(6).to_upper()
                if tag.is_empty():tag="#%02d" % (idx + 1)
                leaf.set_text(0,"%s · %s" % [title, tag])
                leaf.set_text(1,school if not school.is_empty() else "散养")
                leaf.set_metadata(0,[idx])
            group_item.collapsed=not fish_expanded.get(key, not school.is_empty())
    fish_tree_syncing=false
    _update_fish_action_buttons()

func _sync_fish_tree_selection() -> void:
    if not is_inside_tree():return
    var seen := {}
    var item := fish_tree.get_next_selected(null)
    while item:
        var meta = item.get_metadata(0)
        if meta is Array:
            for idx in meta:seen[int(idx)]=true
        item = fish_tree.get_next_selected(item)
    chosen_fish_indices.clear()
    for idx in seen.keys():chosen_fish_indices.append(int(idx))
    chosen_fish_indices.sort()
    _update_fish_action_buttons()

func _update_fish_action_buttons() -> void:
    var bed: Dictionary = session.draft.get("interior", {})
    var rows: Array = bed.get("fish", [])
    var has_sel := not chosen_fish_indices.is_empty()
    fish_retrieve_selected.disabled=not has_sel
    var sp_set := {}
    var grp_set := {}
    for idx in chosen_fish_indices:
        if idx<0 or idx>=rows.size():continue
        sp_set[rows[idx].id]=true
        grp_set[str(rows[idx].get("school", ""))]=true
    var single_sp := sp_set.size()==1
    var is_entire_school := false
    if single_sp and grp_set.size()==1 and not grp_set.has(""):
        var gname := str(grp_set.keys()[0])
        var cnt := 0
        for f in rows:
            if str(f.get("school", ""))==gname:cnt+=1
        is_entire_school = cnt == chosen_fish_indices.size()
    fish_new_school.disabled = not (single_sp and chosen_fish_indices.size() >= 2 and not is_entire_school)
    fish_ungroup.disabled = not has_sel or (grp_set.size()==1 and grp_set.has(""))
    fish_join_school.clear()
    fish_join_school.add_item("加入已有鱼群…")
    if single_sp and has_sel:
        var sp := str(sp_set.keys()[0])
        var existing := {}
        for f in rows:
            var g := str(f.get("school", ""))
            if f.id==sp and not g.is_empty():existing[g]=true
        for g in existing:
            if grp_set.size()!=1 or not grp_set.has(g):
                fish_join_school.add_item("加入 " + g)
                fish_join_school.set_item_metadata(fish_join_school.item_count - 1, g)
    fish_join_school.disabled = fish_join_school.item_count <= 1

func next_school_name() -> String:
    var taken := {}
    for f in session.draft.get("interior", {}).get("fish", []):
        var g := str(f.get("school", ""))
        if not g.is_empty():taken[g]=true
    var n := 1
    while taken.has("鱼群 %02d" % n):n += 1
    return "鱼群 %02d" % n

func _clean_singleton_schools(rows: Array, touched_groups: Dictionary) -> void:
    var counts := {}
    for f in rows:
        var g := str(f.get("school", ""))
        if not g.is_empty():counts[g]=counts.get(g, 0) + 1
    for f in rows:
        var g := str(f.get("school", ""))
        if touched_groups.has(g) and counts.get(g, 0) <= 1:
            f.erase("school")

func retrieve_selected_fish() -> void:
    if session.mode!="interior" or chosen_fish_indices.is_empty():return
    var bed: Dictionary = session.draft.get("interior", preload("FinishedShell.gd").DEFAULT_BED).duplicate(true)
    var rows: Array = bed.get("fish", []).duplicate(true)
    var remove_set := {}
    var touched := {}
    for idx in chosen_fish_indices:
        if idx>=0 and idx<rows.size():
            remove_set[idx]=true
            var g := str(rows[idx].get("school", ""))
            if not g.is_empty():touched[g]=true
    var kept := []
    for i in rows.size():
        if not remove_set.has(i):kept.append(rows[i])
    _clean_singleton_schools(kept, touched)
    bed.fish = kept
    if session.change({"interior": bed}):
        sync(bed, false)
        status.text="已收回 %d 条鱼。" % remove_set.size()

func apply_school_action(school_name: String) -> void:
    if session.mode!="interior" or chosen_fish_indices.is_empty():return
    var selected_count := chosen_fish_indices.size()
    var bed: Dictionary = session.draft.get("interior", preload("FinishedShell.gd").DEFAULT_BED).duplicate(true)
    var rows: Array = bed.get("fish", []).duplicate(true)
    var touched := {}
    for idx in chosen_fish_indices:
        if idx<0 or idx>=rows.size():continue
        var prev := str(rows[idx].get("school", ""))
        if not prev.is_empty():touched[prev]=true
        if school_name.is_empty():rows[idx].erase("school")
        else:rows[idx].school = school_name
    _clean_singleton_schools(rows, touched)
    bed.fish = rows
    if session.change({"interior": bed}):
        sync(bed, false)
        status.text = "已解除所选鱼的编群。" if school_name.is_empty() else "已将 %d 条鱼编入 %s。" % [selected_count, school_name]

func stock_fish() -> void:
    if session.mode!="interior" or species.selected<0:return
    retrieve_button.button_pressed=false
    var id:String=species.get_selected_metadata()
    var available:Dictionary=session.available_fish()
    if not available.has(id):return
    var bed:Dictionary=session.draft.get("interior",preload("FinishedShell.gd").DEFAULT_BED).duplicate(true)
    var uv:Variant=Interior.swim_position(session.draft.design,bed,id)
    if uv==null:
        status.text="这个缸的水深或转身空间不足，放不下%s。"%Fish.LABELS[id]
        return
    var item:={"id":id,"u":uv.x,"v":uv.y}
    if session.hall.warehouse_linked:item.stock=available[id][0]
    var fish:Array=bed.get("fish",[]).duplicate(true)
    fish.append(item)
    bed.fish=fish
    if session.change({"interior":bed}):
        sync(bed,false)
        status.text="已放入一条%s。"%Fish.LABELS[id]

func use_at(p: Vector2) -> void:
    if tool=="passage":
        passage_tools.use_at(p)
        return
    if tool in ["raise","lower"] and session.draft.get("interior",{}).get("substrate")=="bare":
        status.text="请先选择底床材料，再堆挖沙。"
        return
    if tool not in ["raise","lower","place"]:return
    var design:Dictionary=session.draft.design
    var bed:Dictionary=session.draft.get("interior",preload("FinishedShell.gd").DEFAULT_BED).duplicate(true)
    var bounds:=Interior.bounds(design)
    var uv:=(p-bounds.position)/bounds.size
    var gap:=Interior.clearance(p,preload("ShellDesign.gd").contour(design))
    if gap<=.001:status.text="请点展缸轮廓以内。";return
    var remember := true
    if tool in ["raise","lower"]:
        Interior.sculpt(bed,uv,bounds.size,tool=="raise",maxf(brush.value,bounds.size[bounds.size.max_axis_index()]/Interior.GRID),design.height)
        remember = not session.brush_remembered
    else:
        var items:Array=bed.get("props",[])
        items.append({"id":selected_decor_id(),"u":uv.x,"v":uv.y})
        bed.props=items
    if not session.change({"interior":bed}, remember):
        status.text="这里的水深或转身空间不足，请换个位置或调整缸形。"
    else:
        if tool in ["raise","lower"]:session.brush_remembered=true
        sync(bed, false)
        set_tool(tool)

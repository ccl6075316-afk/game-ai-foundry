extends PanelContainer

signal back_requested
signal locate_requested(tank: String)
signal observe_requested(tank: String)
const Register = preload("FishRegister.gd")
const Style = preload("hall/HallInterfaceStyle.gd")
const Icons = preload("hall/HallPixelIcons.gd")
const INK := Color("#1b3036")
const MUTED := Color("#635c4f")
const ACCENT := Color("#169a82")
const PAPER := Color("#10232d")
const WHITE := Color("#f7f1e3")
const PALE := Color("#e9dec8")
const GOLD := Color("#e5a229")
var book := Register.new()
var sell: Callable
var is_demo := false
var in_hall := false
var back_caption := ""
var filter := "*"
var attention := false
var nav: VBoxContainer
var tree: Tree
var detail: VBoxContainer
var totals: Label
var query: LineEdit
var status: Label
var limits := {}
var chosen: Array = []
var expanded := {}
var refreshing := false

func configure(rows: Array, layout_json: String, capacity: int, save: Callable, sale: Callable, demo := false, embedded_hall := false, back_text := "") -> void:
    var doc: Variant = JSON.parse_string(layout_json) if layout_json != "" else {}
    book.configure(rows, doc if doc is Dictionary else {}, capacity, save)
    sell = sale
    is_demo = demo
    in_hall = embedded_hall
    back_caption = back_text
    if is_node_ready(): refresh()

func select_tank_filter(tank_id: String) -> void:
    filter = "*" if tank_id.is_empty() or not book.tanks.has(tank_id) else tank_id
    chosen.clear()
    if is_node_ready(): refresh()

func surface(color: Color, pad := 12, radius := 8) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = color
    s.set_corner_radius_all(radius)
    for side in [SIDE_LEFT,SIDE_RIGHT,SIDE_TOP,SIDE_BOTTOM]: s.set_content_margin(side, pad)
    return s

func label(parent: Control, value: String, size_px: int, color := INK) -> Label:
    var l := Label.new()
    l.text = value
    l.add_theme_color_override("font_color", color)
    l.add_theme_font_size_override("font_size", size_px)
    parent.add_child(l)
    return l

func button(parent: Control, caption: String, fn: Callable, dark := false) -> Button:
    var b := Button.new()
    b.text = caption
    b.focus_mode = Control.FOCUS_NONE
    b.add_theme_font_size_override("font_size", 21)
    if dark:
        Style.style_dark_button(b, Style.TEAL, 10, 14, 9)
    else:
        for mode in ["normal", "hover", "pressed", "disabled"]:
            var bg: Color = {"normal": PALE, "hover": Color("#c4e6df"), "pressed": ACCENT, "disabled": Color("#e4ebe8")}[mode]
            var lip: Color = {"normal": Color("#a4c4be"), "hover": Style.TEAL, "pressed": Style.TEAL_DARK, "disabled": Color("#cbd4d1")}[mode]
            b.add_theme_stylebox_override(mode, Style.tactile_box(bg, lip, lip, 10, 14, 9, 3))
            b.add_theme_color_override("font_" + ("" if mode == "normal" else mode + "_") + "color", Color.WHITE if mode == "pressed" else (MUTED if mode == "disabled" else INK))
    b.pressed.connect(fn)
    parent.add_child(b)
    return b

func stack(parent: Control, color: Color, width: int, gap: int) -> VBoxContainer:
    var panel := PanelContainer.new()
    if color == INK:
        panel.add_theme_stylebox_override("panel", Style.dark_pod(16, 20, 20))
    else:
        panel.add_theme_stylebox_override("panel", Style.tactile_box(color, Color("#b6ccc8"), Color("#8ba7a4"), 16, 22, 20, 4, 8))
    panel.custom_minimum_size.x = width
    parent.add_child(panel)
    var box := VBoxContainer.new()
    box.add_theme_constant_override("separation", gap)
    panel.add_child(box)
    return box

func _ready() -> void:
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    add_theme_stylebox_override("panel", surface(PAPER, 28, 0))
    var page := VBoxContainer.new()
    page.add_theme_constant_override("separation", 16)
    add_child(page)
    var head_pod := PanelContainer.new()
    head_pod.add_theme_stylebox_override("panel", Style.ribbon(Color("#154357"), 14))
    page.add_child(head_pod)
    var head := HBoxContainer.new()
    head.alignment = BoxContainer.ALIGNMENT_CENTER
    head.add_theme_constant_override("separation", 14)
    head_pod.add_child(head)
    var hicon := TextureRect.new()
    hicon.texture = Icons.get_icon("fish", 2)
    hicon.custom_minimum_size = Vector2(36, 36)
    hicon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    hicon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    head.add_child(hicon)
    label(head, "鱼类管理", 34, Color.WHITE).size_flags_horizontal = Control.SIZE_EXPAND_FILL
    totals = label(head, "", 20, Color("#c7f0ea"))
    var body := HBoxContainer.new()
    body.size_flags_vertical = Control.SIZE_EXPAND_FILL
    body.add_theme_constant_override("separation",20)
    page.add_child(body)
    nav = stack(body,INK,303,14)
    var center := stack(body,WHITE,620,14)
    center.get_parent().size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var top := HBoxContainer.new()
    center.add_child(top)
    label(top,"鱼只名册",32).size_flags_horizontal = Control.SIZE_EXPAND_FILL
    query = LineEdit.new()
    query.placeholder_text = "搜索物种或个体编号"
    query.custom_minimum_size.x = 300
    query.clear_button_enabled = true
    query.add_theme_font_size_override("font_size",23)
    query.add_theme_stylebox_override("normal",surface(Color("#e8eee4"),10))
    query.add_theme_color_override("font_color",INK)
    query.add_theme_color_override("font_placeholder_color",MUTED)
    query.add_theme_color_override("caret_color",INK)
    top.add_child(query)
    query.text_changed.connect(func(_q): chosen.clear(); fill_tree())
    tree = Tree.new()
    tree.columns = 2
    tree.hide_root = true
    tree.select_mode = Tree.SELECT_MULTI
    tree.set_column_expand_ratio(0,3)
    tree.size_flags_vertical = Control.SIZE_EXPAND_FILL
    tree.add_theme_font_size_override("font_size",25)
    tree.add_theme_color_override("font_color",INK)
    tree.add_theme_color_override("font_selected_color",INK)
    tree.add_theme_color_override("drop_position_color",ACCENT)
    tree.add_theme_color_override("children_hl_line_color",MUTED)
    tree.add_theme_constant_override("v_separation",10)
    tree.add_theme_constant_override("item_margin",30)
    tree.add_theme_stylebox_override("panel",surface(WHITE,5))
    for mode in ["selected","selected_focus"]: tree.add_theme_stylebox_override(mode,surface(PALE,4))
    center.add_child(tree)
    tree.multi_selected.connect(func(_item,_col,_on): if not refreshing: sync_selection.call_deferred())
    tree.item_collapsed.connect(func(item):
        if not refreshing: expanded[item.get_meta("key","")] = not item.collapsed)
    tree.item_activated.connect(func():
        var item := tree.get_selected()
        if item and item.has_meta("more"):
            var key: String = item.get_meta("more")
            limits[key] = limits.get(key,50) + 50
            fill_tree())
    label(center,"点鱼群可整群操作，展开可选单鱼。Ctrl 或 Shift 可多选。",20,MUTED)
    var right := stack(body,Color("#e5ebdf"),440,12)
    var scroll := ScrollContainer.new()
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    right.add_child(scroll)
    detail = VBoxContainer.new()
    detail.add_theme_constant_override("separation",12)
    detail.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(detail)
    status = label(page, "", 19, Color("#98e6dc"))
    refresh()

func clear_box(box: Control) -> void:
    for child in box.get_children():
        box.remove_child(child)
        child.queue_free()

func refresh() -> void:
    var species := {}
    var counts := {}
    var problems := 0
    for uid in book.stock:
        species[book.stock[uid].species] = true
        var p := book.location(uid)
        counts[p] = counts.get(p,0) + 1
        if book.stock[uid].health < 100: problems += 1
    totals.text = "%s%d 条鱼    /    %d 种    /    %d 个展缸" % ["试玩样本     ·     " if is_demo else "",book.stock.size(),species.size(),book.tanks.size()]
    clear_box(nav)
    label(nav,"位置与展缸",26,GOLD)
    var nav_scroll := ScrollContainer.new()
    nav_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    nav_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    nav.add_child(nav_scroll)
    var nav_list := VBoxContainer.new()
    nav_list.add_theme_constant_override("separation", 8)
    nav_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    nav_scroll.add_child(nav_list)
    nav_button(nav_list, "全馆", "*", book.stock.size(), false)
    for place in book.tanks:
        nav_button(nav_list, book.location_name(place), place, counts.get(place,0), in_hall)
    nav_button(nav_list, "暂养区", "", "%d / %d"%[counts.get("",0),book.capacity], false)
    for place in counts:
        if place != "" and not book.tanks.has(place):
            nav_button(nav_list, place, place, counts[place], false)
    button(nav,("✓  " if attention else "")+"健康未满     %d"%problems,func(): attention = not attention; chosen.clear(); refresh())
    if not is_demo and not in_hall: button(nav,"前往水族馆",func(): locate_requested.emit(""),true)
    var close_label := back_caption if not back_caption.is_empty() else ("关闭试玩" if is_demo else "返回海岸")
    button(nav,close_label,func(): back_requested.emit(),true)
    fill_tree()

func nav_button(parent: Control, title: String, key: String, count, allow_observe := false) -> void:
    if not allow_observe:
        var b := button(parent,"%s    %s"%[title,count],func(): filter=key; chosen.clear(); refresh(),filter!=key)
        b.alignment = HORIZONTAL_ALIGNMENT_LEFT
        b.clip_text = true
        return
    var row := HBoxContainer.new()
    row.add_theme_constant_override("separation", 6)
    parent.add_child(row)
    var b := button(row,"%s  (%s)"%[title,count],func(): filter=key; chosen.clear(); refresh(),filter!=key)
    b.alignment = HORIZONTAL_ALIGNMENT_LEFT
    b.clip_text = true
    b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var obs := Button.new()
    obs.text = "观察"
    obs.focus_mode = Control.FOCUS_NONE
    obs.add_theme_font_size_override("font_size", 16)
    Style.cta_gold(obs)
    obs.pressed.connect(func(): observe_requested.emit(key))
    row.add_child(obs)

func fill_tree() -> void:
    refreshing = true
    tree.clear()
    var root := tree.create_item()
    var buckets := {}
    var term := query.text.strip_edges().to_lower()
    for uid in book.stock:
        var fish: Dictionary = book.stock[uid]
        var place := book.location(uid)
        if filter != "*" and filter != place: continue
        if attention and fish.health >= 100: continue
        if term != "" and not (fish.title+" "+uid+" "+fish.species).to_lower().contains(term): continue
        if not buckets.has(place): buckets[place] = {}
        var group: String = book.members.get(uid,"")
        var key: String = fish.species+"|"+group
        if not buckets[place].has(key): buckets[place][key] = []
        buckets[place][key].append(uid)
    var initial: TreeItem
    var preferred: TreeItem
    var prior := {}
    var visible_picks: Array[TreeItem] = []
    for id in chosen: prior[id] = true
    for place in buckets:
        var section := tree.create_item(root)
        section.set_text(0,book.location_name(place))
        section.set_custom_color(0,ACCENT)
        section.set_selectable(0,false)
        section.set_selectable(1,false)
        section.set_meta("key","section:"+place)
        section.collapsed = not expanded.get("section:"+place,true)
        for key in buckets[place]:
            var ids: Array = buckets[place][key]
            var uid: String = ids[0]
            var k: String = place+"|"+key
            var title: String = book.stock[uid].title
            var row := tree.create_item(section)
            row.set_text(0,title)
            row.set_text(1,"%s · %d 条"%[book.members.get(uid,"散养" if place != "" else "暂养"),ids.size()])
            row.set_metadata(0,ids)
            row.set_meta("key",k)
            row.set_meta("aggregate",true)
            if initial == null: initial = row
            if chosen == ids: preferred = row
            for i in mini(ids.size(),limits.get(k,50)):
                var individual := tree.create_item(row)
                var id: String = ids[i]
                individual.set_text(0,"%s  ·  %s"%[title,id.right(6).to_upper()])
                individual.set_text(1,"健康 %d"%roundi(book.stock[id].health))
                individual.set_metadata(0,[id])
                if prior.has(id): visible_picks.append(individual)
                if chosen == [id] and ids.size()>1: preferred=individual
            if ids.size()>limits.get(k,50):
                var more := tree.create_item(row)
                more.set_text(0,"双击显示更多个体")
                more.set_meta("more",k)
            row.collapsed = not expanded.get(k,term != "" or (row==initial and book.members.has(uid)))
    var target := preferred if preferred else initial
    if not preferred and visible_picks.size()>0:
        chosen.clear()
        for item in visible_picks:
            item.get_parent().collapsed = false
            item.select(0)
            chosen.append(item.get_metadata(0)[0])
    elif target:
        target.select(0)
        chosen = target.get_metadata(0).duplicate()
    else:
        chosen.clear()
        var empty := tree.create_item(root)
        empty.set_text(0,"没有符合条件的鱼只")
    refreshing = false
    show_detail()

func sync_selection() -> void:
    if not is_inside_tree(): return
    var item := tree.get_next_selected(null)
    var ids := {}
    while item:
        for uid in item.get_metadata(0) if item.get_metadata(0) is Array else []: ids[uid]=true
        item = tree.get_next_selected(item)
    chosen = ids.keys()
    show_detail()

func show_detail() -> void:
    clear_box(detail)
    if chosen.is_empty():
        label(detail,"鱼只详情",32)
        return
    var uid: String = chosen[0]
    var f: Dictionary = book.stock[uid]
    var place := book.location(uid)
    var species := {}
    var places := {}
    var groups := {}
    var low := 100.0
    var high := 0.0
    var legacy := false
    for id in chosen:
        species[book.stock[id].species] = true
        places[book.location(id)] = true
        groups[book.members.get(id,"")] = true
        low = minf(low,book.stock[id].health)
        high = maxf(high,book.stock[id].health)
        legacy = legacy or book.stock[id].has("legacy")
    var dhead := PanelContainer.new()
    dhead.add_theme_stylebox_override("panel", Style.ribbon(Style.CORAL if species.size() == 1 else Color("#25566c"), 10))
    detail.add_child(dhead)
    var dbox := VBoxContainer.new()
    dbox.add_theme_constant_override("separation", 2)
    dhead.add_child(dbox)
    label(dbox, "个体档案" if chosen.size() == 1 else "选中鱼只", 15, Color("#ffdedb"))
    label(dbox, f.title if species.size() == 1 else "多个物种", 28, Color.WHITE)
    if species.size()==1 and ResourceLoader.exists(f.image):
        var art := TextureRect.new()
        art.texture = load(f.image)
        art.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
        art.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
        art.custom_minimum_size.y = 160
        detail.add_child(art)
    label(detail,"个体     "+uid.right(6).to_upper() if chosen.size()==1 else "数量     %d 条"%chosen.size(),26)
    label(detail,"位置     "+(book.location_name(place) if places.size()==1 else "多个位置"),25)
    label(detail,"归属     "+(str(groups.keys()[0]) if groups.size()==1 and not groups.has("") else ("未编群" if groups.size()==1 else "多种归属")),25)
    label(detail,"健康     %d / 100"%low if low==high else "健康     %d – %d / 100"%[low,high],25)
    if chosen.size()==1: label(detail,"体型     %.2f 倍"%f.size,25)
    if legacy or places.size()!=1: return
    if place!="":
        var loc_btn := button(detail,"定位到展缸",func(): locate_requested.emit(place),true)
        Style.primary(loc_btn)
        if species.size()==1 and chosen.size()>1:
            var is_entire_school := false
            if groups.size()==1 and not groups.has(""):
                var member_count := 0
                for id in book.members:
                    if book.location(id)==place and book.members[id]==book.members[uid]: member_count+=1
                is_entire_school = member_count==chosen.size()
            if not is_entire_school:
                button(detail,"新建鱼群",func(): apply("school",book.next_school(place)))
        if species.size()==1:
            var existing := {}
            for id in book.members:
                if book.location(id)==place and book.stock[id].species==f.species: existing[book.members[id]]=true
            for g in existing:
                if groups.size()!=1 or not groups.has(g): button(detail,"加入"+g,apply.bind("school",g))
        if groups.size()>1 or not groups.has(""): button(detail,"解除所选鱼的编群",apply.bind("school",""))
    var targets := OptionButton.new()
    targets.add_theme_font_size_override("font_size",23)
    for mode in ["normal","hover","pressed","disabled"]:
        var bg: Color = {"normal":WHITE, "hover":PALE, "pressed":PALE, "disabled":Color("#e4e9de")}[mode]
        targets.add_theme_stylebox_override(mode, surface(bg, 10))
        targets.add_theme_color_override("font_"+("" if mode=="normal" else mode+"_")+"color", MUTED if mode=="disabled" else INK)
    targets.add_item("选择移往的位置…")
    if place!="":
        targets.add_item("收回暂养区")
        targets.set_item_metadata(1,"")
    for p in book.tanks:
        if p!=place:
            targets.add_item(book.location_name(p))
            targets.set_item_metadata(targets.item_count-1,p)
    if targets.item_count>1:
        detail.add_child(targets)
        var move := button(detail,"移动所选鱼只",func(): apply("move",targets.get_selected_metadata()))
        move.disabled = true
        targets.item_selected.connect(func(i): move.disabled = i==0)
    else: targets.free()
    if place=="" and chosen.size()==1 and sell.is_valid():
        button(detail,"出售  ·  %d 金币"%f.price,confirm_sale.bind(uid))

func apply(action: String, value: String) -> void:
    var problem := book.change(chosen, action, value)
    if problem!="":
        status.text = problem
        return
    if action=="move" and filter!="*": filter=value
    status.text = "已移动 %d 条鱼至%s。"%[chosen.size(),book.location_name(value)] if action=="move" else ("已解除所选鱼的编群。" if value=="" else "已将所选鱼编入"+value+"。")
    refresh()

func confirm_sale(uid: String) -> void:
    var dialog := ConfirmationDialog.new()
    dialog.title = "出售鱼只"
    dialog.dialog_text = "出售这条%s，获得 %d 金币？"%[book.stock[uid].title,book.stock[uid].price]
    dialog.ok_button_text = "出售"
    dialog.cancel_button_text = "取消"
    add_child(dialog)
    dialog.confirmed.connect(func():
        if sell.call(uid):
            book.stock.erase(uid)
            chosen.clear()
            status.text = "已出售鱼只。"
            refresh()
        else: status.text = "出售失败，已保留鱼只。"
        dialog.queue_free())
    dialog.canceled.connect(dialog.queue_free)
    dialog.popup_centered()

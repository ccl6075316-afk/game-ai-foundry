extends RefCounted
## Multi-Genre Aquarium UI Style Engine (5 completely distinct game-genre styles):
##   1. ceramic_white  - 现代海洋白瓷 (Nintendo / Japanese Aquarium / Two Point crisp white)
##   2. scifi_sonar    - 深海全息探测 (Subnautica / Death Stranding translucent tactical glass)
##   3. cozy_wood      - 暖木手账绘本 (Animal Crossing / Stardew / Ghibli oak wood & linen paper)
##   4. zelda_obsidian - 荒野黑金遗迹 (Zelda BOTW/TOTK translucent obsidian & champagne gold)
##   5. pop_arcade     - 潮玩波普画报 (Dave the Diver / Splatoon / Persona bold comic ink pop)

const THEME_IDS := [
	"ceramic_white",
	"scifi_sonar",
	"cozy_wood",
	"zelda_obsidian",
	"pop_arcade",
]

const THEME_LABELS := {
	"ceramic_white": "1 · 海洋白瓷",
	"scifi_sonar": "2 · 深海全息",
	"cozy_wood": "3 · 暖木绘本",
	"zelda_obsidian": "4 · 荒野黑金",
	"pop_arcade": "5 · 潮玩波普",
}

const THEME_DESCS := {
	"ceramic_white": "现代水族馆导视 · 纯白瓷卡 + 晴空蔚蓝 + 珊瑚橙",
	"scifi_sonar": "海底科考 HUD（深海迷航/死亡搁浅）· 锐角冰玻 + 声呐荧光青",
	"cozy_wood": "温馨手账绘本（动森/星露谷/吉卜力）· 粗木边框 + 暖棉纸",
	"zelda_obsidian": "开放世界奢华极简（塞尔达旷野/王国）· 透黑曜石 + 香槟金丝",
	"pop_arcade": "高对比潮玩画报（潜水员戴夫/斯普拉遁/P5）· 粗黑漫描 + 电光黄蓝",
}

static var active_theme_id := "ceramic_white"

# Legacy static constants kept for backward compatibility across older scripts
const OCEAN_DEEP := Color("#0d2238", 0.94)
const OCEAN_MID := Color("#163554", 0.95)
const OCEAN_RIM := Color("#4685b8")
const OCEAN_SHADOW := Color("#061322")
const PAPER := Color("#ffffff")
const CARD_INNER := Color("#f3f8fd")
const SANDSTONE := Color("#eaf2fa")
const SAND_BORDER := Color("#cfe0f0")
const SAND_LIP := Color("#afc9e2")
const INK := Color("#10253a")
const MUTED := Color("#5c748c")
const TEAL := Color("#1677e8")
const TEAL_DARK := Color("#0e55ad")
const CYAN_GLOW := Color("#43d4f0")
const GOLD := Color("#ff7648")
const GOLD_DARK := Color("#cc4d24")
const ESPRESSO := Color("#1c7ed6")
const ESPRESSO_DARK := Color("#115499")
const CORAL := Color("#e5484d")
const CORAL_DARK := Color("#a8242a")
const CURATOR_HEAD := Color("#12427a")
const VIOLET := Color("#7656e8")
const OCEAN_BLUE := Color("#00a5c4")

const CATEGORY_COLORS := {
	"全部": Color("#1677e8"),
	"展缸": Color("#00a5c4"),
	"模块展缸": Color("#2185f2"),
	"墙和柱": Color("#4c6ef5"),
	"地面": Color("#0ea58a"),
	"楼梯楼板": Color("#f59e0b"),
	"天花": Color("#7656e8"),
	"家具": Color("#ff6b4a"),
	"鱼类": Color("#ff6b4a"),
	"水草": Color("#12a878"),
	"石头": Color("#5c768d"),
	"沉木": Color("#b8733e"),
	"珊瑚/海葵": Color("#e85d8a"),
	"摆件": Color("#2185f2"),
}

static func set_theme(id: String) -> void:
	if id in THEME_IDS:
		active_theme_id = id

static func next_theme_id() -> String:
	var idx := THEME_IDS.find(active_theme_id)
	return THEME_IDS[(idx + 1) % THEME_IDS.size()]

static func pal() -> Dictionary:
	match active_theme_id:
		"scifi_sonar":
			return {
				"dark": true,
				"paper": Color("#081929", 0.88),
				"card_inner": Color("#0d2438", 0.94),
				"stage_bg": Color("#071c2e", 0.96),
				"stage_border": Color("#1c5875"),
				"btn_bg": Color("#112d45", 0.95),
				"btn_hover": Color("#184263", 0.98),
				"border": Color("#28a8c9", 0.78),
				"lip": Color("#136b87"),
				"ink": Color("#e6f7ff"),
				"muted": Color("#7bb5cc"),
				"primary": Color("#00d4eb"),
				"primary_dark": Color("#008fa6"),
				"primary_text": Color("#031622"),
				"glow": Color("#6bf2ff"),
				"cta": Color("#ffb428"),
				"cta_dark": Color("#b87508"),
				"cta_text": Color("#191204"),
				"danger": Color("#ff5468"),
				"danger_dark": Color("#a81e32"),
				"curator_head": Color("#0b304d"),
				"status_bg": Color("#0b4b63"),
				"status_border": Color("#38e4fa"),
				"status_text": Color("#e8fbff"),
				"shield_bg": Color("#0a2c47", 0.96),
				"shield_rim": Color("#38e4fa"),
				"shield_lip": Color("#0e6b85"),
				"shield_title": Color("#46eeff"),
				"shield_sub": Color("#b6e6f5"),
				"capsule_bg": Color("#081c2e", 0.90),
				"capsule_border": Color("#28b5d6", 0.82),
				"capsule_lip": Color("#116480"),
				"chip_hover": Color("#153d59"),
				"bar_bg": Color("#04101c", 0.95),
				"bar_accent": Color("#2cf0ff"),
				"bar_wave": Color("#20d4f0"),
				"slider_bg": Color("#0e2b42"),
				"slider_fill": Color("#00d4eb"),
				"cb_on": Color("#0f435c"),
				"input_bg": Color("#071826"),
				"r_card": 4,
				"r_btn": 3,
				"r_pill": 4,
				"r_medallion": 5,
				"bw": 1,
				"lip_px": 2,
				"shadow_col": Color(0.0, 0.78, 0.95, 0.16),
				"shadow_sz": 12,
				"shadow_off": Vector2(0, 3),
				"wave_mode": "sonar",
			}
		"cozy_wood":
			return {
				"dark": false,
				"paper": Color("#fbf3e0", 0.99),
				"card_inner": Color("#fffaf0"),
				"stage_bg": Color("#f2e4c7"),
				"stage_border": Color("#c9ab7e"),
				"btn_bg": Color("#efe1c4"),
				"btn_hover": Color("#f7ebd0"),
				"border": Color("#7a5230"),
				"lip": Color("#54361d"),
				"ink": Color("#382314"),
				"muted": Color("#7c5e44"),
				"primary": Color("#3c945c"),
				"primary_dark": Color("#26633c"),
				"primary_text": Color("#ffffff"),
				"glow": Color("#8ce0a8"),
				"cta": Color("#e89a25"),
				"cta_dark": Color("#9c600b"),
				"cta_text": Color("#2b1908"),
				"danger": Color("#d65345"),
				"danger_dark": Color("#8f2c22"),
				"curator_head": Color("#5c3a21"),
				"status_bg": Color("#46945d"),
				"status_border": Color("#2b613b"),
				"status_text": Color("#fffdf5"),
				"shield_bg": Color("#e89a25"),
				"shield_rim": Color("#ffe29e"),
				"shield_lip": Color("#8f560a"),
				"shield_title": Color("#2d1908"),
				"shield_sub": Color("#573514"),
				"capsule_bg": Color("#fbf2dc", 0.98),
				"capsule_border": Color("#7a5230"),
				"capsule_lip": Color("#54361d"),
				"chip_hover": Color("#ecdab8"),
				"bar_bg": Color("#3f2818", 0.97),
				"bar_accent": Color("#e3a342"),
				"bar_wave": Color("#8f6239"),
				"slider_bg": Color("#dfd0b2"),
				"slider_fill": Color("#6e4829"),
				"cb_on": Color("#dff2e3"),
				"input_bg": Color("#fffcf4"),
				"r_card": 22,
				"r_btn": 14,
				"r_pill": 22,
				"r_medallion": 99,
				"bw": 2,
				"lip_px": 5,
				"shadow_col": Color(0.18, 0.10, 0.04, 0.34),
				"shadow_sz": 10,
				"shadow_off": Vector2(0, 5),
				"wave_mode": "wood",
			}
		"zelda_obsidian":
			return {
				"dark": true,
				"paper": Color("#11161f", 0.88),
				"card_inner": Color("#171e29", 0.94),
				"stage_bg": Color("#1b2432", 0.96),
				"stage_border": Color("#5c4e32"),
				"btn_bg": Color("#1b2330", 0.94),
				"btn_hover": Color("#263142", 0.98),
				"border": Color("#c9aa68", 0.78),
				"lip": Color("#826937"),
				"ink": Color("#f2ead8"),
				"muted": Color("#9f9580"),
				"primary": Color("#28c7be"),
				"primary_dark": Color("#16827c"),
				"primary_text": Color("#09191b"),
				"glow": Color("#7cf2ea"),
				"cta": Color("#d6b25e"),
				"cta_dark": Color("#8c6d27"),
				"cta_text": Color("#17130a"),
				"danger": Color("#d95757"),
				"danger_dark": Color("#8f2929"),
				"curator_head": Color("#1b2330"),
				"status_bg": Color("#172a30"),
				"status_border": Color("#28c7be"),
				"status_text": Color("#9bf5ee"),
				"shield_bg": Color("#19202b", 0.95),
				"shield_rim": Color("#d6b25e"),
				"shield_lip": Color("#826937"),
				"shield_title": Color("#f0d38b"),
				"shield_sub": Color("#b5aa94"),
				"capsule_bg": Color("#10161f", 0.88),
				"capsule_border": Color("#c9aa68", 0.72),
				"capsule_lip": Color("#7a6232"),
				"chip_hover": Color("#232d3d"),
				"bar_bg": Color("#0a0e14", 0.92),
				"bar_accent": Color("#c9aa68"),
				"bar_wave": Color("#8f7848"),
				"slider_bg": Color("#222b38"),
				"slider_fill": Color("#d6b25e"),
				"cb_on": Color("#173638"),
				"input_bg": Color("#0d121a"),
				"r_card": 8,
				"r_btn": 6,
				"r_pill": 8,
				"r_medallion": 8,
				"bw": 1,
				"lip_px": 2,
				"shadow_col": Color(0.0, 0.0, 0.0, 0.48),
				"shadow_sz": 18,
				"shadow_off": Vector2(0, 6),
				"wave_mode": "obsidian",
			}
		"pop_arcade":
			return {
				"dark": false,
				"paper": Color("#fffef7", 0.99),
				"card_inner": Color("#ffffff"),
				"stage_bg": Color("#e4f3ff"),
				"stage_border": Color("#141923"),
				"btn_bg": Color("#f2f4f8"),
				"btn_hover": Color("#fff2b3"),
				"border": Color("#141923"),
				"lip": Color("#141923"),
				"ink": Color("#111622"),
				"muted": Color("#4d596e"),
				"primary": Color("#1e66ff"),
				"primary_dark": Color("#1040b5"),
				"primary_text": Color("#ffffff"),
				"glow": Color("#66a6ff"),
				"cta": Color("#ffd426"),
				"cta_dark": Color("#c79b00"),
				"cta_text": Color("#111622"),
				"danger": Color("#ff3d6e"),
				"danger_dark": Color("#b5143e"),
				"curator_head": Color("#15223d"),
				"status_bg": Color("#00c98d"),
				"status_border": Color("#141923"),
				"status_text": Color("#0b1a14"),
				"shield_bg": Color("#ffd426"),
				"shield_rim": Color("#141923"),
				"shield_lip": Color("#141923"),
				"shield_title": Color("#111622"),
				"shield_sub": Color("#2a3142"),
				"capsule_bg": Color("#fffef7", 0.99),
				"capsule_border": Color("#141923"),
				"capsule_lip": Color("#141923"),
				"chip_hover": Color("#fff1a8"),
				"bar_bg": Color("#131824", 0.98),
				"bar_accent": Color("#ffd426"),
				"bar_wave": Color("#26334d"),
				"slider_bg": Color("#dde3ee"),
				"slider_fill": Color("#1e66ff"),
				"cb_on": Color("#d6f7ec"),
				"input_bg": Color("#ffffff"),
				"r_card": 12,
				"r_btn": 9,
				"r_pill": 14,
				"r_medallion": 11,
				"bw": 2,
				"lip_px": 4,
				"shadow_col": Color("#111622", 0.92),
				"shadow_sz": 1,
				"shadow_off": Vector2(4, 4),
				"wave_mode": "pop",
			}
		_: # ceramic_white
			return {
				"dark": false,
				"paper": Color("#ffffff", 0.98),
				"card_inner": Color("#f3f8fd"),
				"stage_bg": Color("#edf5fc"),
				"stage_border": Color("#dbe9f6"),
				"btn_bg": Color("#eaf2fa"),
				"btn_hover": Color("#dcecff"),
				"border": Color("#cfe0f0"),
				"lip": Color("#afc9e2"),
				"ink": Color("#10253a"),
				"muted": Color("#5c748c"),
				"primary": Color("#1677e8"),
				"primary_dark": Color("#0e55ad"),
				"primary_text": Color("#ffffff"),
				"glow": Color("#43d4f0"),
				"cta": Color("#ff7648"),
				"cta_dark": Color("#cc4d24"),
				"cta_text": Color("#ffffff"),
				"danger": Color("#e5484d"),
				"danger_dark": Color("#a8242a"),
				"curator_head": Color("#12427a"),
				"status_bg": Color("#00a5c4"),
				"status_border": Color("#0b7f99"),
				"status_text": Color("#ffffff"),
				"shield_bg": Color("#1677e8"),
				"shield_rim": Color("#8cd4ff"),
				"shield_lip": Color("#0e55ad"),
				"shield_title": Color("#ffffff"),
				"shield_sub": Color("#d8efff"),
				"capsule_bg": Color("#ffffff", 0.97),
				"capsule_border": Color("#cfe0f0"),
				"capsule_lip": Color("#afc9e2"),
				"chip_hover": Color("#e7f2fc"),
				"bar_bg": Color("#0b2038", 0.94),
				"bar_accent": Color("#46d4f0"),
				"bar_wave": Color("#47c7fa"),
				"slider_bg": Color("#d9e8f6"),
				"slider_fill": Color("#1677e8"),
				"cb_on": Color("#e3f2ff"),
				"input_bg": Color("#f4f9fe"),
				"r_card": 18,
				"r_btn": 11,
				"r_pill": 99,
				"r_medallion": 99,
				"bw": 1,
				"lip_px": 3,
				"shadow_col": Color(0.03, 0.11, 0.22, 0.24),
				"shadow_sz": 14,
				"shadow_off": Vector2(0, 5),
				"wave_mode": "wave",
			}

static func is_dark() -> bool:
	return bool(pal().dark)

static func box(fill: Color, stroke: Color, radius: int, x: int, y: int, bottom_lip := 1, lip_color := Color.TRANSPARENT) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = fill
	s.border_color = lip_color if (lip_color != Color.TRANSPARENT and bottom_lip > 1) else stroke
	var bw: int = maxi(1, int(p.bw))
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = maxi(bw, bottom_lip)
	s.set_corner_radius_all(mini(radius, int(p.r_card) if radius > 10 else radius))
	s.content_margin_left = x
	s.content_margin_right = x
	s.content_margin_top = y
	s.content_margin_bottom = y
	return s

static func tactile_box(fill: Color, rim: Color, lip: Color, radius: int, x: int, y: int, lip_px := 3, shadow := 0) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = fill
	s.border_color = lip if lip_px >= 2 else rim
	var bw: int = int(p.bw)
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = maxi(bw, lip_px)
	s.set_corner_radius_all(radius)
	s.content_margin_left = x
	s.content_margin_right = x
	s.content_margin_top = y
	s.content_margin_bottom = y
	if shadow > 0:
		if active_theme_id == "pop_arcade":
			s.shadow_size = 1
			s.shadow_color = p.shadow_col
			s.shadow_offset = Vector2(3, 3)
		else:
			s.shadow_size = shadow
			s.shadow_color = p.shadow_col
			s.shadow_offset = Vector2(0, 4)
	return s

static func museum_card(_radius := 16, pad_x := 14, pad_y := 12) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = p.paper
	s.border_color = p.border
	var bw: int = int(p.bw)
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = int(p.lip_px)
	s.set_corner_radius_all(int(p.r_card))
	s.content_margin_left = pad_x
	s.content_margin_right = pad_x
	s.content_margin_top = pad_y
	s.content_margin_bottom = pad_y
	s.shadow_size = int(p.shadow_sz)
	s.shadow_color = p.shadow_col
	s.shadow_offset = p.shadow_off
	return s

static func metric_tile(_radius := 10, pad_x := 8, pad_y := 6) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = p.card_inner
	s.border_color = p.border
	var bw: int = int(p.bw)
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = maxi(bw, int(p.lip_px) - 1)
	s.set_corner_radius_all(mini(10, int(p.r_btn)))
	s.content_margin_left = pad_x
	s.content_margin_right = pad_x
	s.content_margin_top = pad_y
	s.content_margin_bottom = pad_y
	return s

static func card_stage() -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = p.stage_bg
	s.border_color = p.stage_border
	s.set_border_width_all(int(p.bw))
	s.set_corner_radius_all(maxi(3, int(p.r_btn) - 1))
	s.content_margin_left = 4; s.content_margin_right = 4
	s.content_margin_top = 3; s.content_margin_bottom = 3
	return s

static func dark_pod(radius := 15, pad_x := 14, pad_y := 9) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = p.bar_bg
	s.border_color = p.bar_accent if p.dark else Color("#4a6e7c")
	s.border_width_left = 1
	s.border_width_right = 1
	s.border_width_top = 2
	s.border_width_bottom = 3
	s.set_corner_radius_all(mini(radius, int(p.r_card)))
	s.content_margin_left = pad_x
	s.content_margin_right = pad_x
	s.content_margin_top = pad_y
	s.content_margin_bottom = pad_y
	s.shadow_size = int(p.shadow_sz)
	s.shadow_color = p.shadow_col
	s.shadow_offset = p.shadow_off
	return s

static func pill(fill: Color, stroke: Color, pad_x := 10, pad_y := 3) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = fill
	s.border_color = stroke
	s.set_border_width_all(1 if active_theme_id != "pop_arcade" else 2)
	s.set_corner_radius_all(int(p.r_pill))
	s.content_margin_left = pad_x
	s.content_margin_right = pad_x
	s.content_margin_top = pad_y
	s.content_margin_bottom = pad_y
	return s

static func ribbon(accent: Color, radius := 11) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = accent
	s.border_color = p.border if active_theme_id in ["pop_arcade", "zelda_obsidian", "scifi_sonar"] else accent.darkened(0.30)
	var bw: int = int(p.bw)
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = maxi(bw, 3)
	s.set_corner_radius_all(mini(radius, int(p.r_card)))
	s.content_margin_left = 12
	s.content_margin_right = 12
	s.content_margin_top = 9
	s.content_margin_bottom = 9
	return s

static func style_bookmark_button(button: Button, accent: Color, active := false) -> void:
	var p := pal()
	var r: int = int(p.r_btn)
	var lip: int = int(p.lip_px)
	var norm := tactile_box(accent if active else p.card_inner, accent, p.border if active_theme_id == "pop_arcade" else accent.darkened(0.20), r, 10, 7, lip)
	var hov_bg: Color = accent.lightened(0.10) if active else (accent.darkened(0.55) if p.dark else accent.lightened(0.78))
	var hov := tactile_box(hov_bg, accent, p.border if active_theme_id == "pop_arcade" else accent.darkened(0.24), r, 10, 7, lip)
	var prs := tactile_box(accent, accent.lightened(0.25), accent.darkened(0.34), r, 10, 7, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	var act_txt: Color = p.primary_text if p.dark else Color.WHITE
	button.add_theme_color_override("font_color", act_txt if active else p.ink)
	button.add_theme_color_override("font_hover_color", act_txt if active else p.ink)
	button.add_theme_color_override("font_pressed_color", act_txt)
	button.add_theme_color_override("font_hover_pressed_color", act_txt)

static func create() -> Theme:
	var p := pal()
	var t := Theme.new()
	t.default_font_size = 15
	var panel := museum_card(int(p.r_card), 15, 13)
	for type in ["Panel", "PanelContainer", "PopupMenu"]:
		t.set_stylebox("panel", type, panel)
	var r: int = int(p.r_btn)
	var lip: int = maxi(2, int(p.lip_px) - 1)
	var normal := tactile_box(p.btn_bg, p.border, p.lip, r, 11, 6, lip)
	var hover := tactile_box(p.btn_hover, p.primary, p.primary_dark, r, 11, 6, lip)
	var active := tactile_box(p.primary, p.glow, p.primary_dark, r, 11, 6, maxi(2, int(p.lip_px)))
	var dis_bg: Color = Color(p.btn_bg.r, p.btn_bg.g, p.btn_bg.b, 0.52)
	var disabled := tactile_box(dis_bg, p.border, p.border, r, 11, 6, 1)
	for type in ["Button", "OptionButton", "MenuButton"]:
		for pair in [["normal", normal], ["hover", hover], ["pressed", active], ["hover_pressed", active], ["disabled", disabled]]:
			t.set_stylebox(pair[0], type, pair[1])
		for pair in [["font_color", p.ink], ["font_hover_color", p.ink], ["font_pressed_color", p.primary_text], ["font_hover_pressed_color", p.primary_text], ["font_disabled_color", p.muted]]:
			t.set_color(pair[0], type, pair[1])
	t.set_color("font_color", "Label", p.ink)
	t.set_color("font_color", "PopupMenu", p.ink)
	t.set_color("font_hover_color", "PopupMenu", p.ink)
	t.set_stylebox("hover", "PopupMenu", hover)
	t.set_constant("v_separation", "PopupMenu", 10)
	var cb_norm := tactile_box(p.card_inner, p.border, p.lip, r, 8, 5, 2)
	var cb_hov := tactile_box(p.btn_hover, p.primary, p.primary_dark, r, 8, 5, 2)
	var cb_on := tactile_box(p.cb_on, p.primary, p.primary_dark, r, 8, 5, 2)
	for pair in [["normal", cb_norm], ["hover", cb_hov], ["pressed", cb_on], ["hover_pressed", cb_on], ["disabled", disabled]]:
		t.set_stylebox(pair[0], "CheckBox", pair[1])
		t.set_stylebox(pair[0], "CheckButton", pair[1])
	var cb_on_txt: Color = p.glow if p.dark else p.primary_dark
	for type in ["CheckBox", "CheckButton"]:
		t.set_color("font_color", type, p.ink)
		t.set_color("font_hover_color", type, cb_on_txt)
		t.set_color("font_pressed_color", type, cb_on_txt)
		t.set_color("font_hover_pressed_color", type, cb_on_txt)
	for type in ["LineEdit", "TabBar"]:
		t.set_color("font_color", type, p.ink)
	t.set_color("caret_color", "LineEdit", p.primary)
	t.set_color("font_placeholder_color", "LineEdit", p.muted)
	t.set_stylebox("normal", "LineEdit", tactile_box(p.input_bg, p.border, p.lip, r, 12, 5, 2))
	t.set_stylebox("focus", "LineEdit", tactile_box(p.card_inner, p.primary, p.primary_dark, r, 12, 5, 2))
	t.set_stylebox("tab_selected", "TabBar", tactile_box(p.primary, p.glow, p.primary_dark, r, 11, 6, 3))
	t.set_stylebox("tab_unselected", "TabBar", tactile_box(p.btn_bg, p.border, p.lip, r, 11, 6, 2))
	t.set_stylebox("tab_hovered", "TabBar", hover)
	t.set_color("font_selected_color", "TabBar", p.primary_text)
	t.set_color("font_unselected_color", "TabBar", p.muted)
	t.set_color("font_hovered_color", "TabBar", p.ink)
	t.set_stylebox("slider", "HSlider", box(p.slider_bg, p.border, mini(6, r), 0, 5))
	for key in ["grabber_area", "grabber_area_highlight"]:
		t.set_stylebox(key, "HSlider", box(p.slider_fill, p.primary_dark, mini(6, r), 0, 5))
	var knob := Image.create_empty(20, 20, false, Image.FORMAT_RGBA8)
	var k_outer: Color = p.border if active_theme_id == "pop_arcade" else p.primary_dark
	var k_mid: Color = p.cta if active_theme_id in ["zelda_obsidian", "pop_arcade", "cozy_wood"] else p.primary
	var k_core: Color = Color("#ffffff")
	for y in 20:
		for x in 20:
			var d := Vector2(x - 9.5, y - 9.5).length()
			if d <= 9.2:
				if d > 7.4:
					knob.set_pixel(x, y, k_outer)
				elif d > 4.8:
					knob.set_pixel(x, y, k_mid)
				else:
					knob.set_pixel(x, y, k_core)
	var grip := ImageTexture.create_from_image(knob)
	for key in ["grabber", "grabber_highlight"]:
		t.set_icon(key, "HSlider", grip)
	return t

static func primary(button: Button) -> void:
	var p := pal()
	var r: int = int(p.r_btn)
	var lip: int = int(p.lip_px)
	var bdr: Color = p.border if active_theme_id == "pop_arcade" else p.primary_dark
	var norm := tactile_box(p.primary, p.glow, bdr, r, 14, 7, lip)
	var hov := tactile_box(p.primary.lightened(0.10), p.glow, bdr, r, 14, 7, lip)
	var prs := tactile_box(p.primary_dark, p.primary_dark, bdr, r, 14, 7, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color"]:
		button.add_theme_color_override(k, p.primary_text)

static func cta_gold(button: Button) -> void:
	var p := pal()
	var r: int = int(p.r_btn)
	var lip: int = int(p.lip_px)
	var bdr: Color = p.border if active_theme_id == "pop_arcade" else p.cta_dark
	var norm := tactile_box(p.cta, p.cta.lightened(0.32), bdr, r, 15, 7, lip, 6 if active_theme_id == "pop_arcade" else 0)
	var hov := tactile_box(p.cta.lightened(0.10), p.cta.lightened(0.40), bdr, r, 15, 7, lip)
	var prs := tactile_box(p.cta_dark, p.cta_dark, bdr, r, 15, 7, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color"]:
		button.add_theme_color_override(k, p.cta_text)

static func danger(button: Button) -> void:
	var p := pal()
	var r: int = int(p.r_btn)
	var bg_n: Color = Color(p.danger.r, p.danger.g, p.danger.b, 0.16) if p.dark else Color("#fdeeee")
	var bg_h: Color = Color(p.danger.r, p.danger.g, p.danger.b, 0.30) if p.dark else Color("#fad6d6")
	var norm := tactile_box(bg_n, p.danger, p.danger_dark, r, 11, 6, maxi(2, int(p.lip_px) - 1))
	var hov := tactile_box(bg_h, p.danger, p.danger_dark, r, 11, 6, maxi(2, int(p.lip_px) - 1))
	var prs := tactile_box(p.danger, p.danger, p.danger_dark, r, 11, 6, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_color_override("font_color", Color("#ff8a95") if p.dark else p.danger_dark)
	button.add_theme_color_override("font_hover_color", Color.WHITE if p.dark else p.danger_dark)
	button.add_theme_color_override("font_pressed_color", Color.WHITE)

static func style_dark_button(button: BaseButton, accent := TEAL, radius := 10, pad_x := 11, pad_y := 6) -> void:
	var p := pal()
	var r: int = mini(radius, int(p.r_btn))
	var norm := tactile_box(Color("#193442"), Color("#335b6d"), Color("#0a1820"), r, pad_x, pad_y, 3)
	var hov := tactile_box(Color("#234759"), p.bar_accent, Color("#102633"), r, pad_x, pad_y, 3)
	var prs := tactile_box(accent, accent.lightened(0.28), accent.darkened(0.35), r, pad_x, pad_y, 3)
	var dis := tactile_box(Color("#142630", 0.72), Color("#233b48"), Color("#0a151c"), r, pad_x, pad_y, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	button.add_theme_stylebox_override("disabled", dis)
	button.add_theme_color_override("font_color", Color("#edeae1"))
	button.add_theme_color_override("font_hover_color", Color.WHITE)
	button.add_theme_color_override("font_pressed_color", Color.WHITE)
	button.add_theme_color_override("font_hover_pressed_color", Color.WHITE)
	button.add_theme_color_override("font_disabled_color", Color("#64808e"))

static func style_dock_button(button: Button, accent: Color) -> void:
	var p := pal()
	var r: int = mini(14, int(p.r_pill))
	var norm := tactile_box(p.card_inner, p.border, p.lip, r, 10, 5, maxi(2, int(p.lip_px) - 1))
	var hov := tactile_box(p.btn_hover, accent, p.border if active_theme_id == "pop_arcade" else accent.darkened(0.25), r, 10, 5, maxi(2, int(p.lip_px) - 1))
	var prs := tactile_box(accent, accent.lightened(0.25), p.border if active_theme_id == "pop_arcade" else accent.darkened(0.32), r, 10, 5, int(p.lip_px))
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	var prs_txt: Color = Color("#061620") if accent.get_luminance() > 0.54 else Color.WHITE
	button.add_theme_color_override("font_color", p.ink)
	button.add_theme_color_override("font_hover_color", p.ink)
	button.add_theme_color_override("font_pressed_color", prs_txt)
	button.add_theme_color_override("font_hover_pressed_color", prs_txt)

static func style_capsule_chip(button: Button, accent := TEAL, pad_x := 12, pad_y := 5) -> void:
	var p := pal()
	var r: int = int(p.r_pill)
	var norm := StyleBoxFlat.new()
	norm.bg_color = Color(0, 0, 0, 0)
	norm.set_corner_radius_all(r)
	norm.content_margin_left = pad_x; norm.content_margin_right = pad_x
	norm.content_margin_top = pad_y; norm.content_margin_bottom = pad_y
	var hov := StyleBoxFlat.new()
	hov.bg_color = p.chip_hover
	hov.set_corner_radius_all(r)
	hov.content_margin_left = pad_x; hov.content_margin_right = pad_x
	hov.content_margin_top = pad_y; hov.content_margin_bottom = pad_y
	var prs_col: Color = p.primary if (active_theme_id in ["scifi_sonar", "zelda_obsidian"] and accent == TEAL) else accent
	var prs := tactile_box(prs_col, prs_col.lightened(0.25), p.border if active_theme_id == "pop_arcade" else prs_col.darkened(0.30), r, pad_x, pad_y, 2)
	var dis := norm.duplicate() as StyleBoxFlat
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	button.add_theme_stylebox_override("disabled", dis)
	var prs_txt: Color = Color("#061620") if (prs_col.get_luminance() > 0.52) else Color.WHITE
	button.add_theme_color_override("font_color", p.ink)
	button.add_theme_color_override("font_hover_color", p.ink)
	button.add_theme_color_override("font_pressed_color", prs_txt)
	button.add_theme_color_override("font_hover_pressed_color", prs_txt)
	button.add_theme_color_override("font_disabled_color", p.muted)

static func style_round_medallion(button: BaseButton, accent := TEAL) -> void:
	var p := pal()
	var r: int = int(p.r_medallion)
	var lip: int = int(p.lip_px)
	var norm := tactile_box(p.capsule_bg, p.capsule_border, p.capsule_lip, r, 8, 8, lip, 8)
	var hov := tactile_box(p.btn_hover, p.primary, p.primary_dark, r, 8, 8, lip, 8)
	var prs := tactile_box(p.primary if accent == TEAL else accent, p.glow, p.primary_dark, r, 8, 8, lip, 8)
	var dis := tactile_box(Color(p.capsule_bg.r, p.capsule_bg.g, p.capsule_bg.b, 0.55), p.border, p.border, r, 8, 8, 2)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	button.add_theme_stylebox_override("disabled", dis)
	button.add_theme_color_override("font_color", p.ink)
	button.add_theme_color_override("font_hover_color", p.ink)
	button.add_theme_color_override("font_pressed_color", p.primary_text)
	button.add_theme_color_override("font_hover_pressed_color", p.primary_text)
	button.add_theme_color_override("font_disabled_color", p.muted)

static func white_capsule_shell(pad_x := 8, pad_y := 4) -> StyleBoxFlat:
	var p := pal()
	var s := StyleBoxFlat.new()
	s.bg_color = p.capsule_bg
	s.border_color = p.capsule_border
	var bw: int = int(p.bw)
	s.border_width_left = bw
	s.border_width_right = bw
	s.border_width_top = bw
	s.border_width_bottom = int(p.lip_px)
	s.set_corner_radius_all(int(p.r_pill))
	s.content_margin_left = pad_x
	s.content_margin_right = pad_x
	s.content_margin_top = pad_y
	s.content_margin_bottom = pad_y
	s.shadow_size = int(p.shadow_sz)
	s.shadow_color = p.shadow_col
	s.shadow_offset = p.shadow_off
	return s

static func style_ear_bookmark(button: Button, accent: Color, active := false) -> void:
	var p := pal()
	var r_ear: int = mini(14, maxi(4, int(p.r_btn)))
	var bw: int = maxi(2, int(p.bw))
	var make_sb := func(bg: Color, bdr: Color, lip_b: int) -> StyleBoxFlat:
		var sb := StyleBoxFlat.new()
		sb.bg_color = bg
		sb.border_color = bdr
		sb.border_width_left = 0
		sb.border_width_top = bw
		sb.border_width_right = bw
		sb.border_width_bottom = lip_b
		sb.corner_radius_top_left = 0
		sb.corner_radius_bottom_left = 0
		sb.corner_radius_top_right = r_ear
		sb.corner_radius_bottom_right = r_ear
		sb.content_margin_left = 6
		sb.content_margin_right = 8
		sb.content_margin_top = 5
		sb.content_margin_bottom = 5
		if active_theme_id == "pop_arcade":
			sb.shadow_size = 1
			sb.shadow_color = p.shadow_col
			sb.shadow_offset = Vector2(3, 3)
		else:
			sb.shadow_size = 6
			sb.shadow_color = Color(0.02, 0.05, 0.08, 0.30)
			sb.shadow_offset = Vector2(2, 2)
		return sb
	var norm_bdr: Color = p.border if active_theme_id in ["pop_arcade", "zelda_obsidian"] else (Color("#fff5d6") if active else accent.darkened(0.32))
	var bg_col: Color = accent if active else (accent.darkened(0.35) if p.dark else accent.darkened(0.14))
	var norm: StyleBoxFlat = make_sb.call(bg_col, norm_bdr, 4 if active else 3)
	var hov: StyleBoxFlat = make_sb.call(accent.lightened(0.10), Color.WHITE if active_theme_id != "pop_arcade" else p.border, 4)
	var prs: StyleBoxFlat = make_sb.call(accent.lightened(0.05), norm_bdr, 3)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	var txt_c: Color = Color("#111622") if (bg_col.get_luminance() > 0.56) else Color.WHITE
	button.add_theme_color_override("font_color", txt_c)
	button.add_theme_color_override("font_hover_color", txt_c)
	button.add_theme_color_override("font_pressed_color", txt_c)
	button.add_theme_color_override("font_hover_pressed_color", txt_c)

static func style_wave_chip(button: BaseButton, accent := TEAL) -> void:
	var p := pal()
	var r: int = int(p.r_pill)
	var norm := StyleBoxFlat.new()
	norm.bg_color = Color(1, 1, 1, 0.08)
	norm.border_color = Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.28)
	norm.set_border_width_all(1)
	norm.set_corner_radius_all(r)
	norm.content_margin_left = 9; norm.content_margin_right = 9
	norm.content_margin_top = 3; norm.content_margin_bottom = 3
	var hov := norm.duplicate() as StyleBoxFlat
	hov.bg_color = Color(1, 1, 1, 0.17)
	hov.border_color = p.bar_accent
	var prs_col: Color = p.cta if accent == GOLD else p.primary
	var prs := norm.duplicate() as StyleBoxFlat
	prs.bg_color = prs_col
	prs.border_color = Color("#ffffff")
	var dis := norm.duplicate() as StyleBoxFlat
	dis.bg_color = Color(1, 1, 1, 0.03)
	button.add_theme_stylebox_override("normal", norm)
	button.add_theme_stylebox_override("hover", hov)
	button.add_theme_stylebox_override("pressed", prs)
	button.add_theme_stylebox_override("hover_pressed", prs)
	button.add_theme_stylebox_override("disabled", dis)
	var prs_txt: Color = Color("#0d1520") if prs_col.get_luminance() > 0.52 else Color.WHITE
	button.add_theme_color_override("font_color", Color("#edf4fa"))
	button.add_theme_color_override("font_hover_color", Color.WHITE)
	button.add_theme_color_override("font_pressed_color", prs_txt)
	button.add_theme_color_override("font_hover_pressed_color", prs_txt)
	button.add_theme_color_override("font_disabled_color", Color("#5c7488"))

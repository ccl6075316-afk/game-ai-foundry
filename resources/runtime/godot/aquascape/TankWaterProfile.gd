extends RefCounted
## Rendering properties only; independent of animal welfare / water cleanliness.
## Physical water schema: 5 real-world water chemistries (Pure Freshwater, Clear Seawater,
## Tannin Blackwater, Natural River, Murky Estuary), decoupled from independent lighting & backdrops.

const DEFAULT := {
	"enabled": true,
	"water_level": 1.0,
	"tint": "2a86b6",
	"deep_scatter": "06224a",
	"visibility_m": 16.0,
	"strength": 0.84,
	"scatter_fog": 0.16,
	"red_absorption": 0.88,
	"blue_clarity": 0.84,
	"vertical_decay": 0.18,
	"shaft_strength": 0.56,
	"shaft_color": "dcf4ff",
	"shaft_decay": 0.18,
	"light_tilt_x": 0.24,
	"light_tilt_z": 0.14,
	"caustics": 0.56,
	"caustic_color": "ecfaff",
	"caustic_scale": 0.72,
	"wave_amp": 0.24,
	"ripple": 0.28,
	"reflection": 0.14,
	"meniscus_strength": 0.52,
	"surface_glow": 1.0,
	"particle_density": 0.22,
	"current_speed": 1.0,
	"fish_translucency": true,
	"fish_caustics_gain": 1.05,
	"fish_fill_gain": 1.0,
	"back_lining": false,
	"lining_coverage": 1,
	"lining_custom_color": false,
	"lining_top_color": "1d74a8",
	"lining_bottom_color": "061c34",
	"lining_brightness": 1.0,
	"lining_vignette": 0.35,
	"gallery_spill": 0.0,
	"wetness": 0.74,
	"glass_style": 1,
	"glass_refraction": 0.38,
	"glass_edge_tint": 0.45,
	"edge_caustics": 0.85,
}

const REQUIRED_NUMERIC := ["visibility_m", "strength", "reflection", "ripple", "caustics"]
const COLOR_KEYS := ["tint", "deep_scatter", "shaft_color", "caustic_color", "lining_top_color", "lining_bottom_color"]
const BOOL_KEYS := ["enabled", "fish_translucency", "back_lining", "lining_custom_color"]

const LINING_COVERAGES := [
	{"id": "none", "name": "无背板", "label": "四面全透明裸玻璃", "back_lining": false, "lining_coverage": 1},
	{"id": "back_only", "name": "仅后背板", "label": "仅遮挡后墙（单面镜），左右侧玻璃保持通透", "back_lining": true, "lining_coverage": 0},
	{"id": "three_sides", "name": "三面包覆", "label": "背墙 + 左右侧墙单面镜全包，营造沉浸海洋馆景深", "back_lining": true, "lining_coverage": 1},
]

const LINING_STYLE_PRESETS := [
	{"id": "follow_water", "name": "跟随水色", "label": "自动跟随当前水质深浅梯度与独立灯色", "lining_custom_color": false},
	{"id": "studio_black", "name": "纯黑影棚", "label": "经典 ADA 黑卡背板：高反差衬托鱼体、水草与暗夜珊瑚", "lining_custom_color": true, "lining_top_color": "090e14", "lining_bottom_color": "030508", "lining_brightness": 1.0, "lining_vignette": 0.14},
	{"id": "frosted_white", "name": "磨砂白光", "label": "经典 ADA 磨砂发光背板：通透清新空气感草缸", "lining_custom_color": true, "lining_top_color": "dceef8", "lining_bottom_color": "88b4cc", "lining_brightness": 1.24, "lining_vignette": 0.10},
	{"id": "ocean_gradient", "name": "海蓝渐变", "label": "经典水族馆清澈海蓝背景板", "lining_custom_color": true, "lining_top_color": "1e86c8", "lining_bottom_color": "072042", "lining_brightness": 1.12, "lining_vignette": 0.26},
	{"id": "tiffany_aqua", "name": "蒂芙尼浅海", "label": "亚特兰蒂斯浅海活珊瑚馆常用青绿亮色背板", "lining_custom_color": true, "lining_top_color": "28bcd4", "lining_bottom_color": "09547c", "lining_brightness": 1.28, "lining_vignette": 0.14},
	{"id": "abyss_navy", "name": "深海幽蓝", "label": "冲绳黑潮/鲨鱼深渊大缸深邃远洋深蓝背板", "lining_custom_color": true, "lining_top_color": "0e427c", "lining_bottom_color": "030e24", "lining_brightness": 0.96, "lining_vignette": 0.42},
]

const GLASS_STYLES := [
	{"id": "ultra_clear", "style": 0, "name": "超白无色", "label": "超白低铁鱼缸玻璃：极低青绿偏色，高通透度 + 锐利水线弯月面", "glass_refraction": 0.30, "glass_edge_tint": 0.16, "meniscus_strength": 0.58},
	{"id": "standard_aquarium", "style": 1, "name": "标准水族", "label": "经典水族馆钢化玻璃：适度青绿切边 + 真实水线分界与侧壁内反射", "glass_refraction": 0.40, "glass_edge_tint": 0.46, "meniscus_strength": 0.62},
	{"id": "thick_acrylic", "style": 2, "name": "厚亚克力", "label": "海洋馆巨型厚亚克力：沉实冰青切边 + 明显液态折射感与侧壁镜面", "glass_refraction": 0.64, "glass_edge_tint": 0.72, "meniscus_strength": 0.76},
	{"id": "frameless_minimal", "style": 3, "name": "极简通透", "label": "几乎隐形的极简玻璃：极轻贴壁接触线，适合无干扰展示水体", "glass_refraction": 0.12, "glass_edge_tint": 0.06, "meniscus_strength": 0.24},
]

const LIMITS := {
	"water_level": [0.25, 1.0],
	"visibility_m": [2.0, 30.0],
	"strength": [0.0, 1.0],
	"scatter_fog": [0.0, 1.0],
	"red_absorption": [0.0, 1.0],
	"blue_clarity": [0.0, 1.0],
	"vertical_decay": [0.0, 0.8],
	"shaft_strength": [0.0, 1.2],
	"shaft_decay": [0.05, 0.8],
	"light_tilt_x": [-0.6, 0.6],
	"light_tilt_z": [-0.6, 0.6],
	"caustics": [0.0, 1.0],
	"caustic_scale": [0.3, 2.0],
	"wave_amp": [0.0, 1.0],
	"ripple": [0.0, 1.0],
	"reflection": [0.0, 0.4],
	"meniscus_strength": [0.0, 1.0],
	"surface_glow": [0.0, 2.0],
	"particle_density": [0.0, 1.0],
	"current_speed": [0.2, 2.5],
	"fish_caustics_gain": [0.0, 1.5],
	"fish_fill_gain": [0.5, 1.8],
	"lining_coverage": [0, 1],
	"lining_brightness": [0.2, 2.2],
	"lining_vignette": [0.0, 1.0],
	"gallery_spill": [0.0, 1.0],
	"wetness": [0.0, 1.0],
	"glass_style": [0, 3],
	"glass_refraction": [0.0, 1.0],
	"glass_edge_tint": [0.0, 1.0],
	"edge_caustics": [0.0, 1.0],
}

# 5 water surface agitation presets (Placid / Calm / Rippling / Flowing / Choppy).
const SURFACE_PRESETS := [
	{"id": "placid", "name": "镜面", "label": "静如镜面", "wave_amp": 0.08, "ripple": 0.06, "reflection": 0.24, "current_speed": 0.55, "meniscus_strength": 0.35},
	{"id": "calm", "name": "微澜", "label": "柔和微澜", "wave_amp": 0.22, "ripple": 0.22, "reflection": 0.18, "current_speed": 0.90, "meniscus_strength": 0.55},
	{"id": "rippling", "name": "涟漪", "label": "清澈涟漪", "wave_amp": 0.38, "ripple": 0.44, "reflection": 0.16, "current_speed": 1.15, "meniscus_strength": 0.72},
	{"id": "flowing", "name": "涌流", "label": "活跃涌流", "wave_amp": 0.55, "ripple": 0.58, "reflection": 0.18, "current_speed": 1.55, "meniscus_strength": 0.84},
	{"id": "choppy", "name": "碎浪", "label": "剧烈碎浪", "wave_amp": 0.84, "ripple": 0.88, "reflection": 0.20, "current_speed": 1.95, "meniscus_strength": 0.95},
]

# 3 physical optical clarity quick-switches (Zero Absorption / Crystal Clear / Turbid Fog).
const CLARITY_PRESETS := [
	{"id": "air_clear", "name": "零吸光清透", "label": "吸收 0% + 浑浊雾感 0%：极清透空气感，仅保留水面、焦散与光柱", "strength": 0.0, "scatter_fog": 0.0},
	{"id": "crystal_clear", "name": "洁净无雾", "label": "保留真实水深吸光（88%），散射雾感 0% 零发蒙", "strength": 0.88, "scatter_fog": 0.0},
	{"id": "turbid_fog", "name": "浑浊雾感", "label": "开启明显悬浮微粒体积雾感（58%），模拟河口/深海微粒散射", "strength": 0.90, "scatter_fog": 0.58},
]

# 5 true real-world physical water chemistries (pure medium properties; lighting & backdrops stay independent!).
const PRESETS := [
	{
		"id": "pure_freshwater",
		"name": "纯净淡水",
		"summary": "高滤清度清水：极低吸光与零浑浊，近看晶莹如空气（草缸/山泉/锦鲤通用）",
		"tint": "76b6c2",
		"deep_scatter": "143844",
		"visibility_m": 18.0,
		"strength": 0.44,
		"scatter_fog": 0.06,
		"red_absorption": 0.42,
		"blue_clarity": 0.68,
		"vertical_decay": 0.12,
		"shaft_strength": 0.48,
		"shaft_color": "f4faf8",
		"shaft_decay": 0.22,
		"caustics": 0.58,
		"caustic_color": "f8fcf8",
		"caustic_scale": 0.78,
		"particle_density": 0.14,
		"wetness": 0.72,
	},
	{
		"id": "clear_seawater",
		"name": "清澈海水",
		"summary": "真实过滤海水：浅水通透见底，6~28m 深缸自然吸收红光转为深邃海蓝（浅礁/巨藻/鲸鲨/鲨鱼通用）",
		"tint": "2884b8",
		"deep_scatter": "05204a",
		"visibility_m": 17.5,
		"strength": 0.88,
		"scatter_fog": 0.15,
		"red_absorption": 0.90,
		"blue_clarity": 0.88,
		"vertical_decay": 0.18,
		"shaft_strength": 0.62,
		"shaft_color": "dcf4ff",
		"shaft_decay": 0.16,
		"caustics": 0.58,
		"caustic_color": "ecfbff",
		"caustic_scale": 0.72,
		"particle_density": 0.22,
		"wetness": 0.76,
	},
	{
		"id": "tannin_blackwater",
		"name": "单宁黑水",
		"summary": "沉木与枯叶溶出真实植物单宁：强烈吸收蓝光，呈现温润琥珀茶色（亚马逊雨林缸）",
		"tint": "8a5a26",
		"deep_scatter": "1e1106",
		"visibility_m": 6.2,
		"strength": 0.86,
		"scatter_fog": 0.28,
		"red_absorption": 0.18,
		"blue_clarity": 0.06,
		"vertical_decay": 0.26,
		"shaft_strength": 0.56,
		"shaft_color": "f4cf8c",
		"shaft_decay": 0.28,
		"caustics": 0.36,
		"caustic_color": "fce4b4",
		"caustic_scale": 0.66,
		"particle_density": 0.34,
		"wetness": 0.78,
	},
	{
		"id": "light_river",
		"name": "自然河水",
		"summary": "含轻微矿物质与浮游生物的自然淡河水：柔和青褐能见度 7~8m（亚洲大河/温带淡水）",
		"tint": "547862",
		"deep_scatter": "14261c",
		"visibility_m": 7.5,
		"strength": 0.76,
		"scatter_fog": 0.30,
		"red_absorption": 0.48,
		"blue_clarity": 0.24,
		"vertical_decay": 0.22,
		"shaft_strength": 0.44,
		"shaft_color": "e6eedc",
		"shaft_decay": 0.26,
		"caustics": 0.42,
		"caustic_color": "f0f6e6",
		"caustic_scale": 0.72,
		"particle_density": 0.36,
		"wetness": 0.74,
	},
	{
		"id": "murky_estuary",
		"name": "浑浊河口",
		"summary": "高悬浮泥沙与微藻河口水：低能见度与明显丁达尔浑浊散射（红树林/泥底潮汐）",
		"tint": "627248",
		"deep_scatter": "182012",
		"visibility_m": 4.6,
		"strength": 0.88,
		"scatter_fog": 0.54,
		"red_absorption": 0.36,
		"blue_clarity": 0.10,
		"vertical_decay": 0.30,
		"shaft_strength": 0.42,
		"shaft_color": "dcdcb6",
		"shaft_decay": 0.34,
		"caustics": 0.24,
		"caustic_color": "e8e6c6",
		"caustic_scale": 0.62,
		"particle_density": 0.56,
		"wetness": 0.80,
	},
]

static func valid_hex(value: Variant) -> bool:
	if not value is String:
		return false
	var s: String = value
	return s.length() == 6 and s.is_valid_hex_number(false)

static func as_color(value: Variant, fallback: Color = Color.WHITE) -> Color:
	if value is Color:
		return value
	if value is String and value.length() >= 6:
		return Color(value)
	return fallback

static func valid(value: Variant) -> bool:
	if not value is Dictionary:
		return false
	if not value.get("enabled") is bool or not valid_hex(value.get("tint")):
		return false
	for key in REQUIRED_NUMERIC:
		var n: Variant = value.get(key)
		if not (n is float or n is int) or not is_finite(float(n)) or float(n) < LIMITS[key][0] or float(n) > LIMITS[key][1]:
			return false
	for key in COLOR_KEYS:
		if value.has(key) and not valid_hex(value[key]):
			return false
	for key in BOOL_KEYS:
		if value.has(key) and not (value[key] is bool):
			return false
	for key in LIMITS:
		if value.has(key):
			var n: Variant = value[key]
			if not (n is float or n is int) or not is_finite(float(n)) or float(n) < LIMITS[key][0] or float(n) > LIMITS[key][1]:
				return false
	if value.has("preset") and not (value["preset"] is String):
		return false
	return true

static func normalized(value: Dictionary = {}) -> Dictionary:
	var result := DEFAULT.duplicate(true)
	if not valid(value):
		return result
	for key in DEFAULT:
		if value.has(key):
			if key == "glass_style":
				result[key] = clampi(int(round(float(value[key]))), 0, 3)
			elif key == "lining_coverage":
				result[key] = clampi(int(round(float(value[key]))), 0, 1)
			else:
				result[key] = value[key]
	if value.has("preset") and value["preset"] is String:
		result["preset"] = str(value["preset"])
	return result

static func from_shell_interior(interior: Dictionary) -> Dictionary:
	if interior.has("water") and valid(interior["water"]):
		return normalized(interior["water"])
	return preset(1) # Default clear_seawater

static func preset(index: int) -> Dictionary:
	return apply_preset_to(DEFAULT, index)

## Applies ONLY pure physical water-medium properties from PRESETS[index],
## preserving the tank's water level, glass material, backdrop, and surface agitation!
static func apply_preset_to(base_cfg: Dictionary, index: int) -> Dictionary:
	var idx := clampi(index, 0, PRESETS.size() - 1)
	var result := normalized(base_cfg) if not base_cfg.is_empty() else DEFAULT.duplicate(true)
	var row: Dictionary = PRESETS[idx]
	for key in row:
		if key == "id":
			result["preset"] = row["id"]
		elif key != "name" and key != "summary":
			result[key] = row[key]
	return result

static func preset_index_by_id(id: String) -> int:
	for i in PRESETS.size():
		if PRESETS[i].id == id:
			return i
	return -1

static func lining_style_patch(style_id: String) -> Dictionary:
	for ls in LINING_STYLE_PRESETS:
		if str(ls.id) == style_id:
			var out: Dictionary = {"back_lining": true, "lining_custom_color": bool(ls.lining_custom_color)}
			for ck in ["lining_top_color", "lining_bottom_color", "lining_brightness", "lining_vignette"]:
				if ls.has(ck):
					out[ck] = ls[ck]
			return out
	return {}

static func extinction_vector(red_absorption: float, blue_clarity: float = 0.35, tint_val: Variant = null) -> Vector3:
	var r := clampf(red_absorption, 0.0, 1.0)
	var bc := clampf(blue_clarity, 0.0, 1.0)
	var base_b := lerpf(1.15, 0.48, r)
	var ext_b := lerpf(base_b, 0.10, bc)
	var ext_g := lerpf(lerpf(0.88, 1.12, r), 0.92, bc * 0.65)
	if tint_val != null:
		var ct := as_color(tint_val, Color("2884b8"))
		# Respect physical green-vs-blue transmission balance across the full ocean spectrum:
		# Okinawa aqua-teal (high g/b) keeps green transmissive, while royal cobalt (low g/b) absorbs green for pure sapphire blue!
		var gb := clampf(ct.g / maxf(ct.b, 0.08), 0.18, 1.05)
		var g_shift := clampf((0.72 - gb) / 0.48, -0.75, 1.15)
		ext_g = clampf(ext_g * (1.0 + g_shift * 0.68), 0.36, 2.10)
		ext_b = clampf(ext_b * lerpf(1.0, 0.68, clampf(g_shift, 0.0, 1.0)), 0.07, 1.40)
	var ocean_ext := Vector3(
		lerpf(1.45, 3.65, r),
		ext_g,
		ext_b
	)
	if tint_val == null:
		return ocean_ext
	# Derive true physical Beer-Lambert chromatic extinction (-log(tint)) for warm/tea/emerald/custom tints
	# while preserving calibrated ocean-blue curves for marine presets!
	var c := as_color(tint_val, Color("2884b8"))
	var warm_or_green := clampf((maxf(c.r, c.g * 0.92) - c.b) * 3.5 + 0.35, 0.0, 1.0)
	if warm_or_green <= 0.005:
		return ocean_ext
	var max_c := maxf(0.08, maxf(c.r, maxf(c.g, c.b)))
	var nr := clampf(c.r / max_c, 0.06, 1.0)
	var ng := clampf(c.g / max_c, 0.06, 1.0)
	var nb := clampf(c.b / max_c, 0.06, 1.0)
	# Preserve real tannin/pigment darkness (1 - max_c) so dark tea/blackwater & murky water
	# genuinely absorb light down to the bottom sand instead of normalizing into bright pale yellow!
	var base_abs := 0.34 + clampf(1.0 - max_c, 0.0, 0.85) * 1.35
	var tint_ext := Vector3(
		clampf((base_abs - log(nr) * 2.15) * lerpf(0.82, 1.32, r), 0.14, 4.20),
		clampf(base_abs - log(ng) * 2.15, 0.14, 4.20),
		clampf((base_abs - log(nb) * 2.15) * lerpf(1.12, 0.52, bc), 0.14, 4.20)
	)
	return ocean_ext.lerp(tint_ext, warm_or_green)

static func wave_amp_meters(water_cfg: Dictionary, waterline_y: float, tank_height: float = -1.0) -> float:
	if not bool(water_cfg.get("enabled", true)):
		return 0.0
	var raw_amp := clampf(float(water_cfg.get("wave_amp", DEFAULT.wave_amp)), 0.0, 1.0) * 0.16 * clampf(waterline_y / 3.0, 0.45, 1.15)
	if tank_height > 0.0:
		var max_freeboard := maxf(0.0, tank_height - waterline_y - 0.022)
		raw_amp = minf(raw_amp, max_freeboard * 0.78)
	return raw_amp

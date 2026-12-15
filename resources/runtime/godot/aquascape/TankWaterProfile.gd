extends RefCounted
## Rendering properties only; independent of animal welfare / water cleanliness.
## v2.1 schema: 12 ecological & mega-aquarium presets + full optical/theater/particle/fish controls,
## 100% backward-compatible with v1 water dictionaries, v2.0 saves, and legacy shell tint/brightness.

const DEFAULT := {
	"enabled": true,
	"water_level": 1.0,
	"tint": "2f829c",
	"deep_scatter": "0b2a42",
	"visibility_m": 8.0,
	"strength": 0.82,
	"scatter_fog": 0.30,
	"red_absorption": 0.62,
	"blue_clarity": 0.35,
	"vertical_decay": 0.22,
	"shaft_strength": 0.42,
	"shaft_color": "c4e4ea",
	"shaft_decay": 0.26,
	"light_tilt_x": 0.24,
	"light_tilt_z": 0.14,
	"caustics": 0.44,
	"caustic_color": "e2f2ee",
	"caustic_scale": 0.72,
	"wave_amp": 0.22,
	"ripple": 0.28,
	"reflection": 0.12,
	"meniscus_strength": 0.45,
	"surface_glow": 1.0,
	"particle_density": 0.30,
	"bubble_curtain": 0.0,
	"current_speed": 1.0,
	"fish_translucency": true,
	"fish_caustics_gain": 1.0,
	"fish_fill_gain": 1.0,
	"back_lining": false,
	"lining_coverage": 1,
	"lining_custom_color": false,
	"lining_top_color": "1d74a8",
	"lining_bottom_color": "061c34",
	"lining_brightness": 1.0,
	"lining_vignette": 0.35,
	"lighting_mode": 0,
	"gallery_spill": 0.0,
	"wetness": 0.72,
	"glass_style": 1,
	"glass_refraction": 0.38,
	"glass_edge_tint": 0.45,
	"edge_caustics": 0.85,
}

const REQUIRED_V1_NUMERIC := ["visibility_m", "strength", "reflection", "ripple", "caustics"]
const COLOR_KEYS := ["tint", "deep_scatter", "shaft_color", "caustic_color", "lining_top_color", "lining_bottom_color"]
const BOOL_KEYS := ["enabled", "fish_translucency", "back_lining", "lining_custom_color"]

const LINING_COVERAGES := [
	{"id": "none", "name": "无背板", "label": "四面全透明裸玻璃", "back_lining": false, "lining_coverage": 1},
	{"id": "back_only", "name": "仅后背板", "label": "仅遮挡后墙（单面镜），左右侧玻璃保持通透", "back_lining": true, "lining_coverage": 0},
	{"id": "three_sides", "name": "三面包覆", "label": "背墙 + 左右侧墙单面镜全包，营造沉浸海洋馆景深", "back_lining": true, "lining_coverage": 1},
]

const LINING_STYLE_PRESETS := [
	{"id": "follow_water", "name": "跟随水色", "label": "自动跟随当前水体浅/深层配色与缸顶灯光", "lining_custom_color": false},
	{"id": "studio_black", "name": "纯黑影棚", "label": "经典 ADA 黑卡背板：高反差衬托鱼体与水草", "lining_custom_color": true, "lining_top_color": "090e14", "lining_bottom_color": "030508", "lining_brightness": 1.0, "lining_vignette": 0.12},
	{"id": "frosted_white", "name": "磨砂白光", "label": "经典 ADA 磨砂发光背板：通透清新空气感草缸", "lining_custom_color": true, "lining_top_color": "dceef8", "lining_bottom_color": "88b4cc", "lining_brightness": 1.24, "lining_vignette": 0.10},
	{"id": "ocean_gradient", "name": "深海渐变", "label": "经典水族馆蓝白渐变背景纸", "lining_custom_color": true, "lining_top_color": "2298dc", "lining_bottom_color": "061c3a", "lining_brightness": 1.15, "lining_vignette": 0.28},
]

const GLASS_STYLES := [
	{"id": "ultra_clear", "style": 0, "name": "超白无色", "label": "超白低铁鱼缸玻璃：极低青绿偏色，高通透度 + 锐利水线弯月面", "glass_refraction": 0.30, "glass_edge_tint": 0.16, "meniscus_strength": 0.58},
	{"id": "standard_aquarium", "style": 1, "name": "标准水族", "label": "经典水族馆钢化玻璃：适度青绿切边 + 真实水线分界与侧壁内反射", "glass_refraction": 0.40, "glass_edge_tint": 0.46, "meniscus_strength": 0.62},
	{"id": "thick_acrylic", "style": 2, "name": "厚亚克力", "label": "海洋馆巨型厚亚克力：沉实冰青切边 + 明显液态折射感与侧壁镜面", "glass_refraction": 0.64, "glass_edge_tint": 0.72, "meniscus_strength": 0.76},
	{"id": "frameless_minimal", "style": 3, "name": "极简通透", "label": "几乎隐形的极简玻璃：极轻贴壁接触线，适合无干扰展示水体", "glass_refraction": 0.12, "glass_edge_tint": 0.06, "meniscus_strength": 0.24},
]

const LIGHTING_MODES := [
	{"id": "skylight_array", "mode": 0, "name": "均匀天幕", "label": "全宽均匀高照度天窗灯阵（迪拜/亚特兰蒂斯全亮感）"},
	{"id": "theater_spot", "mode": 1, "name": "舞台聚光", "label": "高反差中心聚焦光束+深邃边角（长隆/黑潮剧场感）"},
	{"id": "soft_diffuse", "mode": 2, "name": "柔和漫射", "label": "柔和无强光束漫射顶光（淡水草缸/溪流自然感）"},
]

const LIMITS := {
	"water_level": [0.25, 1.0],
	"visibility_m": [2.0, 30.0],
	"strength": [0.0, 1.0],
	"scatter_fog": [0.0, 1.0],
	"red_absorption": [0.0, 1.0],
	"blue_clarity": [0.0, 1.0],
	"vertical_decay": [0.0, 0.8],
	"shaft_strength": [0.0, 1.0],
	"shaft_decay": [0.05, 0.8],
	"light_tilt_x": [-0.6, 0.6],
	"light_tilt_z": [-0.6, 0.6],
	"caustics": [0.0, 1.0],
	"caustic_scale": [0.3, 2.0],
	"wave_amp": [0.0, 1.0],
	"ripple": [0.0, 1.0],
	"reflection": [0.0, 0.4],
	"meniscus_strength": [0.0, 1.0],
	"surface_glow": [0.4, 1.8],
	"particle_density": [0.0, 1.0],
	"bubble_curtain": [0.0, 1.0],
	"current_speed": [0.2, 2.5],
	"fish_caustics_gain": [0.0, 1.5],
	"fish_fill_gain": [0.5, 1.8],
	"lining_coverage": [0, 1],
	"lining_brightness": [0.2, 2.2],
	"lining_vignette": [0.0, 1.0],
	"lighting_mode": [0, 2],
	"gallery_spill": [0.0, 1.0],
	"wetness": [0.0, 1.0],
	"glass_style": [0, 3],
	"glass_refraction": [0.0, 1.0],
	"glass_edge_tint": [0.0, 1.0],
	"edge_caustics": [0.0, 1.0],
}

# PZ2-inspired 5 water surface agitation presets (Placid / Calm / Rippling / Flowing / Choppy).
# Selecting one updates wave_amp, ripple, reflection, current_speed, and meniscus_strength together.
const SURFACE_PRESETS := [
	{"id": "placid", "name": "镜面", "label": "静如镜面", "wave_amp": 0.08, "ripple": 0.06, "reflection": 0.24, "current_speed": 0.55, "meniscus_strength": 0.35},
	{"id": "calm", "name": "微澜", "label": "柔和微澜", "wave_amp": 0.22, "ripple": 0.22, "reflection": 0.18, "current_speed": 0.90, "meniscus_strength": 0.55},
	{"id": "rippling", "name": "涟漪", "label": "清澈涟漪", "wave_amp": 0.38, "ripple": 0.44, "reflection": 0.16, "current_speed": 1.15, "meniscus_strength": 0.72},
	{"id": "flowing", "name": "涌流", "label": "活跃涌流", "wave_amp": 0.55, "ripple": 0.58, "reflection": 0.18, "current_speed": 1.55, "meniscus_strength": 0.84},
	{"id": "choppy", "name": "碎浪", "label": "剧烈碎浪", "wave_amp": 0.84, "ripple": 0.88, "reflection": 0.20, "current_speed": 1.95, "meniscus_strength": 0.95},
]

# 3-state clarity quick switcher (Air-Clear / Clear Jewel Blue / Foggy Deep Blue)
const CLARITY_PRESETS := [
	{"id": "air_clear", "name": "纯空气清透", "label": "蓝染 0% + 雾感 0%：零吸光零雾化，只留水面、光柱、焦散与泡泡", "strength": 0.0, "scatter_fog": 0.0},
	{"id": "jewel_blue", "name": "清雾宝石蓝", "label": "蓝染 90% + 雾感 0%：彻底清雾零发蒙，保留纯净透亮的水下蓝调", "strength": 0.90, "scatter_fog": 0.0},
	{"id": "foggy_ocean", "name": "深海雾感蓝", "label": "蓝染 92% + 雾感 65%：开启柔和体积散射水雾，增强深海纵深氛围", "strength": 0.92, "scatter_fog": 0.65},
]

# Indices 1 (经典蓝观赏缸) and 2 (深海蓝洞大洋, tint=19547b) preserve legacy preset index compatibility.
const PRESETS := [
	{
		"id": "tropical_reef",
		"name": "清澈热带浅礁",
		"tint": "3ca4b8",
		"deep_scatter": "0c3c56",
		"visibility_m": 14.0,
		"strength": 0.78,
		"scatter_fog": 0.24,
		"red_absorption": 0.55,
		"blue_clarity": 0.45,
		"vertical_decay": 0.15,
		"shaft_strength": 0.62,
		"shaft_color": "e8f7f2",
		"shaft_decay": 0.20,
		"light_tilt_x": 0.26,
		"light_tilt_z": 0.14,
		"caustics": 0.72,
		"caustic_color": "f4faf2",
		"caustic_scale": 0.78,
		"wave_amp": 0.38,
		"ripple": 0.36,
		"reflection": 0.16,
		"meniscus_strength": 0.62,
		"surface_glow": 1.08,
		"particle_density": 0.22,
		"bubble_curtain": 0.0,
		"current_speed": 1.15,
		"fish_translucency": true,
		"fish_caustics_gain": 1.25,
		"fish_fill_gain": 1.05,
		"back_lining": false,
		"gallery_spill": 0.15,
	},
	{
		"id": "classic_blue",
		"name": "经典蓝观赏缸",
		"tint": "2f829c",
		"deep_scatter": "0b2a42",
		"visibility_m": 8.0,
		"strength": 0.82,
		"scatter_fog": 0.30,
		"red_absorption": 0.62,
		"blue_clarity": 0.35,
		"vertical_decay": 0.22,
		"shaft_strength": 0.42,
		"shaft_color": "c4e4ea",
		"shaft_decay": 0.26,
		"light_tilt_x": 0.24,
		"light_tilt_z": 0.14,
		"caustics": 0.44,
		"caustic_color": "e2f2ee",
		"caustic_scale": 0.72,
		"wave_amp": 0.22,
		"ripple": 0.28,
		"reflection": 0.12,
		"meniscus_strength": 0.45,
		"surface_glow": 1.0,
		"particle_density": 0.30,
		"bubble_curtain": 0.0,
		"current_speed": 1.0,
		"fish_translucency": true,
		"fish_caustics_gain": 1.0,
		"fish_fill_gain": 1.0,
		"back_lining": false,
		"gallery_spill": 0.0,
	},
	{
		"id": "deep_ocean",
		"name": "深海蓝洞大洋",
		"tint": "19547b",
		"deep_scatter": "05142b",
		"visibility_m": 9.5,
		"strength": 0.94,
		"scatter_fog": 0.42,
		"red_absorption": 0.92,
		"blue_clarity": 0.55,
		"vertical_decay": 0.34,
		"shaft_strength": 0.48,
		"shaft_color": "8ec8eb",
		"shaft_decay": 0.16,
		"light_tilt_x": 0.20,
		"light_tilt_z": 0.12,
		"caustics": 0.34,
		"caustic_color": "a8dcf2",
		"caustic_scale": 0.55,
		"wave_amp": 0.45,
		"ripple": 0.24,
		"reflection": 0.14,
		"meniscus_strength": 0.55,
		"surface_glow": 1.0,
		"particle_density": 0.32,
		"bubble_curtain": 0.0,
		"current_speed": 0.85,
		"fish_translucency": true,
		"fish_caustics_gain": 0.85,
		"fish_fill_gain": 1.0,
		"back_lining": false,
		"gallery_spill": 0.25,
	},
	{
		"id": "chimelong_luminous_blue",
		"name": "长隆·亚特兰蒂斯亮蓝",
		"tint": "1494de",
		"deep_scatter": "042054",
		"visibility_m": 16.5,
		"strength": 0.94,
		"scatter_fog": 0.28,
		"red_absorption": 0.92,
		"blue_clarity": 0.92,
		"vertical_decay": 0.19,
		"shaft_strength": 0.88,
		"shaft_color": "bcefff",
		"shaft_decay": 0.14,
		"light_tilt_x": 0.22,
		"light_tilt_z": 0.14,
		"caustics": 0.58,
		"caustic_color": "daf8ff",
		"caustic_scale": 0.85,
		"wave_amp": 0.40,
		"ripple": 0.34,
		"reflection": 0.22,
		"meniscus_strength": 0.82,
		"surface_glow": 1.24,
		"particle_density": 0.30,
		"bubble_curtain": 0.42,
		"current_speed": 1.0,
		"fish_translucency": true,
		"fish_caustics_gain": 1.32,
		"fish_fill_gain": 1.18,
		"back_lining": true,
		"lining_brightness": 0.95,
		"lining_vignette": 0.56,
		"lighting_mode": 1,
		"gallery_spill": 0.82,
	},
	{
		"id": "atlantis_tiffany_reef",
		"name": "亚特兰蒂斯·蒂芙尼浅礁",
		"tint": "22d8e2",
		"deep_scatter": "0a74aa",
		"visibility_m": 19.0,
		"strength": 0.88,
		"scatter_fog": 0.22,
		"red_absorption": 0.82,
		"blue_clarity": 0.85,
		"vertical_decay": 0.09,
		"shaft_strength": 0.86,
		"shaft_color": "dcfffc",
		"shaft_decay": 0.13,
		"light_tilt_x": 0.26,
		"light_tilt_z": 0.14,
		"caustics": 0.60,
		"caustic_color": "ecfffb",
		"caustic_scale": 0.60,
		"wave_amp": 0.42,
		"ripple": 0.36,
		"reflection": 0.18,
		"meniscus_strength": 0.78,
		"surface_glow": 1.32,
		"particle_density": 0.28,
		"bubble_curtain": 0.38,
		"current_speed": 1.1,
		"fish_translucency": true,
		"fish_caustics_gain": 1.30,
		"fish_fill_gain": 1.32,
		"back_lining": true,
		"lining_brightness": 1.48,
		"lining_vignette": 0.10,
		"lighting_mode": 0,
		"gallery_spill": 0.68,
	},
	{
		"id": "okinawa_kuroshio",
		"name": "冲绳黑潮·深邃蓝海",
		"tint": "126ae4",
		"deep_scatter": "052e8c",
		"visibility_m": 16.0,
		"strength": 0.96,
		"scatter_fog": 0.34,
		"red_absorption": 0.96,
		"blue_clarity": 0.92,
		"vertical_decay": 0.14,
		"shaft_strength": 0.78,
		"shaft_color": "88ceff",
		"shaft_decay": 0.14,
		"light_tilt_x": 0.18,
		"light_tilt_z": 0.12,
		"caustics": 0.60,
		"caustic_color": "a4dcff",
		"caustic_scale": 0.50,
		"wave_amp": 0.50,
		"ripple": 0.28,
		"reflection": 0.16,
		"meniscus_strength": 0.76,
		"surface_glow": 1.24,
		"particle_density": 0.36,
		"bubble_curtain": 0.32,
		"current_speed": 0.9,
		"fish_translucency": true,
		"fish_caustics_gain": 1.10,
		"fish_fill_gain": 1.28,
		"back_lining": true,
		"lining_brightness": 0.68,
		"lining_vignette": 0.72,
		"lighting_mode": 1,
		"gallery_spill": 0.72,
	},
	{
		"id": "clear_stream",
		"name": "自然清溪淡水",
		"tint": "4ca68a",
		"deep_scatter": "113a34",
		"visibility_m": 11.5,
		"strength": 0.74,
		"scatter_fog": 0.10,
		"red_absorption": 0.35,
		"blue_clarity": 0.25,
		"vertical_decay": 0.18,
		"shaft_strength": 0.46,
		"shaft_color": "dff4ea",
		"shaft_decay": 0.24,
		"light_tilt_x": 0.28,
		"light_tilt_z": 0.16,
		"caustics": 0.60,
		"caustic_color": "edf9ec",
		"caustic_scale": 1.05,
		"wave_amp": 0.30,
		"ripple": 0.42,
		"reflection": 0.14,
		"meniscus_strength": 0.50,
		"surface_glow": 1.05,
		"particle_density": 0.26,
		"bubble_curtain": 0.15,
		"current_speed": 1.35,
		"fish_translucency": true,
		"fish_caustics_gain": 1.10,
		"fish_fill_gain": 1.05,
		"back_lining": false,
		"gallery_spill": 0.0,
	},
	{
		"id": "amazon_blackwater",
		"name": "亚马逊黑水茶缸",
		"tint": "8c642e",
		"deep_scatter": "241508",
		"visibility_m": 6.8,
		"strength": 0.90,
		"scatter_fog": 0.34,
		"red_absorption": 0.12,
		"blue_clarity": 0.0,
		"vertical_decay": 0.46,
		"shaft_strength": 0.58,
		"shaft_color": "f5d288",
		"shaft_decay": 0.38,
		"light_tilt_x": 0.30,
		"light_tilt_z": 0.18,
		"caustics": 0.14,
		"caustic_color": "f5dc9e",
		"caustic_scale": 0.88,
		"wave_amp": 0.14,
		"ripple": 0.18,
		"reflection": 0.10,
		"meniscus_strength": 0.35,
		"surface_glow": 1.08,
		"particle_density": 0.58,
		"bubble_curtain": 0.0,
		"current_speed": 0.65,
		"fish_translucency": true,
		"fish_caustics_gain": 0.80,
		"fish_fill_gain": 0.95,
		"back_lining": false,
		"gallery_spill": 0.15,
	},
	{
		"id": "planted_aquascape",
		"name": "绿意水草造景缸",
		"tint": "3ea684",
		"deep_scatter": "0d382c",
		"visibility_m": 13.0,
		"strength": 0.68,
		"scatter_fog": 0.10,
		"red_absorption": 0.30,
		"blue_clarity": 0.30,
		"vertical_decay": 0.14,
		"shaft_strength": 0.58,
		"shaft_color": "e6faea",
		"shaft_decay": 0.18,
		"light_tilt_x": 0.16,
		"light_tilt_z": 0.10,
		"caustics": 0.56,
		"caustic_color": "f0fce8",
		"caustic_scale": 1.15,
		"wave_amp": 0.18,
		"ripple": 0.26,
		"reflection": 0.12,
		"meniscus_strength": 0.48,
		"surface_glow": 1.12,
		"particle_density": 0.20,
		"bubble_curtain": 0.20,
		"current_speed": 0.90,
		"fish_translucency": true,
		"fish_caustics_gain": 1.15,
		"fish_fill_gain": 1.08,
		"back_lining": false,
		"gallery_spill": 0.10,
	},
	{
		"id": "murky_estuary",
		"name": "浑浊河口/泥底",
		"tint": "788644",
		"deep_scatter": "161b0a",
		"visibility_m": 3.8,
		"strength": 0.92,
		"scatter_fog": 0.85,
		"red_absorption": 0.22,
		"blue_clarity": 0.0,
		"vertical_decay": 0.58,
		"shaft_strength": 0.32,
		"shaft_color": "dce2ac",
		"shaft_decay": 0.50,
		"light_tilt_x": 0.22,
		"light_tilt_z": 0.12,
		"caustics": 0.06,
		"caustic_color": "d8ddb4",
		"caustic_scale": 0.65,
		"wave_amp": 0.24,
		"ripple": 0.30,
		"reflection": 0.08,
		"meniscus_strength": 0.30,
		"surface_glow": 1.02,
		"particle_density": 0.85,
		"bubble_curtain": 0.0,
		"current_speed": 1.10,
		"fish_translucency": true,
		"fish_caustics_gain": 0.50,
		"fish_fill_gain": 0.88,
		"back_lining": false,
		"gallery_spill": 0.0,
	},
	{
		"id": "nocturnal_reef",
		"name": "夜间蓝光珊瑚缸",
		"tint": "142d6e",
		"deep_scatter": "040a20",
		"visibility_m": 10.5,
		"strength": 0.90,
		"scatter_fog": 0.32,
		"red_absorption": 0.85,
		"blue_clarity": 0.72,
		"vertical_decay": 0.42,
		"shaft_strength": 0.56,
		"shaft_color": "5b88ff",
		"shaft_decay": 0.24,
		"light_tilt_x": 0.14,
		"light_tilt_z": 0.10,
		"caustics": 0.48,
		"caustic_color": "78a8ff",
		"caustic_scale": 0.92,
		"wave_amp": 0.16,
		"ripple": 0.22,
		"reflection": 0.18,
		"meniscus_strength": 0.50,
		"surface_glow": 1.10,
		"particle_density": 0.28,
		"bubble_curtain": 0.22,
		"current_speed": 0.75,
		"fish_translucency": true,
		"fish_caustics_gain": 1.05,
		"fish_fill_gain": 1.12,
		"back_lining": true,
		"lining_brightness": 0.72,
		"lining_vignette": 0.62,
		"lighting_mode": 1,
		"gallery_spill": 0.55,
		"wetness": 0.80,
		"glass_style": 2,
		"glass_refraction": 0.62,
		"glass_edge_tint": 0.70,
		"edge_caustics": 0.88,
	},
	{
		"id": "atlantis_skylight_bright",
		"name": "迪拜·全亮水晶天窗",
		"tint": "38ccff",
		"deep_scatter": "127ed8",
		"visibility_m": 25.0,
		"strength": 0.86,
		"scatter_fog": 0.14,
		"red_absorption": 0.88,
		"blue_clarity": 0.96,
		"vertical_decay": 0.04,
		"shaft_strength": 0.48,
		"shaft_color": "ddf8ff",
		"shaft_decay": 0.10,
		"light_tilt_x": 0.14,
		"light_tilt_z": 0.10,
		"caustics": 0.56,
		"caustic_color": "edfcff",
		"caustic_scale": 0.82,
		"wave_amp": 0.30,
		"ripple": 0.28,
		"reflection": 0.18,
		"meniscus_strength": 0.72,
		"surface_glow": 1.56,
		"particle_density": 0.18,
		"bubble_curtain": 0.22,
		"current_speed": 0.95,
		"fish_translucency": true,
		"fish_caustics_gain": 1.15,
		"fish_fill_gain": 0.96,
		"back_lining": true,
		"lining_brightness": 1.82,
		"lining_vignette": 0.04,
		"lighting_mode": 0,
		"gallery_spill": 0.96,
		"wetness": 0.76,
		"glass_style": 2,
		"glass_refraction": 0.58,
		"glass_edge_tint": 0.64,
		"edge_caustics": 0.95,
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
	for key in REQUIRED_V1_NUMERIC:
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
			if key == "lighting_mode":
				result[key] = clampi(int(round(float(value[key]))), 0, 2)
			elif key == "glass_style":
				result[key] = clampi(int(round(float(value[key]))), 0, 3)
			elif key == "lining_coverage":
				result[key] = clampi(int(round(float(value[key]))), 0, 1)
			else:
				result[key] = value[key]
	if value.has("preset") and value["preset"] is String:
		result["preset"] = value["preset"]
	return result

static func from_shell_interior(interior: Dictionary) -> Dictionary:
	if interior.has("water") and valid(interior["water"]):
		return normalized(interior["water"])
	var cfg := DEFAULT.duplicate(true)
	var tint_key: String = str(interior.get("tint", "neutral"))
	if tint_key == "warm":
		cfg["tint"] = "3c8e9c"
		cfg["deep_scatter"] = "0c2e40"
		cfg["shaft_color"] = "dceee6"
		cfg["caustic_color"] = "eceee0"
	elif tint_key == "cool":
		cfg["tint"] = "2274a6"
		cfg["deep_scatter"] = "061a34"
		cfg["shaft_color"] = "9ad0ea"
		cfg["caustic_color"] = "b8e2f0"
	else:
		cfg["tint"] = "3588a0"
		cfg["deep_scatter"] = "0b2a42"
		cfg["shaft_color"] = "c4e4ea"
		cfg["caustic_color"] = "e2f2ee"
	var brightness := float(interior.get("brightness", 1.0))
	cfg["shaft_strength"] = clampf(0.28 + brightness * 0.14, 0.14, 0.54)
	cfg["caustics"] = clampf(0.32 + brightness * 0.16, 0.12, 0.56)
	return cfg

static func preset(index: int) -> Dictionary:
	var idx := clampi(index, 0, PRESETS.size() - 1)
	var result := DEFAULT.duplicate(true)
	var row: Dictionary = PRESETS[idx]
	for key in row:
		if key == "id":
			result["preset"] = row["id"]
		elif key != "name":
			result[key] = row[key]
	return result

static func preset_index_by_id(id: String) -> int:
	for i in PRESETS.size():
		if PRESETS[i].id == id:
			return i
	return -1

static func extinction_vector(red_absorption: float, blue_clarity: float = 0.35, tint_val: Variant = null) -> Vector3:
	var r := clampf(red_absorption, 0.0, 1.0)
	var bc := clampf(blue_clarity, 0.0, 1.0)
	var base_b := lerpf(1.15, 0.48, r)
	var ext_b := lerpf(base_b, 0.10, bc)
	var ext_g := lerpf(lerpf(0.88, 1.12, r), 0.92, bc * 0.65)
	var ocean_ext := Vector3(
		lerpf(1.45, 3.65, r),
		ext_g,
		ext_b
	)
	if tint_val == null:
		return ocean_ext
	# Derive true physical Beer-Lambert chromatic extinction (-log(tint)) for warm/tea/emerald/custom tints
	# while preserving calibrated ocean-blue curves for marine presets!
	var c := as_color(tint_val, Color("2f829c"))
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

# 实体静物（场馆设施 / 家具 + 自然硬造景）统一 PBR 生产权威 SOP（v1.0）

> **唯一权威入口（2026-12-25 定稿）**：本 SOP 适用于本仓库**全部无骨骼、无透明叶片的实体静物 3D 资产**，包括：
> - **模式 A（`facility`）**：全部场馆人造设施与家具（咖啡吧台、售货机、餐桌、圆凳、餐椅、长椅、洗手间、垃圾桶、纪念品柜台/货架、捐款箱、ATM、科普屏、甜品推车等）；
> - **模式 B（`hardscape`）**：后续全部新增缸内自然硬造景（石头、火山岩、礁石块、沉木、树根等；不再强制走 Poly Haven 扫描）。

---

## 一、绝对红线（严禁违反）

1. **无审定四视图不开工建模**：每件资产必须先产出并由用户图审通过正/侧/背（或顶/底）/3/4 四视图正交参考图，禁止凭空编造或猜背面。
2. **禁止套用旧像素地板图与 `NEAREST` 像素硬采样**：
   - 严禁复用 `hall-pbr-v1/textures/museum_oak_grain_albedo.png` 等带黑拼缝的旧像素地板图贴在家具/静物表面；
   - Godot 加载静物 GLB 时必须启用平滑过滤（`HallPbrLoader.instantiate_glb(path, true)` → `TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC`），严禁 `NEAREST` 锯齿采样。
3. **强制「灰模锁形反生平光素图」**：
   - 不直接从低清四视图拼图里硬抠贴图；
   - 必须先建好厚实圆润的灰模，渲染**单视角满帧正交灰模图（1024×1024，85%+ 占幅）**并导出精确相机参数 `clay_cameras.json`，再以灰模图为锁形输入做图生图，产出**100% 轮廓对齐、纯平光、零死阴影、零刺眼高光**的素 Albedo 图。
4. **强制 PBR Albedo 亮度校准（防过曝）**：
   - 所有 AI 生成的平光素图必须经标准脚本 `resources/scripts/static_props/pbr_map_calibrate.py` 处理：漫反射能量压平 `×0.82`、上限截断 `≤ 0.84`，防止在 Godot Forward+ 真实灯光下过曝发白。
5. **克制自发光与哑光质感**：
   - 木头 `roughness ≈ 0.64–0.68`，哑光金属 `roughness ≈ 0.66–0.70, metallic ≈ 0.10–0.14`；
   - 仅灯箱/橱窗/标识牌允许极克制自发光（`emission_strength ≤ 0.14`），普通家具（桌/椅/凳/长椅）**零自发光**。

---

## 二、标准 6 步生产流程

1. **Step 1 · 审定四视图定形**：生成该资产的 4 视图正交参考图（正/侧/背或顶/3/4），交用户图审通过后归档至 `work/<batch>/refs/`。
2. **Step 2 · Blender 厚实圆润灰模 + 满帧正交渲染**：
   - 对齐现役 Tomodachi 游客（~1.45m）比例，倒角厚实圆润（`segments = 2–3`），脚底精确贴地 `Z = 0.0`，正面朝 Blender `-Y`（导出 glTF `+Z` 朝向游客）；
   - 输出 1024×1024 满帧正交灰模图（如 `front_clay.png`、`back_clay.png`、`top_clay.png`）并写出 `clay_cameras.json`（含 `ortho_scale` 与 `center`）。
3. **Step 3 · 灰模锁形反生平光素图**：
   - 拿着满帧灰模图调用图生图，锁定 100% 像素轮廓，要求“均匀平光、零投影阴影、无强高光、风格化平滑 PBR 材质”。
4. **Step 4 · 标准化 PBR 贴图校准与提取**：
   - 运行 `resources/scripts/static_props/pbr_map_calibrate.py`：输出校准后 `*_albedo_cal.png`（`×0.82, ≤0.84`）、柔和微表面 `*_normal.png` 与 `*_orm.png`。
5. **Step 5 · 0.0mm 正交投影绑定与导出 GLB**：
   - 按 `clay_cameras.json` 中的 `ortho_scale` 与 `center` 将正/背/顶图精确投回模型 UV；90° 侧面与顶面过渡区使用同源提取的无缝素木纹/素石材/哑光金属（零拉伸）；
   - **`facility` 模式**：保留语义材质名 `mat_wood_primary` / `mat_wood_accent` / `mat_metal_frame`，自动兼容 [HallFacilityCatalog.gd](file:///Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/scripts/aquarium/hall/HallFacilityCatalog.gd) 的 4 档运行时换色（`warm_oak` / `dark_walnut` / `abyss_black` / `coastal_ash`）；
   - **`hardscape` 模式**：合并单材质水密闭合网格，适度提高 `normal_strength`（`0.55–0.85`）表现岩石/树皮肌理。
6. **Step 6 · Godot 4.7.1 实机验收**：
   - 在真实灯光（亮厅 / 墨田暖木 / 深海暗厅）下检查曝光、无过曝、无像素发刺、4 档换色与游客交互槽位闭环。

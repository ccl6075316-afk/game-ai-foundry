# Game AI Foundry — Agent 总路由目录（One-pager）

> **原则**：本文件只做「路由目录 + 全局底线 + 运行环境规范」。各品类的具体建模、贴图、验收与门禁以对应唯一权威 SOP 为准；历史发布流水账已归档至 [docs/ARCHIVE-AGENTS-CHANGELOG-2026.md](docs/ARCHIVE-AGENTS-CHANGELOG-2026.md)，除非排查历史回溯否则不要加载。

---

## 一、全项目唯一「4 套 3D 资产 SOP」路由表

接到任何 3D 资产任务时，**先按品类命中唯一对应 SOP 再动手**，严禁自创第 5 套流程或回退旧像素流程：

1. **活体水生生物（鱼 / 鲨 / 鲸 / 龟等）**
   - 唯一权威 SOP：[resources/skills/fish-volume-production/references/new-fish-pbr-sop-v2.md](resources/skills/fish-volume-production/references/new-fish-pbr-sop-v2.md)（v4.7，四向/环绕投影 2K 单材质 PBR + 骨骼游动与张嘴）。
   - 游动运动学标准：[resources/skills/fish-volume-production/references/lively-swim-kinematics-standard.md](resources/skills/fish-volume-production/references/lively-swim-kinematics-standard.md)；展示体长预算：[resources/skills/fish-volume-production/references/display-length-budget.md](resources/skills/fish-volume-production/references/display-length-budget.md)。
   - 交付游动效果时必须随附该物种实证资料（日常速度、推进方式、守位条件）。
2. **植物与叶片软造景（水草 / 海藻 / 海草 / 珊瑚）**
   - 沿用 Batch 1–9 权威流程（参考样板脚本 `work/aquascape-pbr-batch9/generate_batch9_sources.py` + `prepare_batch9_atlases.py`）：纯白底 2×2 平光叶片标本生图 + 6 视图造型 → 去白边/去反光/提 2K 法线与 ORM → 实体弯曲叶片网格 + 水流摆动。
3. **实体静物统一 PBR（合并：全部场馆人造设施/家具 + 后续全部缸内石头/沉木硬造景）**
   - 唯一权威 SOP：[resources/skills/static-prop-pbr-production/SOP.md](resources/skills/static-prop-pbr-production/SOP.md)（v1.0）。
   - 标准校准脚本：[resources/scripts/static_props/pbr_map_calibrate.py](resources/scripts/static_props/pbr_map_calibrate.py)（`×0.82, ≤0.84` 防过曝 + 柔和 Normal/ORM）。
   - 核心铁律：四视图定形 → 满帧灰模正交截 → 灰模锁形反生平光素图 → 亮度校准与正交投影平滑 PBR GLB；新增硬造景不再走 Poly Haven 扫描。
4. **模块化人物角色（游客及后续员工）**
   - Tomodachi v4 风格化赛璐珞管线（`projects/fishing-2d/game/assets/visitors-tomodachi-v4/` + `tomodachi_switch_cel.gdshader` + 干净平面矢量贴图 + 6 槽实时眨眼/表情）。

---

## 二、全局 3 条通用底线

1. **无审定原画不开工建模**：任何可见 3D 资产在未获用户过图确认参考图/多视图前，严禁直接建模、写代码拼模型或凭记忆脑补对标游戏（如《巨型水族馆》《动物园之星》《动物森友会》）画风。
2. **严禁代码拼凑可见 3D 物件**：严禁在 Godot/GDScript/C# 中用 `BoxMesh`、`CylinderMesh`、`SphereMesh`、`PrismMesh` 或 `SurfaceTool` 拼凑可见 3D 物体/家具/装饰（仅极薄地坪贴面与物理碰撞体除外）。
3. **严禁回退旧像素采样与归档文档**：场馆设施/静物严禁复用 `museum_oak_grain_albedo.png` 等带黑缝旧像素地板图，加载必须用 `HallPbrLoader.instantiate_glb(path, true)` 平滑各向异性过滤；`docs/` 下 2026-10/11 月旧像素笔记、`ThreeViewArtwork.gdshader` 及旧 `*Lab.gd` 均为历史遗留，禁止作为新资产参考。

---

## 三、现役正式库与核心入口速查

- **活体鱼类（84/84 正式安装）**：`resources/volume-fish/pbr-84-catalog-20261208/release.json`。
- **缸内造景（202/202 + Batch 1–9 植物）**：`resources/aquascape/expansion-202-20261130/release.json`、`projects/fishing-2d/game/assets/aquascape-pbr-v3/`。
- **场馆设施与游客系统**：设施目录 `projects/fishing-2d/game/scripts/aquarium/hall/HallFacilityCatalog.gd`（Batch 1 餐饮 7 件已入库）；游客与交互槽 `projects/fishing-2d/game/scripts/aquarium/visitors_tomodachi/TomodachiCrowdSimulator.gd` & `HallInteractionRegistry.gd`。
- **大厅源同步校验**：`resources/scripts/aquascape/test_hall_source_sync.py`。

---

## 四、Godot 审查窗口运行规范（macOS / Windows）

- **macOS**：审查窗口默认在主屏可用区域内居中（读取 `DisplayServer.screen_get_usable_rect`，禁止固定桌面坐标），启动时设置 `FLAG_NO_FOCUS` 保留用户当前焦点与键盘输入。**所有调用 `Godot_mono.app` 的命令必须同时设置 `DOTNET_ROOT=$HOME/.gamefactory/toolchain/dotnet` 并将该目录加入 `PATH`**，避免弹出阻塞式 `.NET runtime` 提示框。
- **Windows**：用户运行全屏游戏时，自动验证使用 `--headless` 无控制台进程，不抢前台焦点；图形审查由用户手动打开。

# Game AI Foundry — External Agent One-pager

**2026-12-25 全项目唯一「4 套 3D 资产生产 SOP 总路由表」（硬性锁定，严禁自创第 5 套或回退旧像素流程）**：
- **① 活体水生生物（鱼/鲨/鲸/龟等）**：唯一权威 SOP 见 [new-fish-pbr-sop-v2.md](resources/skills/fish-volume-production/references/new-fish-pbr-sop-v2.md)（v4.7，四向/环绕投影 2K 单材质 PBR + 骨骼游动与张嘴）。
- **② 植物与叶片软造景（水草/海藻/海草/珊瑚）**：沿用 Batch 1–9 权威流程（白底 2×2 平光叶片标本生图 + 6 视图造型 → 去白边/去反光/提 2K 法线与 ORM → 实体弯曲叶片网格 + 水流摆动）。
- **③ 实体静物统一 PBR（合并：全部场馆人造设施/家具 + 后续全部缸内石头/沉木硬造景）**：唯一权威 SOP 见 [static-prop-pbr-production/SOP.md](resources/skills/static-prop-pbr-production/SOP.md)（v1.0）。**强制**「审定四视图定形 → Blender 厚实圆润灰模满帧正交截 → 灰模锁形反生纯平光无阴影素图 → 标准脚本 `resources/scripts/static_props/pbr_map_calibrate.py` 亮度校准(`×0.82, ≤0.84`)与柔和 Normal/ORM 提取 → 0.0mm 正交投影导出平滑 PBR GLB」。**绝对禁止**：① 复用 `museum_oak_grain_albedo.png` 等旧带黑缝像素地板图；② 对静物/设施开启 `TEXTURE_FILTER_NEAREST` 像素硬采样（必须使用 `HallPbrLoader.instantiate_glb(path, true)` 平滑各向异性过滤）；③ 跳过灰模反生图或亮度校准导致过曝；④ 新增硬造景不再走 Poly Haven 扫描。
- **④ 模块化人物角色（游客及后续员工）**：Tomodachi v4 风格化赛璐珞管线（模块化换装 + 干净平面矢量贴图 + 实时眨眼/表情 `tomodachi_switch_cel.gdshader`）。
- **历史归档隔离**：`docs/` 下 2026-10/11 月旧像素风笔记、`ThreeViewArtwork.gdshader` 及旧 `*Lab.gd` 均为历史遗留，严禁作为新资产生产参考。

**2026-12-22 绝对红线：严禁无图凭空编造任何 3D 模型（所有类型模型一律适用）**：
- **无审定原画绝不开工建模**：任何 3D 模型（鱼、水草、石头、家具、建筑、道具、人物角色、NPC 等，无一例外）在没有经过用户图审确认的参考图 / 多视图原画作为明确视觉标准之前，**严禁**直接写代码、拼几何体、用 PIL/程序手画假贴图或凭空编造 3D 模型。
- **严禁凭记忆脑补指定参考游戏的画风**：凡涉及对标特定游戏（如《巨型水族馆》《动物森友会》《动物园之星》《双点博物馆》等）或真实世界物件，必须先查实真实截图与资料核对准确视觉特征，先出忠实对应的参考图/多视图原画交用户审定，未获用户过图确认前绝不进入 3D 建模。

**2026-12-16 硬性美术铁律：严禁在游戏代码/Godot 脚本中用基础图元程序化拼凑 3D 模型**：
- 严禁在 Godot/GDScript/C# 代码中用 `BoxMesh`、`CylinderMesh`、`SphereMesh`、`PrismMesh` 或手写 `SurfaceTool` 三角片去拼凑任何可见的 3D 物体、植物、生物标本、家具、灯具或建筑雕饰（如假鲸骨、假水母灯、假植物、假桌椅、假拱廊等）。
- 所有可见 3D 资产必须满足**双来源 + 真实参考**：① 优先复用库内已验收/已烘焙的真实 Blender PBR GLB（如 `hall-pbr-v1/` 与 202 造景库）；② 需要新增资产时，必须先查真实世界参考照片与资料，确认该物件确实合理存在于真实水族馆对应分区（禁止凭空脑补如“展厅中央大饭桌”），再走正式 3D 资产管线（先出参考原画/六视图给用户图审确认 → Blender 精细建模与贴图烘焙单材质 PBR GLB → Godot 实机验收合格后入库）。仅极薄地面材质层（如地坪贴面/收口条）或纯物理碰撞体允许用基础几何。

**2026-12-08 84 鱼 Stage 6 性能终优与正式安装发布（`pbr-84-catalog-20261208`）**：用户确认执行 Stage 6（贴图降采 + LOD1–3）与全库正式安装并提交推送。全部 **84/84** 物种（原 31 种升级 + 53 种新扩建，全部单材质 `Draw Call = 1` PBR）已完成：53 种 2K Normal/ORM 降采至 `1024×512` / `1024×1024`（保留 2K Albedo，体积 `257.3MB → 158.9MB / -38.3%`，冷导 SHA-256 `EXACT_MATCH`）；SOP v2.4 全 61 硬骨鱼偶鳍 BVH 贴体钉根与零交叉（64/64 带腹鳍鱼 0 交叉）；5 条 A 级重塑鱼（火焰神仙鱼腹鳍/背鳍/胸鳍与白鲢胸鳍修净）+ 无斑护士鲨定稿，七彩神仙鱼/红皇帝鱼/东星斑恢复原色（`max_rgba_diff = 0`）。正式 GLB、Godot `fish-lod.res`、`pbr_catalog_84_20261208.json`、`motion.json` 与 `FinalizedPbrCatalog20261208.gd` / `FishDisplayCatalog.gd` / `FishInstanceFactory.gd` / `FishAppearanceCache.gd`（缓存上限 96）已安装至 `projects/fishing-2d/`，实机验证 `display 84/84`、`cached 84/84`、`lod 84/84`、`actions 84/84`、`jaw 77/77`、`fishing 84/84`、`hall_source_sync 3/3` 全绿。全部 84 份打包 `.blend` 源与实证资料归档于 `resources/volume-fish/pbr-84-catalog-20261208/release.json`（LFS 追踪），游戏侧交接见 `plans/reviews/pbr-84-catalog-20261208/HANDOFF.md`；6 档水下分级透明着色器套件已归档于 `resources/runtime/godot/fish_translucency/`，待下一批正式接入展缸水体渲染链。

**2026-12-03 80 鱼单材质 PBR 返修 51 条扩建收官终审通过（Batch 1–8 全 49 新种 + 2 条正式鱼升级）与 SOP v3.5 定稿**：用户在 Godot 4.7.1 三窗对照审查器验收通过 Batch 8 最后 8 种（5 软骨鱼鲨鱼：`bull_shark`/`nurse_shark`/`shortfin_mako_shark`/`thresher_shark`/`tiger_shark`；3 异形：`pacific_halibut`/`spotted_eagle_ray`/`humpback_whale`），累计 **51/51**（49 新扩建鱼 + 2 条正式鱼升级），全部满足 `Draw Call = 1`、LOD0 严守 `<=5k/8k/10k/15k` 档、全鳍/须刺水密闭合（`non_eye_open_edges = 0`）、冷导出 SHA-256 `EXACT_MATCH`、`JawOpen` 完整闭张往复。全部经验已整合写入唯一权威 SOP [new-fish-pbr-sop-v2.md](resources/skills/fish-volume-production/references/new-fish-pbr-sop-v2.md)（**v3.5**，新增：硬骨/软骨双轨分流、灰模形锁生图 + 俯视双侧对称门、躯干椭圆极角连续环绕投影消除虎鲨条纹断层与侧背色差、细分前展平 `.obj` 鳃折 + 图像驱动柔和鳃法线、四向盒式 UV 最外表面 Z-Buffer 洁净白腹、拓扑分颌逐牙刚体绑定 + 鲸须帘 + 比目鱼侧向张嘴）；验收台账更新至 [rework-80-13fish-acceptance-lessons-20261202.md](resources/skills/fish-volume-production/references/rework-80-13fish-acceptance-lessons-20261202.md)。当前 51 条成品仍保留在 `work/rework-80-20261130/`（**尚未执行 Stage 6 降采/LOD1–3、安装覆盖 `projects/fishing-2d/` 或推送**）；下一步按用户指令对旧正式库其余 **29 种**（真鲷同批老正式鱼 22 硬骨 + 5 鲨 + 2 异形）分批对标 SOP v3.5 排查返修。

**2026-11-30 造景扩建 102 → 202 发布**：用户在 Godot 4.7.1 统一审查窗确认 100 件新增造景（含 15 件 P0/P1 返修与第 100 件 `reef_stepped_buttress`）并要求提交推送。正式 GLB 与目录安装至 `projects/fishing-2d/game/assets/aquascape-expansion-v2/`，游戏与本库 `ShellInterior.gd` 同步注册第五张目录并原生支持 `top_hang` 水面顶挂；全部 100 份打包 `.blend` 源与验证收据归档于 `resources/aquascape/expansion-202-20261130/release.json`（LFS 追踪），游戏侧交接见 `plans/reviews/aquascape-expansion-202-20261130/HANDOFF.md`。100/100 预算与二进制闭合流形门禁通过，Godot 4.7.1 冷导与 202/202 正式展缸摆放/`top_hang` 对齐/临时存档回读通过；原有 102 件未改动。

**2026-11-21 逐鱼游动交付**。用户要求展示鱼的游动时随附一篇该物种的实证资料，包括日常速度、推进方式、能否守位及条件。新鱼及已做的鲤鱼、蓝鳃太阳鱼、大黄鱼同样执行。制作前查同种原始录像或观测分析，按[游动 SOP 第 8 节](resources/skills/fish-volume-production/references/production-sop.md#8-骨骼动作与衔接)核对实机。待补的鱼可交研究资料，不交游动效果。

**2026-11-24 展缸试玩交接**。游戏仓库 `fishing-2d` 的入口 `open-tank-design.cmd` 指向当前展缸，真实水族馆样板由 `open-aquarium-reference-gallery.cmd` 打开。游戏的 `docs/HALL-HANDOFF-20261120.md` 记录新展缸、空大厅与正式存档入口。本库的大厅部署源通过 `resources/scripts/aquascape/test_hall_source_sync.py` 与游戏校对。

**2026-11-17 路氏与无沟双髻鲨发布**：用户接受联合 Godot 返修版并授权正式安装和提交推送。两鱼均 3994 三角、22 骨、8 鳍。路氏尾鳍与尾柄接色及共享外环法线已顺平，两鱼独立小猎物摄入与大猎物夹持。正式冷导、490/072/077、四动作/缓存/96 次钓鱼上唇以及两支各 241 个口腔和 267 个鳍姿态通过。运行时 SOP 通过，完整资料、形态、原画唇域和全动画展示待补。新风格 28/28，入口 `resources/volume-fish/final-hammerheads-20261117/release.json`。

**Windows Godot 与前台游戏**：保留用户当前应用的键盘焦点。用户运行 Dota 2 等全屏游戏时，自动验证使用 `--headless` 与无控制台窗口的进程；图形审查留给用户手动打开。用 `--minimized` 启动仍可能让全屏游戏切回桌面。

**macOS Godot 审查窗口**：默认在主屏可用区域内居中，启动时保留当前前台应用与键盘焦点，将审查窗口置于主屏普通窗口的最底层，用户自行点开。GPU 验证优先后台或隐藏执行。启动时读取实际屏幕范围，禁止使用固定的全桌面坐标。所有 macOS 上调用 `Godot_mono.app` 的命令（含离屏验证与审查脚本）必须同时设置 `DOTNET_ROOT=$HOME/.gamefactory/toolchain/dotnet` 并将该目录加入 `PATH`，避免找不到 `hostfxr` 弹出阻塞式的 `.NET runtime` 提示框。

**2026-11-17 黑鳍礁鲨、大双髻鲨新材质接受**：用户看过 Godot 修正版并要求提交。两鱼正式 Blender、GLB 和实际入口复验；黑鳍图集提高密度，按确认图实烘鳃线、眼周与体侧细节；大双髻鲨按上下分面衔接四片配对鳍。140/218 非图像流、原下颌和捕食骨姿态保持，展厅/缓存/钓鱼通过，完整形态与物理专项本轮未重跑。新风格 26/28，余路氏双髻鲨与无沟双髻鲨。入口 resources/volume-fish/clean-pixel-shark-pair-20261117/release.json。

**2026-11-17 大双髻鲨 R5 已接受并安装**：用户确认当前捕食版，要求把完整资产提交并作为后续动作基线。正式源/GLB为4668三角、22骨、8鳍。眼片、真实口缘和完整鳍按此版冻结；大食物夹持及小猎物摄入继续用各自的回放配置。正式源冷导、490/072/077、两支各253捕食姿态、首次/缓存、480控制/360切换与96次实际挂钩通过。runtime SOP通过，完整资料、形态和展示阶段仍待验。入口 `resources/volume-fish/great-hammerhead-feeding-20261116/release-r5.json`。黑鳍礁鲨 R5 和鲸鲨吸滤按各自已接受版本继续，两鱼正式源及GLB已从百度 LFS 回读验证。本条取代下文大双髻鲨仍停在R4的状态描述。

**2026-11-16 鲸鲨主动吸滤接受**：用户接受 Godot 现版并要求验收、提交推送。鲸鲨宽口口缘、两侧口角、鼻缘和前喉使用形态键，正式展厅「吸滤」一次三口，每口3.5秒。正式源和GLB已安装，与候选逐字节一致，9990三角/7骨/8鳍，原R8材质与SlowCruise数据保持。正式按钮631个采样与用户所看版本零误差，29项正式/缓存/钓鱼、四动作480控制/360切换、46个头部形态碰撞取样通过。钓鱼实例使用回位口型和原上唇挂钩。整鱼077、全鳍专项与完整SOP待验。入口 `resources/volume-fish/whale-shark-suction-20261116/release.json` 和游戏同名交接。新材质24/28。

**2026-11-16 非鲨鱼嘴部收尾接受**：用户接受其余八条联合 Godot 嘴部，并要求带鱼取消张嘴。八条在原游动上叠加 2.4 秒单次张嘴。带鱼 2000 三角/67 骨/3 鳍，顺下唇、保留原生 LowerJaw 和原游动配置，正式展厅隐藏张嘴按钮。九条正式源和 GLB 已安装，独立冷导逐字节一致；适用 490/072/077、真实游戏展厅/缓存/钓鱼 291 项、逐鱼四动作 480 控制/360 切换及正式按钮复核通过。固化和 runtime SOP 通过，完整资料、形态、原画全唇域及视频阶段待复验。非鲨鱼嘴部 **23/23**，其中 **22 条带下颌动作**，带鱼按用户要求仅修嘴。新风格 24/28。入口 `resources/volume-fish/non-shark-mouth-finish-20261116/release.json` 与游戏同名交接。

**2026-11-16 鲤鱼、草鱼、梭鲈、海鲈、褐鳟嘴部接受**：用户看过五鱼联合 Godot 窗口后接受并要求提交推送。正式源/GLB安装，鲤鱼1522/19/7、草鱼1918/19/7、梭鲈2000/20/8、海鲈1994/20/8、褐鳟1960/20/8（三角/骨/鳍）。2.4秒游动叠加0–10°/10°/12°/14°/14°，鲤鱼原四口须按实际根位随下颌。现版双490/072、077、正式源冷导、138项正式/缓存/钓鱼、逐鱼480控制/360切换与145个张嘴采样通过。SOP运行时通过，完整原画唇域/资料形态/全套视频待验。入口 `resources/volume-fish/five-fish-jaws-20261116/release.json`。非鲨鱼嘴部已验收14/23，余9条；新风格24/28。

**2026-11-16 真鲷、鲫鱼、红腹食人鱼嘴部接受**：用户看过联合 Godot 候选后接受并要求提交推送。正式源/GLB安装，真鲷1940/19/7、鲫鱼1716/19/7、食人鱼2000/20/8（三角/骨/鳍）。2.4秒游动叠加0–10°/10°/12°下颌开合，真实上唇保持。三鱼现版双490/072、077、独立源冷导、75项正式/缓存/钓鱼、逐鱼480控制/360切换与145张嘴采样通过。SOP运行时通过，完整资料/形态/原画唇域/全套视频待验。入口 `resources/volume-fish/three-fish-jaws-20261116/release.json`。非鲨鱼嘴部已验收9/23，余14条；新风格24/28。

**2026-11-16 太平洋蓝鳍金枪鱼 V2 新材质与下颌接受**：用户接受当前 Godot 版，授权验收、提交推送。正式源与 GLB 已安装，3976 三角、36 骨、24 鳍。眼圈调圆、腹底去暗线、尾鳍根承接蓝银体色。展厅「张嘴」在游动上叠加 2.4 秒、0–12°–0，回位微张，下唇连续。现版双 490/072、077、正式源冷导、首次/缓存、四动作与 480 控制/360 切换、53 项实际入口和 145 个正式按钮采样通过。SOP 运行时通过，完整资料/形态/原画供体/视频待验。入口 `resources/volume-fish/clean-pixel-pacific-bluefin-tuna-20261116/release.json`。新风格 **24/28**，余 4 条。

**2026-11-16 黑鲷可动下颌 R3 接受**：用户“黑鲷可以了，验收提交吧”。正式源和 GLB 安装，1988 三角、19 骨、7 鳍。0–10°、2.4 秒单次张嘴，回位留细缝，下唇暗边以相邻原皮肤重取 771 个 RGB 纹素。正式源冷导、双 490/072、077、Godot 首次/缓存、四动作、480 控制/360 切换、25 项钓鱼及 145 个正式按钮采样通过。runtime SOP 通过，完整原画唇域、整体形态和全动作视频待验。母记录为 `resources/volume-fish/black-seabream-jaw-20261116/release.json`，游戏验收报告在 `plans/reviews/black-seabream-jaw-20261116`。新风格仍为 23/28。

**2026-11-15 黑鳍礁鲨捕食样板接受**：用户接受R5及60fps效果并要求知识/资料总结、提交推送。当前3962三角/22骨/8鳍源与GLB安装，完整490/072/077、实际摄食147姿态鳍根/鳍面、源冷导与36项首次/缓存/钓鱼上唇检查通过；只修一个口内三角法线，不改接受动作。独立捕食回放/控制、资料与复用边界见 `resources/volume-fish/blacktip-feeding-20261115/release.json` 和游戏同名HANDOFF；其他鲨鱼只获准参考，鲸鲨滤食另分支；未新增自动游戏捕食或新风格烘焙。SOP运行时通过，完整资料/形态等阶段pending。


**2026-11-15 大黄鱼下颌成品接受**：用户看过 Godot R3 后接受并要求提交、继续下一条。正式源与 GLB 已安装，2000 三角、19 骨、7 鳍。沿用已接受的像素风格，顺口缘并加入 0–14° 可动下颌，正式展厅「张嘴」动作长 2.4 秒。当前回位和全开各 490 姿态、072/077、正式源冷导、首次/缓存、实际上唇与四动作控制已复验。runtime 阶段通过，完整资料/形态/唇供体和视频仍待验。入口 `resources/volume-fish/yellow-croaker-jaw-20261115/release.json`。

**2026-11-15 后续鱼类动作增加取食或张嘴**：用户要求后续逐鱼制作动作时，在游动、转向、上浮、下潜之外增加一个取食或张嘴动作，按物种与玩法选择。实际在 Godot 中播放检查起口、张口及回位，核对与游动的衔接。采用取食时复看食物与嘴的接触。

**2026-11-15 鲨鱼必须可动下颌（11月16日更新状态）**：用户明确全部鲨鱼都需要可动下颌和能真正张开的嘴，逐种确定支点、幅度、下口沿/下巴/口内权重，按正、侧、斜及腹视核对，不以贴图嘴缝代替。黑鳍礁鲨已接受并安装，见上文R5入口；大双髻鲨R4已接受为阶段快照，尚未替换正式游戏入口，眼睛分裂与动作真实感待修，见 `resources/volume-fish/great-hammerhead-feeding-20261116/release.json`。其他鲨鱼仍须逐种完成，不能继承样板通过。可检索资料记录 `resources/fish-database/references/blacktip-reef-shark-shape-review-20261115.json`。

**2026-11-14 竞品鱼参考入库与嘴部优先**：用户确认将沈阳纵艺《钓鱼达人》4.3 和嘉丰永道《全民钓鱼2》2.6.7 作为本地资料，逐鱼检索见 [鱼资料库入口](resources/fish-database/README.md)。用户认为两款与库内《欢乐钓鱼大师》整体效果没有明显好于项目，指出嘴巴是当前最需要改善的部位。竞品面数只作比较，项目继续按展示体长预算。后续逐鱼对照优先看下唇线、实际开口、上下颌和口内，从正、侧、斜及腹视核对。当前反馈已登记为评审意见，现有定稿模型继续沿用。

**2026-11-13 带鱼与银龙鱼新材质接受**：用户“行了 上吧”。正式源与GLB已安装。带鱼2000三角/67骨/3鳍，银龙鱼1984三角/35骨/7鳍。先完整身体再独立烘鳍，逐鱼七向裸身体图像素一致。当前490/072/077、正式源冷导、正式/缓存、四动作、480控制/360切换及实际上唇共74项通过。runtime SOP通过，完整资料/形态/视频待验。入口 `resources/volume-fish/clean-pixel-long-fish-20261113/release.json` 与游戏同名交接。新风格 **23/28**，余5条。

**2026-11-12 巨骨舌鱼整身重建与灰绿银红材质接受**：用户“可以了 验收提交吧”。正式源/GLB已安装，3972三角、33骨、7鳍；先完整身体后独立鳍，3,787,522身体纹素保持。整身/头吻/尾柄重建，独立下颌0–14°、0仍略开，未加自动呼吸。验收补修完整鳍根厚度/近端权重与臀鳍有限面片，身体、嘴、眼和全部贴图保持接受预览。当前490/072/077、正式源冷导、首次/缓存/四动作、480控制/360切换和实际钓鱼上唇36项通过。runtime SOP通过，完整资料/形态/全视频仍pending，动作质量另验。入口 `resources/volume-fish/clean-pixel-arapaima-20261112/release.json` 与游戏同名HANDOFF。新风格 **21/28**，余7条；带鱼/银龙鱼待后续。

**2026-11-12 梭鲈、鲯鳅、非洲鲇鱼新材质接受**：用户“ok 验收提交吧”。三鱼正式源和 GLB 已安装，梭鲈及非洲鲇鱼用连续环向取色修复背侧接缝，鲯鳅采用同批已审候选。先完整身体后独立鳍；当前 490/072/077、正式源冷导、正式和缓存加载、四动作及实际钓鱼挂钩通过。完整资料、形态、唇供体链和全套视频仍待验。新风格 **20/28**，余 8 条。入口 `resources/volume-fish/clean-pixel-three-20261112/release.json` 与游戏同名交接。

**2026-11-11 孔雀鲈R5成品接受**：用户要求“先提交吧……现在也当成品提交”。正式源/GLB已安装，1892三角、18骨、8鳍；完整身体后独立烘鳍，1,664,812身体纹素保持。嘴部按资料库与同种博物馆资料区分实体上颌褶、真实口缘和后退口腔，局部几何/法线/口内拓扑和RGB重开，其他完整鳍、外皮UV、骨架/绑定/动作保持。入口 `resources/volume-fish/clean-pixel-peacock-bass-20261111/release.json`，游戏同名HANDOFF。当前0–18°下颌控制保留，0°仍略开；未来小幅呼吸开合与合理闭口仅记意图，本次未新增动作或全鱼推广。当前完整490/072/077、正式源冷导与游戏运行时证据见入口；完整资料/形态/唇供体链/视频SOP仍pending，动作质量另验。新风格17/28接受，余11条。


**2026-11-11 红腹食人鱼与大黄鱼新材质、嘴部接受**：用户“红腹食人鱼和大黄鱼提交吧”。两鱼正式源/GLB已安装，各2000三角，食人鱼19骨、大黄鱼18骨。先完整身体后鳍。食人鱼补四枚附着上颌的细牙，大黄鱼局部打开下颌并修口腔内色。当前490/072/077、正式源冷导、Godot正式/缓存、480控制/360切换、四动作像素与实际上唇检查均通过；完整SOP的资料、形态及视频仍待验。入口 `resources/volume-fish/clean-pixel-piranha-20261111/release.json`、`resources/volume-fish/clean-pixel-yellow-croaker-20261111/release.json`，游戏同名交接。新风格16/28接受，余12条。孔雀鲈待真实口角及开口几何返修和单独验收。

**2026-11-11 真鲷/黑鲷新材质及尾叉后缘接受**：用户“可以了 提交吧”。两鱼正式源/GLB已安装，真鲷1904/黑鲷1952三角、各18骨；先完整身体后7鳍，身体纹素与8向去鳍图保持。按用户反馈把尾叉中央后缘减薄至0.45mm（造型值非生物实测），完整原鳍根、尾侧轮廓、UV、骨权、骨架与动作保持；仅尾厚和对应法线重开，不能称全非图像流不变。当前逐鱼490/072/077、正式源独立冷导、正式/缓存/四动作及真实上唇各25项通过；SOP运行时通过，完整资料/形态/视频项仍pending。入口 `resources/volume-fish/clean-pixel-red-seabream-20261111/release.json`、`resources/volume-fish/clean-pixel-black-seabream-20261111/release.json`，游戏同名handoff。新风格14/28接受，余14条；下一批仍两条先意向图。Mac 上的 Godot 窗口遵循页首审查窗口规则。

**2026-11-11 红皇帝鱼新材质接受**。用户“验收 提交  下一次两条”。正式源和 GLB 已安装，1742 三角、18 骨、58 个非图像流保持。先身体后七鳍，1,353,415 身体纹素及八张去鳍图保持。当前 490/072/077、正式源冷导、正式/缓存/四动作、真实上唇 25 项通过。入口 `resources/volume-fish/clean-pixel-red-emperor-20261111/release.json`、游戏同名交接。28 条静态基线，新材质 12 条接受、16 条待换。下一批两条，先一起给出意向图，获确认后逐鱼烘焙和复验。

**2026-11-11 海鲈新材质接受**。用户看过 Godot 后要求“提交 下一条”。正式源和 GLB 已安装，1958 三角、19 骨、65 个非图像流保持。先完整身体后 8 鳍，1,376,281 身体纹素和 8 张去鳍图保持。当前 490/072/077、正式源独立冷导、正式/缓存/四动作和真实上唇 25 项通过。入口 `resources/volume-fish/clean-pixel-sea-bass-20261111/release.json`、游戏同名交接。28 条静态基线，新材质 11 条接受、17 条待换。下一条红皇帝鱼先出图。

**2026-11-11 大西洋鲑R3新材质接受**：用户接受当前R3并要求“呃，差不多了，验收然后提交吧。”。正式源/GLB已安装，64个非图像accessor、几何/UV/骨权/骨架/动作不变，1952三角、19骨。原先身体后8鳍阶段961589身体纹素保持；获反馈后R3仅调整背部243188个RGB纹素，头眼56767纹素、嘴/全部8鳍RGBA保持。当前490/072/077、独立正式源冷导、正式/缓存480控制及360切换、四动作像素对照和真实上唇25项通过。入口 `resources/volume-fish/clean-pixel-atlantic-salmon-20261111/release.json`、游戏同名handoff。28条静态基线，新风格10条接受、18条待做；SOP runtime通过，未重复资料/形态/视频仍pending，动作质量另验。保留正式源/供体/根域与必要证据，退休候选及密集实验；本条覆盖旧数量。

**2026-11-11 褐鳟新材质接受**：用户查看Godot R2后要求“问题不大，验收提交，然后下一步”。正式源/GLB已安装，62个非图像accessor、几何/UV/骨权/骨架/动作不变；先身体后8鳍，843118身体纹素保持。当前490/072/077、独立正式源冷导、正式/缓存480控制与360切换、四动作像素对照及真实上唇25项通过。完整根域只恢复原接受版文字配置，不恢复旧实验链。入口 resources/volume-fish/clean-pixel-brown-trout-20261110/release.json，游戏同名handoff。28条静态基线，新风格9条接受、19条待做；SOP runtime通过，未重做资料/形态/视频仍pending，不称完整SOP通过。下一条仍先出意向图获用户确认后烘焙。

**2026-11-10 虹鳟新材质接受**：用户看过Godot R2后明确“可以了 验收 提交”。当前正式源/GLB已安装，60个非图像流及几何/UV/蒙皮/骨架/动作保持；先完整身体、后8鳍，1,281,164身体像素及8个裸身体视图保持。当前490/072/077、独立正式源冷导、正式/缓存/四动作和真实上唇25项通过；SOP固化/运行时阶段通过，未重复的资料/形态/全套视频项仍pending，不宣称整套SOP通过。入口 `resources/volume-fish/clean-pixel-rainbow-trout-20261110/release.json`、游戏 `plans/reviews/clean-pixel-rainbow-trout-20261110/HANDOFF.md`。28条静态基线，新风格8条接受、20条待做；动作质量另验，下一鱼仍先出图获用户确认后烘焙。

**2026-11-10 蓝鳃新材质接受**：用户看过 Godot R4 后要求“提吧 提了 下一条”。蓝鳃当前源/GLB已安装，60个非图像流、几何/UV/蒙皮/骨架/动作保持；整张去鳍身体先完成，再仅烘鳍，734729个身体像素及八张裸身体图保持。当前490/072/077、独立源冷导、正式/缓存/四动作及真实上唇25项通过。入口 `resources/volume-fish/clean-pixel-bluegill-20261110/release.json`、游戏 `plans/reviews/clean-pixel-bluegill-20261110/HANDOFF.md`。28条静态基线，新风格7条接受、21条待做；完整生产SOP未重复的资料/形态/视频项仍pending，动作质量另验。本条覆盖旧数量，下一鱼仍先出图获用户确认后烘焙。

**2026-11-10 三鱼新材质接受**：用户看过 Godot 嘴部修正版后接受鲫鱼、鲤鱼、草鱼并要求提交推送、验百度云 LFS。当前源/GLB已安装，57个非图像流逐鱼不变；当前490/072/077、独立源冷导、正式/缓存及钓鱼上唇75项通过。入口 `resources/volume-fish/clean-pixel-three-20261110/release.json`、游戏 `plans/reviews/clean-pixel-three-20261110/HANDOFF.md`。28条静态基线，新风格已接受6条、剩余22条；动作不改。完整生产SOP未重复的形态/资料/视频项仍pending，不宣称整套SOP通过。保留当前供体/白模/根域文字配置，退休旧候选和密集实验。此条覆盖下文“仅3条新风格、剩余25条”的当前数量。

**2026-11-08 本轮收尾范围最终确认**：用户选择“本次先提交清理，下次再重烘焙”。本轮不继续剩余25鱼生图/烘焙；未采用的鲫鱼准备截图已清理，已发出的单张生成图未入库、未烘焙、未安装。下次从当前28鱼正式静态基线与清爽像素风格卡恢复。

**2026-11-08 静态成品与动作分开接受**：用户明确接受当前大西洋旗鱼 R4、鲸鲨 R8 材质模型以及罗非鱼 C，并要求本地成品改动提交推送、清理实验；游动不满意不否定静态模型。当前共 28 条静态基线，入口 `resources/volume-fish/static-fish-release-20261108.json`、`resources/volume-fish/accepted-fish-inventory-20261108.json`，游戏交接 `plans/reviews/static-fish-release-20261108/HANDOFF.md`。旗鱼/鲸鲨正式源和 GLB 已安装、冷导逐字节相同；当前三鱼正式/缓存/挂钩 91 项通过，旗鱼当前 490/072 通过。鲸鲨完整动作专项及完整生产 SOP 未伪称通过，动作质量另做。只确认这三条已采用本轮新风格；其余 25 条授权材质重烘焙，保持静态几何/UV/骨权，不能把“28 条模型接受”写成“28 条新材质完成”。B/C 清爽像素风格样板、当前源/模型、必要原图、共享资料库和 PDF 保留；旧实验图片/模型/日志退休，不恢复旧实验链。

**2026-11-06 尾部封闭/衔接维护完成**：用户要求直接修复并在完成后清理实验、提交推送。本轮17鱼当前源/GLB均已安装，逐鱼490/072/077、源独立冷导、17鱼游戏首次/缓存/四动作/真实上唇挂钩545项与SOP通过。入口 `resources/volume-fish/tail-closure-repair-20261106.json`，游戏 `plans/reviews/tail-repair-20261106/HANDOFF.md`；当前完整鳍基维护数据在同名Foundry目录。只保留当前源/模型、必要原图与精简数值/代表图、共享资料库/图标/PDF；本轮实验候选/重复媒体/密集数据/临时计划已退休，不恢复旧实验链。未采用材质AB或撤回头部试作。两普通鱼原源骨权未改、stock导出微差有逐位预测证明；罗非鱼非尾EXACT_UV重写引起的6角邻像素误采已恢复原流并重新跑门。三鱼额外静态.5mm组合诊断false如实保留，正式1/6mm根门通过，不声称全self0或后视绝对零抗锯齿像素。默认重新静态冻结；旧接受manifest SHA仅作历史。


**2026-11-06 双髻鲨成品冻结**：用户整鱼接受大双髻鲨/无沟双髻鲨 R42 并要求提交推送；普通源与GLB已固化安装，静态外形、完整鳍、UV/材质、蒙皮及骨架冻结，默认只改动作。入口 `resources/volume-fish/final-hammer-pair-20261106.json` 与游戏 `plans/reviews/hammer-pair-release-20261106/HANDOFF.md`；正式入口精确绑定R42，不恢复旧静态实验装配。当前完整490/077、厚度/尾截面、源冷导出、正式/缓存/钓鱼入口及SOP已通过；清理与历史溯源范围见交接。

**2026-11-06 指定九鱼返修完成**：用户重开真鲷、黑鲷、红腹食人鱼、孔雀鲈、大黄鱼、梭鲈、巨骨舌鱼、太平洋蓝鳍金枪鱼的俯视体形及黑鳍礁鲨的鳍位/尺寸，并明确必要检查通过即按成品直接提交推送，无需再次展示。九条均已完成逐鱼检查、源固化和正式安装，再次静态冻结；当前维护入口为 `resources/volume-fish/fish-shape-repair-20261105.json` 与游戏 `plans/reviews/fish-shape-repair-20261105/HANDOFF.md`。原接受manifest保留历史SHA，不再代表返修后的当前字节。大黄鱼已把旧GLB正确、旧blend遗漏的MASK/.5/单面合同真正落源，公共水体未改；真鲷旧基底重叠及黑鳍11个尾根点/线接触等限制如实见逐鱼记录，不声称全self0。当前源/GLB、原图、图标、资料库及29页PDF保留，实验模型/媒体/稠密数据和一次性作者链退休，不恢复旧实验链。

**2026-11-05 十一鱼成品接受与历史退休**：用户明确本轮黑鳍礁鲨、红腹食人鱼、孔雀鲈、鲯鳅（鬼头刀）、非洲鲇鱼、大黄鱼、梭鲈、带鱼、银龙鱼、巨骨舌鱼、太平洋蓝鳍金枪鱼算成品，授权安装、提交推送并清理相关实验历史。连同原13条共24条成品，默认静态冻结，后续以正式 `assets/source/fish/<species>/fish.blend` 和 `game/assets/models/fish/<species>.glb` 为基础维护，不恢复旧实验链。入口为 `resources/volume-fish/final-eleven-fish-20261105.json` 和游戏 `plans/reviews/eleven-fish-release-20261105/HANDOFF.md`。按用户明确要求，旧实验图片/视频、旧模型/供体、密集姿态/网格数据和重复导出退休，只保留有价值的方法、问题、节点和核心数值文字；本条覆盖下文这些成品鱼须继续保留历史代表图片或唯一旧实验输入的要求。保留29页 `docs/reviews/fish-reference-comparison-20261105.pdf`，当前成品/可编辑源、内嵌纹理、游戏实际2D/图标及共享鱼资料库继续保留。历史路径/SHA仅作溯源，不能将已退休证据说成可重放或重新验证通过；新改动仍按影响逐鱼复验。见[成品保留规则](resources/skills/fish-volume-production/references/accepted-fish-retention-20261105.md)。

**2026-11-04 六鱼成品冻结**：真鲷、黑鲷、鲫鱼、草鱼、鲤鱼、蓝鳃太阳鱼已全部获用户整鱼接受、安装并固化，与罗非鱼R5同类。真鲷/黑鲷鳍厚度侧壁UV浮线已修复并逐鱼复验；默认后续只改动作，外形、完整鳍、UV/材质、蒙皮和骨架静态数据冻结，重新开启须有明确用户要求。正式入口为 `resources/volume-fish/final-six-fish-20261104.json` 和游戏 `plans/reviews/six-fish-release-20261104/HANDOFF.md`。当前源 `assets/source/fish/<species>/fish.blend`，游戏成品 `game/assets/models/fish/<species>.glb`；旧实验和四条旧运行时静态装配链已退役。每轮只保留必要输入、完整数值与少量代表图，按精确清单清理重复/密集实验产物。

**2026-11-04 五鱼成品冻结**：用户整鱼接受虹鳟、褐鳟、大西洋鲑、海鲈、红皇帝鱼当前资料库调整版，授权安装、清理旧实验和提交推送。与罗非鱼R5同类：默认后续只改动作；外形、完整鳍、UV/材质、蒙皮和骨架静态数据冻结，重开须有明确用户要求。统一入口 `resources/volume-fish/final-five-fish-20261104.json`；游戏交接 `plans/reviews/five-fish-release-20261104/HANDOFF.md`，可编辑源 `assets/source/fish/<species>/fish.blend`。不再恢复旧实验装配链；动作修改仍按影响复验鳍根、鳍面、身体与切换。资料库艺术模型不升级为生物实测，红皇帝鱼近似参考的限制继续保留。

**2026-11-03 成品与项目体积**：用户接受当前罗非鱼R5为成品。默认后续只改动作；外形、完整鳍、UV/材质、蒙皮及骨架静态数据冻结，入口为 `resources/volume-fish/nile-tilapia-final-20261103.json` 和游戏 `plans/reviews/nile-tilapia-release-20261103/HANDOFF.md`。重新开启静态造型须有明确用户要求。实验须轻量，每轮保留当前源与成品、必要来源、完整数值结论和少量代表图视频；密集帧、采样、重复导出和未采用候选在结论落盘后按精确清单及时清理。报告实际保留/删除字节，不为清理另造整套大压缩包，也不删除当前唯一原始输入或未查明引用的资产。

**2026-11-02 本地鱼资料库补充**：后续建模先查 [本地鱼资料库](resources/fish-database/README.md)，可用其中已取得、可核对的资料替代重复联网搜索，作为参数与方法选择的参考；缺少、冲突或无法判断的部位再补外部查证。不要求照着库内对应模型建模，拓扑、建模路线、UV、骨架与动作实现按当前原画、目标和预算独立选择。记录实际来源/文件SHA、部位对应、归一化及未知；游戏模型不冒充生物实测，资料入库不等于形态接受。本补充覆盖旧文一律要求重新搜索在线模型的表述，逐鱼来源审核和全部制作验收要求继续生效。

**2026-11-02 用户厚度参考补充**：同种横宽资料不足时，可以使用体型接近的同属/同科鱼资料或已审模型作为近缘造型参考；用户指定的已定稿样板优先。本轮黑鲷按已定稿真鲷的大致身体及头部厚度调整。记录参考物种、实际模型/来源SHA、部位对应、长度归一化及未知，不冒充目标物种生物实测，不继承另一鱼的外观接受。此补充覆盖旧文“其他鱼曲线不能作头型依据、缺同种资料必须生俯视图”的绝对限制；嘴、完整鳍根/鳍面、身体、动作、预算和冷导出仍逐鱼复验。左右贴图须同光照比较侧腹覆盖，不能把单侧未铺到腹部的映射差异当光照放行。

**2026-11-02 鲨鱼起步档澄清（覆盖11月1日表述）**：鲨鱼以3000～4000三角面作为最低起步预算范围，体长更长继续升档，不能把4000当所有鲨鱼的统一封顶。当前实现起步档取优选3500/本档硬上限4000，适用于展示体长≤300cm；>300–600cm采用5500/6000，>600cm采用7500/8000。正好300/600cm归前档。覆盖下文1500/2000对鲨鱼的限制；不为凑数加面，计入身体、嘴/口内、全部鳍两侧/厚度/封边和附层，其他形体、嘴优先、完整鳍、动作与固化验收要求不变。

**2026-10-31 水草追加要求**：美术描述使用“一簇自然生长的某种水草”，以品种的叶形、叶宽、颜色及生长方式区分；不规定叶片数量、固定叶片变体、外张/弯曲角度，不要求侧卷叶、翘叶或展开嫩叶作统一点缀。构建器不得复用一套逐叶角度/特殊叶位模板来制造物种差别，应依据已审核整簇来源确定排列。原有制作记录中的叶片数量只作历史输入，不作新生图要求。当前修正使用同种已存在的正常叶片原画，保留根部连接、低面预算与轻微水流；模型修正须固化在GLB及构建方法，不能只在Godot临时掰叶。技术三角面预算继续生效。

**2026-10-31 批量摆缸面数预算**：当前及以后新增、重建的水草、石头、沉木、人工摆件，均执行 `resources/aquascape/geometry-budgets.json`，按完整摆放实例的三角面合计，包含全部叶片/茎根、双面/封边、子网格及附层。普通石优选400/硬上限600；沉木800/1200；带状草整丛400/600；宽叶草整丛700/1000；复杂人工摆件1200/2000。大主景石须明确分类才可700/1000，不能默默升档。鱼类预算按2026-11-02用户再次确认的展示体长分档执行，保留11月1日鲨鱼例外；旧“新鱼统一1500/2000覆盖体长档”条款不再作为当前规则。本造景任务不改鱼资产。不得用密集拓扑替代已有材质细节；保留原尺寸画风、轮廓、连接、洞口和动作，必须实际对照。当前 scenery 构建最后经 `optimize_scenery.py --deploy` 和 `validate_scenery_budget.py` 阻断门；不允许绕开预算直接把高面源模型挂入运行目录。大量简单植物动画优先实验低面+shader摆动+实例化，实验通过不冒充用户已验收。

本仓库是给外部 Agent 使用的纯 CLI / Workflow 工具箱。不要假设任何桌面客户端、内置会话或品牌专属运行时。

## 3D制作与知识维护入口

[统一知识导航与每轮收尾卡](docs/3D-ASSET-KNOWLEDGE.md)连接当前SOP、物种/物件配置、历史负例和状态证据。鱼用[fish-volume-production](resources/skills/fish-volume-production/SKILL.md)，水草/石木/人工摆件/底床用[aquascape-production](resources/skills/aquascape-production/SKILL.md)。鱼类预算按[2026-11-02用户确认的展示体长规则与鲨鱼例外](resources/skills/fish-volume-production/references/display-length-budget.md)执行；不因体长档允许更多面就给合格低面资产凑数。修改结束先在原handoff回写通用方法、本对象参数、本次证据和清理范围；无新方法就引用已有方法及参数差异，不把“已提交”当知识沉淀或验收。

## 读取顺序

1. 读取 [`resources/skills/gamefactory-toolkit/SKILL.md`](resources/skills/gamefactory-toolkit/SKILL.md)。
2. 运行 `python cli/gamefactory.py workflow --help` 和需要的子命令 `--help`。
3. 按 `context → validate → init → run → status → resume` 调用，全部加 `--json`。
4. 只把 `manifest`、`progress`、`handoff`、`assets-manifest`、`validation report` 当作状态。

鱼类3D新建、返修和批量推广，先读[完整生产SOP](resources/skills/fish-volume-production/references/production-sop.md)：准备材料与生图用途、各部位制作、动作、最终对照和证据按同一流程执行。每次修正回写通用方法、本鱼参数、本次证据；交付前运行 `volume sop-check --review <逐鱼清单> --output <报告> --json`，不能用清单通过替代实际看图或专项验证。清单用 `volume sop-init` 建立，字段与操作见SOP第9节。

鱼类任务开工还须读[真鲷经验的跨鱼执行表](resources/skills/fish-volume-production/references/red-seabream-lowpoly-trial-lessons-20261101.md#跨鱼执行表开工先读)：先审二维去鳍底图、按实际色相识别描边、头底不复制侧鳃、保留像素纹理、灰模查头身接口、缩眼实测和正式入口冷读。将本鱼适用风险及拟用证据写进现有handoff/逐鱼清单，不只写“已阅读”；具体尺寸、坐标、鳍数与用户接受不跨鱼继承。入口和方法进版本库，本机技能只是同步副本，切换聊天后仍从这里恢复。

**2026-10-31用户明确的检查优先级与约束保留**：基础检查后，第一优先检查嘴，第二优先检查全部鱼鳍，再查其余项。嘴必须实际给出本鱼下唇线、真实开口、上下颌体积、两侧原画补色与跨口缘接续的对应证据；一道横缝、消除黑斑、整块抹色、闭体或SOP机械通过均不能放行。嘴未完成不推进下一鱼、不进入整鱼完成流程。所有旧要求同时生效：整鱼按展示体长分档：≤120cm优选1500/硬上限2000；>120–300cm优选3500/上限4000；>300–600cm优选5500/上限6000；>600cm优选7500/上限8000（2026-10-31用户追加；正好120/300/600cm归前档），计入身体、嘴/口内、全部鳍双侧/封边和附层；修嘴在总预算内重布拓扑，不能堆高密度新嘴或丢掉画风、头型、鳍、身体完整性、蒙皮及正常动作。执行[嘴优先检查卡](resources/skills/fish-volume-production/references/mouth-first-review.md)。

每轮准备完成/正式交付，由Agent主动执行[资产固化与导出收尾](resources/skills/fish-volume-production/references/final-asset-export.md)，不等待用户提醒。正式提交前须完成[网格与材质合批验收](resources/skills/fish-volume-production/references/final-asset-export.md#提交前验收网格与材质合批)，处理可合并部件，记录前后实测数量及必要的保留分组。应属于模型的静态修正回写可编辑源和最终导出；保存引擎专用资源，正常实时动作保留。在冻结最终验收候选前完成固化，以新进程关闭实验静态构建链直接冷读导出成品并复核。未通过 `sop-check` 的固化/冷读项不能称正式完成；仅有实验预览或进程内缓存不算交付。

## 最小命令

```bash
.\gamefactory.cmd workflow context --brief <brief> --json
.\gamefactory.cmd workflow validate --brief <brief> --json
.\gamefactory.cmd workflow init --brief <brief> --json
.\gamefactory.cmd workflow run --manifest <manifest> --stage assets --detach --json
.\gamefactory.cmd workflow status --manifest <manifest> [--job-id <job_id>] --json
.\gamefactory.cmd workflow resume --manifest <manifest> --task-id <task_id> --json
```

首次若无 `.venv`：`py -3 cli/gamefactory.py setup ensure-python --json`，之后不要用裸 `python`（Windows Store stub）。

## 行动规则

1. `ok=false` 或 `next_action=fix_input` 时读取 `failures[].kind/code/message`，先修输入，不继续执行。
2. `status=blocked` 按 `next_action` 处理；`status=failed` 才用 `resume`；`status=paused` 用 `resume`；`pending` 且 `next_action=run` 时再 `run`；`status=running` / `next_action=poll` 时只查同一 job/manifest，禁止再开一轮 `run`。
3. 只有 `status=done` 且 `next_action=human_review` 才进入 assets review、Godot、test。
4. `validate before matting`；图像失败先修 prompt/Brief。
5. 长任务：短超时宿主默认 `workflow run --detach` + `workflow status --job-id`；长超时可用同步阻塞。动画拆帧默认 **24**（3–4s 视频；`duration×6` 可上调；Brief `sprite_frames` 可覆盖）。
6. 动画原始帧、idle 独立 `*_nobg.png`；视频帧用 `video matte-frames --engine ai`；`split-frames` 默认 `optimize_loop`。
   已有动画的角色续做动作，必须从已验收动画的稳定动态帧取参考，避开静转动过渡段；转身首尾帧分别匹配切入与回接动画。只有运行时也使用左右镜像时，尾帧才可由目标游动帧镜像得到，不能复用不匹配的旧转身尾帧。详见 `docs/AI-HANDOFF.md`「连续动作的首尾帧规则」。
7. **导入保清晰**：静帧/动画导入不压到 `display_size`；游戏内大小用 `real_length_cm` / runtime scale。
   鱼类转向的生成、相位衔接、曝光、深度边界及验收按 [`docs/FISH-TURN-WORKFLOW.md`](docs/FISH-TURN-WORKFLOW.md)；复用方法，每条鱼独立确定参数，不照搬银龙鱼帧号和时长。
   **3D 鱼先统一源图画风**：新鱼先走 Foundry 生图，引用已有像素鱼作风格参考；源图生成完成且资产审核接受后，才走 `volume plan → build → validate → render`，完成视觉审核后 `volume accept --handoff <handoff> --note <实际审核说明> --json`（均 `--json`）。已有已接受源图可经同一来源/审核门复用。通用建模器和物种 profile 保存在 Foundry `resources`，不得只留在某个游戏实验目录。原尺寸像素贴图用 nearest 采样；源图/风格参考/三视及引擎对比的视觉审核不能由机械检查代替。详见 [`docs/FISH-VOLUME-WORKFLOW.md`](docs/FISH-VOLUME-WORKFLOW.md)。
   **鱼类部位不确定或无法验收先查证**：对位置、形状、连接、测位或动作判断不清，或用户指出形态不符时，按 `projects/fishing-2d/docs/3d-fish/ANATOMY-RESEARCH.md` 查询部位术语和目标物种资料，转成制作约束与有效验证后再修该部位；查不到保留未知，不以机械通过或连续猜测代替。可复用方法与物种参数分别沉淀，不把找到术语等同已有实现或跨鱼种验收。
8. 图片后处理使用 `--input` / `--output`。
   **每条3D鱼交付前必须验鳍根**：新建、微调、换材质、重新导出或改动作后，都检查全部适用鱼鳍的完整鳍基，覆盖静止、原生循环、Godot四动作与切换。用同姿态实际蒙皮身体表面的有符号距离，不能用“与旧版一样”“包围盒内”或单个埋入点代替。执行 `resources/scripts/volume-fish/validate_fin_completion.py` 阻断检查，模型/配置改变后旧报告失效；缺鱼鳍、空选区、悬空或过度埋入不得声明完成。根区须按物种源图/资料定义，不能照抄其他鱼的选点。仍需灰模/贴图多视与原图对照，离散采样不证明全连续时间。详见项目 `docs/3d-fish/VALIDATION.md` 的072门。
   **本地 Godot 静态脚本合并临时例外（用户于2026-10-27指定）**：仅将当前实际显示的静态部件从 Godot 装配脚本回写可编辑源和 GLB、且尚未作为正式鱼资产交付时，允许先完成“本地迁移检查点”：核对旧实际装配与新冷读导出的部件、几何/UV/蒙皮、材质绑定和代表姿态画面，记录输入哈希、差异与已知缺陷。此检查点暂不重复跑完整鳍根/整鳍面177/490姿态，也不为此补齐历史逐鱼账本；受重导出影响的旧报告标为失效/待复验，不写通过。发现新增鳍穿体或装配不等价须先修相关问题。后续两次计划中的鳍大修完成并冻结正式候选时，再执行全部适用鳍专项、实际视觉审核和 `volume sop-check`；本例外不适用于新鱼、主动修鳍形/厚度/拓扑/骨骼、批量推广或正式交付。细则见生产SOP第0.2节。
   **静态模型修改逐鱼隔离**：Godot 中的实验性造型脚本仅可作用于明确指定的一条鱼和实验入口；未经该鱼旧装配对照、源 blend/GLB 固化及新进程冷读，不得加入通用进场链或推广至其他鱼。后续优化前，静态形状、UV、蒙皮及应属模型的贴图应落在可编辑源和导出资产；Godot 保留正常实时动画、行为及引擎材质绑定。每条鱼独立确定参数并记录结果，不复用上一鱼的外观验收结论。
9. Godot 只实现 Brief / Production Delta 范围。
10. shell、配置写入、删除和网络请求必须显式确认或走白名单。
   实验命令的临时目录、日志和重定向输出必须放在当前仓库明确指定的 `work/`、`output/` 或实验目录内；执行前核对解析后的绝对路径，不得把产物写到 `E:\` 等盘符根目录。实验结束后按已核验的保留清单清理临时产物和空目录，保留被 manifest、handoff、validation report 引用的证据。
   **每轮实验/验证结束必须做产物收尾，不能等到提交时才清理。**先核对运行状态及输入/输出引用，把有用结论、失败原因、参数、来源哈希、代表性图片/视频和复现方法写入既有 handoff、validation report 或项目正式记录；再按明确清单删除未采用候选、重复截图/录像、逐帧图片、稠密采样、临时模型/工程、日志和可重建缓存。验收所需的原始输入、当前资产及唯一证据不得因体积大而直接删除；不确定用途的文件先查引用与归档，不能把实验报告或技术通过当成用户验收。清理后核对实际剩余体积、清单目标及 Git/LFS 状态，并在本轮交付中说明保留与删除的范围，避免本地累积数十或数百 GB 的残留。
11. 用户说“提交”时，提交本次任务的改动，推送到对应远端分支，然后重新查询远端分支（例如用 git ls-remote），确认远端分支指向本次提交的完整 SHA 后再报告完成。同时检查 Foundry 主仓库和 `projects/fishing-2d` 独立 Git 仓库。只提交、推送有保留价值的代码、记录与验收资产。未验收的实验输出先提炼必要证据和结论，再清理无用临时文件。完成前分别确认两仓库 `git status --short` 为空，并报告各自的提交与推送结果。

## 文档

| 需要 | 文档 |
|---|---|
| 外部 Agent 协议 | [`resources/skills/gamefactory-toolkit/SKILL.md`](resources/skills/gamefactory-toolkit/SKILL.md) |
| CLI 与字段 | [`docs/AI-HANDOFF.md`](docs/AI-HANDOFF.md) |
| 工具链与配置 | [`docs/TOOLS.md`](docs/TOOLS.md) |
| 施工与验收 | [`docs/CONSTRUCTION-SYSTEM.md`](docs/CONSTRUCTION-SYSTEM.md) |
| 迭代 Delta | [`docs/ITERATIVE-PRODUCTION.md`](docs/ITERATIVE-PRODUCTION.md) |
| Pipeline 阶段 | [`resources/skills/orchestrator/pipeline-schedule.md`](resources/skills/orchestrator/pipeline-schedule.md) |

077鱼类验收补充：用户明确身体除正常口腔外不接受镂空。每鱼交付须通过 `validate_body_integrity.py`，检查闭合身体、逐surface不透明供体及GPU同姿态覆盖；不能以网格闭合代替透明缺块检查。详见项目 `docs/3d-fish/BODY-INTEGRITY.md`。

083鱼类验收补充：身体纺锤形不意味着吻端应收成针尖。新鱼/头部修改须以同种吻型资料和正、俯、斜视灰模独立验证口裂、眼前宽度与唇缘；不要为贴图方便改错头型。已有鳍/身体门和旧profile approved不得替代此门。冻结物种横向包络时运行 `check_head_form.py` 并检查旧尖头负例，详见目标游戏 `HEAD-TRANSVERSE.md`。

125用户拒绝记录：嘴前端的平切面需要与上下唇自然弧面过渡，不能靠在原端面前追加尖突来伪造圆滑，更不能做成鸟嘴；不得为材质取色缩小眼前颅部。125非双髻鲨嘴部改动已按用户要求全部撤回，失败参数和运行时补丁不再作为模板。三种双髻鲨仅保留嘴线UV修复，不代表用户验收通过。详见目标游戏 `docs/3d-fish/ANTERIOR-125.md`。

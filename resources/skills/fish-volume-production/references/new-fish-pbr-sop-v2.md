# 全新与返修海洋生物「100% 原创清房拓扑 · 只读 BVH/体素 SDF · 仰视真嘴实扫 · 单材质 PBR」统一权威生产 SOP（v4.7）

> **唯一权威入口（v4.7 · 2026-12-06 Track B 7 鲨 + Track C 3 须鲸 10/10 全数终审过关定稿）**：本文件为本仓库全部鱼类与海洋生物新建、重建及存量原位整修的**唯一全流程权威 SOP**。
> 所有旧版借用外部 `.obj` 网格脚本（`build_final8_from_obj.py`、`build_special3_from_obj.py` 等）、旧版盲猜嘴巴回退（`detect_mouth()`）、旧版单通道鳃盖函数（`detect_real_gill_curve()`）及零散旧指令文档均已**从代码与脚本层面彻底删除**，杜绝新流程下退回旧流程。
> **v4.7 重大实证升级（7 鲨 + 3 须鲸 10/10 过关固化）**：在 v4.6 基础上，全面攻克长尾/大眼/张嘴参考模型与贴图对位顽疾，正式固化六大通用新铁律：**「原画自然出图 + 3D 眼/嘴 0.0mm 自动锁位（严禁 AI 生成无眼无嘴怪图）」**、**「纯 4 正交 + 局部穿透厚度（`<= 34mm`）成对鳍 2K UV 图集（彻底淘汰导致长尾拉爆与鳃裂糊成 15px 的 `ANGLE_BASED`）」**、**「`BODY_TOP`（`c.z > zm_c`）与 `BODY_BOT`（`c.z < zm_c`）严格上下半体隔离（根除腹鳍覆写背部白点）」**、**「体素高模 Step B0 纯 Y 轴柔颊（零轮廓漂移擦除旧 `.obj` 错位凸眼）」**、**「张嘴参考体素前先绕铰链闭合下颌 + 切嘴后外皮翻转面自动展开（`outer_inverted_cheek == 0`，根除侧颊疤痕/亮白块/下巴钝角）」** 与 **「须鲸 3D 分颌曲线与 2D 贴图映射 1:1 共用原画实测口裂曲线 `f_mouth(x)` + 口角锁眼」**。
>
> **唯一配套专册（按需查表，不重复维护第二套规则）**：
> - **80 鱼返修验收台账**：[rework-80-13fish-acceptance-lessons-20261202.md](rework-80-13fish-acceptance-lessons-20261202.md)（含 Batch 8 历史 `.obj` 雕塑物种待原创建模清单）；
> - **体长 × 形态复杂度预算**：[display-length-budget.md](display-length-budget.md)（代码裁决：`cli/fish_budget.py`）；
> - **游动运动学权威标准**：[lively-swim-kinematics-standard.md](lively-swim-kinematics-standard.md)（5 大生物力学类群公式与 `motion/*.json`）；
> - **历史归档（严禁用于新鱼生产）**：[production-sop.md](production-sop.md)（旧 2000 面像素时代归档，仅作历史溯源与旧 CLI 快照兼容）。

---

## 一、核心红线（铁律，零妥协）

1. **100% 原创清房拓扑红线（允许只读 `BVHTree` 1:1 贴面借鉴形体，严禁直接复用外部 `.obj` 网格）**：
   - `resources/fish-database/` 与本地参考 `.glb`/`.obj` **仅限只读量测、三窗对照与临时内存 `BVHTree` 贴面导向**；
   - **绝对禁止**将任何外部 `.obj`/`.glb` 的顶点、三角面、UV、材质或骨架直接导入、细分、变形或换皮作为输出资产。使用只读 `BVHTree` 时，必须在提取完只读空间树后**立刻执行 `read_factory_settings(use_empty=True)` 彻底清空场景**，从零构建全新水密清房四边网格并逐点投射贴面，并在保存 `fish.blend` 前显式清空全部 `BVHTree` 引用；
   - 凡参考模型与权威生物学存在明显偏差（如手游把蓝鲸短鳍母模复用为座头鲸）或大型物种缺失口内结构/表面细节，一律以权威生物学比例为准并由清房拓扑补足全部缺失结构（中空口腔、上腭、下颌、鲸须/牙齿、舌体、独立眼眶等）。
2. **脚本级硬门禁（禁止任何旧版静默回退）**：
   - `prepare_body_first_donors.py` 已永久删除旧版盲猜嘴巴 `detect_mouth()` 与单通道鳃盖 `detect_real_gill_curve()`，强制走多线索主鳃盖 `detect_operculum_multicue()` 并输出 2× 坐标网格 `head_lip_gill_grid_2x.png`；
   - `prepare_body_first_donors.py`、`build_body_first_fish.py` 与 `batch_precheck_and_audit.py` 三处脚本均已硬编码阻断：**缺少 2× 网格核验的 4 曲线 `lip_bands`（除明确标注 `lipless_beak_override: true` 的硬剑吻物种外）立即报错中止**，物理杜绝退回旧版盲猜 `closed_slit` 挖洞。
3. **单网格单材质（`Draw Call = 1`）**：
   - 每条鱼交付 **1 个 Mesh + 1 个 Primitive + 1 个 Material + 3 张共享 PBR 图（`Albedo` + OpenGL `Normal` + 通道打包 `ORM`）**。
4. **静态 100% 归 Blender，动态归 Godot**：
   - 形体、原生中空口腔、眼球、单片闭合水密实体鳍（`non_eye_open_edges == 0`）、3D 须刺、UV、贴图、骨架权重、原生 `Swim` 与 `JawOpen` 全部固化在 `fish.blend`；
   - 独立重开 Blender 5 冷导 GLB 必须与上线 GLB **SHA-256 逐字节一致**，且导出关闭 `export_optimize_animation_size=False`（确保 `JawClosed` 完整复位所有骨骼）。
5. **严格四轨分流（严禁混用管线）**：
   - **Track A · 常规硬骨鱼（`standard_lateral`）**：`prepare_body_first_donors.py`（先 `--prep-grid-only` 出 2× 网格 → 标 `lip_bands` + `gill_ctrl_px` → 锁供体）→ `build_body_first_fish.py`；
   - **Track B · 软骨鱼/鲨鱼（`shark`）**：100% 原创流线躯干 + 原生下位中空弧形鲨口 + 原创分片水密肉鳍（含独立腹鳍/臀鳍清晰正反面 UV）+ 光滑哑光缎面皮纹 + 0px 图像驱动 5 鳃裂；
   - **Track C · 巨型大口须鲸（`cetacean`）**：按 NOAA 权威形态学比例 100% 原创中空分颌拓扑，内置立体鲸须帘、独立舌体与可膨大褶皱喉囊；
   - **Track D · 鳗鱼与宽扁/异形底栖种（`eel` / `dorsal_complex`）**：100% 原创对应解剖拓扑（鳗鱼真分颌中空口+连续背尾臀通鳍；鮟鱇宽扁头盘+真上仰铰链大嘴+全鳍独立 UV 岛）。
6. **两个人工停点 + 安装边界**：
   - **检查点 #1（Stage 1 结束）**：原画画风、生物鳍数/解剖与 NOAA/鱼类学比例定调；
   - **检查点 #2（Stage 5 结束）**：逐条自检 5 列对照图、顶/底/口内特写与 Godot 三窗审查器终审；
   - 未获用户明确指令前，**严禁**修改 `projects/fishing-2d/` 或执行 `git push`。

---

## 二、Stage 0 · 物种立项、权威比例核验与预算锁定

开工前按序完成 3 项只读核验并锁定 `species-brief.json`：

1. **权威解剖与 NOAA/鱼类学比例前置核验**：
   - 核查真实鳍数（背鳍 1/2、脂鳍、臀鳍 1/2、有无腹鳍/胸鳍、通鳍）、鳃型（悬挑硬骨鳃盖 / 5 道侧鳃裂 / 5 对腹鳃裂 / 小鳃孔）、口型（端位 / 上位 / 下位 / 宽大滤食口 / 尖喙）、口须与棘刺数量；
   - 对比本地 `resources/fish-database/` 中 `.obj` 的**只读量测数据**（躯干俯宽曲线、肩宽、`3×3` 鳍厚比）与权威鱼类学/NOAA 比例——**严防外部游戏共用母模错配物种**（例如已查实某手游 APK 将蓝鲸 12% 短鳍细身模型复用为座头鲸）；凡参考 `.obj` 与真实生物学冲突，一律以权威生物学比例为准。
2. **游动实证（`swim-evidence.md`）**：按 `AGENTS.md`（2026-11-21）记录同种巡航速度、推进方式与守位条件。
3. **LOD0 面数与运行预算**（`cli/fish_budget.py`，详见 [display-length-budget.md](display-length-budget.md)）：

| 形态赛道（`anatomical_group`） | 建模方式 | LOD0 优选 / 硬上限 | 贴图与透明模式 | 运行时 LOD1 / LOD2 / LOD3 | 典型物种 |
|---|---|---:|---|---|---|
| **`standard_lateral`** | Track A 原创硬骨管线 | `4,000 / 5,000`（≤120cm）<br>`6,500 / 8,000`（120–300cm）<br>`8,500 / 10,000`（>300cm） | `2:1` 图集（入库前 Normal/ORM 降 `1024×512`）<br>`MASK (0.5)` + `doubleSided: true` | `400–600` / `120–160` / `32–64` | 鲷、鲈、鲤、金枪鱼、枪鱼、剑鱼、鲶、鲟、鹦嘴鱼等 |
| **`shark`** | Track B 原创鲨鱼拓扑 | `6,500 / 8,000`（起步）<br>`8,500 / 10,000`（>3m）<br>`12,000 / 15,000`（>6m） | `1:1` 方图（`1024²` / 巨兽 `2048²`）<br>**`OPAQUE`** | `800–1,200` / `250–350` / `64–96` | 格陵兰鲨、大斑猫鲨、大白鲨、黑鳍礁鲨、双髻鲨、鲸鲨等 |
| **`cetacean` / `dorsal_complex`** | Track C / D 原创拓扑 | `6,500 / 8,000`（起步）<br>`8,500 / 10,000`（>3m）<br>`12,000 / 15,000`（>6m 巨鲸） | `1:1` 方图（巨鲸 `2048²`）<br>`OPAQUE`（薄饰鳍可选 `MASK 0.5`） | `1,000–1,600` / `300–500` / `96–140` | 蓝鲸、座头鲸、长须鲸、黄鮟鱇、比目鱼、鳐、蝠鲼、海龟、裸胸鳝等 |
| **`multi_limb`** | 原创分肢拓扑 | `8,500 / 10,000` | `1:1` 方图 + `OPAQUE` | `1,500–2,400` / `500–800` / `150–220` | 章鱼、鱿鱼、龙虾、螃蟹等 |

---

## 三、Stage 1 · 清爽像素原画、生物审查门与 2× 头部网格标定（检查点 #1）

1. **原画生成与生物真实性门**：
   - 挂载清爽细像素风格卡（`nile-tilapia-C.png`），只借清爽像素笔触与平光漫射，**严禁把粗鳞抄到无鳞鱼/鲨鱼/鲸鱼身上，严禁画拟人笑嘴或恐怖大眼**；
   - 立即对照 Stage 0 解剖清单核验**鳍数、鳍位、鳃数（鲨鱼严格 5 道）、大形比例**；原则性错误必须当场重生图；
   - **俯视图双侧对称硬门禁**：双侧对称物种的 `top.png` 必须满足 `|top_lum - bot_lum| <= 0.055` 且 `bright_max <= 0.14`（无单侧白腹/单侧高光条），不通过当场重生。
2. **Track A 硬骨鱼强制两步供体标定（`prepare_body_first_donors.py`）**：
   - **Step 1.5A（预检出网格）**：执行 `prepare_body_first_donors.py ... --prep-grid-only`，产出：
     1. `clean_finless_side_vis.png`（确认背/腹/胸/尾柄零残鳍残棘，用 `body_top_trim_pts` / `body_bot_trim_pts` / `pectoral_polygon` 1px 精修）；
     2. `head_lip_gill_grid_2x.png`（2× 放大带 20px 主网格/10px 辅网格的头部标定图，含洋红主鳃盖线与黄眼圆）。
   - **Step 1.5B（2× 网格逐像素标定并锁定）**：肉眼审 `head_lip_gill_grid_2x.png`，在物种配置 JSON 中精确写入：
     1. **`lip_bands` 四曲线**（`upper_outer`、`upper_inner`、`lower_inner`、`lower_outer`，每条 `>= 3` 点，严格贴合原画外唇缘与口裂内缘；硬剑吻无唇种需显式写 `lipless_beak_override: true` + `mouth_override`）；
     2. **`gill_ctrl_px`（若自动 `detect_operculum_multicue` 偏离 `>3px`、抓到前鳃盖或冲进背鳞）**：在 2× 网格取 6 点自然三次样条精校主鳃盖后缘；
     3. 去掉 `--prep-grid-only` 重跑 `prepare_body_first_donors.py`，复审更新后的 `head_lip_gill_grid_2x.png`（标题栏显示 `[VERIFIED]`）及 `batch_precheck_and_audit.py --mode precheck` 退出码 `0`，方可进入 Blender！

---

## 四、Stage 2 · 100% 原创 Blender 规范建模（四轨细则）

### 4.1 Track A · 硬骨鱼原创管线（`build_body_first_fish.py`）
- **脚本硬门禁**：无 `mouth_verified == True` 且 `lip_dome_2d != None`（或显式 `lipless_beak_override`）立即抛 `RuntimeError` 中止。
- **主轴与俯宽（只读 `.obj` 测量）**：利用尾鳍扁平度定理 / 高鳍 IQR 守卫锁定 `.obj` 轴向，采无胸鳍 3D 垂向切片俯宽曲线（长剑圆肩鱼开启 `obj_preserve_shoulder: true`，非椭圆棱背种开启 `use_obj_cross_section: true`）。
- **先拉外唇轮廓 → 再内切中空口腔**：
  - 沿 `lip_bands` 先建立饱满外凸圆弧上/下唇（`lip_dome_2d`），再沿真实口角劈开独立上颌壳（`jaw_w = 0`）与下颌壳（`jaw_w = 0.55 → 1.0`），向内挤出 3 圈深邃中空口腔（内环内缩唇脊 `>= 2.4mm`，最外 `7mm` 混入唇皮色，闭嘴零露红，不撑大原画头廓）。
- **双层硬骨鳃盖 + 二级脸部骨板**：
  - 主鳃盖后缘沿已核验的 `gill_curve_pts` 做 2 环分法线 3D 阶差，并作为躯干大鳞的硬前边界；主鳃盖以内的头部通过双尺度骨缝通道还原前鳃盖、眶下骨甲、下鳃盖与上颌骨沟，杜绝塑料蛋壳头。
- **正圆 3D 眼球 + 单片闭合水翼鳍 + 3D 须刺**：
  - 48 角射线贴斜颊眼眶环 `y_rim(a)`，弧高比 `0.26–0.34`，裙边埋入脸颊 `1.2mm`；
  - 全鳍由 `.obj` 只读实测 `3×3` 厚度比驱动，单片水密闭合（`non_eye_open_edges == 0`），自由外缘水翼收刃至 `<= 0.24–0.28mm`；贴腹斜胸鳍用 `pectoral_row_grid: true` + `pectoral_seat_on_flank: true` 全根弦嵌身；有须刺种按 `part_id=14` 生成闭合锥管，下颌须随 `jaw_lower` 联动。

### 4.2 通用核心技术 · 多分区只读 `BVHTree` 清房贴面重拓扑（Track B / C / D 统一引擎）
- **核心流程**（纯 Blender 5 `bpy` + `bmesh` + `mathutils.bvhtree` + `numpy`，**零 `PIL`/`scipy` 外部依赖**）：
  1. 导入同种只读参考模型并居中归一化 → 按空间包络外科式切分为独立只读 `BVHTree`（`bvh_trunk` 躯干 + 各鳍独立 `bvh_pec_l` / `bvh_pelv_l` / `bvh_dorsal` / `bvh_anal` / `bvh_caudal`）→ **立即 `read_factory_settings(use_empty=True)` 清空场景**；
  2. **躯干高密贴面（`w = 1.0`）**：
     - 沿 `112` 个纵向截面，先向 `bvh_trunk` 发射垂直 `±Z` 射线求真实上下边界再平滑（`sigma = 3.2`）得到玻璃般顺滑的脊轴 `trunk_zc`（**严禁从稀疏顶点切片估算上下界，否则缺顶点处脊轴突变引发整身 UV 锯齿波纹**）；
     - 沿 `49` 个半周角（`0..π`）双向发射向心射线构建左右对称 `r_grid`；
     - **先沿角向 `theta` 桥接并抚平参考模型的口缝凹沟**（防 `~75°` 射线穿透参考自带窄口缝打到对侧脸颊导致吻部坍塌或下巴捏扁），**再沿 `X` 仅补内部鳍根洞且两端用 `left=0.002, right=0.002` 收尖并叠加头部真实包络宽 `max_y_head` 上限**（彻底杜绝 `np.interp` 端点平推把吻尖拉成方盒）；
  3. **全鳍逐点射线贴面**：
     - **外科式鳍身分离**：胸鳍/腹鳍参考点云必须严格取在体宽包络之外（`y > hw_up(x) + 0.006`），严禁用 `hw * 0.78` 把后腹侧壁切进鳍体形成体侧怪异凸棚；鳍根最内 `8%` 弦长收窄 `22%` 并深嵌躯干 `>= 2.0cm` 消除根缝；
     - 胸鳍/腹鳍/水平尾叶沿翼面法向 `±blade_normal` 或 `±Z` 对每个内点做双向 `BVHTree` 射线投射，1:1 复刻真实翼型弯度、扭转角、厚薄渐消与前缘结节；背鳍/臀鳍/竖尾鳍先在 `(x, z)` 平面做密集 `-Y` 侧影射线追踪精确前/后缘轮廓，再沿 `±Y` 双向对称投射厚度并自然收圆尖端（防方形平顶）。
  4. 保存 `fish.blend` 前显式置空 `ref_curves = None`，确保零参考残留。

### 4.3 Track B · 软骨鱼/鲨鱼 100% 原创清房重拓扑（`build_original_shark.py` + `shark_mouth_v44.py` · 7/7 全过审）
- **1. 张嘴参考先合颌 + 体素前内腔实心预封平 + Step B0 纯 Y 轴柔颊（零外部网格、零钝角下巴、零旧眼凸包）**：
  - 仅用本地参考模型在内存中构建只读 `bvh_ref` 与临时体素导向；若参考模型呈大张嘴下垂下颌（如短鳍灰鲭鲨），**体素化前先绕颌铰链平滑上抬闭合下颌**，严禁把封口盒向前伸出唇线（`x_front_pad <= -0.5mm`），杜绝闭嘴前唇钝角；
  - 在 `voxel_remesh(0.0024)` 前向旧嘴槽内部塞入完全藏于外皮之内（底面 `z_ref_bot + 1.2mm`）的实心填块，体素并集一步填实内洞；
  - **Step B0 纯 Y 轴柔颊**：在高密体素网格（减面前）仅对眼周侧颊平滑 `v.co.y`（侧/俯/腹轮廓与嘴部零漂移），彻底抹平旧 `.obj` 错位凸眼鼓包；
  - 保流形减面 → `Y=0` 镜面中线切分只留最大连通体 → 提取纯数组后**立刻 `read_factory_settings(use_empty=True)` 清空场景**，从零重建水密网格（`open_edges == 0`）。
- **2. 仰视 `+Z` 射线直提真嘴曲线 + 精准嘴角拆边 + 外皮翻转面自动展开（`outer_inverted_cheek == 0`）**：
  - 严禁用水平面切下位鲨嘴，直接从正下方对 `bvh_ref` 逐 `Y` 扫描提取左右对称真嘴折线 `x_ref(y)`，BFS 提取唯一简单边链并锁定左右嘴角（三点误差 `<= 1.5mm`），输出 `mouth_curve_audit.json`；
  - 预对齐仰视贴合**严格仅限朝下腹面顶点（`v.normal.z < -0.35` 且落差 `< 9mm`）**，并在切嘴完成后运行**外皮翻转面展开护栏**（检测并柔化任意 `normal.y * sign(y) < -0.05` 的侧颊外皮面），从物理上根除侧颊 180° 翻转洞疤、眼后“小黑眼”与下巴后方亮白反光块。
- **3. 有限宽 `split_edges` 鳃帮子弹性拉扯 + 圆厚上卷下唇 + 三环深腔 + 0.0mm 原画锁眼**：
  - 仅在两嘴角间执行 `split_edges` 保持口角焊接与鳃帮子弹性肉膜，配 2 环上卷下唇、`gullet_top/mid/bot` 三环深暗口腔与独立刚体锐齿；
  - **原画自然出图 + 0.0mm 自动锁眼（`detect_donor_painted_eye`）**：严禁让 AI 生成“无眼/无嘴”怪图；直接从正常写实原画/供体提取高对比低饱和瞳孔核坐标，在 0.0mm 原位生成圆润光滑 3D 眼球直接覆盖底图眼（零像素擦除补丁痕）；有鼻须种（护士鲨）在体素前收拢旧须片并重建洁净 8 边锥管刚体鼻须。
- **4. 纯 4 正交 + 局部穿透厚度成对鳍 2K UV 图集（彻底淘汰 `ANGLE_BASED`）**：
  - **严禁对长尾/复杂鲨鱼使用 `ANGLE_BASED` 自动展开**（会把长尾拉爆至 70–90% 贴图、头鳃压成 ~15px 并产生数百翻转 UV 面）；
  - 统一采用 **纯 4 正交 + 局部 `-f.normal` 穿透厚度（`<= 34mm`）成对鳍 2K 图集**：左右 `BODY_SIDE`（各 `2000×463px` 纯 `(X,Z)`）、`BODY_TOP`（`nz > +0.78` **且 `c.z > zm_c`**）与 `BODY_BOT`（`nz < -0.78` **且 `c.z < zm_c`**，各 `2000×320px` 纯 `(X,Y)`，根除腹鳍顶面覆写背部白点）、4 个独立成对鳍岛 `FIN_TOP/FIN_BOT × L/R`（动态前界 `x_jaw_corner - 0.055` 防切断长尾鲨靠前胸鳍，腹鳍区门槛放宽至 `30mm` 覆盖灰鲭鲨小腹鳍）、及 `BARBEL / LIP_CURL / ORAL / EYES / TEETH` 独立岛；
  - **平滑羽化与防溢蓝**：`FIN_BOT` 射线严格要求 `hn.z < -0.25` 防 thin rim 采样到背蓝，唇周/腹底修色统一采用连续 `smoothstep` 羽化（严禁硬布尔阈值制造黑锯齿点）；已有清晰 5 鳃裂的供体种强制 `gill_h = 0` 杜绝双层错位假鳃；所有腹底清理掩码必须用真实腹底高度 `zbot_g` 与 `Z < -0.025` 双重约束，绝不误触背鳍根。

### 4.4 Track C · 巨型大口须鲸 100% 原创清房重拓扑与精细口腔（`build_original_cetacean.py` · 蓝鲸 / 真·座头鲸 / 长须鲸 3/3 全过审）
- **原画口裂实测锁位（v4.7 新增铁律）**：`extract_art_mouth_and_eye()` 直接追踪侧视原画真实口裂曲线 `f_mouth(x)` 至口角并在口角邻域 `[x_corner - 0.015, x_corner + 0.025]` 锁定 3D 眼球（避开座头鲸吻部结节瘤干扰）；3D 分颌几何与 2D 贴图映射（上颌止于口裂上 `3.5px`、下颌起于口裂下 `3.5px`）1:1 共用同一条 `f_mouth(x)`，实现 `0.0mm` 贴图口裂对齐、彻底消除双嘴。
- **物种专属参考 + NOAA 权威形态学**：
  - **蓝鲸**：修长流线（`12,076` 面）、宽 U 形吻、光滑短镰胸鳍、极小后置背鳍、**24 条抗锯齿平滑喉褶**；
  - **真·座头鲸**：敦实拱背（`12,652` 面）、巨型白色结节长翼胸鳍（`~35% L`）、背驼峰+小钩鳍、宽波浪边尾叶、头部三排结节瘤+藤壶斑、**20 条抗锯齿宽喉褶**；
  - **长须鲸**：修长高速（`12,076` 面）、窄尖 V 形吻、高耸镰刀背鳍、**右侧纯白下颌 + 右前 1/3 乳白鲸须 vs 左侧深炭灰不对称配色**、**24 条抗锯齿平滑喉褶**。
- **双方向绝对包络防穿模中空口腔（实证铁律）**：
  - 上腭（`pal_rings`）与下颌底槽（`floor_rings`）的每个内壁点必须**先按高度 `z` 查实际已建外壳宽度 `y_outer(z) - 4.2mm`、再按宽度 `|y|` 查实际外壳高度 `z_outer(|y|) - 3.2mm`**，且强制 `z_p >= z_slit + 0.8mm`（上腭永不下垂漏出闭嘴缝）、`z_f <= z_rim - 1.0mm`（下颌底槽永不顶穿下巴）；下巴最前端封口三角使用外皮 `body_uv` 消除下巴尖暗缝；
  - **平滑丝状鲸须帘**：采用光滑连续渐缩曲面（**严禁锯齿折线几何免像尖牙**），严格收容于上腭内侧安全宽 `hw_bal_safe` 之内（闭嘴 `0.000mm` 露边），由高密度 140 线垂直角蛋白纤维贴图与法线表达质感；
  - **独立湿润舌体（`tongue`）+ 喉囊（`throat_pouch`）+ 克制鲸眼**：舌体留足上下壁间隙、带中央浅纵沟；双侧 2 枚克制解剖眼精确落于贴面颊部并擦除原画底眼（零双目/乌眼青）。

### 4.5 Track D · 鳗鱼与宽扁异形底栖种 100% 原创清房重拓扑（`build_original_exotic.py`）
- **鳗鱼类（如网纹裸胸鳝 `tesselata_eel`）**：
  - 按 §4.2 多分区只读 BVH 贴面建长柱侧扁躯干 + 连续背-尾-臀通鳍（无胸/腹鳍）+ **真实中空上下双颌**：下颌绕真实后口角铰链纯旋转打开 `28°–32°`，内置深暗口腔与颌缘刚体尖牙，**严禁对实心闭合下巴做顶点下拉（避免下巴变厚被揪长假象）**；10+ 节躯干骨驱动 `Anguilliform` S 波；高对比网纹采用光滑无鳞法线。
- **宽扁底栖种（如黄鮟鱇 `yellow_goosefish` / 太平洋大比目鱼 / 斑点鹰鳐）**：
  - 按 §4.2 贴面建宽扁盘体与全部独立厚肉鳍（胸/腹/背/尾鳍及鮟鱇钓竿），真正沿宽阔铰链口裂张开露出中空口腔与倒刺牙；
  - **全覆盖独立 UV 岛硬校验**：躯干顶/底面、尾柄左右侧、嘴周与全部鱼鳍必须 100% 映射有效贴图区，严禁留下任何未贴图空白块。

---

## 五、Stage 3 · 单材质 PBR 烘焙核心准则

1. **OpenGL 法线方向铁律**：在 `row=0` 朝上的 2D 高度场上，正凸起法线**必须**为 `(-dx_h * slope, +dy_h * slope, 1)`，严禁使用 DirectX `-dy_h`。
2. **缎面哑光 ORM 基准**：
   - 硬骨鱼：`Roughness 0.60–0.64, Metallic 0.025–0.055`；
   - 鲨鱼/软骨鱼/鲸/光滑无鳞鱼：`Roughness 0.62–0.70, Metallic 0`；
   - 眼球角膜：`Roughness 0.16–0.22, Metallic 0`（显式保护零皮肤噪点）；
   - 口腔：`Roughness 0.84–0.88`；须刺：`Roughness 0.56`。
3. **跨岛保护与防假沟**：
   - 多岛 UV 在做任何高斯滤波或法线梯度前，必须先对 `RGB` 做 `nearest_pad_2d` 跨岛外扩（防黑底 gutter 渗入）；
   - 岛界 `guard` 膨胀限制为 **1px**（`guard_frac >= 0.75`）；
   - 高对比条纹/豹斑/网纹交界处用色度/亮度梯度遮罩抑制假凹槽；硬骨鱼主鳃盖前 100% 零躯干大鳞、开启二级脸部骨板双尺度法线。
4. **原画零色差与零摩尔纹抗锯齿准则（v4.1 新增）**：
   - 严禁硬编码脱离原画的人工 gamma 压暗或灰腹覆盖；跨视图贴图仅做自动 RGB 均值色锁；
   - **密排并行纹路防摩尔纹**：如须鲸喉褶等重复条纹，必须使用 mip 安全的纯正弦低次频段（如 20–24 条，禁 40–60+ 条硬折线）、按实际贴面局部体宽 `trunk_hw` 驱动 `chin_w_fade` 在窄下巴前平滑渐隐、并对法线高度图做 `sigma = 1.4px` 高斯预滤波，消除实时缩放摩尔纹；
   - 俯视原画采色严禁将左右半幅平均（会糊化斑点并制造虚假镜像对称），应按左右原位直接映射 + 轻量锐化（`unsharp 0.38`）保留原画清晰笔触。

---

## 六、Stage 4 · 骨架、动作（`JawOpen` + 灵动 `Swim`）与确定性冷导出

1. **骨架与权重**：全部顶点限 `Top-4` 权重归一化；眼球刚性绑头骨；牙齿按单牙刚体归属上下颌（零拉丝）；下颌须绑 `jaw_lower`；记录可钓鱼上唇顶点 `foundry_upper_lip_vertex_index`。
2. **`JawClosed` / `JawWide` / `JawOpen` 闭张复位铁律**：
   - `JawOpen` 严格按 `JawClosed → JawWide → JawClosed` 往复（首尾四元数点积 `>= 0.9999`，中点与 `JawWide` `>= 0.9999`）；
   - **Blender glTF 导出必须设置 `export_optimize_animation_size=False`，且在 `JawClosed` 3 帧片段的第 2 帧对全部头/颌/舌/喉囊骨加 `0.002 rad / 0.4mm` 极微脉冲（第 1、3 帧严格 `0.0`）**，防止 exporter 静默裁掉恒等轨道导致切回 `JawClosed` 卡死（实测 `JawWide → JawClosed` 复位 `MAE <= 1.3 / 255`）；
   - 须鲸滤食动画联动 `jaw_lower`（36°–38°）+ `body_00` 微抬头（-4°）+ `throat_pouch` 吞水膨大并滞后回弹 + `tongue` 压低/推水。
3. **灵动 `Swim`（按 [lively-swim-kinematics-standard.md](lively-swim-kinematics-standard.md) 5 大类群）**：`Labriform` / `Subcarangiform` / `Thunniform` / `Anguilliform` / `Carangiform-Shark`（鲨鱼胸鳍刚性水翼绝不拍翅；须鲸使用垂直上下尾叶拍动）。
4. **绝对确定性冷导出验证**：开启 `export_tangents=True`，保存 `fish.blend` 后独立新进程冷导 GLB 时**必须同时传入 Blender CLI `-t 1`、`scene.render.threads_mode = 'FIXED'; threads = 1` 与 `PYTHONHASHSEED=0`**（消除多线程 ORM PNG 打包哈希抖动），断言两次独立冷导 **SHA-256 `EXACT_MATCH`**。

---

## 七、Stage 5 · 10 项交付前自检硬门禁（检查点 #2）

**交付用户看 Godot 三窗审查器前，Agent 必须逐条在 Godot 4.7.1 离屏渲染并亲眼用 `read_file` 审过全部 QA 图**：
- **macOS Godot 离屏抓图硬规范（v4.1）**：
  - 严禁与 Blender 并发；必设 `DOTNET_ROOT=$HOME/.gamefactory/toolchain/dotnet` + `PATH`；
  - `--path` **必须指向 `projects/fishing-2d/game`**（含 `project.godot`，漏写 `/game` 会静默误启项目管理器）；
  - 离屏抓图使用 `SubViewport` + `UPDATE_ALWAYS` + `RenderingServer.force_draw(true)`（杜绝息屏/遮挡时 `frame_post_draw` 挂死），并自动断言每张图 `RGB std > 5.0`（杜绝纯灰底误检）；交互审查窗居中置底不抢焦。

1. **100% 原创拓扑门**：确认未使用任何外部 `.obj` 网格作为输出几何（仅读测量参数与右/中窗参照）。
2. **2× 唇线/鳃盖标定门（硬骨鱼）**：`head_lip_gill_grid_2x.png` 呈 `[VERIFIED]`，`batch_precheck_and_audit.py --mode precheck` 退出码 `0`。
3. **水密单材质预算门**：`Draw Call = 1`、`non_eye_open_edges == 0`、LOD0 严守 `cli/fish_budget.py` 档位、冷导出 SHA-256 `EXACT_MATCH`。
4. **五列同排对照门**：逐条肉眼核对 `[成品侧视 | 参考 OBJ 侧视 | 原画 side.png | 成品俯视 | 参考 OBJ 俯视]`，轮廓与 `side_iou >= 0.85`（宽翼/异形加测 `top_iou >= 0.85`）。
5. **底视、全鳍覆图与 1:1 仰视曲线叠加门（v4.6 新增硬门禁）**：
   - 必看**正底视 + 正顶视 + 左右侧视**贴图与白模，确认：腹底零硬直角方框/脏斑、尾柄腹背过渡顺滑无 90° 直角断层、腹鳍/臀鳍/胸鳍/尾鳍正反面无串色无未贴图空白块、宽背斑点物种背部斑点保持圆形无拉横线；
   - **下位嘴物种（全部鲨鱼/鳐/底栖种）必出 8 视角对照图 + 专项 1:1 正交仰视叠加图 `compare_ventral_<sp>.png`**（红线 = 参考模型底视实扫真嘴缝、绿线 = 我方实际切口），肉眼+数据双确认：**左起点、中间最前点、右终点三点误差 `<= 1.5mm`、闭嘴零下巴凹洞与双嘴、张嘴沿红线鳃帮子弹性张合**；同步在 `PilotClayReviewer.gd` 中用 **`仰视嘴部`** 预设联动复检。
6. **张嘴/闭嘴零穿模双态门**：必看**闭嘴（0°）+ 全开（斜前 3/4 + 正面特写）**，确认：闭嘴严密不露红/不露鲸须、张嘴口角无拉裂、舌体/上腭/鲸须/牙齿零穿模、下巴不被拉长变厚、切回 `JawClosed` 100% 复位。
7. **眼球与皮质门**：严格 2 只自然眼（无乌眼青大黑球、无四眼、无噪点）；软骨鱼/鲸/无鳞鱼光滑哑光零坑洼；硬骨鱼主鳃盖清晰、鳃前零躯干大鳞、二级脸部骨板清晰。
8. **全鳍根贴合与水翼收刃门**：背/臀/尾/胸/腹鳍根部饱满嵌身、外缘平滑收薄至薄刃、无单点悬垂。
9. **原画零色差门**：实机渲染与参考原画色彩、质感一致。
10. **三窗审查器就绪门**：通过 `打开样板灰模与对照审查.command` 后台置底启动并确认 `PILOT_CLAY_REVIEWER_READY`。

---

## 八、Stage 6 · 性能终优、正式装载与 5 项实机验收（仅获用户授权后执行）

1. **贴图降采与四级 LOD**：近景保留 `Albedo 2048×1024`（小群游鱼 `1024×512`），批处理将 `Normal/ORM` 降采至 `1024×512`；按预算生成共享单材质的 `LOD1 / LOD2 / LOD3` 并核验 `FishMeshLod.gd` 兼容性。
2. **正式落位与冷导复验**：安装 `fish.blend` / `<species>.glb` / `*-mouth-anchor.json` 至 `projects/fishing-2d/` 正式路径并复验独立冷导 SHA-256。
3. **着色器与运行注册**：登记 `manifest.json`（`"pbr_material": true`）、分群 `motion/*.json` 与 `FishUnderwaterLit.gdshader`（确保 1:1 `OPAQUE` 鲨鱼/鲸鱼启用 `!has_split_atlas_uv && !pixel_is_fin && orm.g < 0.28` 眼球湿润高光与焦散屏蔽）。
4. **游戏 5 项实机验收**：
   - `FishInstanceFactory.create_display(species)` 首次冷加载；
   - `FishAppearanceCache` 二次缓存命中（法线/ORM 不洗白）；
   - `FishInstanceFactory.create_fishing(species)` + `FishingVolumeFish.bind_upper_lip()` 上唇挂钩无漂移；
   - 展厅四动作 + 主动张嘴/捕食回放；
   - 真实 `current_exhibit.tscn` 水下光学同框确认图。
5. **报告与推送**：落 `install.validation.json` + `HANDOFF.md` 至 `projects/fishing-2d/plans/reviews/<batch>/`，获用户明确指令后再按 `git-lfs` + `bdpan`（确保非交互 `PATH` 含 `/Users/czl/.local/bin:/opt/homebrew/bin:/usr/local/bin`）提交推送。

---

## 九、存量正式鱼原位体检与整修通道（Audit → Targeted Refurbish）

针对 `projects/fishing-2d/assets/source/fish/<species>/fish.blend` 中已有良好原创拓扑的存量正式鱼，先跑只读体检 `audit_formal_species_sop.py`，仅修体检不达标项：
- 水密封口（含单面鳍 `solidify`、裸边 `1e-5` 焊点；含 `shape_keys` 网格一律在 Edit Mode 用 `bmesh.from_edit_mesh` 封口并插值全形态键层，严禁 `bm.to_mesh`）；
- 眼球按 `y_rim(a)` 贴斜颊埋裙 `1.2mm`、鳍厚按 `.obj 3×3` 只读测量比加厚并单调收刃至 `<= 0.26mm`；
- 硬骨鱼主鳃盖走 `detect_operculum_multicue()` + 2× 网格 `gill_ctrl_px` 6 点自然样条精校，嘴唇走 `lip_dome_2d`；
- 凡轮廓、鳍数、下颌或拓扑来源存在硬伤的物种，一律停止原位补丁，直接转入第四节 100% 原创建模四轨重做。

---

## 十、重大踩坑红线速查（严禁重犯）

| 致命踩坑 | 根因 | SOP v4.0 唯一正确做法 |
|---|---|---|
| 借用外部 `.obj` 网格变形/换皮交付 | 违背原创红线，且强切闭口壳必然穿模拉裂 | **永久删除所有 `*_from_obj.py` 脚本**；外部 `.obj` 仅作只读测量与对照，100% 从零原创建模 |
| 硬骨鱼退回盲猜默认 `closed_slit` 挖洞 | 缺 `lip_bands` 时脚本静默回退 `detect_mouth()` | **脚本层永久删除 `detect_mouth()`**；必须 `--prep-grid-only` 出 2× 网格标 4 曲线 `lip_bands`，否则报错中止 |
| 主鳃盖抓错前鳃盖或冲进背鳞 | 旧单通道 `detect_real_gill_curve()` 仍在主链调用 | **脚本层永久删除 `detect_real_gill_curve()`**；统一用 `detect_operculum_multicue()` + 2× 网格 `gill_ctrl_px` |
| 宽背斑点鲨背部斑点被拉成横线（大斑猫鲨） | 对斑点物种套用了虎鲨的椭圆极角环绕投影 | 极角环绕仅限竖条纹种；宽背斑点种必须用 **1:1 顶视 `top_aligned.png` 投影** |
| 鲨鱼腹底出现硬弧线、腹鳍底面串上体侧脏斑 | 硬 `NZ` 阈值覆盖白腹 + 腹鳍未做独立 UV 岛 | 腹面反荫蔽用平滑渐变；全鳍（含腹/臀鳍）各自建独立水密拓扑与干净正反面 UV 岛 |
| 巨鲸张嘴穿模、口角拉裂、舌/上腭穿出、乌眼青 | 在闭合 `.obj` 壳上强切并塞零件 + 过大黑眼珠 | 100% 原创中空分颌拓扑（原生拱形上腭+下颌槽+口角柔膜+内缩鲸须帘+舌体+喉囊）+ 克制眼眶 |
| 鳗鱼张嘴下巴变厚被揪长（网纹裸胸鳝） | 在实心闭口头下拉扯下巴顶点冒充张嘴 | 100% 原创真实中空上下双颌，绕后口角铰链纯旋转打开 |
| 异形底栖鱼尾巴/嘴周未贴图、张嘴变形（黄鮟鱇） | 外源壳 UV 遗漏区域 + 错误铰链分权 | 100% 原创宽扁头盘+上仰真铰链大嘴+全部位完整独立 UV 岛，交付前必审顶/底/侧/张嘴四图 |
| 巨鲸/大口鱼闭嘴露口内暗缝或下巴摩尔纹 | 上腭/下颌底槽未按实测外壳宽高双约束，或喉褶过高频率在窄下巴混叠 | 上腭/底槽双方向查实测外壳包络并锁安全距；纯正弦 20–24 褶 + `chin_w_fade` + `sigma=1.4` 法线预滤 |
| 只读 BVH 贴面出现方盒吻尖、体侧凸棚或 UV 锯齿 | 稀疏顶点算中轴跳变、未沿 `theta` 桥接参考口缝、`np.interp` 端点平推、胸鳍切进体侧 | 垂直射线平滑中轴 + 先沿 `theta` 补口缝再沿 `X` 收尖（`0.002` + `max_y_head`）+ `y > hw_up(x)+0.006` 严格分离鳍身 |
| Blender 5 冷导 SHA-256 偶发不一致 / `JawClosed` 复位卡死 | glTF 多线程打包 ORM PNG + 恒等关键帧被优化裁剪 | 冷导进程必带 `-t 1` + `threads=1` + `PYTHONHASHSEED=0`；`JawClosed` 第 2 帧加 `0.002 rad` 微脉冲并验复位 MAE |
| Godot 离屏 QA 挂死或抓到项目管理器/纯灰图 | `--path` 漏 `/game` 或息屏下 `frame_post_draw` 不触发 | `--path` 锁定 `projects/fishing-2d/game`；用 `SubViewport` + `force_draw(true)` + 校验 `RGB std > 5.0` |
| 鲨鱼出现“两张嘴”（吻尖假小嘴 + 腹面真大嘴） | 用水平面 `P_mouth` 取 `max(x)` 切下位鲨嘴，刀口直接劈到前突吻尖 | **废除水平面切鲨嘴**；改用 `extract_ref_ventral_mouth_curve()` 正底视 `+Z` 射线实扫真实嘴缝曲线 `x_ref(y)` + 腹面逐边细分 + `phi > 0` 吻尖刚体锁 |
| 鲨鱼仰视三点（左/中/右）全偏且闭嘴下巴出现椭圆破口/凹洞 | 手填错数自检 + 未封参考旧嘴洞直接体素化 + 22 次无约束拉普拉斯把下巴往后抽塌 `1.3cm` | **体素前先在旧嘴洞内塞实心填块（`z_ref_bot + 1.2mm`）** + 仰视实扫原参考 24 点真嘴折线 + BFS 精确拆边定死左右嘴角 + 必审 1:1 红绿仰视叠加图 `compare_ventral_<sp>.png` |
| 鲨鱼侧腹出现 90° 直角方框、胸/腹鳍底面脏斑、尾柄 90° 直角色差断层 | 用含低位胸/腹鳍的 `hw * 0.72` 做硬布尔 `is_out_fin`，且尾柄用 `np.where(X < x_peduncle, 0, ...)` 硬切 | 改用纯上躯干平滑宽度 `trunk_hw` + 胸/腹鳍 X 区间 `smoothstep` 连续遮罩 `w_fin`；尾柄反荫蔽在**腹鳍之后**做 `12cm` 平滑 `smoothstep` 渐隐 |
| 鲨鱼张嘴像吃豆人硬裂开或口腔深处拉丝 | 全颊通切 + `gullet_top` (`w≈0`) 直连 `gullet_bot` (`w≈0.6`) | 有限宽 `split_edges` 保持双嘴角焊接完整鳃帮子弹性肉膜 + 2 环上卷圆厚下唇 + 增加 `gullet_mid` 中环承接过渡权重（`bad_edges == 0`） |
| 嘴唇灰模凹陷 / macOS Godot 弹窗卡死 | DirectX `-dy_h` 反符号 / 缺 `DOTNET_ROOT` 或并发 | 统一 OpenGL `(-dx_h, +dy_h, 1)`；macOS 必带 `DOTNET_ROOT` + `PATH` 且与 Blender 严格串行 |

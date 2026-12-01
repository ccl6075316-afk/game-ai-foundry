# 鱼库扩充至 80 物种（+49 新种）一步到位开工总表（2026-11-29）

> **目标**：在当前已正式验收装库的 **31 种**（28 鱼 + 蠵龟 + 蝠鲼 + 公子小丑鱼）基础上，一次性推进 **+49 种新海洋/淡水生物**，建成 **80 物种** 完整生态阵容（海水 49 / 淡水 31，含 **11 鲨 + 1 鲸 + 12 群游 + 12 掠食 + 18 特色观赏与奇观**）。  
> **机读清单**：全部 49 种的精确本地 3D `.obj` 路径、面数预算、贴图合同、安全材质名与目标运动学参数已同步固化在 **[expansion-80-roster-20261129.json](expansion-80-roster-20261129.json)**，脚本可直接读取跑批。

---

## 一、统一执行标准与必守硬门禁（全 49 种一步到位，绝不走旧像素低模弯路）

开工前必须遵循以下 4 份已定稿手册，并把 11 月 28–29 日返修沉淀的所有排雷经验默认前置执行：
- **新物种从零主手册**：`resources/skills/fish-volume-production/references/new-fish-pbr-sop-v2.md`（v2.1）
- **鲨鱼专项手册**：`resources/scripts/fish-pbr-pipeline/README-SHARK-PBR-SOP-v1.md`（v1.0）
- **灵动游动标准**：`resources/skills/fish-volume-production/references/lively-swim-kinematics-standard.md`（v1.1）
- **正式装载验收**：`resources/scripts/fish-pbr-pipeline/README-HANDOFF-GPT-ASTRA-6.2.md`（v4 第六节）

### 必须一次性做到位的 8 条硬门禁（每条新物种提交前自动卡门）

1. **单网格单材质 + 强制切线流 + 材质名防误触**：
   - 严格 **`1 Mesh / 1 Surface / 1 Material（Draw Call = 1）`**；
   - 必须包含 `Albedo` + `Normal` + `ORM` 三图，且 GLB **必须导出 `TANGENT`（VEC4，顶点数匹配）**；
   - **单材质名称严禁包含 `"eye"` 或 `"fin"` 子串**（直接采用 `expansion-80-roster-20261129.json` 内的 `safe_material_name`，如 `MakoShark_PBR_Opaque`、`TrevallySixband_PBR`、`YellowTuna_PBR`），防止误触 `FishUnderwaterOptics.gd` 整鱼染色 Bug；
   - **全部通过 `work/all-swimmers-review-20261128/asset_gate.py` 与 `cli/fish_budget.py`**。
2. **贴图与水下着色器分区合同**：
   - **薄鳍硬骨鱼**：`2:1` 图集（中小鱼 `1024×512` = `8 MB` 未压缩 / `2 MB` BC7；大型鱼 `2048×1024` Albedo + `1024×512` Normal/ORM = `16 MB` / `4 MB` BC7）+ `alphaMode: MASK (0.5)` + `doubleSided: true`；左半 `UV.x < 0.5` 为身/眼/口腔，右半 `UV.x >= 0.5` 为薄鳍；双眼角膜落于 Godot `UV.x < 0.09 && UV.y > 0.82` 且 `ORM.G < 0.36`。
   - **不透明厚皮/软骨/巨兽**（座头鲸、6 鲨、翻车鱼、大比目鱼、斑点鹰魟）：强制 **`1:1` 方图 + `alphaMode: OPAQUE`**（确保 `has_split_atlas_uv = false`，绝不误触薄鳍透射 `fin_sss`）；常规 `1024×1024`（仅 12 m 座头鲸允许 `2048×2048`），角膜 `ORM.G = 0.20–0.24`（`< 0.28` 自动触发水下眼部高光）。
3. **三级本地参考 + 清爽细像素风格统一**：
   - 严禁抛弃本地 3D 参考！优先直接导入 `expansion-80-roster-20261129.json` 指定的 `resources/fish-database/` `.obj`（41/49 已有精确同种模型，余 8 种已标明近缘参考）量测头吻、口位与体厚；
   - 生图统一挂载清爽细像素风格卡 `resources/volume-fish/styles/clean-pixel-20261108/nile-tilapia-C.png`（不抄粗鳞到无鳞/细鳞鱼、禁拟人笑嘴/恐怖大眼），常规侧扁鱼坚持纯侧投无缝铺满、拓扑安全域 UV 防腹底黑线。
4. **真切中空口腔 + 实体特征附件 + 外向法线**：
   - 上下颌从真实口角劈开、严锁原画外廓不撑大脑袋、闭口唇缝均匀零正中缺口、内挤 3 圈深邃口腔；带牙/须物种（大白鲨、灰鲭鲨、大梭鱼、鳄雀鳝、巨人虎鱼、锦鲤、红尾鲶、施氏鲟、护士鲨）保留实体牙/须；脚本断言外皮法线严格朝外。
5. **眼球严控流线克制弧高（严禁弹珠凸眼！）**：
   - 所有硬骨鱼 3D 眼球（32–48 段）弧高比严控 **`dome_h / radius = 0.20–0.25`** 并贴合微嵌眼窝（俯视与 3/4 视角自然流线不鼓泡），靠解析法线曲率（`~1.3–1.4×`）保留水下湿润高光；
   - 6 条鲨鱼严格遵循 `README-SHARK-PBR-SOP-v1.md`，原头皮局部贴合重建，正交俯视超廓 **`0 px`**。
6. **灵动游动一步到位（重点：前半身胸鳍 + 腹鳍活度，绝不前后身割裂）**：
   - `Swim` 原生循环仅含 `rotation` 通道、首尾接缝误差 `< 0.1°`，按表执行各物种周期与角度：
     - **礁区划水型（Labriform）**：胸鳍 2 倍频大划水 **`34°–42°`** + 腹鳍 **`18°–24°`** 异步平衡；
     - **慢游/守位/长体硬骨鱼**：胸鳍 2 倍频 **`28°–38°`** + 腹鳍 **`14°–22°`** 清晰侧视联动（打破前后身分离感）；
     - **远洋高速鱼（金枪鱼/旗鱼/剑鱼/蓝枪鱼/浪人鲹）**：前身流线稳健、高节奏尾拍 **`1.30–1.45s`** + 胸/腹鳍 **`12°–18° / 8°–14°`** 活体微配平；
     - **6 条新鲨鱼**：胸鳍死守刚性水翼 **`2°–4°` 绝不拍翅**，后躯与尾鳍宽幅有力 S 波 **`22°–32°`**（22 骨捕食满幅零误差）；
     - **特殊推进**：座头鲸上下拍尾（`24°–30°`）+ 长胸鳍柔缓滑翔配平；斑点鹰魟宽翼行波翼拍（`46°–54°`）；翻车鱼背臀双翼同步大划水（`38°–46°`）；大比目鱼背腹全身波浪；电鳗长臀鳍波浪推进。
   - 全物种严守胸鳍防穿腹底限（`minimum_radians >= 0.12`），原生/展缸/极限/切换 480+480+480+360 帧游离鳍面碰撞全部为 **`0`**；并随附含日常速度、推进方式、守位条件的 `swim-evidence.md`。
7. **独立冷导逐字节一致 + 6 视图棚拍 + 真实水下同框审查**：
   - 独立 Blender 进程冷导 GLB 与候选 GLB **SHA-256 逐字节相同**；
   - 交付 `comparison.jpg`（含正前/俯视/仰腹/闭口vs张口自检）、真实 `current_exhibit.tscn` 水下确认图（核对 `normal_and_orm == true` 及与既有正式鱼同框画风和谐）、可交互实机入口（刷新至 `work/all-swimmers-review-20261128/` 合并总览至 80 种）。
8. **仓库卫生边界**：
   - 全部 49 种先在 `work/expansion-80-20261129/<species>/` 产出并通过自动门禁与终审汇总表；**终审通过前不覆盖 `projects/fishing-2d` 正式目录、不擅自 push**。

---

## 二、49 种新物种统一开工总表（31 + 49 = 80 种）

> **说明**：下表按生态分类排列，**无需等人工逐批停顿，可直接整表统筹并行推进**（如需先过一轮 49 种概念意向图汇总卡做风格定调，也可打包一次性发审后全速跑通 Stage 2–5）。

| # | `species` | 中文名 | 水体 | 分类 | 体长 cm | 赛道 / LOD0 优选-硬上限 | 贴图与透明合同 | 安全材质名 | 运动类群 / 周期 s | 胸 / 腹 / 尾 目标峰峰值 (°) | 本地 3D 参考与解剖要点 |
|---:|---|---|---|---|---:|---|---|---|---|---|---|
| 1 | `humpback_whale` | **座头鲸** | 海 | 鲸鱼 | 1200 | `shark` · 12000/15000 | `2048² 1:1 OPAQUE` | `HumpbackWhale_PBR` | 鲸类上下拍尾 · 4.60 | 10-16 / — / 24-30(垂) | `hookem:座头鲸` · 超长白边胸鳍、喉腹褶、缺刻尾叶、滤食微口 |
| 2 | `great_white_shark` | **大白鲨** | 海 | 鲨鱼 | 500 | `shark` · 8500/10000 | `1024² 1:1 OPAQUE` | `GreatWhiteShark_PBR` | 刚性水翼鲨 · 3.10 | 2-4 / 1-2 / 24-28 | `nf2:大白鲨` · 5鳃裂、灰背白腹分界、实体三角锯齿牙、22骨捕食 |
| 3 | `tiger_shark` | **虎鲨** | 海 | 鲨鱼 | 400 | `shark` · 8500/10000 | `1024² 1:1 OPAQUE` | `TigerShark_PBR` | 刚性水翼鲨 · 3.20 | 2-4 / 1-2 / 24-28 | `FM:TigerShark` · 宽钝吻、体侧深虎斑、5鳃裂、22骨捕食 |
| 4 | `shortfin_mako_shark` | **短鳍灰鲭鲨** | 海 | 鲨鱼 | 320 | `shark` · 8500/10000 | `1024² 1:1 OPAQUE` | `MakoShark_PBR_Opaque` | 刚性水翼鲨 · 2.40 | 2-4 / 1-2 / 26-30 | `FM:MakoShark` · 尖锥吻、靛蓝背白腹、新月尾、尖牙、22骨捕食 |
| 5 | `thresher_shark` | **长尾鲨** | 海 | 鲨鱼 | 450 | `shark` · 8500/10000 | `1024² 1:1 OPAQUE` | `ThresherShark_PBR` | 刚性水翼鲨 · 3.00 | 2-4 / 1-2 / 26-32 | `FM:ThresherShark` · 占体长近半镰刀上尾叶(多节尾骨防僵)、22骨捕食 |
| 6 | `bull_shark` | **公牛鲨** | 海 | 鲨鱼 | 280 | `shark` · 6500/8000 | `1024² 1:1 OPAQUE` | `BullShark_PBR` | 刚性水翼鲨 · 2.80 | 2-4 / 1-2 / 24-28 | `FM:BullShark` · 粗短圆钝吻、厚实胸躯、5鳃裂、22骨捕食 |
| 7 | `nurse_shark` | **护士鲨** | 海 | 鲨鱼 | 250 | `shark` · 6500/8000 | `1024² 1:1 OPAQUE` | `NurseShark_PBR` | 刚性水翼鲨 · 3.40 | 3-5 / 2-3 / 22-26 | `FM:NurseShark` · 黄褐砂皮、鼻须、圆钝双背鳍、底栖慢游 |
| 8 | `sardine` | **沙丁鱼** | 海 | 群游 | 22 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `Sardine_PBR` | 快群巡游 · 1.35 | 22-28(2x) / 12-16 / 34-38 | 近缘 `FM:Herring+Anchovy` · 银蓝高反光体侧细黑点，5万鱼球核心 |
| 9 | `japanese_anchovy` | **日本鳀** | 海 | 群游 | 15 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `JapaneseAnchovy_PBR` | 快群巡游 · 1.25 | 22-28(2x) / 12-15 / 34-38 | `FM:Anchovy` · 细长银带、下位大口裂、薄透鳍 |
| 10 | `atlantic_herring` | **大西洋鲱** | 海 | 群游 | 30 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `AtlanticHerring_PBR` | 快群巡游 · 1.45 | 24-28(2x) / 12-16 / 32-36 | `FM:Herring` · 蓝绿背银白鳞腹、深叉尾 |
| 11 | `japanese_scad` | **蓝圆鲹** | 海 | 群游 | 28 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `JapaneseScad_PBR` | 快群巡游 · 1.40 | 20-26(2x) / 12-16 / 32-36 | `FM:JapaneseScad` · 纺锤青背银腹、尾柄棱鳞与离鳍 |
| 12 | `bigeye_trevally` | **大眼鲹** | 海 | 群游 | 60 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `TrevallySixband_PBR` | 鲹群巡游 · 1.65 | 24-30(2x) / 14-18 / 32-36 | `FM:BigeyeTrevally` · 大眼、白尖二背鳍、银色鲹鱼风暴 |
| 13 | `blue_green_chromis` | **蓝绿光鳃鱼** | 海 | 群游 | 10 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `BlueGreenChromis_PBR` | 礁区划水 · 1.60 | 36-42(2x) / 18-24 / 30-34 | 近缘 `FM:Clownfish+bluegill` · 翡翠青蓝珠光、燕尾深叉 |
| 14 | `sea_goldie_anthias` | **金花鲈** | 海 | 群游 | 12 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `SeaGoldieAnthias_PBR` | 礁区划水 · 1.55 | 36-42(2x) / 18-24 / 30-34 | `FM:Anthias` · 亮橙粉发光珊瑚群、拉丝背棘、燕尾 |
| 15 | `yellowback_fusilier` | **黄背梅鲷** | 海 | 群游 | 28 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `YellowbackFusilier_PBR` | 礁崖群游 · 1.65 | 28-34(2x) / 16-20 / 32-36 | 近缘 `FM:YellowtailSnapper` · 电光蓝体+明黄背与叉尾 |
| 16 | `blue_tang` | **蓝吊** | 海 | 群游 | 25 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `BlueTang_PBR` | 礁区划水 · 1.75 | 36-42(2x) / 18-24 / 28-32 | `FM:BlueSurgeonfish` · 宝蓝黑调色板纹+亮黄楔尾(色块边缘法线抑制) |
| 17 | `neon_tetra` | **霓虹灯鱼** | 淡 | 群游 | 4 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `NeonTetra_PBR` | 小型划水群 · 1.45 | 34-40(2x) / 16-22 / 30-34 | 近缘 `FM:EurasianMinnow` · 青蓝霓虹灯带+绯红后腹，草缸群游 |
| 18 | `sharpbelly` | **餐条** | 淡 | 群游 | 16 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `Sharpbelly_PBR` | 快群巡游 · 1.45 | 26-32(2x) / 14-18 / 32-36 | `FM:Sharpbelly` · 细长侧扁银白亮鳞、微翘口，千岛湖表层群 |
| 19 | `yellow_perch` | **黄鲈** | 淡 | 群游 | 30 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `YellowPerch_PBR` | 守位群游 · 1.90 | 30-36(2x) / 18-22 / 32-34 | `FM:YellowPerch` · 金黄黑横斑、橙红腹臀鳍、双背鳍 |
| 20 | `giant_trevally` | **浪人鲹(GT)** | 海 | 掠食 | 120 | `std_lat` · 4000/5000 | `2048×1024 2:1 MASK` | `GiantTrevally_PBR` | 高速力量 · 1.45 | 16-22 / 10-14 / 32-36 | `FM:GiantTrevally` · 陡峭厚额头、镰刀胸鳍、尾柄棱鳞 |
| 21 | `great_barracuda` | **大梭鱼** | 海 | 掠食 | 150 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `GreatBarracuda_PBR` | 伏击巡游 · 1.95 | 26-32(2x) / 14-18 / 32-36 | `FM:GreatBarracuda` · 银箭长身、突出下颌与实体尖犬齿、后移双背鳍 |
| 22 | `swordfish` | **剑鱼** | 海 | 掠食 | 300 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `Swordfish_PBR` | 远洋高速 · 1.35 | 12-16(1x) / — / 32-36 | `FM:Swordfish` · 宽扁长剑上吻、高镰刀一背鳍、无腹鳍 |
| 23 | `blue_marlin` | **蓝枪鱼** | 海 | 掠食 | 350 | `std_lat` · 8500/10000 | `2048×1024 2:1 MASK` | `BlueMarlin_PBR` | 远洋高速 · 1.40 | 14-18(1x) / 8-12 / 30-34 | `FM:BlueMarlin` · 圆锥长枪吻、厚肩背、钴蓝竖斑、长条腹鳍 |
| 24 | `giant_grouper` | **鞍带石斑鱼** | 海 | 掠食 | 220 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `GiantGrouper_PBR` | 重型守位 · 2.40 | 30-36(2x) / 16-22 / 28-32 | `FM:GiantGrouper` · 宽头巨口、灰褐黄黑云斑、宽扇胸尾鳍 |
| 25 | `yellowfin_tuna` | **黄鳍金枪鱼** | 海 | 掠食 | 180 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `YellowTuna_PBR` | 远洋高速 · 1.30 | 12-16(1x) / 8-12 / 32-36 | `FM:YellowfinTuna` · 标志性超长亮黄镰刀二背鳍/臀鳍与黄色离鳍 |
| 26 | `largemouth_bass` | **大口黑鲈** | 淡 | 掠食 | 55 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `LargemouthBass_PBR` | 守位巡游 · 1.95 | 30-36(2x) / 18-22 / 32-34 | `FM:LargemouthBass` · 上颌过眼后大口、橄榄绿背与深绿体侧纵带 |
| 27 | `northern_pike` | **白斑狗鱼** | 淡 | 掠食 | 110 | `std_lat` · 4000/5000 | `2048×1024 2:1 MASK` | `NorthernPike_PBR` | 长体伏击 · 2.20 | 28-34(2x) / 16-20 / 36-40 | `FM:NorthernPike` · 鸭嘴长吻、墨绿浅金斑、后置背臀鳍与红棕尾 |
| 28 | `alligator_gar` | **鳄雀鳝** | 淡 | 掠食 | 200 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `AlligatorGar_PBR` | 长体伏击 · 2.50 | 26-32(2x) / 14-18 / 34-38 | `FM:AlligatorGar` · 宽长鳄吻双排利齿、硬质菱鳞法线、后置圆鳍 |
| 29 | `goliath_tigerfish` | **巨人虎鱼** | 淡 | 掠食 | 130 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `GoliathTigerfish_PBR` | 力量巡游 · 1.85 | 28-34(2x) / 16-20 / 34-38 | `FM:GoliathTigerfish` · 闭口外露实体交错巨齿、大银鳞、橙红深叉尾 |
| 30 | `nile_perch` | **尼罗尖吻鲈** | 淡 | 掠食 | 150 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `NilePerch_PBR` | 重型守位 · 2.25 | 30-36(2x) / 16-22 / 30-34 | `FM:NilePerch` · 微凹额线、突出下颌、银灰蓝光、亮黄眼圈 |
| 31 | `snakehead` | **乌鳢(黑鱼)** | 淡 | 掠食 | 80 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `Snakehead_PBR` | 长体伏击 · 2.25 | 30-36(2x) / 14-18 / 36-40 | `FM:Snakehead` · 蛇形扁头大口、灰黑云斑、贯背长鳍与圆尾 |
| 32 | `lionfish` | **魔鬼蓑鲉** | 海 | 观赏 | 35 | `dorsal` · 6500/8000 | `1024×512 2:1 MASK` | `Lionfish_PBR` | 礁区悬停 · 2.30 | 24-32 / 16-22 / 24-28 | `FM:Lionfish` · 红白黑竖纹、多根羽状背棘与大扇胸鳍条(严防穿插) |
| 33 | `flame_angelfish` | **火焰神仙鱼** | 海 | 观赏 | 12 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `FlameAngelfish_PBR` | 礁区划水 · 1.75 | 36-42(2x) / 18-24 / 26-30 | `FM:FlameAngelfish` · 烈焰橙红+5粗黑纹+电蓝后缘(色块边缘法线抑制) |
| 34 | `longnose_butterflyfish` | **长吻蝴蝶鱼** | 海 | 观赏 | 20 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `LongnoseButterflyfish_PBR` | 礁区划水 · 1.80 | 36-42(2x) / 18-24 / 26-30 | `FM:LongnoseButterflyfish` · 细长尖吻、明黄高体、黑头罩白颊、眼斑 |
| 35 | `humphead_wrasse` | **曲纹唇鱼(苏眉)** | 海 | 观赏 | 160 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `HumpheadWrasse_PBR` | 大型划水 · 2.40 | 34-40(2x) / 16-20 / 26-30 | `FM:HumpheadWrasse` · 标志隆额、厚唇、翡翠蓝绿脸颊迷宫纹、大胸鳍划水 |
| 36 | `leopard_coralgrouper` | **豹纹鳃棘鲈(东星斑)** | 海 | 观赏 | 65 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `LeopardCoralgrouper_PBR` | 守位巡游 · 2.00 | 30-36(2x) / 16-22 / 30-34 | `FM:LeopardCoralgrouper` · 朱红橙红体表满布蓝宝石细点、浅凹尾 |
| 37 | `ocean_sunfish` | **翻车鱼** | 海 | 奇观 | 220 | `dorsal` · 6500/8000 | `1024² 1:1 OPAQUE` | `OceanSunfish_PBR` | 背臀双翼 · 2.80 | 20-28 / — / 38-46(背臀) | `FM:OceanSunfish` · 圆盘无尾柄、舵鳍波浪尾、超高背臀鳍同步左右大翼划水 |
| 38 | `atlantic_tarpon` | **大西洋大海鲢** | 海 | 观赏 | 180 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `AtlanticTarpon_PBR` | 银甲巡游 · 2.05 | 26-32(2x) / 14-18 / 32-36 | `FM:Tarpon` · 超大镜面银鳞(`Metallic 0.22-0.32`)、上翘大口、背鳍拉丝 |
| 39 | `pacific_halibut` | **太平洋庸鲽** | 海 | 底栖 | 150 | `dorsal` · 6500/8000 | `1024² 1:1 OPAQUE` | `PacificHalibut_PBR` | 扁体波浪 · 2.60 | 14-20 / 10-14 / 34-40(垂) | `FM:Halibut` · 菱形扁平双眼同侧、砂褐斑驳有眼侧/纯白盲侧 |
| 40 | `spotted_eagle_ray` | **斑点鹰魟** | 海 | 鳐类 | 200 | `dorsal` · 6500/8000 | `1024² 1:1 OPAQUE` | `SpottedEagleRay_PBR` | 宽翼翼拍 · 3.00 | 46-54(翼) / 10-14 / 14-20 | `FM:SpottedEagleRay` · 鸭嘴尖吻、深蓝白环斑背、纯白腹、长鞭尾 |
| 41 | `mandarin_fish` | **翘嘴鳜(鳜鱼)** | 淡 | 名鱼 | 50 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `MandarinFish_PBR` | 守位伏击 · 2.05 | 30-36(2x) / 18-22 / 30-34 | 近缘 `FM:LargemouthBass+peacock_bass` · 尖翘下颌、拱背硬棘、黑虎斑 |
| 42 | `silver_carp` | **鲢鱼** | 淡 | 名鱼 | 80 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `SilverCarp_PBR` | 中上巡游 · 1.95 | 26-32(2x) / 14-18 / 32-36 | `FM:SilverCarp` · 显著低眼位、宽银白细鳞、微翘滤食口 |
| 43 | `black_carp` | **青鱼** | 淡 | 名鱼 | 120 | `std_lat` · 4000/5000 | `2048×1024 2:1 MASK` | `BlackCarp_PBR` | 底层沉稳 · 2.25 | 26-32(2x) / 14-18 / 32-36 | `FM:BlackCarp` · 乌青大鳞、圆筒厚身、乌黑各鳍 |
| 44 | `koi` | **锦鲤** | 淡 | 观赏 | 65 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `Koi_PBR` | 优雅守位 · 2.20 | 32-38(2x) / 18-22 / 32-36 | `FM:Koi` · 红白/大正三色高饱和花纹、4实体口须、舒展白胸鳍 |
| 45 | `discus` | **七彩神仙鱼** | 淡 | 观赏 | 18 | `std_lat` · 4000/5000 | `1024×512 2:1 MASK` | `Discus_PBR` | 盘鱼悬停 · 2.15 | 36-42(2x) / 18-24 / 22-26 | 近缘 `FM:FlameAngelfish+bluegill` · 正圆盘体、青绿波纹红眼、长腹鳍丝 |
| 46 | `electric_eel` | **电鳗** | 淡 | 奇观 | 180 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `ElectricEel_PBR` | 长臀波浪 · 2.40 | 24-30(2x) / — / 38-44(波) | `FM:ElectricEel` · 无背无腹鳍、通腹长臀鳍波浪、橙黄咽喉、无鳞湿皮 |
| 47 | `redtail_catfish` | **红尾鲶** | 淡 | 奇观 | 110 | `std_lat` · 4000/5000 | `2048×1024 2:1 MASK` | `RedtailCatfish_PBR` | 长体底栖 · 2.50 | 28-34(2x) / 14-18 / 36-40 | 近缘 `FM:ChannelCatfish+Piraiba` · 黑背白腹艳红尾、6长须、无鳞湿皮 |
| 48 | `amur_sturgeon` | **施氏鲟** | 淡 | 奇观 | 180 | `std_lat` · 6500/8000 | `2048×1024 2:1 MASK` | `AmurSturgeon_PBR` | 歪尾底栖 · 2.60 | 14-20 / 10-14 / 32-36 | `FM:AmurSturgeon` · 5列硬骨板、尖吻、下位口与4吻须、鲨鱼式歪尾 |
| 49 | `murray_cod` | **墨瑞鳕** | 淡 | 名鱼 | 110 | `std_lat` · 4000/5000 | `2048×1024 2:1 MASK` | `MurrayCod_PBR` | 重型守位 · 2.30 | 30-36(2x) / 16-22 / 30-34 | 近缘 `FM:GiantGrouper+LargemouthBass` · 宽头厚身、墨绿大理石网纹、白边圆尾 |

---

## 三、最终交付物要求（全部 49 种完成后统一交审）

1. **工作区目录**：`work/expansion-80-20261129/<species>/`，每条包含 `fish.blend`、`<species>.glb`、`motion.json`、`cold-export.json`、`swim-evidence.md`、`comparison.jpg`（含正/俯/仰/闭口vs张口）、`underwater-comparison.jpg`（真实 `current_exhibit.tscn` 同框实拍）、`qa/gate_report.json`。
2. **合并实机审查器**：将新 49 种与既有 31 种合并接入 `work/all-swimmers-review-20261128/`（升级为 **80 物种实机总览**）并附一份 `rework/80种扩充复审汇总.md` + `metrics.json`（逐条列明 `tris`、`has_tangent`、`safe_material_name`、`eye_dome_h_over_r`、`free_fin_contact_peak`、`pec/pelv/tail_ptp_deg`、`period_s`、`cold_export_sha256`）。
3. **装载纪律**：等终审全部通过后，再统一按 `README-HANDOFF-GPT-ASTRA-6.2.md` 第六节 6 步正式装载进 `projects/fishing-2d`、更新 LOD 与 `fish-lod.res` 并提交推送。

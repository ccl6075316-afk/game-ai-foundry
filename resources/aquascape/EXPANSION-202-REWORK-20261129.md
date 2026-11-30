# 造景扩充（102 → 202）返修与补齐指令书

日期：2026-11-29  
依据文档：[EXPANSION-202-PLAN.md](EXPANSION-202-PLAN.md) · [expansion-202-backlog.json](expansion-202-backlog.json) · [geometry-budgets.json](geometry-budgets.json) · [production-sop.md](../skills/aquascape-production/references/production-sop.md)  
审查对象：[work/aquascape-expansion-202/batch-1](../../work/aquascape-expansion-202/batch-1/HANDOFF.md)（27 件）· [work/aquascape-expansion-202/remaining](../../work/aquascape-expansion-202/remaining/HANDOFF.md)（72 件）· [work/sop-trial-reef_stepped_buttress-20261128](../../work/sop-trial-reef_stepped_buttress-20261128)（1 件）

---

## 0. 执行原则与冻结范围（必读）

1. **只改本清单列出的对象，严禁无故重跑已通过初审的约 78 件资产**。
   - Batch 4 全部 16 件人文摆件/人工鱼礁、Batch 3 全部六面礁石/地貌（含太湖石、黄龙石拱峰、双跨礁桥）、以及未列名的淡水水草与海草均已通过初审，保持当前 `.glb` / `.blend` 字节不变。
2. **所有硬门禁不得退化**：
   - 闭合流形：`open_edges = 0`、`nonmanifold_edges = 0`；单网格、单表面、无骨骼（`skins = 0`）。
   - 完整实例面数严格低于 `geometry-budgets.json` 对应 `budget_type` 的 `hard_limit`，**严禁静默升档**。
   - 像素质感红线：`minFilter = 9728`、`magFilter = 9728`、`Roughness = 1.0`、`Metallic = 0.0`、内嵌无 mipmap、无额外 PBR 贴图；**严禁套用鱼类 PBR 的 Catmull-Clark 圆润细分或线性平滑重烘**。
   - 动态件须维持 `RootedCurrent`（float32 `COLOR_0` + `TEXCOORD_1`，并在 Godot 4.7.1 实测开启有位移、关闭零漂移）。
   - 每件修改后必须同步重新打包可编辑 `.blend` 并冷开复核。
3. **本轮仅在 `work/` 返修并准备入库补丁，未获复审确认前不要擅自部署覆盖正式游戏资产或 commit/push**（第 3 节的 `ShellInterior.gd` 锚点补丁可在工作区验证或单独提交补丁说明，待验收统一合入）。

---

## 1. 必改清单（P0 / P1，共 15 件）

### A 组 · 机械脚手架 / 铁丝网感重构（P0，2 件）

#### A1. `red_mangrove_root_wall`（红树密根岸壁）
- **当前目录**：`work/aquascape-expansion-202/batch-1/hardscape/red_mangrove_root_wall/`（`budget_type: wood`，硬上限 `< 1200`）
- **当前问题**：灰模是完全笔直的木棍挂在一条笔直横梁上的 **A 字形脚手架**，缺乏红树支柱根自然的弧形弯曲、粗细分叉与有机交错感。
- **修改要求**：
  - 放弃当前笔直横梁 + 等距直杆骨架；改为 **非对称高低起伏的有机岸根主干（带粗细变化与自然弯折）**，从主干不同高度向斜前方与下方**弧形外拱（prop-root arch）**分出主根与次级支根，根柱间距、粗细、曲率全部错落变化。
  - 保留真实穿洞（鱼可穿过根隙，保持 `aperture` 射线与内壁厚度校验通过），尽量用足 950–1150 面预算表达弧度，不要再做笔直棱杆。
  - 贴图继续使用已审像素树皮/湿润青苔供体，保证根柱表面纹理连续无明显条状拉伸。
- **验收判据**：八方向灰模中不再出现水平直梁或等距直栅栏；正/斜视呈现自然弧拱红树根墙轮廓；穿洞检验通过。

#### A2. `hanging_root_curtain`（垂吊岸根幕）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/hanging_root_curtain/`（`budget_type: wood`，硬上限 `< 1200`）
- **当前问题**：灰模是一圈规则方框顶环下垂着**周期重复的菱形交叉网（像竹篮/铁丝网）**，完全没有自然水岸树根垂落、分叉、疏密交错的垂帘感。
- **修改要求**：
  - 彻底取消规则 `X` 形网格交叉拓扑。顶部改为不规则有机岸边根盘/树桩基部（略宽厚，贴合水面下缘）；向下垂出 **8–14 束粗细不一、长短错落、自然微弯且向下逐渐变细分叉的自由垂根**（主根粗、末端分出细须，允许少量自然缠绕，但绝不做规则菱形网格）。
  - 顶部对齐 `local_bounds.end.y` 方便 `top_hang` 挂点贴合水面下 4mm；下部根尖高低参差，避免齐平截断。
- **验收判据**：正/背/侧/斜灰模无规则网格或重复几何节段，呈现自然有机垂根幕轮廓；在 Godot 展缸中顶部贴水面自然垂落。

---

### B 组 · 淘汰「十边形光溜饼干墩 + 平面贴片」模板（P0，5 件）

> **共性根因**：以下 5 件在 `work/aquascape-expansion-202/remaining/organisms/` 下共用几乎同一套光滑十边形低面圆墩底座，表面只粘了几片薄扁多边形，导致灰模像「光滑面包/饼干」，与同批高水准六面礁石画风格格不入。**必须重构底座为不规则折面礁石，并为珊瑚/管虫建立真实立体形态。**

#### B1. `green_star_polyps_mat`（荧光绿草皮珊瑚毯）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/green_star_polyps_mat/`（`broadleaf_plant`，硬上限 `< 1000`，动态 `RootedCurrent`）
- **当前问题**：光滑十边形紫色圆墩上平贴十几颗**平面纸片星星**，侧视像扁平忍者飞镖，完全不是草皮珊瑚（*Pachyclavularia*）直立摇曳的荧光绿毛绒星状触手毯。
- **修改要求**：
  - 紫色匍匐匍茎基岩改为**低矮起伏的不规则折面活石块**（不要光滑多边形饼干）。
  - 表面改为 **大量高密度、错落朝上/微斜伸展的立体簇状水螅体/星状触手片**（可复用高清晰分离星状触手簇 RGBA 贴图，用 `MASK 0.5` + 多角度交错弯曲双面叶壳，仿 `build_rooted_plant.py` 思路！），在 1000 面预算内做出茂密蓬松的绿毯轮廓。
  - `RootedCurrent` 仅驱动绿色水螅体随水流轻轻摆动，紫色基岩部分严格钉死（`flow_weight = 0`）。
- **验收判据**：侧视与斜视能看到茂密立体的荧光绿草皮绒毛轮廓，而非平坦圆墩上贴几颗平面星；展缸水流测试下基岩静止、绿色草皮有明显像素摆动。

#### B2. `christmas_tree_worm_rock`（圣诞树管虫礁块）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/christmas_tree_worm_rock/`（`rock`，硬上限 `< 600`）
- **当前问题**：底座是光滑十边形面包块且正面贴图出现明显像素网格重复；顶面管虫呈尖锐折纸锯齿条，比例过小且缺少标志性「双层圣诞树羽毛螺旋塔」剪影。
- **修改要求**：
  - 底座改走与 Batch 3 同等级的**六面像素活石/滨珊瑚块折面地形**（利用已有 `front/right/rear/left/top/bottom.png` 正确投影，彻底消除正面平铺重复网格）。
  - 管虫改为 **3–5 组错落分布在礁石顶面与前坡的立体双锥螺旋羽冠**（每个羽冠至少有 2–3 层由宽收窄的塔状轮廓，颜色红/黄/蓝鲜明，略微加大尺寸让展缸中距一眼可辨），底座与羽冠总面数控制在 540–590 面内。
- **验收判据**：灰模底座呈自然折面活石而非规则十边形面包；无贴图网格重复；羽冠剪影清晰可辨圣诞树锥塔形态。

#### B3. `zoanthid_garden_rock`（拼色纽扣珊瑚群）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/zoanthid_garden_rock/`（`rock`，硬上限 `< 600`）
- **当前问题**：底座为光滑十边形饼干，侧壁几乎是垂直平滑折面贴图，纽扣盘仅在顶部做了一小片浅浮雕六角块。
- **修改要求**：
  - 用不规则起伏的六面像素活石块替代光滑圆墩，使**整块礁石从侧面和斜上方看都有天然礁岩凹凸轮廓**。
  - 在礁石顶面及前侧斜面做出**成群高低错落、带短柱茎或圆盘凸起体积的拼色纽扣群落**（不要只在平顶撒几片薄六边形），充分利用 `600` 面预算（550–590 面）。
- **验收判据**：灰模侧面/底面不再呈现规则十边形饼干轮廓；正面/斜视可看出高低起伏的纽扣盘体积簇。

#### B4. `mushroom_coral_cluster`（彩菇珊瑚贴石群）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/mushroom_coral_cluster/`（`rock`，硬上限 `< 600`）
- **当前问题**：同款十边形饼干底胚，顶面菇片过薄且紧贴成平面，缺少圆润波浪边缘与叠瓦状立体层次。
- **修改要求**：
  - 替换光滑十边形底胚为不规则折面礁石块。
  - 彩菇珊瑚（*Discosoma / Rhodactis*）做成 **7–11 枚大小错落、边缘微翘波浪、呈叠瓦状斜向包覆在礁石顶面与前侧的肉质圆盘**（每枚盘体略带厚度与中心微凹，相互部分遮挡产生丰富立体层次）。
- **验收判据**：灰模可见明显的叠瓦状圆盘层次与不规则基岩，不再是光滑圆墩。

#### B5. `sun_coral_overhang`（亮橙太阳花珊瑚）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/sun_coral_overhang/`（`rock`，硬上限 `< 600`）
- **当前问题**：同款圆墩底胚，没有体现名称要求的 `overhang`（悬挑岩檐/斜坡丛生感），花萼突起生硬且贴图侧面拉伸明显。
- **修改要求**：
  - 基岩改为带**前倾悬挑或阶梯斜坡**的不规则深色礁岩体（呼应 `overhang` 命名，避免对称圆面包）。
  - 亮橙/明黄太阳花水螅体（*Tubastraea*）改为**从基岩前坡与檐面放射状伸出的管状花萼群 + 盛开菊花状花盘**，使正面与斜视能清楚看到花萼管与花盘体积。
- **验收判据**：灰模呈现非对称悬挑礁岩 + 放射簇生花萼形态，无侧面明显贴图拉伸。

---

### C 组 · 刚性程序化枝管 / 触手重构（P0 / P1，4 件）

#### C1. `torch_coral_colony`（金头火柴头珊瑚）& C2. `hammer_coral_branch`（荧光绿榔头珊瑚）
- **当前目录**：
  - `work/aquascape-expansion-202/remaining/organisms/torch_coral_colony/`（`broadleaf_plant`，硬上限 `< 1000`，动态 `RootedCurrent`）
  - `work/aquascape-expansion-202/remaining/organisms/hammer_coral_branch/`（`broadleaf_plant`，硬上限 `< 1000`，动态 `RootedCurrent`）
- **当前问题**：两者俯视灰模均为**严格对称的五角星硬直管道骨架**；触手极少且呈粗硬直棍/棱角小块，完全没有 LPS 珊瑚「饱满浓密、柔软飘逸触手头遮盖大部分钙化枝骨」的标志性观感。
- **修改要求**：
  - **打破五角星对称**：下方钙化珊瑚枝改为 **3–5 根长短、倾角、方位均不对称的自然分叉粗枝**（控制在 ~200–250 面，底部固定 `flow_weight = 0`）。
  - **饱满肉质触手头（核心升级）**：
    - `torch_coral_colony`：每个枝头顶部改为 **浓密蓬松的放射状长触手束**（采用多向弯曲 `MASK 0.5` 高清像素触手簇叶壳 + 少量核心立体软触手混合，让深紫褐触手体 + 亮金圆球尖端在任意角度看起来都饱满柔和、不再露出一根根死板棱棍）。
    - `hammer_coral_branch`：每个枝头顶部改为 **饱满簇拥的荧光绿肾形/T 形榔头肉质头冠**（密集重叠形成丰满花球感，不再像光秃分叉树枝上粘几块稀疏方块）。
  - `RootedCurrent` 仅让触手/肉质头冠柔和水流摆动，钙化骨骼枝干保持静止。
- **验收判据**：俯视/正视灰模不再出现规则五角星硬骨架；展缸中呈饱满柔美的高饱和 LPS 焦点珊瑚效果，且水流摆动自然、枝骨不飘。

#### C3. `tube_anemone_cluster`（沙栖管海葵）
- **当前目录**：`work/aquascape-expansion-202/batch-1/ribbons/tube_anemone_cluster/`（`broadleaf_plant`，硬上限 `< 1000`，动态 `RootedCurrent`）
- **当前问题**：两根笔直生硬的 V 字圆筒粘在一起，侧面有明显水平条纹镜像拼缝；顶部触须呈僵硬放射状针刺，像海胆而非柔软下垂飘逸的管海葵流苏。
- **修改要求**：
  - 沙管主体改为 **1 主 1 副（或 2–3 根高低粗细不同）略带自然弯曲、底部埋沙渐粗的不规则泥沙管**，重展无缝柱面 UV（避免左右视图出现镜像接缝），顶部做出真实管口内凹边缘。
  - 触须改为 **内外双层柔软飘逸曲线**（外圈长触须自然弧形外展微垂、内圈短触须环绕口盘，可用弯曲丝带或 `MASK 0.5` 多簇细腻像素触须帘结合，彻底消除直针海胆感）。
- **验收判据**：管身无缝且姿态自然有高低差；触须呈柔顺弧形流苏冠而非硬直尖刺；水流摆动流畅。

#### C4. `sea_grapes_caulerpa`（海葡萄蕨藻丛）
- **当前目录**：`work/aquascape-expansion-202/batch-1/ribbons/sea_grapes_caulerpa/`（`broadleaf_plant`，硬上限 `< 1000`，动态 `RootedCurrent`）
- **当前问题**：粗硬直杆旁零星贴着尖锐棱角菱形小方块，像绿色仙人掌而非圆润密集群聚的「海葡萄」串珠（*Caulerpa lentillifera*）。
- **修改要求**：
  - 底部匍匐茎（stolon）自然贴地起伏，向上长出 **7–11 支高低错落、微微弧弯的串珠藻穗**。
  - 藻穗不要用粗杆贴零碎菱角块——改为 **原生高清晰分离海葡萄串像素图（`MASK 0.5`）构建的十字/三面交错弯曲饱满穗体**（类似 `build_rooted_plant.py` 宽叶/茂密茎草方法，或低面葫芦串包络 + 高密度圆润葡萄串像素贴图），确保 512→1024+ 清晰像素呈现出晶莹圆润的密集绿葡萄串，彻底摆脱低面尖角块感。
- **验收判据**：正/侧/斜视一眼可辨圆润密集的串状海葡萄，不再像棱角仙人掌；图集清晰无糊块。

---

### D 组 · 几何简陋修复 & 3 种根茎水草布局加密（P1，4 件）

#### D1. `seed_pod_botanical_cluster`（莲蓬与枯果壳原生丛）
- **当前目录**：`work/aquascape-expansion-202/remaining/organisms/seed_pod_botanical_cluster/`（`gravel`，硬上限 `< 300`）
- **当前问题**：灰模中莲蓬像插在细牙签上的薄扁飞碟，左下角甚至是一块**纯四方形平板菱片**，四件彼此悬空分离，极像临时占位块。
- **修改要求**：
  - 在 `< 300` 面预算下做减法提质：聚焦 **3 件有真实饱满体积且自然聚拢贴地的原生黑水果壳**（例如：1 个倒伏斜靠的大莲蓬 + 1 个小莲蓬，莲蓬须有真实的倒锥杯身而非薄圆片+牙签；1 个微张开裂的立体椭圆/杯状佛塔果壳或枯叶卷，**严禁出现纯四边形平板**）。
  - 所有果壳直接稳稳落底并相互轻微倚靠成自然小堆，不能悬空平衡在细杆尖上。
- **验收判据**：灰模无四边形平板、无牙签撑飞碟感；所有部件自然着地聚拢，面数严格 `< 300`。

#### D2–D4. 3 种根茎水草布局加密与外展（仅调布局，**不重画单叶原画**）
- **涉及对象与目录**：
  - `anubias_coffeefolia`（咖啡大榕）：`work/aquascape-expansion-202/remaining/plants/anubias_coffeefolia/plant-layout.json`（当前 716 / 1000）
  - `anubias_lanceolata`（细叶大水榕）：`work/aquascape-expansion-202/remaining/plants/anubias_lanceolata/plant-layout.json`（当前 828 / 1000）
  - `bucephalandra_brownie_ghost`（幽灵辣椒榕）：`work/aquascape-expansion-202/remaining/plants/bucephalandra_brownie_ghost/plant-layout.json`（当前 884 / 1000）
- **当前问题**：这三件的单叶像素纹理非常优秀，但 3D 排布太稀疏且叶片几乎笔直朝上（70°–85°），导致正/俯/斜视出现大片空洞并裸露光秃横茎，不像真实水榕/辣椒榕浓密平展叠翠的附生簇。
- **修改要求**：
  - **完全复用现有已审单叶图集**，仅修改各自的 `plant-layout.json` 并用 `build_rooted_plant.py` + `blender_rooted_plant.py` 重新生成：
    - 加密叶片分布（充分利用 900–980 面预算，减少单叶冗余分段即可多放 4–8 片叶，形成饱满紧凑的叶丛遮盖大部分根茎）。
    - **显著降低外层与中层叶片仰角（调整至约 25°–55° 外展微拱，中心新叶 55°–70°）**，加入合理的叶面自然俯仰/翻卷角变化，避免叶片像栅栏一样直插天际。
    - 让叶片沿根茎分双排错落着生并向四周放射遮盖，俯视看呈茂密自然叶冠。
- **验收判据**：俯视与 45° 斜视不再看到大片稀疏空隙与光秃横杆，叶片层叠饱满自然，同时总面数仍严格 `< 1000`、`RootedCurrent` 校验通过。

---

## 2. 可选润色清单（P2，7 件，视排期顺手提升）

若时间充裕，建议按以下清单顺手打磨（不影响 P0/P1 优先级）：
1. **`bubble_tip_anemone_rose` / `bubble_tip_anemone_green` / `magnificent_anemone`**（`batch-1/ribbons/`）：增加触手自然弯度与疏密层次（弱化棱柱硬杆感），修复绿奶嘴柱底细微黑白边及公主葵紫柱侧面纵向 UV 折缝。
2. **`bull_kelp_stipe`**（`batch-1/ribbons/`）：增大并凸显顶部标志性圆球浮囊（pneumatocyst），略加粗主茎提升展缸中远景辨识度。
3. **`organ_pipe_coral`**（`remaining/organisms/`）：去掉底部像汤碗一样的托盘底座，改为扁平附着礁基 + 略微错落成束的红管群与管口小绿星水螅体。
4. **`branching_bonsai_wood`**（`remaining/organisms/`）：修平根部中央向下低过根爪的圆球（保证全部根足平稳落底），增加 Z 轴前后分枝打破俯视平面扇形感。
5. **`river_cobble_cluster`**（`remaining/rocks/`）：在 `< 300` 面内清理卵石俯视投影暗边接缝，使河卵石圆润过渡更自然。

---

## 3. 入库集成前必补的 3 项工程缺口

1. **补齐第 100 件 `reef_stepped_buttress`（海蚀阶梯礁）**：
   - 当前 `batch-1/candidate-catalog.json`（27 件）+ `remaining/candidate-catalog.json`（72 件）合计仅 **99 件**；第 100 件 `reef_stepped_buttress` 仍在 `work/sop-trial-reef_stepped_buttress-20261128/`（556 面、闭合流形、2048 像素已验证合格）。
   - 请将其纳入总候选目录（或统一合并生成 100 件总 `candidate-catalog.json`），核对 `102 + 100 = 202` 且零 ID 冲突。
2. **补齐 `top_hang` 顶部垂吊挂点支持**：
   - `hanging_root_curtain` 在 `expansion-202-backlog.json` 和 `remaining/candidate-catalog.json` 中的字段为 `"placement_anchor": "top_hang"`。
   - 游戏代码 `projects/fishing-2d/game/scripts/aquarium/tank_design/ShellInterior.gd` 第 89–92 行的 `prop_anchor_y()` 目前只判断 `== "water_surface"`：
     ```gdscript
     static func prop_anchor_y(id: String, uv: Vector2, bed: Dictionary, height: float, basis: Basis, local_bounds: AABB) -> float:
         if assets()[id].get("placement_anchor") in ["water_surface", "top_hang"]:
             return waterline(height) - .004 - (Transform3D(basis, Vector3.ZERO) * local_bounds).end.y
         return floor_y(uv,bed,height)
     ```
   - 请补上 `"top_hang"` 分支并在 Godot 4.7.1 实机摆放/保存/回读测试中验证 `hanging_root_curtain` 无需手动 `lift_m` 即可自动倒挂于水面下 4mm，且 `prop_fits()` 边界判定通过。
3. **补全静态资产目录的 `triangles` 元数据**：
   - 当前两份 `candidate-catalog.json` 中，动态植物均记录了整型 `triangles`，但全部静态岩体、沉木与摆件的 `triangles` 均为缺省/`null`。
   - 请在生成/合表脚本中从实际 GLB 读取真实三角面数并写入每个条目的 `triangles` 字段，保证 100 件元数据字段一致完整。

---

## 4. 返修完成后的复验与交付标准

全部修改完成后，请按顺序执行并输出以下交付物供复审：
1. 对每一件修改过的资产重拍 **Godot 4.7.1 八方向彩色 + 灰模（`views.webp`）与展缸图（`tank.webp` / `tank.png`）**，并生成一张 **修改前后对比拼板（`rework-before-after.webp`，含彩图与灰模对照）** 放在 `work/aquascape-expansion-202/` 下。
2. 重跑对应批次的冷开 `.blend`、`check_candidates.py`、`close_batch.py` 与 `validate_scenery_budget.py`，刷新 `batch.validation.json`、`budget.validation.json`、`visual.validation.json`、`candidate-catalog.json` 与总览图（`marine-plants.webp` / `anemones-and-estuary.webp` / `batch-2.webp` / `batch-3.webp` / `batch-4.webp`）。
3. 核对总候选数 = **100 件**（含 `reef_stepped_buttress`）、所有静态条目 `triangles` 非空、`hanging_root_curtain` 的 `top_hang` 实机摆放回读通过。
4. 在 `work/aquascape-expansion-202/` 输出简明返修记录（列出每件改前/改后面数、SHA、关键修改点与未改项冻结确认），**等待人工复审通过后再统一部署入库并提交推送**。

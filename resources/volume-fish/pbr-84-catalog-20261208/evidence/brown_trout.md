# Brown Trout (*Salmo trutta*, 褐鳟) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Salmo trutta*（鲑科 Salmonidae，冷水性溪流与湖泊掠食性鲑鳟鱼）
- **常见体长**：`30–65 cm`
- **推进分类**：**亚鲹科型（Subcarangiform-Salmonid）**

## 2. 实证速度、摆频与守位能力
- **日常巡航与泳道实证**：Tudorache et al. (2008) 与 Liao (2007 *Phil. Trans. R. Soc. B*) 表明褐鳟常规游速 `0.6–1.4 BL/s`，临界游速 `U_crit ≈ 3.5–4.5 BL/s`，捕食突击爆发 `7.5 BL/s`。
- **能否守位及条件**：**极强（`can_station_hold = true`，`river_boulder_current_hold`）**。典型的溪流砾石后方“定点守流捕食者”，通过调整尾摆与胸鳍下压角度在湍急水流中保持极低能耗驻留。
- **呼吸与常态嘴型**：**颊泵呼吸（`buccal_pump`）**，巡航常态近闭（`0.7°`）+ 节律抽吸（`+3.0°`）。

## 3. 动画参数映射（SOP v2.3）
- 周期 `1.80 s`（`0.56 Hz`），波长 `0.94 BL`，弯转半径 `0.98 BL`，内倾 `12°`，完整 5 态 + 四元数 `JawOpen`（`14°`）。

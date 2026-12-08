# Rainbow Trout (*Oncorhynchus mykiss*, 虹鳟) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Oncorhynchus mykiss*（鲑科 Salmonidae，鱼类流体力学与游泳运动学研究的核心模式鱼种）
- **常见体长**：`35–70 cm`
- **推进分类**：**标准亚鲹科型（Subcarangiform-Salmonid）**

## 2. 实证速度、摆频与守位能力
- **经典运动学与卡门涡街实证**：Webb (1971, 1975 *J. Exp. Biol.*)、Bainbridge (1958, 1963) 及 Liao et al. (2003 *Science*) 建立了虹鳟游动基准数据：稳态巡航 `0.7–1.5 BL/s`，步长 `0.62 BL/次`，推进波长 `λ ≈ 0.95 BL`，`U_crit ≈ 3.5–4.8 BL/s`，短时爆发 `8.0 BL/s`。
- **能否守位及条件**：**极强（`can_station_hold = true`，`karman_current_hold`）**。能在圆柱或砾石后方的卡门涡街中采用被动节能“卡门步态（Kármán gait）”长时间原地守位。
- **呼吸与常态嘴型**：**颊泵呼吸（`buccal_pump`）**，近闭（`0.7°`）+ 沉稳节律呼吸（`+3.0°`）。

## 3. 动画参数映射（SOP v2.3）
- 周期 `1.70 s`（`0.59 Hz`），波长 `0.95 BL`，弯转半径 `0.98 BL`，内倾 `12°`，完整 5 态 + 四元数 `JawOpen`（`14°`）。

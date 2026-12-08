# Black Seabream (*Acanthopagrus schlegelii*, 黑鲷) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Acanthopagrus schlegelii*（鲷科 Sparidae，近岸礁区、港湾及河口咸淡水广盐鱼类）
- **常见体长**：成鱼 `25–50 cm`
- **推进分类**：**亚鲹科型（Subcarangiform-Sparid）** + 活跃胸鳍操舵

## 2. 实证速度、摆频与守位能力
- **日常巡航与临界游速**：日常巡航 `0.4–1.0 BL/s`；泳道实测 `U_crit ≈ 3.5–4.8 BL/s`（Yan et al. 2012 *Aquac. Res.*；Lin et al. 2015），受惊或抢食爆发可达 `5.5 BL/s`。
- **步长与推进波**：步长 `0.57 BL/次`，推进波长 `λ ≈ 0.95 BL`，侧扁高体躯干让转向灵活度优于纺锤型远洋鱼（最小紧转半径 `0.28 BL`，巡航弯转 `0.92 BL`）。
- **能否守位及条件**：**能（`can_station_hold = true`，`reef_structure_hover`）**。极善于贴近防波堤、礁壁与海草丛利用胸鳍+腹鳍平衡微调实现定点守候。
- **呼吸与常态嘴型**：**颊泵呼吸（`buccal_pump`）**，巡航基线近闭（`0.6°`），节律性微开合（`+3.2°`）。

## 3. 动画参数映射（SOP v2.3）
- 周期 `1.90 s`（`0.53 Hz`），内倾 `11°`，保留实机验收的 `JawClosed`/`JawOpen`/`JawWide`（`10°`）并锚定真闭口姿态。

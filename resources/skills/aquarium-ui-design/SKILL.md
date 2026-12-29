---
name: aquarium-ui-design
description: Project-wide Godot 4 UI/UX design system for 蔚蓝水族馆, combining Two Point Museum tactile card craft, dual Light/Dark skinning ("黑白换肤"), and strict anti-pattern rules inspired by pbakaus/impeccable and Game UI Database. Read before creating or modifying ANY Godot UI screen, HUD panel, drawer, modal, card, or inspector.
---

# 蔚蓝水族馆 — 游戏 UI 设计规范与反模式门禁（v1.0）

> **美术定位**：**Two Point Museum（双点博物馆）系 · 轻快触感卡片风**，原生支持 **浅暖瓷白（Light）⇄ 深海黑曜（Dark）** 双皮肤无缝切换。
> **核心理念**：界面必须像一款商业模拟经营游戏（触感清晰、图形优先、主次分明、轻松耐看），绝不能像企业后台 SaaS 表单或引擎调试器。

---

## 一、8 条强制红线（Anti-Pattern Gate，违者直接打回）

参考 `pbakaus/impeccable` 机械反模式规范与《双点博物馆》《动物园之星》《巨型水族馆》商业标准：

1. **严禁 `✕ 关闭` / `✕ 关闭 (Esc)` 冗余按钮**：
   - 全游戏所有弹窗、抽屉、悬浮卡、检视卡的关闭控件**必须唯一**：右上角 **`30×30` 或 `32×32` 圆形纯图标 `✕` 按钮**（调用 `HallUiWidgets.make_close_btn(...)`），快捷键提示只放 `tooltip_text`（如 `"关闭 (Esc)"`）。
   - 严禁在同一按钮内混排 `✕` 和 `关闭`，严禁各页面自创 `收起` / `关闭` / `返回大厅` 杂乱退场方式。
2. **严禁 `side-stripe-border`（卡片左侧彩色竖条）**：
   - 禁止在 KPI 卡、列表项、任务卡左侧加 3–4px 彩色竖条（典型 AI 后台模板味）。改用**柔和圆角底板层级 + 圆形/圆角图标徽章 + 粗体数值**表达分类与重点。
3. **严禁 `chip-soup`（胶囊标签汤）**：
   - 单张卡片/单行内最多允许 **1~2 个语义胶囊**（例如健康状态或展缸位置）；其他次要数值用**「矢量图标 + 紧凑数值」**直接排成干净的指标列，绝不把 5~7 个带框小胶囊糊成一团。
4. **严禁 3 套图标混用（禁系统 Emoji、禁锯齿像素图标）**：
   - 新 UI 和改造页面**统一使用 `HallVectorIcons.gd` 矢量 SVG 图标**（高 DPI 光栅化 + 线性抗锯齿），严禁在按钮/标题/指标里继续塞 `💰☀🐟🧪` 系统原生 Emoji，也严禁在平滑圆角卡片里混用 `NEAREST` 锯齿 16×16 像素图。
5. **严禁原生 `Tree` 控件或空格硬拼对齐充当玩家列表**：
   - 玩家名册（鱼类、展缸、游客、员工）必须使用**可视化卡片/表行**（缩略图/头像 + 粗体主标题 + 进度条 + 清晰操作按钮），严禁用 Godot `Tree` 当主视图，严禁用 `"健康     100"` 多空格凑对齐。
6. **严禁纯白 `#FFFFFF` 与纯黑 `#000000`**：
   - Light 皮肤底板用微带海洋冷暖平衡的**暖瓷白**（主面 `#F7FAFD`、次面 `#EDF3F9`、凹槽 `#E2ECF6`）；Dark 皮肤用**深海黑曜**（主面 `#141C27`、次面 `#1D2837`、凹槽 `#263549`），让高饱和主题色和 3D 水体自然跳出。
7. **严禁扁平细体一字排开**：
   - 必须使用 `HallInterfaceStyle.bold_font()` / `semibold_font()` / `ui_font()` 拉开字重层级：主标题 `16–18px Bold`、KPI 大数字 `18–22px Bold`、卡片主标题 `13–14px SemiBold`、正文/次要信息 `11–12px Regular`。
8. **双皮肤强制同验**：
   - 任何面板改动必须在 **Light** 和 **Dark** 两套皮肤下同时截图核对：文字对比度 ≥ 4.5:1、选中态明确、按钮 hover/pressed 有触感反馈、无裁切溢出。

---

## 二、Two Point Museum 触感卡片 Design Tokens（黑白双肤通用）

所有颜色从 `HallInterfaceStyle.pal()` 读取，严禁在业务脚本里硬编码 `Color("#e9dec8")` 等孤立旧色值：

| 层级 | 语义 | Light（暖瓷白） | Dark（深海黑曜） | 圆角 / 立体感 |
| :--- | :--- | :--- | :--- | :--- |
| L0 遮罩 | 模态暗幕 | `rgba(9, 22, 38, 0.42)` | `rgba(4, 10, 18, 0.62)` | — |
| L1 窗体 | 悬浮窗/抽屉底板 | `#F7FAFD` (98%) | `#141C27` (97%) | `r=18`, 底边 `3px` 触感厚边 + 柔和投影 |
| L2 卡片 | 列表项/KPI 卡 | `#FFFFFF` / `#EDF3F9` | `#1C2736` | `r=14`, `1px` 细描边 + `2px` 触感底边 |
| L3 凹槽 | 缩略图框/搜索框/进度底槽 | `#E4EEF7` | `#243347` | `r=10–12` |
| 主色 | 选中/导航/确认 | `#1677E8` | `#3B9EFF` | 选中高亮白字 + 饱和底边 |
| CTA 强调 | 核心正向行动（观察/出海/建造） | `#FF6E42` | `#FF7D54` | 饱满触感圆角按钮 |
| 语义色 | 健康/盈利 · 预警 · 危险 | `#16A34A` · `#E89611` · `#E5484D` | `#2BD47C` · `#FBBF24` · `#F45D68` | 仅用于关键指标与状态，不铺满整屏 |

---

## 三、标准原子组件调用表

- **统一关闭按钮**：`HallUiWidgets.make_close_btn(parent, callback, tooltip)`（右上角圆形纯 SVG `✕`，自动随 Light/Dark 换肤）
- **矢量 SVG 图标**：`HallVectorIcons.get_icon(icon_name, color, size_px)`（如 `"close"`, `"fish"`, `"tank"`, `"heart"`, `"locate"`, `"observe"`, `"search"`, `"school"`, `"move"`, `"sell"`, `"alert"`, `"boat"`, `"research"`）
- **粗体/半粗体字体**：`HallInterfaceStyle.bold_font()`、`HallInterfaceStyle.semibold_font()`
- **分段/KPI/计量条**：`HallUiWidgets.make_kpi_tile(...)`（无左竖条）、`HallUiWidgets.make_meter_row(...)`、`HallUiWidgets.make_pill_badge(...)`（单卡最多 1~2 枚）
- **弹窗顶栏规范**：左侧「圆形主题色 SVG 图标徽章 + 粗体主标题 + 简短副标或关键指标」，右侧「最多 1 个辅助跳转按钮 + 唯一圆形 `✕` 按钮」。

---

## 四、交付前自检清单（4 步）

1. 检查是否残留 `✕ 关闭`、`收起` 纯文字退场、系统 Emoji 或锯齿像素图。
2. 检查卡片是否干净无左竖条、单行胶囊 ≤ 2 个、列表行有可视化缩略图或进度条。
3. 切换 **浅色 (`light`)** 与 **深色 (`dark`)** 实机截图对比，确认对比度与层级一致。
4. 按 `Esc` 能否可靠关闭当前弹窗/抽屉，且鼠标悬浮所有纯图标按钮时都有清晰的中文 Tooltip。

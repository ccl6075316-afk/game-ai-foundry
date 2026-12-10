# 《动物园之星 2》全量代码与 GPU 着色器补充包（2026-12-10）

本包是 2026-11-25 归档 `Hall-management-20261125-43dc3593...zip` 的增量补充，补齐了前次仅聚焦“场馆建设与经营”时未提取/未反编译的**全部非纯美术代码、GPU 着色器、前端 UI、动物/渲染/物理/地形配置及原生 C++ 伪代码**。

## 目录结构与阅读入口

1. **`shaders/`（GPU 着色器 & 水体着色器 & VFXGraph）**
   - 来自 `Win64/Effects/Effects_Final_Win64_SM60.arc`（1871 个 SM6.0 DXIL 着色器）和 `VFXGraph_Final_Win64_SM60.arc`（8 个）。
   - 共 **1879/1879** 个着色器全部通过 `dxcompiler.dll` 反汇编为纯文本 `.dxil.ll`（0 失败）。
   - 先看 `shaders/shader-water-index.tsv`（水体/焦散/体积光/水下/玻璃重点索引，1007 条）和 `shaders/effects-water-metadata.tsv`，全局查 `shaders/shader-index.tsv`。

2. **`ovl-supplement/`（全部剩余非纯美术 OVL 配置、渲染参数与 UI 前端）**
   - 覆盖前次未提取的全部非纯美术类型（共处理 442 个 OVL、4547 个条目）：
     - 渲染/水体/焦散/LOD：`frenderdirectionalcaustics`、`frendervolumetrics`、`frenderlodspec`、`frenderfeatureset`、`renderparameters`、`renderparametercurves`、`lakeautopaint`、水体相关 `fgm` 参数等。
     - 前端 UI：`ppuipkg`（Coherent UI 前端包，已自动解包非图片文本文件 20 个）。
     - 动物与状态机：`specieslocomotiondata`、`speciesanimdata`、`speciesenrichmentdata`、`motiongraph`、`motiongraphvars`、`xmogvargraph`、`bakedanimtree`。
     - 导航/物理/粒子/轨道/地形/音频逻辑：`navigationworldres`、`physicssurfacesxmlres`、`particleeffect`、`trackelement`、`autopaint`、`dynamicaudioeventdefinitions` 等。
   - Cobra 工具暂未内置结构体的条目已以 `.fields.json` 保存完整内存块、指针引用和可读字符串。

3. **`native-pseudocode-supplement/`（原生 C++ 伪代码补全）**
   - 在前次已反编译的 1248 个经营/建设函数基础上，补充反编译了 **1587/2114** 个原生函数（涵盖水体/流体、渲染/着色器/LOD/性能、游客补漏与通用 AI/寻路、动物游动/水族馆、物理碰撞、存档/网络）。
   - 先看 `native-pseudocode-supplement/pseudocode-index.tsv` 按分类和字符串引用定位对应的 `<RVA>.c` 文件。

4. **校验文件**
   - `coverage.json`：完整覆盖统计。
   - `SHA256SUMS.tsv`：包内每个文件的 SHA-256 与字节数清单。

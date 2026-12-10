# ZZZ_Toon 着色器完整实现流程（v0.5.1 · Blender 5.3 原生 NPR）

本文按仓库 `zzz_toon/` 的实际源码与 `ZZZ_Toon_Core.blend` 的实际结构编写：端口数量、子组名称、四条数据链路都取自代码与实测，公式按节点连线逐项对应。旧的 v0.4.x（Goo Engine 4.4）文档口径已作废，若看到 `_ZZZ_01`~`_ZZZ_13` 命名或 `ScreenspaceInfo` / `ShaderNodeShaderInfo` 的描述，那是历史版本。

---

## 一、整体架构

### 1.1 三个节点组

| 节点组 | 输入 / 输出 | 职责 |
| --- | --- | --- |
| `ZZZ_Toon_Core` | 77 / 6 | 完整着色管线：输入归一化 → 反照率准备 → 光照与色带 → 高光 / 边缘光 / MatCap → 调色与输出 |
| `ZZZ_Toon_Maps` | 4 / 10 | 把游戏数据贴图（LightTex / OtherData / OtherData2）解包成浮点与向量 |
| `ZZZ_Toon_Outline` | 8 / 1 | 描边壳颜色：按材质 ID 取 5 槽调色板，加暗部钳制与受光动态因子 |

`ZZZ_Toon_Core` 的 6 个输出：`Shader`（材质输出）、`Color`（预览色）、`Avatar`、`AOV Normal`、`AOV Rim`、`Hair Front`（后四个供合成器做角色掩码、法线、边缘光与双层眼透）。

77 个输入按 9 个面板分组：`Surface` 10、`Shade` 16、`Specular` 13、`Rim` 4、`Face` 21、`MatCap` 3、`Grade` 4、`Emission` 2、`Stocking` 4。

### 1.2 双路合成：基底层 + 逐灯增量

5.3 的原生 NPR 节点里，`LightAccumulation` 只接收「逐灯增量」，不能承载整体底色。所以管线拆成两条并行链路，最后在 `_ZZZ53_13_OutputAOV` 相加：

- **基底层（Base）**：`T Base` → `08b` 色带 → `10b` 压暗与高光相加 → `11b` MatCap → `12b` ACES 调色 → `Emission` 本体。它不碰任何逐灯节点，因此多灯舞台不会把暗部重复叠加。
- **逐灯层（Per-Light）**：`T Body` → `08a` 色带 → `10a` 菲涅尔边缘光 → `11a` MatCap → `12a` ACES 调色 → `Lit NoEmit`。最终以 `max(0, Lit − Base) × Light Tint` 作为 `LightAccumulation` 的 `Diffuse Light`。
- **Preview 链路**：`T Preview` → `08c`，不依赖逐灯，供 `Color` 输出与 `AOV Rim` 使用。
- **Face 链路**：`T Face` → `08d`。脸的光照由 SDF / 椭球决定，所以逐灯增量还要乘 `(1 − Face Region) × Not Eye` 把它门控掉。

```mermaid
flowchart TD
    A01["01 Entry<br/>6→8"] --> A02["02 AlbedoPrep<br/>16→1"]
    A02 --> A04["04 NormalBlend<br/>2→2"]
    A01 --> A03["03 ContactShadow<br/>1→1（当前恒 0）"]
    A02 --> B05["05 BodyLighting<br/>9→5"]
    A01 --> B06["06 FaceSDF<br/>21→3"]
    A02 --> B07["07 ShadePalette<br/>5→3"]
    B05 --> B08a["08a ToonBands（T Body）"]
    B05 --> B08b["08b ToonBands（T Base）"]
    B05 --> B08c["08c ToonBands（T Preview）"]
    B06 --> B08d["08d ToonBands（T Face）"]
    B07 --> B08a
    B07 --> B08b
    B07 --> B08c
    B07 --> B08d
    B08a --> C10a["10a FresnelRim"] --> C11a["11a MatCapChrome"]
    B08b --> C10b["10b 基底压暗（Rim=0）"] --> C11b["11b MatCapChrome"]
    B08c --> PREVIEW["Color 预览 / AOV Rim"]
    C11a --> D12a["12a GradeEmission"] --> D13["13 OutputAOV<br/>17→6"]
    C11b --> D12b["12b GradeEmission"] --> D13
```

### 1.3 顶层装配

顶层只有 32 个节点：4 个彩色 `NodeFrame`（对应 4 个阶段）、4 个 `Group Input`（按阶段拆开，未连线的端口自动隐藏）、1 个 `Group Output`、4 个 `Mix`（脸/身体与基底/预览的混合）以及 **19 个 Group 实例**。13 个子组里 4 个被复用：

| 子组 | 实例数 | 实例标签 |
| --- | --- | --- |
| `_ZZZ53_01_Entry` ~ `_ZZZ53_07_ShadePalette`、`_ZZZ53_09_Specular`、`_ZZZ53_13_OutputAOV` | 各 1 | 单链路 |
| `_ZZZ53_08_ToonBands` | 4 | `08a` 逐灯 / `08b` 基底 / `08c` 预览 / `08d` 脸部 |
| `_ZZZ53_10_FresnelRim` | 2 | `10a` 逐灯（带边缘光）/ `10b` 基底（`Rim Strength = 0`） |
| `_ZZZ53_11_MatCapChrome` | 2 | `11a` 逐灯 / `11b` 基底 |
| `_ZZZ53_12_GradeEmission` | 2 | `12a` 逐灯 / `12b` 基底 |

---

## 二、贴图通道解包（`ZZZ_Toon_Maps`）

### 2.1 端口

| 输入 | 输出 |
| --- | --- |
| `Light Tex`、`Other Data`、`Other Data 2`、`Bump Scale` | `Normal`、`Shade Bias`、`AO`、`Metal`、`Spec Mask`、`Smooth`、`ID`、`MatCap Mask`、`MatCap UV`、`Emission Mask` |

### 2.2 通道定义与公式

- **LightTex**：`RG` = 切线空间法线 xy，`B` = Shade Bias。`x = 2R − 1`、`y = 2G − 1`、`z = sqrt(clamp(1 − x² − y²))`，重打包成切线法线后经 `Normal Map`（强度 = `Bump Scale`）转世界法线，再转到相机空间。`Shade Bias = (B − 0.5) × 4`。
- **OtherData**：`R` = 材质 ID（`ID`）、`G` = `Metal`、`B` = `Spec Mask`，三者直通。
- **OtherData2**：`R` = `AO`、`G` = `Smooth` 直通；`B` 同时接到 `MatCap Mask` 与 `Emission Mask`。
- **MatCap UV**：相机空间法线 `n` 映射为 `n × 0.46 + 0.5`。半径取 0.46 而不是 0.5，是为了让轮廓处法线仍落在贴图圆盘内，不出现黑色描边环。

---

## 三、核心着色四阶段（13 个子组）

端口数量为 `.blend` 实测值，实例数为顶层实际连线数。

| # | 子组 | 输入 → 输出 | 要点 |
| --- | --- | --- | --- |
| 01 | `_ZZZ53_01_Entry` | 6 → 8 | 归一化与域判别 |
| 02 | `_ZZZ53_02_AlbedoPrep` | 16 → 1 | 鼻尖线 / 提纯 / 丝袜三段 |
| 03 | `_ZZZ53_03_ContactShadow` | 2 → 1 | 近场 AO 接触阴影 |
| 04 | `_ZZZ53_04_NormalBlend` | 2 → 2 | 贴图法线与几何法线混合 |
| 05 | `_ZZZ53_05_BodyLighting` | 10 → 5 | 逐灯 + 静态两套 T |
| 06 | `_ZZZ53_06_FaceSDF` | 21 → 3 | 贴图 SDF 与 3D 椭球兜底 |
| 07 | `_ZZZ53_07_ShadePalette` | 5 → 3 | 浅影 / 深影 / 亮部溢色 |
| 08 | `_ZZZ53_08_ToonBands` | 12 → 2 | 三段色带 + 终结线 |
| 09 | `_ZZZ53_09_Specular` | 19 → 2 | 躯体金属高光与发丝高光 |
| 10 | `_ZZZ53_10_FresnelRim` | 12 → 2 | 视角菲涅尔剪影 |
| 11 | `_ZZZ53_11_MatCapChrome` | 10 → 1 | 三模式 MatCap 与镀铬 |
| 12 | `_ZZZ53_12_GradeEmission` | 9 → 2 | ACES 与自发光 |
| 13 | `_ZZZ53_13_OutputAOV` | 17 → 6 | 逐灯增量、混合模式与 AOV |

### 阶段 1 · 输入归一化与表面准备

**01 Entry**（6 → 8）：`Safe Scale = max(Model Scale, 1e-4)`；`Light Dir` / `Head Forward` / `Head Right` 归一化；`Face Light Dir` 长度 > 0.5 时用独立面部主光，否则回退到主光；`Is Face = (Domain == 1)`、`Is Eye = (Domain == 2)`、`Not Eye = 1 − Is Eye`，`Domain = 3` 为身体 / 头发。

**02 AlbedoPrep**（16 → 1）：三个串联小段。
1. **鼻尖线门控**：`Up = normalize(Head Right × Head Forward)`；`d_u = Incoming · Up`，`pitch = smoothstep(clamp(0.85 − d_u), 0, 0.75)` 在 `Nose Down`（0.62）与 `Nose Front`（0.92）之间插值出视线阈值 `thr`；`seen = smoothstep(d_f − thr, 0, 0.02)`；`mask = clamp(seen − Nose Alpha) × Nose Line × Is Face`。
2. **非皮肤提纯**：`L = Base Color · (0.2126, 0.7152, 0.0722)`，`γ = 1.4375 + 0.2875 · L`；权重 `Albedo Purify × (1 − Skin Mask) × Not Eye`。
3. **丝袜菲涅尔透肉**：`|N·V|` 取绝对值，`sheer = |N·V| ^ Stocking Power`；`bleed = clamp((1 − Stocking Density) · sheer)`；布面 `edge = 0.65 + 0.35 · sheer`，`fabric = 反照率 × edge`；皮肤底色 `skin = Stocking Skin Color × (0.85 + 0.15 · sheer)`；`sheen = (1 − |N·V|)³ × 0.12 × (1 − 0.4 · Stocking Density)`；先按 `bleed` 混合布面/皮肤，再按 `Stocking Amount × Not Eye` 与提纯结果混合。

**03 ContactShadow**（2 → 1）：`ShaderNodeAmbientOcclusion`（`only_local`，8 samples）的近场遮蔽，距离 `0.02 × Model Scale` 米，`Contact Shadow = clamp(1 − AO) × Contact Strength`。`Contact Strength = 0` 即回到「无接触阴影」的旧行为。脸部色带的 `s2 = max(s2_raw, 1 − Contact Shadow)` 依赖它，所以强度为 0 时脸部只剩「亮 / 浅影」两段。

**04 NormalBlend**（2 → 2）：`has = |Normal| > 0.5`，`nb = has × Normal Blend`，`N = normalize(mix(几何法线, 贴图法线, nb))`，同时输出 `Has Normal` 供后续门控。

### 阶段 2 · 逐灯评估、面部 SDF 与三段色带

**05 BodyLighting**（9 → 5）：两套互相独立的 T。
- 逐灯支路：`LightEvaluation(mode=DIFFUSE)` + `ShadowRaycast`（`Softness` 由输入 `Shadow Softness` 驱动，默认 2.0）+ `LightInfo`；`hl = 0.5 · (N·L) + 0.5`；`lit = ShadowRaycast.Red × (1 − Contact Shadow)`；`T Body = hl × mix(1, lit, Receive Shadow) + Shade Bias`，眼睛域强制 `2.0`；`Light Tint = LightInfo.Color × clamp(LightEvaluation.Mask, 0, 1)`。
- 静态支路（不碰逐灯节点）：`hl_map = 0.5 · (N_map·L) + 0.5`，`hl_mesh` 同理但用几何法线；`dd = clamp((hl_mesh − hl_map) × 6) × Has Normal × Detail Dark`，`γ = 1 + 1.5 · dd` 用于压暗贴图法线里的细微凹陷；`T Preview = hl_map × mix(1, 1 − Contact Shadow, Receive Shadow) + Shade Bias`；`T Base = (1 − Receive Shadow) + Shade Bias`，即无光基底层从纯暗部起步（Receive Shadow = 0 时保留常量亮部）。

**06 FaceSDF**（21 → 3）：
- **头空间角度**：`θ = atan2(L·Right, −L·Forward) / π`，`side = (L·Right) > 0`；据此在 `Face SDF` / `Face SDF Mirror` 与 `Face Edge` / `Face Edge Mirror` 之间选择；`thr_angle = (1 − |θ|) × Face Shadow`。
- **鼻梁/嘴唇锐化**：`kk = clamp((Face Edge_pick − 0.5) × 2.5)`，`s = mix(Face Soft, 0.025, kk)`，`inv = mix(1/(4·Face Soft + 1), 1/(4·s + 1), Nose Shade)`；`thr = (SDF_pick × 1.2 − 0.6) × inv + 0.6`；`T Face(SDF) = thr + Face Bias − thr_angle + Light Edge − 0.5 × Contact Shadow × Receive Shadow`。
- **3D 头部椭球兜底**（`Face Normal Mix = 1`）：在头心局部基 `(Right, Forward, Up)` 里构造 `N_ellip = normalize(Right·dx + Forward·(0.78·max(dy,0) + 0.03·Safe Scale) + Up·0.35·dz)`，再与网格法线按 `Face Ellipsoid Blend` 混合；主光先去掉 0.70 的 Up 分量得 `L_flat`；`T Face(3D) = mix(1, 0.5·(N·L_flat) + 0.5, Face Shadow) + Face Bias − 0.5 × Contact Shadow × Receive Shadow`。
- 输出 `T Face`、`Face Soft Out`（色带软边，SDF 与 3D 两路分别取值）与 `Face Region = Is Face × Face Mask`。

**07 ShadePalette**（5 → 3）：`far = clamp(View Z Depth / Safe Scale × 0.437, 0, 1)`；`hue_only(c) = c / max(avg(c), 0.05)`（去掉亮度、只留色相）；`Shallow = mix(hue_only(Shallow Tint), Shallow Tint, far) × Shade Gain × 0.791`，`Deep` 同式但系数 0.61；`Lit Base = mix(白, Shallow, Lit Bleed)`。也就是近处偏纯色相、远处回到原设阴影色。

**08 ToonBands**（12 → 2）：`s1 = smoothstep(T; Light Edge − Softness, Light Edge + Softness)`；`DeepEdge = Light Edge − Shadow Depth`，`s2_raw = smoothstep(T; DeepEdge − Softness, DeepEdge + Softness)`；脸部再取 `s2 = max(s2_raw, 1 − Contact Shadow)`；`tint = mix(Deep, Shallow, s2)`；终结线 `band = s1 × (1 − smoothstep(T; hi, hi + 2·Softness)) × Glow Amount`，`litc = mix(Lit Base, Terminator Glow, band)`；`Lit = mix(tint, litc, s1) × Base Color`。输出 `Lit` 与 `S2`——`S2` 同时是边缘光与 MatCap 的门控。

### 阶段 3 · 高光、边缘光与反射

**09 Specular**（19 → 2）：
- **头部球面法线**：`d = |P − Head Center|`，`w = clamp(1 − (d − Head Sphere·Safe Scale) / (0.05·Safe Scale), 0, 1) × (Head Sphere > 1e-4) × (Hair Spec > 0.001)`，`Ns = normalize(mix(N, normalize(P − Head Center), w))`，用于消掉刘海碎面造成的条状断裂。
- **躯体 / 金属高光**：`Roughness = clamp(1 − 0.85·Glossiness, 0.08, 0.95)`，`Glossy → ShaderToRGB → RGBToBW`，`thr = 1.2 − 1.1·Spec Size`，`sp = smoothstep(v; thr, thr + Spec Soft) × Spec Mask`。
- **发丝高光**：`H = normalize(L + V)`，`e0 = (0.5·(Ns·H) + 0.5) × sqrt(clamp(0.5·(Ns·L) + 0.5)) + Spec Mask`，`strands = smoothstep(e0; 1, 1 + Hair Soft)`，`hs = strands × clamp(0.75·(Ns·L) + 0.25) × Hair Spec`；`Hair Spec > 0.001` 时切换到发丝模型。
- **着色**：`tint = mix(Spec Color, Base Color, Metal)`（金属把反照率当高光色），`Body Spec = tint × sp × (1 + 4·Metal)`；面部另给 `Face Spec = Spec Color × (N·H_face)^10 × Face Spec Mask × Face Spec Strength × Face Region`。

**10 FresnelRim**（12 → 2）：`rim_edge = 1 − |N·V|`，`start = clamp(0.88 − 0.14·Rim Width, 0.15, 0.88)`，`r = smoothstep(rim_edge; start, 0.96)`，`mask = r × S2 × Not Eye`；`Rim Tint = Rim Color × Base Color`，`rimc = Rim Tint × mask × Rim Strength`。金属压暗：`has_mc = clamp(MatCap Alpha × 3)`，`scale = 0.35 + 0.65·has_mc`，`diff = Lit × (1 − Metal · Metal Diffuse Darken · scale)`；`pre = diff + Spec`；**HDR 安全 Screen**：`Shaded = pre + clamp(rimc, 0, 1) × max(1 − pre, 0)`，避免金属 HDR 高光（>1）被常规 Screen 公式反黑。`10b` 实例把 `Rim Strength` 钉成 0，只承担压暗与高光相加。

**11 MatCapChrome**（10 → 1）：`amt = clamp(MatCap Alpha × Not Eye)`；三模式 `0 = Lerp`、`1 = Add`、`2 = Overlay`（Overlay 用 `half = mix(灰, MatCap, amt)`），结果保底 `≥ 0.6 × Shaded` 防止暗边死黑。镀铬：反照率饱和度 `sat = (max − min) / max`，`gate = smoothstep(sat; 0.3, 0.65) × Chrome Tint`，黄金加深走固定 `Hue 0.49 / Saturation 1.45 / Value 0.87`；`tint_c = mix(白, gold, gate) × (0.6 + 0.4·max_channel)`；`shade = mix(0.65 灰, 白, S2)`；`refl = MatCap × tint_c × 1.3 × shade`，`cw = smoothstep(Metal; 0.6, 0.9) × min(MatCap Alpha × 3, 1) × Chrome × Not Eye`；`refl` 再保底 `≥ 0.8 × 前置结果`，最后 `Color = mix(前置, refl, cw)`。

### 阶段 4 · 调色、自发光与输出

**12 GradeEmission**（9 → 2）：`x = max(Color, 0) × Exposure`；ACES RRT+ODT 曲线 `f(x) = x(2.51x + 0.03) / (x(2.43x + 0.59) + 0.14)`；`graded = mix(x, f(x), Tone Curve)` → 全局 `Saturation` → 皮肤 `+0.09 × Skin Mask`。眼睛域刻意绕过调色，改用原始 `Color × Eye Saturation` 保住清澈瞳色。`Out Color = mix(皮肤结果, 眼睛结果, Is Eye) + Emission Color × Emission Strength`，`NoEmit Color` 是不含自发光的同一条链，供基底/逐灯相减。

**13 OutputAOV**（17 → 6）：
- **逐灯增量**：`delta = max(0, Lit NoEmit − Base NoEmit) × Light Tint × (1 − Face Region) × Not Eye`，拆成 RGB 后接到 `LightAccumulation.Diffuse Light`（`Diffuse Color = 白`），再与 `Emission(Base Out Color)` 用 `Add Shader` 相加。
- **混合模式**：默认 `Mix Shader(Alpha, Transparent, 结果)`；`Multiply Mode` 用透明 BSDF 颜色 `mix(白, Base Out Color, Alpha)` 做正片叠底眼影；`Additive Mode` 切换成 `Transparent + Emission(Base Out Color, Strength = Alpha)`，给 FX 加色层用。
- **AOV**：`Avatar = 1.0`；`AOV Normal = 世界法线转相机空间`；`AOV Rim = Rim Tint × S2 Preview × Not Eye × max(0, N·L)² × (1 − Additive Mode) × Rim AOV Strength`；`Hair Front = smoothstep((P − Head Center)·Head Forward / Safe Scale; −0.02, 0.06)`，用来区分前刘海与后脑，不必再加代理网格。
- `Color` 输出是 Preview 链路的颜色，供渲染对照。

---

## 四、描边壳着色（`ZZZ_Toon_Outline`）

端口：8 输入（`Domain`、`OtherDataTex`、`OutlineColor1`~`5`、`Base Color`）/ 1 输出（`Shader`）。

- **调色板取色**：`bucket = clamp(floor(OtherData.R × 5), 0, 4)`，`Slot k` 命中的条件是 `bucket == 5 − k`（即 `Slot 1` 对应 bucket 4）；`Domain == 3`（身体）走调色板，其余域用 `OutlineColor`。
- **暗部钳制**：保留调色板色相，只在表面比线更暗时降低亮度——`ratio = clamp((Base Color·luma × 0.35) / (pick·luma), 0, 1)`，`DARK_K = 0.35`。
- **受光动态因子**：读到几何属性 `LightDirectionWS` 时，`lit_k = 0.78 + 0.22 × clamp(0.5·(N·L) + 0.5)`；属性缺失则退化为 1.0。
- **输出**：`Emission.Color = pick × ratio × lit_k`，即描边是纯 emission（不受灯光二次调制）。
- **几何侧常量**（由插件侧几何节点读取）：`WIDTH_K = 0.0011`（按画幅长边比例，任意焦距下屏幕线宽恒定）、`WELD = 1e-5`、`SMALL_ISLAND = 0.0055`（小于该面积的碎片不加壳，避免缝线与纽扣）、`SHELL_ATTRIBUTE = 'ZZZ_OutlineShell'`（壳面标记）。节点组带自定义属性 `zzz_toon_role` / `zzz_toon_version` / `zzz_owner`，用于按角色复用与失效重建。

---

## 五、代码生成、自动排版与自检

### 5.1 源码模块职责

| 模块 | 职责 |
| --- | --- |
| `zzz_toon/toon_core.py` | 定义 `ZZZ_Toon_Core` 对外 77 输入 / 6 输出接口契约与 9 个面板分组 |
| `zzz_toon/toon_build.py` | 构建 13 个子组（`_ZZZ53_01_Entry` ~ `_ZZZ53_13_OutputAOV`）、4 阶段顶层装配与 `LightAccumulation` 增量相加；`NPR53_REQUIRED_NODES` 列出必需的原生节点类型 |
| `zzz_toon/toon_maps.py` | 构建 `ZZZ_Toon_Maps`（贴图通道解包） |
| `zzz_toon/toon_outline.py` | 构建 `ZZZ_Toon_Outline` 颜色着色与几何常量 |
| `zzz_toon/toon_surface.py` | 插件侧材质接入的桥接层：按域写默认值、连 `Core` / `Maps` / `MatCap` / `Emission` |
| `zzz_toon/toon_lib.py` | 节点构造封装 `G`、零偏移彩色 `NodeFrame`、`sub_input`（自动隐藏未连线端口）、基于 Kahn 拓扑排序与分阶段网格的 `layout_group()` 自动排版 |
| `export.py` | 校验 5.3 原生 NPR 节点类型、递归拓扑自检、无重叠自检，原子压缩导出 `.blend` |

### 5.2 重建与校验命令

在 **Blender 5.3**（官方普通分支）命令行中执行：

```bash
blender --factory-startup -b --python export.py
```

`export.py` 依次完成以下检查，任意一项失败立即中断：
1. **5.3 原生节点检查**：`toon_build.ensure_npr53_nodes()` 校验 `NPR53_REQUIRED_NODES`（`ShaderNodeLightInfo` / `ShaderNodeLightAccumulation` / `ShaderNodeLightEvaluation` / `ShaderNodeShadowRaycast`）齐备；
2. **递归拓扑自检**（`_verify_group`）：覆盖 3 个顶层组与全部 13 个子组（共 16 个节点树），保证零 `NodeUndefined`、零未连接输出端口、零不可达死节点；
3. **递归无重叠检查**（`_verify_no_overlap`）：按确定性节点宽高估算包围盒，验证同一节点树内任意两个节点不相交、各阶段 `NodeFrame` 互不重叠；
4. **压缩原子导出**：以 `compress=True` 写临时文件再原子替换 `ZZZ_Toon_Core.blend`，并写入 `zzz_toon_version` 与 `zzz_toon_package_version` 自定义属性。

---

## 六、已知占位与限制

以下都是当前源码的真实行为，不是文档遗漏：

1. **接触阴影是近场 AO**：`only_local` 的 `ShaderNodeAmbientOcclusion`，只反映自遮挡，不包含舞台/地面遮挡；需要地面接触影时用合成器那一路。
2. **`ShadowRaycast` 的投影权重直接取 `ShadowRaycast.Red`**，没有额外软化曲线；软化半径由 `Shadow Softness` 输入控制。
3. **镀铬黄金加深是固定常量**（`Hue 0.49 / Saturation 1.45 / Value 0.87`），不随材质或灯光变化。
4. **边缘光是视角菲涅尔**（`1 − |N·V|`），不是屏幕深度差；屏幕空间那一路在插件合成器（`ZZZ_ScreenSpaceRim`）里，两者互补。
5. **描边壳几何由插件侧生成**，本仓库只提供颜色着色与几何常量，单独 append 三个节点组不会自动长出描边。
6. **眼睛域绕过 ACES** 是刻意设计（保留清澈瞳色），不是调色链漏接。

# ZZZ_Toon 演进路线图（Goo 4.4 → Blender 5.3 原生 NPR）

> 本文档规划独立着色器节点库 `ZZZ_Toon` 从 **v0.4.1（Goo Engine 4.4）** 迁移至 **官方普通分支 Blender 5.3 原生 NPR** 的技术路径，与主插件 [zzz-toon-plugin 路线图](https://github.com/Teyvat0/zzz-toon-plugin/blob/main/docs/ROADMAP.md) 同步推进。

---

## 一、版本对应关系与总览

```mermaid
flowchart LR
    S04["ZZZ_Toon v0.4.1<br/>Goo Engine 4.4 冻结基线<br/>4 处 Goo 专有节点"]
    S05["ZZZ_Toon v0.5.0<br/>Blender 5.3 原生 NPR 移植<br/>+ 丝袜 / 武器 / 粒子接口"]
    S10["ZZZ_Toon v1.0.0<br/>Blender 5.3 正式版定稿<br/>零 Goo 依赖"]

    S04 --> S05 --> S10
```

| `ZZZ_Toon` 版本 | 对应插件版本 | 目标引擎 | 核心变化 |
|---|---|---|---|
| **v0.4.1**（当前） | `v0.6.0` / `v0.7.x` | Goo Engine 4.4 | Goo 4.4 最终冻结基线（4 阶段 13 子模块、`MatCap Alpha` 金属压暗自适应、`SkinMatId` 修复） |
| **v0.5.0** | `v0.8` / `v0.9` | Blender 5.3 | 用 5.3 原生 NPR 节点替换 Goo 专有节点；新增丝袜、武器与粒子/特效接口；保持无全局单例支持多人同场 |
| **v1.0.0** | `v1.0` | Blender 5.3 | 全量回归定稿，同步更新 `ZZZ_Toon_Core.blend`（CC BY 4.0）与 `IMPLEMENTATION.md` |

> **引擎冻结策略**：`v0.4.x` 系列作为 Goo Engine 4.4 维护基线保留在历史分支；自 `v0.5.0` 起全面面向官方普通分支 **Blender 5.3** 构建与导出，不再背负双引擎节点树维护负担。

---

## 二、Goo 专有节点清单与 5.3 替换方案

当前 `zzz_toon/toon_build.py` 中对 Goo Engine 4.4 的专有依赖高度集中，全库仅存在 **4 处节点实例化**（分布在 2 个子模块中）：

| Goo 4.4 专有节点 | 当前代码位置 | 所属子模块与功能 | Blender 5.3 替换方向 |
|---|---|---|---|
| `ShaderNodeShaderInfo` × 2 | `toon_build.py:245, 254` | `03 · Shadow & Light Sampling`：分别读取 Blended Normal 与 Mesh Normal 的光照/阴影采样 | 迁移至 Blender 5.3 原生 **Material Lighting / NPR 光照提取节点**，还原三段明暗与阴影衰减计算 |
| `ShaderNodeScreenspaceInfo`（采样深度） | `toon_build.py:191` | `02 · Screen Contact Shadow`：采样屏幕空间深度差实现接触阴影 | 迁移至 Blender 5.3 原生屏空间 / 射线 / 滤镜管线 |
| `ShaderNodeScreenspaceInfo`（轮廓深度） | `toon_build.py:578` | `10 · Screen Rim & Specular`：法线偏移采样屏幕深度差生成轮廓边缘光 | 迁移至 Blender 5.3 原生屏空间深度差或 NPR 边缘光方案 |

### 配套脚本与构建器适配

- [ ] 移除 `toon_build.py` 中的 `ensure_goo_nodes()` 硬性检查，替换为 Blender 5.3 原生 NPR 节点存在性校验。
- [ ] 更新 `toon_lib.py` 中的节点尺寸估算表（覆盖新增 5.3 原生节点类型），保证无重叠自动排版继续成立。
- [ ] 升级 `export.py` 在官方 Blender 5.3 下运行 `_verify_group`（零未定义/零死节点）与 `_verify_no_overlap`（零重叠），并重新导出压缩版 `ZZZ_Toon_Core.blend`。
- [ ] 适配 `toon_surface.py` 对 `Material.surface_render_method`（替代旧 `blend_method`）的设置规范。

---

## 三、v0.5.0 材质与多人渲染接口扩展

### 1. 丝袜、武器与粒子/特效校准接口
- [ ] **丝袜（Stocking）**：在 `ZZZ_Toon_Core` 增加丝袜参数组/控制端口（视角菲涅尔透肉系数、织物密度、皮肤底色透出与丝袜高光粗糙度），替代当前仅靠 `Eff_MatCap_Socks` 近似的做法。
- [ ] **武器（Weapon）**：强化高对比金属、各向异性/锐利高光与能量纹路自发光通道，适配独立道具与角色手持武器。
- [ ] **粒子与特效（FX）**：增加面向加色/半透明混合的能量特效输出路径，与 Blender 5.3 线性 HDR MultiBloom 协同，避免暗部发灰或过曝钳位。

### 2. 多人同场渲染兼容要求
- 保持 `ZZZ_Toon_Core`、`ZZZ_Toon_Maps`、`ZZZ_Toon_Outline` **无全局单例状态**：所有光源方向（`LightDirectionWS` / `FaceLightDirectionWS`）与头部坐标系（`HeadCenter` / `HeadForward` / `HeadRight`）继续完全由几何点属性按角色物体独立喂入，使同场景多角色可安全共享同一套节点组实例。

---

## 四、验收标准（Checklist）

- [ ] `ZZZ_Toon_Core.blend` 在官方普通分支 **Blender 5.3** 下直接追加（Append）可用，零 `NodeUndefined` 节点。
- [ ] `blender --factory-startup -b --python export.py` 通过递归拓扑校验与零重叠排版校验。
- [ ] 与 `v0.4.1`（Goo 4.4）在基准测试角色上的卡通明暗、面部 SDF/3D 椭球、鼻尖线、金属 MatCap 与边缘光视觉一致，且丝袜/武器/特效表现显著提升。
- [ ] 同步更新 `docs/IMPLEMENTATION.md`（四阶段节点流图与 5.3 节点公式说明）及双许可文件检查。

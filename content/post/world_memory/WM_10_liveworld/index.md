---
title: "WM 10: LiveWorld——演化与渲染解耦，看不见的世界继续走"
date: 2026-11-07
math: true
tags:
  - Notes
  - World Models
  - Memory
  - Video Generation
  - 3D Reconstruction
categories:
  - World Models
description: "状态内核范式第一篇：LiveWorld 把「out-of-sight dynamics」形式化为世界演化 E 与观测渲染 R 的解耦问题——世界状态分解为静态 3D 背景点云 + 保留时间维度的动态实体；每个活跃实体挂一个固定 monitor，离场期间由演化引擎自主快进其局部视频再提升为 4D 点云，重访时投影进渲染器的条件。统一骨干（Wan2.1-14B + 状态适配器 + LoRA）同时扮演演化引擎与渲染器两个角色。LiveBench 上动态实体几何误差（Chamfer）比最强基线低 38 倍（0.135 vs 5.122），VQA 事件完成 54.6 vs 14.7；消融显示去掉演化引擎退化为纯相机控制模型。附 toy：环上 8 实体恒速世界——冻结记忆误差斜率 18.4/回合 ≈ 实体速度，monitor 外推斜率 0.70 ≈ 速率估计误差（26 倍差距），monitor 预算 M=3 淘汰掉的实体斜率跳回 16.1"
---

# WM 10：LiveWorld——演化与渲染解耦，看不见的世界继续走

> 📖 本篇是状态内核范式（WM 10–14）第一篇。前置：[WM 01](../wm_01_why_memory/)（两条方程与「回放 vs 演化」）；建议先读 [WM 09](../wm_09_memobench/)（病已确诊：无模型 ORS 过 0.6，冻结恢复离开时刻状态）。
> 论文：*LiveWorld: Simulating Out-of-Sight Dynamics in Generative Video World Models*（arXiv:2603.07145，Adelaide / ANU / Monash / 浙大 / Auckland）。WM 01 开篇的「狗咬第一口」场景就出自这篇——观察者从吃饭的狗身上移开视线，几分钟后回来，狗应该已经吃完，而不是冻结在第一口。
> 📂 **阅读方式**：正文只保留主线；推导与训练细节收进折叠块。

---

## 1. 这篇论文解决什么问题

### 1.1 把病写成两条方程的坍缩

诊断三连（WM 07–09）证明的病，LiveWorld 在 §3.1 给出形式化。理想的世界模型应维护一个**视角无关的全局世界状态** $\mathcal{W}_t$：

$$
\mathcal{W}_t = \mathcal{E}(\mathcal{W}_{<t}), \qquad F_t = \mathcal{R}(\mathcal{W}_t,\, C_t)
\tag{Eq.1}
$$

$\mathcal{E}$ 是演化引擎（世界怎么自己走下去），$\mathcal{R}$ 是条件渲染器（从状态 + 控制信号 $C_t = \{C_t^{\text{cam}}, C_t^{\text{text}}\}$ 出画面）。而现有视频世界模型实际学的是：

$$
F_t = \mathcal{V}_\theta(\mathbf{F}_{<t},\, C_t)
\tag{Eq.2}
$$

$\mathbf{F}_{<t}$ 是**历史 2D 观测帧**。两条方程被揉进单个黑箱 $\mathcal{V}_\theta$——连续的 4D 世界被压平成一串 2D 快照，区域一旦离开视野就没有任何显式状态在替它更新，于是冻结在最后被观测的时刻。这就是 **out-of-sight dynamics 问题**：WM 01 丢失的第二个解耦（观测 vs 状态）的具象化。

### 1.2 为什么不能直接维护完整 4D 状态

显式恢复 Eq.1 的朴素做法是维护稠密 4D 场（每点每时刻的状态）——计算上不可行。LiveWorld 的关键观察是一句物理直觉：**时间不变性集中在背景，时间变化集中在稀疏的动态实体上**。于是结构化近似：

$$
\mathcal{W}_t \approx \{\mathcal{M}_{\text{static}},\, \mathcal{M}_{\text{dyn},t}\}
\tag{Eq.4}
$$

静态背景沿时间轴**投影坍缩**成静态 3D 点云 $\mathcal{M}_{\text{static}}$（T 轴压缩——SLAM 累积）；动态实体沿空间轴投影保留**2D 视频序列** $\mathcal{M}_{\text{dyn},t}$（Z 轴压缩——保留时间维度继续演化）。这个因子分解正是 WM 01 toy 里 Hybrid 一行的原型：静态格冻结 + 动态格外推，两边同时守住。

---

## 2. 所需背景最小集

- [WM 01](../wm_01_why_memory/) §1.2 两条方程、§4 toy 的因子分解结论（把静态当动态演化与把动态当静态冻结是同一场灾难的两面）；
- [WM 02](../wm_02_vmem/) / [WM 04](../wm_04_relic/)：检索式与 KV cache 记忆为什么天然停在「快照」——本篇 related work 对这两条路线的定性：**KV cache 与显式 3D 空间记忆存的都是观测时刻的 2D 快照，静态世界假设内建于存储格式本身**；
- 3DGS/点云渲染与 ControlNet 式条件注入：[VG 02](../../video_generation/vg_02_video_3d_priors/)；
- Flow matching 训练目标：[VG 01](../../video_generation/vg_01_diffusion_basics/) §4.3。

---

## 3. 方法总览：一个骨干，两个角色

<!-- WMFIGS:BEGIN overview -->
![WM_10_liveworld · 原论文Fig. 1 · 论文方法总览](images/wmfig_overview_01.png)

*图｜**论文方法总览（原论文 Fig. 1）。** 读图重点：区分静态 3D 背景、动态实体和持续推进状态的 monitor。 原论文图注摘录：「Figure 1 : LiveWorld enables persistent out-of-sight dynamics. Instead of freezing unobserved regions, our framework explicitly decouples world evolution from observation rendering. We register stationary Monitors to…」。来源：[原论文](https://arxiv.org/abs/2603.07145)。*
<!-- WMFIGS:END overview -->

**一句话主线**：世界状态 $\{\mathcal{M}_{\text{static}}, \mathcal{M}_{\text{dyn},t}\}$ 由两条并行流水线维护——静态侧用 SLAM 把历史帧背景增量融成全局点云；动态侧给每个检出的活跃实体挂一个**固定不动的虚拟 monitor**，每轮由演化引擎快进其局部视频、提升成局部 4D 点云；渲染时把两个表示投影到目标相机轨迹上，作为显式几何条件交给状态感知渲染器出图。

三个组件的分工：

| 组件 | 输入 | 输出 | 对应 Eq.1 |
|------|------|------|----------|
| 静态累积 | 历史帧（背景分割后） | 全局静态 3D 点云 $\mathcal{M}_{\text{static}}$ | $\mathcal{W}$ 的不变部分 |
| Monitor 演化 | 锚帧 + 实体裁剪参考 + 动作提示 | 局部演化视频 → 4D 点云 $\mathcal{M}_{\text{dyn},t:t+T}$ | $\mathcal{E}$ |
| 状态感知渲染 | 状态投影 + 历史参考帧 + 文本 | 观察者视频 $F_{t:t+T}$ | $\mathcal{R}$ |

### 3.1 统一骨干与双重注入

演化引擎与渲染器**共享同一个视频扩散骨干** $G_\theta$（Wan2.1-14B-T2V 的 DiT）——两者的共性是「条件于过去世界状态与控制信号合成未来视觉内容」，差别只在条件的配置。统一接口：

$$
V_{t:t+T} = G_\theta(\mathbf{P}_{t:t+T},\, \mathbf{A},\, C_{t:t+T}^{\text{text}})
\tag{Eq.6}
$$

三路条件，两种注入方式：

- **状态投影** $\mathbf{P}_{t:t+T} \in \mathbb{R}^{T\times H\times W\times C}$（像素级几何投影，含相机控制）→ 经**状态适配器**注入——ControlNet 结构（初始化自 Wan2.1-VACE-14B），给 DiT 强几何约束；
- **外观参考** $\mathbf{A}$（时间锚帧 + 历史外观锚帧）→ 沿 token 轴拼接进骨干，由 **rank-64 LoRA**（挂在注意力层）消化——补投影信号缺失的细粒度纹理。

<details>
<summary><b>状态注入的训练折中（附录 B，一个很实在的工程发现）</b></summary>

状态投影按 $\{\mathcal{M}_{\text{static}}, \mathcal{M}_{\text{dyn}}\}$ 分成两个 16 通道的 latent（合计 32 通道）输入状态适配器。论文发现两种极端都有病：

| 注入方式 | 结果 | 原因 |
|---------|------|------|
| 严格分通道 | 背景控制强，前景贴合弱 | 前景实体空间占比小，控制信号量不足 |
| RGB 级融合 | 过度依赖投影像素 | 投影有洞（点云稀疏处）时失去补全/幻觉能力 |

最终折中：**训练用分通道，推理时把 $\mathcal{M}_{\text{dyn}}$ 叠加到 $\mathcal{M}_{\text{static}}$ 通道上**——静态通道里带一份前景先验，动态通道保持独立。作者明说这是 practical compromise，更原则化的注入机制留给未来。

</details>

### 3.2 Monitor：离场实体的自主演化

Monitor 机制的完整生命周期：

<!-- WMFIGS:BEGIN mechanism -->
![WM_10_liveworld · 原论文Fig. 3 · 关键技术机制](images/wmfig_mechanism_03.png)

*图｜**关键技术机制（原论文 Fig. 3）。** 读图重点：追踪动态实体出画后，其内部状态如何按时间向前推进。 原论文图注摘录：「Figure 3 : LiveWorld overview. Our system explicitly decouples world modeling into two processes. (1) Static Accumulation (Blue): Temporally-invariant backgrounds are fused into a static 3D point cloud via SLAM. (2)…」。来源：[原论文](https://arxiv.org/abs/2603.07145)。*
<!-- WMFIGS:END mechanism -->

**注册**——每轮生成前，用 VLM（Qwen3-VL）+ SAM3 检查刚生成的帧里有没有动态实体。检出**未见过的**实体、且与已有 monitor 覆盖区域的空间重叠低于阈值，就在该位姿（锚位姿）注册一个新 monitor，当前帧作为锚帧。去重用 DINOv2 嵌入余弦相似度（阈值 0.45）：新检出与已有 monitor 的实例嵌入过近则合并而非新开。**预算**：活跃 monitor 上限 $M=3$，超限时丢弃离观察者最远的那个。

**演化**——monitor 固定在锚位姿（相机不动），每轮调用演化引擎：

$$
v_{t:t+T}^{\text{monitor}} = G_\theta^{\text{evo}}(\mathbf{P}_{t:t+T}^{\text{bg\_anc}},\, \mathbf{A}^{\text{entity}},\, C_{t:t+T}^{\text{text}})
\tag{Eq.7}
$$

状态投影用**锚帧背景的重复帧**（把 monitor 钉在原地），外观参考用锚帧里裁出的实体，文本提示描述实体预期的后续动作（由 Qwen3-VL 的 Automatic Evolver 生成——prompt 工程见附录 E：只许平稳动作、必须走向场景内可见物体、全程不许出画）。

**异步对齐**——实体可能在轮中途才首次被观测（$t_a \in (t-T, t)$），演化引擎先补生成 $t_a \to t$ 的局部帧把它对齐到全局时间线，再进入下一轮演化。

**提升**——用已知锚位姿 + 逐帧深度，把演化视频的 2D 前景反投影回 3D 世界坐标，得到**局部时变 4D monitor 点云**——这就是 $\mathcal{M}_{\text{dyn},t:t+T}$ 的具体形态。

### 3.3 渲染：投影即控制

$$
\mathbf{P}_{t:t+T} = \text{Proj}(\{\mathcal{M}_{\text{static}}, \mathcal{M}_{\text{dyn},t:t+T}\},\, C_{t:t+T}^{\text{cam}})
\tag{Eq.8}
$$

$$
F_{t:t+T} = G_\theta^{\text{render}}(\mathbf{P}_{t:t+T}^{\text{global}},\, \mathbf{A}^{\text{history}},\, C_{t:t+T}^{\text{text}})
\tag{Eq.9}
$$

静态点云与动态 4D 点云一起投影到目标轨迹上——**相机控制与动态状态更新都通过同一个投影通道**，生成严格条件于投影，视角变化不会干扰事件推进（对比：基线把前景运动与相机控制纠缠在单个生成器里，相机一动就打断事件）。参考帧检索：时间锚取上一帧（运动连续性）；轨迹重访已探索区域时，取**最早的**历史帧当外观锚——早期帧视觉漂移最小。

---

## 4. 训练细节

$$
\mathcal{L} = \mathbb{E}_{\mathbf{z}_0, \boldsymbol{\epsilon}, t} \left\| \mathbf{v}_\theta(\mathbf{z}_t, t, \mathbf{P}, \mathbf{A}, C) - (\boldsymbol{\epsilon} - \mathbf{z}_0) \right\|^2
\tag{Eq.10}
$$

标准 flow matching 的速度回归（$\mathbf{z}_t = (1-t)\mathbf{z}_0 + t\boldsymbol{\epsilon}$），损失只在目标帧上算——前导帧与参考帧作为干净条件 token。

<details>
<summary><b>数据与两阶段训练（附录 B）</b></summary>

- **数据**：~40k 条 130 帧片段，来自 MiraData / SpatialVID / RealEstate10K，16 FPS、832×480；MiraData 用 Qwen3-VL 过滤剧烈场景切换的片段。
- **真值构造**：Qwen3-VL 识别至多 4 类动态前景 → SAM3 双向传播实例掩码；Stream3R 估计度量深度 + 内参 + c2w 位姿；$\mathcal{M}_{\text{static}}$ 由有效深度（0–100 m）像素反投影、剔除 SAM3 前景区域得到，Z-buffer 透视投影出 RGB + 有效性掩码；$\mathcal{M}_{\text{dyn}}$ 为逐帧前景 RGB。
- **样本组装**：65 目标帧 + 1 或 9 前导帧（支持图/片段条件两种模式）；至多 10 张场景参考帧按体素占用 IoU ≥ 0.04 挑选保证几何多样性；至多 5 张实体裁剪参考。全部过冻结 VAE，参考帧逐帧独立编码（避免意外时间相关）。
- **两阶段**：Stage 1 冻结骨干训状态适配器 10k 步；Stage 2 冻结适配器、微调注意力层 LoRA 5k 步。均 lr 1e-4 余弦衰减，全局 batch 16，16 张 H200，bf16 FSDP。文本提示 20% 概率丢弃。

</details>

---

## 5. LiveBench：为「看不见的演化」专造的基准

LiveBench 的出发点：out-of-sight dynamics **没有真值视频**（没有任何现有模型能正确生成它），所以协议设计与 MemoBench（有真值、算 R 段保真）完全不同——**用 monitor 的预测当参照**。

| 项 | 内容 |
|----|------|
| 规模 | 100 场景 × 4 变体 = 400 条评测序列；每条 4 轮、260 帧 @ 16 FPS |
| 场景 | 文生图（Qwen-Image）生成 480×832 照片级场景，强制清晰对焦、深度无歧义 |
| 轨迹 | 两族：**同位姿重访**（A→B→A→B→A，相机回到原位姿）与**异位姿重访**（A→B→C，新视角重访）；Stream3R 估几何后按场景尺度缩放 |
| 事件脚本 | Qwen3-VL 生成至多 4 步的实体位移脚本（每步必须有明确空间位移动词 + 场景内可见目标物） |
| 指标 | 背景：PSNR/SSIM/LPIPS（对首帧，剔除动态区）；前景：3D Chamfer 距离（生成动态点云 vs monitor 预测）、掩码 BoF DINOv2（跨视角身份）；事件：VQA-Acc（生成动作与脚本是否一致）、相邻帧 CLIP 相似度 |

<details>
<summary><b>屏幕一致的距离标定（Eq.11）</b></summary>

不同场景尺度下固定米制位移会让「镜头移动感」忽大忽小。LiveBench 改为锁定**屏幕上的水平移位比例**：

$$
d = \frac{w_{\text{img}} \cdot r_{\text{shift}} \cdot z_{\text{ref}}}{f_x}
\tag{Eq.11}
$$

$w_{\text{img}}=832$、$r_{\text{shift}}=0.18$（画面宽的 18%）、$z_{\text{ref}}$ 为场景点云深度的 45 分位、$f_x$ 为焦距。要求前景实体出画的轮次，还会解一个平移幅度使实体在画内移动约 75% 处离场。

</details>

---

## 6. 实验结果

<!-- WMFIGS:BEGIN result -->
![WM_10_liveworld · 原论文Fig. 5 · 实验现象与对比](images/wmfig_result_05.png)

*图｜**实验现象与对比（原论文 Fig. 5）。** 读图重点：观察返场时状态是否正确，而不只是物体是否仍在原地。 原论文图注摘录：「Figure 5 : A comparison result with the latest state-of-the-art methods on LiveBench. With the camera view repeatedly moving rightwards and backwards, our methods stand out alone to successfully maintain long-horizon…」。来源：[原论文](https://arxiv.org/abs/2603.07145)。*
<!-- WMFIGS:END result -->

### 6.1 主对比：基线全军覆没在动态维度

四个 SOTA 相机条件世界模型（Matrix-Game 2.0、Hunyuan-GameCraft 1.0、Spatia†——显式空间记忆的最强代表、以及本文的纯相机控制变体）在 LiveBench 上的第二次重访（长程压力点）：

| 方法 | PSNR(bg) ↑ | CD(fg) ↓ | DINO(fg) ↑ | VQA-Acc ↑ |
|------|-----------:|---------:|-----------:|----------:|
| MG-2 | 16.131 | 7.429 | 0.198 | 5.012 |
| GC-1 | 16.012 | 6.236 | 0.262 | 10.273 |
| Spatia† | 19.020 | 5.122 | 0.416 | 14.655 |
| **LiveWorld** | **19.983** | **0.135** | **0.721** | **54.620** |

两条阅读线：

- **背景列**：LiveWorld 与 Spatia 打平（都靠显式 3D 点云）——**静态一致性 2025 年已是 solved problem**，无空间记忆的 MG-2/GC-1 到第二次重访背景直接崩；
- **动态列才是本篇的战场**：Chamfer 距离比最强基线低 **38 倍**（0.135 vs 5.122），DINO 身份 0.721 vs 0.416，VQA 事件完成 54.6 vs 14.7。异位姿重访下差距继续放大（DINO 0.632 vs Spatia 0.363）——解耦的优势在**新视角**下最大，因为基线的伪影与相机失控从新角度被进一步放大，而投影条件对任意视角等价。

### 6.2 消融：三个组件各守一门

| 变体 | PSNR(bg) ↑ | CD(fg) ↓ | VQA-Acc ↑ | 崩在哪 |
|------|-----------:|---------:|----------:|--------|
| w/o Event Evo | 18.995 | 5.431 | 13.985 | 退化为纯相机控制模型——背景还能打，动态全面失守 |
| w/o Spa. Mem | 16.895 | 6.915 | 8.510 | 无空间锚定的参考注入让 LoRA 注意力错位，鬼影+抖动 |
| w/o Ref. Frame | 17.105 | 4.850 | 22.150 | 丢失纹理 → 背景不稳 → 级联时间崩塌 |
| **Full** | **19.983** | **0.135** | **54.620** | —— |

三个组件的失效模式完全不同且互不可替代：演化引擎只管动态、空间记忆只管几何锚定、参考帧只管纹理——**任何一门失守都会通过渲染级联拖垮另外两门的指标**。

### 6.3 演化引擎本身可靠吗

附录 Table 4 把 $G_\theta^{\text{evo}}$ 单独与 Wan2.1-I2V-14B 比较（第 1 轮 vs 第 4 轮）：Wan 首轮更好（VQA 70.98 vs 61.77），但第 4 轮 LiveWorld 反超（50.54 vs 42.51），CLIP 平滑度 0.972 vs 0.932、背景 PSNR 22.64 vs 20.23。原因：参考帧机制抑制长程误差累积 + 重复锚帧背景保证相机完全静止（Wan 偶尔漂移）。**演化引擎的优势不在单轮质量，在多轮稳定性**——这与 WM 03/04 将要展开的 teacher forcing / self-forcing 一族是同一主题：单步质量与长程误差累积是两个独立的失败轴。

### 6.4 多事件与迟到实体（用户研究）

中途用文本「召唤」新实体（如咖啡店场景里凭空出现柯基），两个并发离场事件同时演化：本文 E1 出现率 92%、事件成功率 42%/35%，**双事件同时成功的 Full Succ 26%**；纯相机控制变体（w/o Event Evo）2%/3%/**0%**——多事件并发演化没有显式机制直接归零。

---

## 7. toy 实验：冻结、外推、预算三条斜率

把 monitor 机制的三个可量化性质做成最小标本（`scripts/world_memory_experiments/wm10_toy.py`）：周长 1200 的环上 8 个实体恒速运动（$v_i \sim U(0.5,1.5)$），观察者视窗宽 40、沿 A→B→A→B→A 轨迹往返，12 回合 × 20 步，按「距上次被观测的回合数 Δ」分桶统计隐身实体的位置误差。

| Δ（回合） | Frozen | Monitor | Oracle | Budget(M=3) |
|---|---:|---:|---:|---:|
| 0–1 | 10.04 | 0.41 | 0.04 | 2.10 |
| 2–3 | 48.14 | 1.79 | 0.04 | 30.67 |
| 4–6 | 102.68 | 3.76 | 0.04 | 78.47 |
| 6–12 | **164.19** | **6.21** | **0.04** | 132.24 |
| 斜率（误差/回合） | **18.44** | **0.70** | **0.00** | **16.07** |

三个机制结论（理论闭式值逐一吻合）：

**结论一（解耦的收益）**：冻结记忆的斜率 18.44 ≈ $\mathbb{E}[v]\times 20 = 20$（完全不知道实体速度）；monitor 外推的斜率 0.70 ≈ $\mathbb{E}|\hat v - v| \times 20 = 0.80$（速率估计误差 5%）。**斜率从「实体速度」压到「速度估计误差」——这正是 WM 01 四级台阶（0.285 → 0.096 → 0.045 → 0）里第三级的实现**。离开 6–12 回合后差距 26 倍（164 vs 6.2）。

**结论二（预算的代价）**：monitor 上限 $M=3 < 8$ 时，被淘汰实体的记忆退回冻结——Budget 斜率 16.07，几乎回到 Frozen 区制（18.44）。LiveWorld 设 $M=3$ 是延迟的妥协（论文局限性第 3 条明说：推理时间与 monitor 数量需要平衡）——**演化能力的覆盖面本身是一个成本变量**。

**结论三（重访即校准）**：Δ=0 桶里 monitor/Oracle 误差在噪声地板（0.41/0.04）——实体重入视野的瞬间，显式状态被观测**重新校准**，误差清零。这是检索式记忆不具备的性质：KV cache 里的快照只会被覆盖，不会对外推误差做闭环修正。

> 脚本教训一条（如实记录）：对齐观测与记忆时，首版用了环坐标（`est % L`）判断圈数——实体在首次被观测前已走过超过半圈时，圈数判断必错且**错位永久传播**（误差恰好 ±L）。改用展开坐标对齐并要求环长 > 2×最大位移后才修复。教训：**模运算下的对齐代码，先构造「跨越一圈」的用例再信输出**——首版输出的「斜率 13.06」看起来完全合理，是打印出误差恰好等于 ±L 的案例才暴露。

---

## 8. 与其他论文的联系

| 论文 | 连接 |
|------|------|
| [WM 01](../wm_01_why_memory/) | 「狗咬第一口」场景出处；Eq.1 就是 WM 01 两条方程的原文；toy 结论二（因子分解是必要条件）的 HyDRA/LiveWorld 一行的定量版 |
| [WM 09](../wm_09_memobench/) | 病-药配对：MemoBench 的 Continuity of Memory 维度 = 本篇的 out-of-sight dynamics。互补点：MemoBench 有真值（R 段保真可算）但 gap 短（59–113 帧）；LiveBench 无真值（用 monitor 预测当参照）但长程（260 帧 4 轮） |
| [WM 04](../wm_04_relic/) / [WM 05](../wm_05_worldplay/) | 同代的静态画布路线：RELIC/WorldPlay 把记忆做到实时与长程，但存储格式（KV token / 重排上下文）冻结在快照语义——LiveWorld 对这条路线的诊断是结构性的 |
| [WM 11](../wm_11_world_director/)（下一篇） | WorldDirector 开篇即批评 monitor 路线：实体一多、遮挡一长，逐实体挂 monitor 扩展不动——状态演化机制升级为 LLM 编排 |
| [WM 16](../wm_16_flowm/) | 论文附录 D.2 亲自对比 FloWM：FloWM 用潜空间流等变**外推**连续刚性运动，LiveWorld 用生成式演化**模拟**语义化非刚性离散事件（人站起来、动物吃东西）——数学约束 vs 生成先验的路线分叉 |
| [VG 06](../../video_generation/vg_06_videoscene/) / [VG 10](../../video_generation/vg_10_video_t1/) | 演化引擎的多轮稳定性问题（§6.3）= 蒸馏与 AR rollout 的训练-推理错配一族 |

---

## 9. 局限与思考

1. **系统复杂度与延迟**：全链路依赖现货模型——Qwen3-VL（检测/脚本）、SAM3（分割）、Stream3R（SLAM）——论文局限性第 1 条自己承认这带来不可避免的系统延迟，方向是端到端隐式动态记忆。
2. **点云是稀疏的**：monitor 从单一锚位姿提升 2D 视频成 4D 点云，从其他视角重访时点云不完整（局限性第 2 条）——候选解是单目视频转 4D mesh。这本质上是「锚位姿视角偏见」：演化的几何证据只来自一个方向。
3. **monitor 数量的平方代价**：$M$ 个 monitor 意味着每轮 $M$ 次演化引擎调用；toy 的 Budget 斜率显示淘汰即退化为冻结。实体密集的场景（集市、战场）这条路能撑到多少实体，论文没有给出压力测试。
4. **monitor 之间不交互**：两个 monitor 各自演化各自的实体，实体间的交互（两个人相遇握手）没有被建模（局限性第 4 条）——这是 WM 13 MASS 的「权威共享状态」要正面解决的问题。
5. **评测的循环性尾巴**：LiveBench 用 monitor 的预测当真值参照——而 monitor 就是 LiveWorld 自己的组件。VQA-Acc 由 LLM 判卷。62 个百分点的 VQA 领先不太可能全是自我兑现，但精确的膨胀幅度未知。
6. **面试可能被问的点**：为什么 monitor 固定在锚位姿而不是跟着实体走？（演化引擎以「静止相机 + 实体动」的构型训练，相机一动控制信号就污染演化）；异步对齐为什么必要？（实体中途出现时其时间线落后于全局时钟，不对齐会让后续每轮演化错位一截）；静态/动态分解的失败情形？（动态背景——水面、火焰、飘动的旗——被归入哪一侧？SAM3 检测黑名单里有 water/fire，即被静默归为背景并冻结）。

---

*病（WM 07–09）有了第一种药：演化与渲染解耦。但 monitor 是「逐实体保姆」——下一个自然的问题是：实体多了怎么办、规则复杂了怎么办。[WM 11：WorldDirector](../wm_11_world_director/) 把状态演化交给 LLM 编排。*

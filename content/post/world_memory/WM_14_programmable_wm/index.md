---
title: "WM 14: Programmable World Model——代码即世界规则"
date: 2026-11-15
math: true
tags:
  - Notes
  - World Models
  - Memory
  - Program Synthesis
  - Video Generation
categories:
  - World Models
description: "状态内核范式的第五级（收顶）：把状态演化从「学习」换成「程序执行」——agent 生成 state schema 与规则代码，确定性引擎演化结构化世界状态（state-augmented 3D OBB），冻结的视频生成主干只负责从状态渲染画面。CombatStateBench 50 clips 上状态准确率 98.0% vs LingBot-World-V2 的 8.0%（50 次死亡事件只画出 4 次）、计数准确率 94.0% vs 40.75%/32.00%；897 帧自回归中大角度相机旋转能揭示初始视野外的角色——持久状态的直接证据。代价同样写透：程序覆盖外的规则完全冻结、写错一条规则的系统性错误比学习引擎的弥散性错误更致命（toy：status 0.653 vs 0.861，hp MAE 56.3 vs 16.2）。附 toy：覆盖率扫描 c∈{0.7,0.9,1.0}，c=1.0 规则内误差归零（hp MAE 0.31）且重放 5 次终局标准差 0.000 vs 学习引擎 17.476——可验证性是程序性的操作化收益"
---

# WM 14：Programmable World Model——代码即世界规则

> 📖 本系列精读 15 篇 world model memory 论文。本篇是**状态内核范式的第五级（收顶）：程序内核**——前置 [WM 01（两条方程）](../wm_01_why_memory/)、[WM 10 LiveWorld](../wm_10_liveworld/)（monitor）、[WM 11 WorldDirector](../wm_11_world_director/)（LLM 编排）、[WM 12 StatePlay](../wm_12_stateplay/)（双分支）、[WM 13 MASS](../wm_13_mass/)（学习的逻辑引擎）。
> 论文：*Programmable World Models*（arXiv:2609.10540v1，2026.09）。与 MASS 同门（Alaya Lab 一脉），是它的直接续作。
> 本篇所有数字按论文 v1 正文逐条核对；toy 数字来自实跑（§6.4）。
>
> 📂 **阅读方式**：正文只保留主线——结论、关键公式与总结表；推导与数字标本收进折叠块（点击展开）。

---

## 1. 这篇论文解决什么问题

### 1.1 视频生成模型当世界用：控制接口的断层

把交互式视频生成模型（LingBot-World、YUME 这一线）当「世界」用，语义层的控制断在两处：

| 断层 | 表现 | CombatStateBench 实测 |
|------|------|---------------------|
| **状态语义** | 「目标中弹死亡」这种事件无法用 prompt 表达——模型只会动镜头和姿态 | 50 次死亡事件，LingBot-World-V2 只画出 4 次（State Acc 8.0%），YUME 58.0% |
| **数量语义** | 「画面里该有 3 个敌人」——生成模型对实体计数没有概念 | 计数准确率 40.75% / 32.00% |

注意这两条**不是渲染质量问题**：三个方法的成像质量、主体/背景一致性、时序稳定性全部在同一档（§6.1 主表前四行咬得很紧）——**坏的是状态与计数，好的是像素**。这正好是 [WM 01](../wm_01_why_memory/) 两条方程的病：观测生成 $r$ 很强，世界动力学 $f$ 寄生在视觉 token 里、根本没有可编址的状态。

### 1.2 二元对立与中间路线

现有的两条路各占一个极端：

| 路线 | 可编程性 | 状态语义 | 短板 |
|------|---------|---------|------|
| 游戏引擎（程序化生成） | 完整——代码就是一切 | 显式、typed、可单元测试 | 写一个世界要一支团队；外观受资产管线约束 |
| 生成式视频模型 | 只有 prompt 与低层轨迹控制 | 无——状态在像素里 | 语义事件（死亡/计数/规则）不可控 |

本文的路线是把两者**按职责切开再拼回**：agent 写程序定义「世界是什么、规则是什么」，确定性引擎执行程序演化状态，冻结的视频生成主干只负责「世界看起来什么样」。[WM 13 MASS](../wm_13_mass/) 用学习的 Logic Engine 换掉了手写转移函数，本篇把最后这块「学习」也换成程序执行。PWM 的 related work 原文点名了两级前辈的软肋——StatePlay「状态由模型预测，误差累积」、MASS「权威状态演化仍依赖学习的转移，对转移预测误差敏感」——第五级的答案是把转移从概率模型变成**代码**。

### 1.3 五级梯度收顶

| 级 | 状态演化机制 | 规则内误差 | 可编程性 | 论文 |
|---|------------|-----------|---------|------|
| 1 | monitor 快进 | — | 无 | WM 10 LiveWorld |
| 2 | LLM 编排 | 在线、不可复现 | prompt 级 | WM 11 WorldDirector |
| 3 | 双分支联合预测 | 学习误差 | 无 | WM 12 StatePlay |
| 4 | 学习的逻辑引擎 | 学习误差（累积） | schema 声明 | WM 13 MASS |
| **5** | **程序执行** | **零（覆盖内）** | **代码级（生成/编辑/验证）** | **本篇 PWM** |

第五级换来三样新东西：**可编程**（agent 生成 state schema + 规则代码）、**可编辑**（改一行代码就改一条物理）、**可验证**（确定性重放 → 规则可单元测试）。§6.4 的 toy 把「规则内误差归零」和「规则外误差集中爆发」两个面都定量演出来。

---

## 2. 所需背景最小集

- [WM 01 §1.2](../wm_01_why_memory/)：$s_{t+1}=f(s_t,a_t,\omega_t)$ 与 $o_t=r(s_t,c_t)+\epsilon_t$ 两条方程——本篇是全系列里对这两条方程**分工最极端**的实现：$f$ 完全交给代码引擎，$r$ 完全交给生成模型；
- [WM 13 MASS](../wm_13_mass/)：typed 状态作循环记忆与同步对象的全套论证；本篇继承「显式结构化状态」的载体结论，替换掉演化机制；
- [WM 12 StatePlay](../wm_12_stateplay/)：双分支已证状态显式化涨一致性，但状态仍是预测目标——本篇把它变成程序的输出；
- [VG 01（扩散基础与 ControlNet）](../../video_generation/vg_01_diffusion_basics/)：本篇控制注入就是 ControlNet 式的旁路注入（§4.4），主干冻结、只训旁路；
- [VG 10（自回归视频生成）](../../video_generation/vg_10_video_t1/)：chunk 自回归长程渲染的思想来源（§4.5）；
- 无需游戏引擎开发背景——「引擎」在本篇指一个执行结构化规则的确定性运行时，概念上就是一个 `dict` + 规则函数。

---

## 3. 方法总览：一个交互步的完整旅程

<!-- WMFIGS:BEGIN overview -->
![WM_14_programmable_wm · 原论文Fig. 1 · 论文方法总览](images/wmfig_overview_01.png)

*图｜**论文方法总览（原论文 Fig. 1）。** 读图重点：辨认程序规则、状态转移和生成式渲染的边界。 原论文图注摘录：「Figure 1 : Overview of the programmable world model. Given a single reference image and a user description, a coding agent generates executable programs that specify entity states and interaction rules. A lightweight…」。来源：[原论文](https://arxiv.org/abs/2609.10540)。*
<!-- WMFIGS:END overview -->

**文字版流程图**（编号步骤 + 表格）：

| 步骤 | 做什么 | 关键约束 |
|------|--------|---------|
| ① 编码 | agent（coding agent）读交互历史与观察，生成/更新一份**程序** $C$：state schema（实体、字段）+ 规则（事件→状态变更） | 代码是世界的唯一规则来源；没有手写引擎 |
| ② 执行 | 确定性引擎按 $C$ 演化世界状态 $s_t$：$s_{t+1}=F_C(s_t,a_t)$。状态是结构化的——每个实体挂 state-augmented 3D OBB | 转移零学习、零随机（除非规则显式声明）；可重放、可单元测试 |
| ③ 编译 | 把 $s_{t+1}$ 编译成渲染器能吃的**三张控制图**：identity（谁）、semantic（什么）、direction（往哪动） | 从世界系状态推导，不从像素推导 |
| ④ 控制注入 | Structured Spatial ControlNet（SSC）：三张图经旁路注入**冻结的**视频生成主干，单帧或 chunk 生成 $I_{t+1}$ | 主干 $\theta$ 冻结、只训 SSC 参数 $\phi$——生成能力来自预训练，规则能力来自代码 |
| ⑤ 长程 | chunk 自回归滚动：新 chunk 以 temporal history（已生成的尾部帧）+ geometry-aligned spatial memory 为条件 | 历史在训练时随机退化（噪声/损坏/丢弃），推理时吃自己的输出 |

贯穿全文的实例：开放世界游戏（训练数据来自 Cyberpunk 2077 / Forza Horizon 6 / GTA V 的 HUD-free 录制），交互目标包括战斗（中弹、死亡、弹药）、驾驶（赛车变道）、异构实体（人+车+怪物）。897 帧自回归演示里，一次大角度相机旋转把**初始视野之外**的角色转进画面——角色状态在看不见的时段里由引擎持续演化，这是持久状态最直接的可见证据。

---

## 4. 核心原理完整推导

<!-- WMFIGS:BEGIN mechanism -->
![WM_14_programmable_wm · 原论文Fig. 3 · 关键技术机制](images/wmfig_mechanism_03.png)

*图｜**关键技术机制（原论文 Fig. 3）。** 读图重点：重点看程序如何定义状态变量与更新规则，渲染不负责决定世界真值。 原论文图注摘录：「Figure 3 : Architecture of the programmable world model. (1) Agent-orchestrated world programming starts from natural-language specifications to instantiate an executable canonical world state, which is maintained an…」。来源：[原论文](https://arxiv.org/abs/2609.10540)。*
<!-- WMFIGS:END mechanism -->

### 4.1 交互环：程序在环里，模型在环外

交互式世界模型的环写成（论文 Eq.3）：

$$
s_t \;\xrightarrow{\;F_C(a_t)\;}\; s_{t+1} \;\xrightarrow{\;P(C_{t+1})\;}\; M_{\text{ctrl}} \;\xrightarrow{\;\mathcal{G}_\theta\;}\; I_{t+1}
$$

四个环节的职责切分是这个范式的全部要义：

| 环节 | 实现 | 学习？ |
|------|------|--------|
| 状态演化 $F_C$ | 确定性引擎执行程序 $C$ | **否**——代码即规则 |
| 程序更新 $P$ | coding agent 按需生成/修改 $C$ | 是（LLM），但产物是**离散可审计的代码** |
| 状态编译 | $s_{t+1}$ → 三张控制图 | 否——确定性映射 |
| 渲染 $\mathcal{G}_\theta$ | 冻结的视频生成主干 + 可训 ControlNet | 预训练 + 旁路微调 |

世界状态本身（论文 Eq.4）：

$$
s_t=\big(E_t,\ A_t,\ Q_t;\ R_t\big)
$$

$E_t$ 实体集合、$A_t$ 动作/事件、$Q_t$ 定性状态（存活/死亡、载具状态这类语义级字段）、$R_t$ 规则集——**规则是状态的一部分**，不是模型权重的一部分。引擎转移（Eq.5）就是按 $R_t$ 对 $(E_t,A_t,Q_t)$ 做纯符号演算。

### 4.2 程序与编译：可编辑性的来源

agent 产出的程序（论文 Eq.6 的编译关系）：

$$
C=\big(\text{schema}(E),\ R\big),\qquad M_{\text{ctrl}}=\kappa\big(F_C(s_t,a_t)\big)
$$

「改一条物理」= 改一行代码，重新编译即可——对照学习式引擎（WM 11–13）：要么重训、要么指望 in-context 泛化。**编辑的粒度从「一次微调」细化到「一次 commit」**。而验证的粒度同样细化：$F_C$ 确定性 ⇒ 同一 $(s_t,a_t)$ 重放必然同一 $s_{t+1}$ ⇒ 规则可以像普通软件一样写单元测试。§6.4 toy 会把这个性质操作化成「重放标准差」。

### 4.3 三张控制图：身份、语义、方向

编译函数 $\kappa$ 把结构化状态变成空间对齐的控制张量（Eq.7–10）：

| 图 | 公式 | 内容 | 关键设计 |
|----|------|------|---------|
| identity（Eq.7） | $M^{\text{id}}_t=\text{Bank}[e]$ | 每个实体从 $K$ 个可学习槽位查一个身份嵌入 | 槽位在**序列内固定、样本间随机**——强迫渲染器学会「同一序列里同槽位 = 同一实体」的绑定，而不是记住「槽位 3 永远是小明」 |
| semantic（Eq.8） | $M^{\text{sem}}_t=\Phi_{\text{text}}(\text{class}(e))$ | 实体类别（人/车/怪物）经文本编码器嵌入 | 类别来自数据引擎的自动标注（§4.6），不靠人工 |
| direction（Eq.9） | $M^{\text{dir}}_t=\psi(v^{\text{world}}_t)$ | 7 态离散方向：forward/backward/left/right/static/up/down | **从世界系速度算，不从像面位移算**——相机旋转时像面位移全变、世界系方向不变，控制信号对相机运动免疫 |
| 拼接（Eq.10） | $M_{\text{ctrl}}=M^{\text{id}}_t\oplus M^{\text{sem}}_t\oplus M^{\text{dir}}_t$ | 三图沿通道拼合 | — |

direction 的「世界系 vs 像面」值得停一拍：像面方向是观测函数 $r$ 的性质（随相机变），世界系方向是状态 $s$ 的性质（不随相机变）。把控制信号定义在 $s$ 一侧，是 [WM 01](../wm_01_why_memory/) 状态/观测分离在控制接口上的落点。

### 4.4 Structured Spatial ControlNet：冻结主干 + 旁路注入

视频主干 $\mathcal{G}_\theta$（预训练 T2V/I2V 模型）全程冻结；SSC 参数 $\phi$ 以 ControlNet 式旁路注入（论文 Eq.12）：

$$
h^{\ell}_{\text{main}} \;\leftarrow\; h^{\ell}_{\text{main}} + r^{\ell}_\phi\big(M_{\text{ctrl}},\ h^{\ell}_{\text{main}}\big)
$$

主干特征加残差修正，$\theta$ 冻结、$\phi$ 可训。收益有二：生成能力（照片级外观、运动先验）**全部白嫖预训练**，训练只付旁路的钱；规则的改变不触碰主干——换一套规则代码不需要碰任何权重。

### 4.5 chunk 自回归与退化历史：长程的工程学

长程渲染按 chunk 滚动（论文 Eq.13–14）：第 $k$ 个 chunk 以（a）前一个 chunk 的尾部帧（temporal history）和（b）geometry-aligned spatial memory（来自 AlayaWorld 一脉的 3D 对齐空间记忆）为条件生成。训练时对 temporal history 做**随机退化**——加噪、损坏、整段丢弃——逼模型适应推理时「历史其实是自己生成的、会带伤」的分布。这是对训练-推理错配的正面处理，与 [WM 03 Memory Forcing](../wm_03_memory_forcing/) 同一主题、不同手段：记忆 forcing 是把真值喂回去矫正，这里是故意喂坏的让模型脱敏。

<details>
<summary><b>训练-推理不对称：同一个 $P(\cdot\mid\cdot)$，两个定义</b></summary>

论文对训练与推理的条件分布用了两套记号，拆开看很有信息量：

| 阶段 | 条件链 | 差异点 |
|------|--------|--------|
| 训练 | realized dynamics → representation → generated dynamics | 状态表示从**真值轨迹**（数据引擎产物）编译；渲染学「真状态 → 真画面」 |
| 推理 | state transition → representation → generated dynamics | 状态由**程序引擎**演化；渲染吃引擎状态 + 自生成历史 |

也就是说渲染器训练时**从没见过引擎产出的状态**，只在推理时第一次接上。这个 gap 靠三件事缝合：状态表示是结构化的（引擎状态与真值状态同 schema，分布差只来自规则覆盖度）；history 退化训练让条件侧分布鲁棒；主干冻结保住外观先验。gap 没有消失——规则覆盖不到的状态字段，引擎与真值各走各的（§6.4 toy 的覆盖率扫描就是这个 gap 的定量版本）。

</details>

### 4.6 数据引擎：把三个开放世界游戏变成训练集

状态-画面对（训练 SSC 的燃料）由一条全自动管线生产（3D OBB 投影即论文 Eq.15）：

| 部件 | 干什么 |
|------|--------|
| ViPE | 相机位姿 + 深度 |
| Qwen3-VL | 实体语义类别 |
| SAM3 | 实例分割与跟踪 |
| WildDet3D | 3D OBB 检测（含速度 → direction 标签） |

源数据：Cyberpunk 2077 / Forza Horizon 6 / GTA V，全部 **HUD-free** 录制——HUD 是画面里的「作弊状态」，训练数据里根本不该出现（toy 里 ammo 的设定就是这条原则的镜像：非视觉变量不进画面、只进状态）。对比 MASS 的「每游戏一份 schema + 人工轨迹」：PWM 把数据工程自动化了，代价是管线里每级自动标注的误差都会漏进训练对。

---

## 5. 训练与推理细节

| 项 | 设置 |
|----|------|
| 视频主干 | 预训练生成模型，$\theta$ **全程冻结** |
| 可训参数 | 仅 SSC 旁路 $\phi$（identity bank 的 $K$ 个槽位含在内） |
| 控制注入 | 三图沿通道拼接，逐层残差加到主干特征（Eq.12） |
| 训练数据 | 三款开放世界游戏 HUD-free 录制 + 四件套数据引擎（§4.6） |
| 历史条件 | temporal history 训练时随机退化（噪声/损坏/丢弃）；推理吃自生成尾部帧 + geometry-aligned spatial memory |
| 长程 | chunk 自回归（Eq.13–14），演示达 897 帧 |
| 交互程序 | coding agent 生成 state schema + 规则；运行时确定性执行 |
| 基线 | LingBot-World-V2（交互式视频生成）、YUME（同），同一测试集同一协议 |

一个结构性的观察：整条管线里**唯一在学的映射是「状态 → 像素」**（加上 identity bank 的实体绑定）。动力学不学（代码）、语义理解不学（借用 VLM 的自动标注）、外观先验不学（借用预训练）——学习被压缩到它不可替代的那一格里：结构化状态与照片级画面之间的渲染间隙。

---

## 6. 实验与消融

<!-- WMFIGS:BEGIN result -->
![WM_14_programmable_wm · 原论文Fig. 4 · 实验现象与对比](images/wmfig_result_04.png)

*图｜**实验现象与对比（原论文 Fig. 4）。** 读图重点：对比规则内状态准确率与规则写错时的系统性偏差。 原论文图注摘录：「Figure 4 : Qualitative comparison of entity-death interactions over five generated frames. We compare LingBot-World-v2 and YUME with our method under (a) a static camera and (b) a dynamic camera with moving entities…」。来源：[原论文](https://arxiv.org/abs/2609.10540)。*
<!-- WMFIGS:END result -->

### 6.1 主表：像素打平，状态碾压

CombatStateBench（50 clips，战斗语义事件密集；论文 Table 1）：

| 指标 | **PWM** | LingBot-World-V2 | YUME |
|------|---------|------------------|------|
| Imaging ↑ | 67.62 | 67.46 | 64.10 |
| Subject Consistency ↑ | **94.74** | 81.87 | 92.35 |
| Background Consistency ↑ | **96.98** | 91.89 | 93.63 |
| Temporal Stability ↑ | **99.00** | 96.85 | 98.76 |
| **Count Accuracy ↑** | **94.00** | 40.75 | 32.00 |
| **State Accuracy ↑** | **98.00** | 8.00 | 58.00 |

读法与前四行 vs 后两行的分裂：成像质量三方法同档（67.6 / 67.5 / 64.1），一致性 PWM 小幅领先；**计数 +53 点、状态 +40 / +90 点**。后两项是纯状态语义指标——程序内核把这两项从「生成模型的弱项」变成「引擎的强项」：引擎里实体死亡就是 `status = down`，渲染器只需要忠实地画出来。

<details>
<summary><b>两个语义指标到底怎么测的</b></summary>

| 指标 | 协议 | 规模 |
|------|------|------|
| Count Accuracy | 对生成帧数画面内实体数，VLM judge 判与预期是否一致 | 400 帧（50 clips × 8 帧） |
| State Accuracy | 死亡事件后第 3 帧采样，VLM judge 只看 RGB 判断目标状态是否正确呈现 | 50 次死亡事件 |

两个细节值得记：judge 是 Qwen3.6-27B、**只看 RGB**——评测端不接触状态，逼着「状态正确」必须体现为「画面对」；采样点在事件后第 3 帧而非当帧——状态变更需要几帧才能在画面上完成（倒地动画），协议上给了渲染的物理时间。

评测循环性的老问题（[WM 01 §7](../wm_01_why_memory/)：VLM 评生成模型）依然在，但这里它的杀伤力小一档：主结论的差距是 90 点对 8 点，量级远超 judge 噪声；且 count/state 都有明确的程序化真值（引擎说了算），不是模型自由发挥的审美题。

</details>

### 6.2 定性长程：持久状态的可见证据

- **897 帧自回归**不断裂、不漂移——chunk AR + 退化历史的组合在开放域撑住了长程；
- **大角度相机旋转实验**：初始视野外的角色，转过镜头后出现在正确的位置与状态——角色在不可见的整段时间里由引擎持续演化，「看不见时怎么演化」这个问题（[WM 01](../wm_01_why_memory/) 三轴地图第三轴）在第五级有唯一确定的答案：按代码演化；
- **minotaur 泛化**：训练集没有的怪物类别，靠 semantic 图的文本嵌入组合出来——控制接口是组合式的，不依赖每个类别见过一次；
- 赛车（Forza 域）与异构实体（人 + 载具同屏）复用同一套 schema 机制。

### 6.3 消融要点（论文报告的主线）

三张控制图逐张拆除的对照（论文消融）：去 identity → 同一实体跨 chunk 换脸/消失（实体绑定丢）；去 semantic → 类别错乱（人画成车）；去 direction → 运动方向与状态不符（世界系/像面混回去了）。三图各自承担的状态维度可以干净地分开——这本身就是「控制信号定义在状态侧」这一设计的可消融性红利。

### 6.4 toy 实验：规则内归零、规则外集中爆发、写错更致命

脚本 `scripts/world_memory_experiments/wm14_toy.py`（12 实体 hp/ammo/shield/poison、事件流 hit 50% / heal 20% / poison 20% / shield 10%、T=200、30 episodes、同一事件流重放、真值平均 161 事件/episode、终局死亡 2.6/12）。四方案唯一差别是「怎么更新状态」：

| 方案 | 机制 | 对应 |
|------|------|------|
| ImplicitState | 无持久状态；死亡 w.p. 0.6「画到尸体」才记 down；hp/ammo 恒报初值 | prompt 切换式视频世界 |
| LearnedEngine | 每事件 w.p. 0.85 精确应用，否则三选一错（伤害幅度错/打错目标/漏掉） | MASS 式学习转移 |
| Program c | 覆盖 c 比例的事件类型确定性执行，**未覆盖类型完全不生效** | PWM 程序内核 |
| ProgramBuggy | 覆盖全但 hit 伤害×1.5（把 20 抄成 30） | agent 写错一条规则 |

| 方案 | status acc @200 | hp MAE @200 | ammo MAE @200 |
|------|----------------|-------------|---------------|
| ImplicitState | 0.917 | 81.62 | 6.80 |
| LearnedEngine | 0.861 | 16.24 | 0.31 |
| Program c=0.7 | 0.897 | 9.12 | 0.00 |
| Program c=0.9 | 0.947 | 9.50 | 0.00 |
| **Program c=1.0** | **1.000** | **0.31** | **0.00** |
| ProgramBuggy | **0.653** | 56.32 | 0.00 |

四条结论，每条都是论文 claim 的 toy 版：

1. **规则内误差归零**。c=1.0 时 hp MAE 0.31（残差来自脚本对中毒「5 步各 -1」简化成「一次 -5」的时序差，不是规则执行误差）、ammo 恒 0.00——确定性执行，没有概率模型的弥散噪声。status 全程 1.000：规则引擎里死亡判断就是比较运算，不会错；
2. **覆盖不足时，误差 = 未覆盖事件通量**。c=0.7（缺 shield+poison）hp MAE 抬到 9.12、c=0.9 抬到 9.50——程序内核没有「差不多对」，覆盖外的规则**完全不生效**，误差不是弥散而是整类事件缺失。学习引擎没有覆盖概念但处处带噪（16.24），程序内核覆盖内零噪、覆盖外全错——误差的**分布形状**变了；
3. **系统性错误比弥散性错误更致命**。ProgramBuggy 一条规则抄错数字：status 掉到 0.653（全场最低，比无状态的 ImplicitState 还差）、hp MAE 56.32（学习引擎的 3.5 倍）——确定性执行把错误的效应也确定性地放大：每次 hit 都错 50%，无一幸免。程序内核的阿喀琉斯之踵不是精度是**正确性**；
4. **可验证性是操作化的**。同一事件流重放 5 次：Program 全系终局 hp 标准差 **0.000**，LearnedEngine **17.476**——确定性 ⇒ 可复现 ⇒ 可以写单元测试定位是哪条规则错了（对 ProgramBuggy，「5 次重放每次都死同一个人」本身就是指向 hit 规则的证据）。

---

## 7. 与其他论文的联系

| 论文 | 连接点 |
|------|--------|
| [WM 13 MASS](../wm_13_mass/) | 同门直接续作：继承 typed 权威状态与「状态唯一循环记忆」的全部论证，把学习的 Logic Engine 换成程序执行——MASS 的软肋（转移误差随 H 累积、72.3%@128）在第五级被架构性消除；MASS 的强项（渲染与状态解耦、按需出视图）被完整保留并升级成生成式主干 |
| [WM 12 StatePlay](../wm_12_stateplay/) | PWM 论文原文点名：StatePlay 状态由模型预测、误差累积——三级到五级是「状态从预测目标 → 学习系统的事实源 → 代码的输出」的三步收紧 |
| [WM 11 WorldDirector](../wm_11_world_director/) | 都用 LLM 写「世界怎么变」；差别在产物：WorldDirector 产出的是**在线的编排决策**（每次调用都有采样噪声、不可复现），PWM 产出的是**离线的代码**（离散、可审计、可版本化）——把 LLM 的输出从控制流降格为数据，是这条线上最关键的一步 |
| [WM 10 LiveWorld](../wm_10_liveworld/) | monitor 式演化只覆盖「所见即所得」的 dynamics；PWM 的规则覆盖度 c 是它的推广形式——toy 的 c 扫描就是一张「演化机制覆盖度」的标尺 |
| [WM 05 WorldPlay](../wm_05_worldplay/) | 都关心「世界模型里的交互一致性」；WorldPlay 在学习式世界模型里保一致性，PWM 把一致性外包给引擎、把学习预算全押到渲染 |
| [VG 01 ControlNet](../../video_generation/vg_01_diffusion_basics/) / [VG 10 自回归视频](../../video_generation/vg_10_video_t1/) | 渲染侧的全部技术来源：旁路注入 + chunk AR——第五级范式「规则交给代码、渲染交给生成模型」里，后半句的工程学就是这两篇的题 |
| AlayaWorld 一脉 | geometry-aligned spatial memory 的来源——长程 chunk AR 的空间条件；与本篇同生态，状态侧/渲染侧互为拼图 |

---

## 8. 局限与思考

1. **覆盖度是新的一等公民**。学习引擎处处带噪但处处覆盖；程序内核覆盖内零噪、覆盖外**冻结**。toy 里 c=0.7 时 hp MAE 9.12 就是「整类事件缺失」的价格。真实部署里没有真值告诉你 c 是多少——覆盖度本身需要一套评估方法（这是比准确率更难的元问题）；
2. **写错比学错更糟**。toy 的 ProgramBuggy：一条数字抄错，status 0.653 全场最低、hp MAE 56.32 是学习引擎 3.5 倍。确定性是把双刃剑——它放大正确也放大错误，且放大的错误**有一致的方向**（更难被平均掉）。agent 生成代码的验证闭环（单元测试、形式化检查）不是锦上添花，是这个范式能用的前提；
3. **程序能表达多少世界**。本篇的规则域是「事件 → 状态字段变更」（死亡、计数、弹药）——离散、符号化、可枚举。连续物理直觉（布料褶皱、流体、碰撞后的翻滚姿态）写不进这种 schema，仍然全部落在渲染器的隐式先验里。「代码即规则」的边界比口号窄；
4. **数据引擎的误差漏斗**。ViPE/Qwen3-VL/SAM3/WildDet3D 四级自动标注，每一级的错误都进训练对；对比 MASS 的人工 schema + 引擎真值轨迹（贵但准）。自动化换来的规模必然付出标注噪声的代价，论文没有量化这条漏斗的最终精度；
5. **训练-推理的 schema gap 没有完全闭合**（§4.5 折叠块）：渲染器训练时只见过真值状态，推理时第一次接引擎状态——引擎与真值的状态分布差就是覆盖度问题在渲染侧的投影；
6. **评测软肋**：CombatStateBench 50 clips 规模有限；VLM judge 只看 RGB 是优点（逼状态体现为画面）也是风险（judge 本身的偏差直接进主表）；State Acc 的 50 次死亡事件样本量对 98.0 vs 8.00 这种量级的差距够用，对更细的比较不够。

**面试可能被问的三个问题**：为什么把转移写成程序而不是继续加大学习引擎？（误差性质不同：学习的误差弥散且累积，程序的误差集中且可定位——换哪种取决于你要「平均的小错」还是「罕见的大错」，以及能不能承受后者）；冻结主干会不会限制表达力？（会——规则能改变状态，改变不了外观先验；但预训练外观先验恰好是程序写不出的那一格，分工成立）；这个范式离通用世界模拟器还差什么？（覆盖度的评估与自动扩展、连续物理的符号化、以及 agent 写代码的验证闭环——第三条 toy 已经给出反面教材）。

---

*下一篇 [WM 15：Causal JEPA](../wm_15_causal_jepa/)——离开状态内核范式，转向另一条主线：用因果表征学习回答「世界模型该学什么不变量」。全系列目录见 [WM 01 §6](../wm_01_why_memory/)。*

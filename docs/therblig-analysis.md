# 18 个动素的原文边界与系统映射

本文给每个动素标出历史来源、机器人标注边界和实现形态，属性表由机读目录提供。

## 验收清单

- [ ] 核对 18 个历史动素及其标注码，并把唯一扩展行单独标明。
- [ ] 标明原文交代的起止与本设计补充的操作化判据。
- [ ] 逐行给出时间形态、层、信息、轨道访问、载荷与接触及实现形态。
- [ ] 说明分轨保持、补充边界与点事件对原义的三个主要改动。
- [ ] 为四种投影（工具、标注、维持态与阶段监测需求）提供统一的阅读入口。

## 来源和读法

David Ferguson 的《Therbligs: The Keys to Simplifying Work》汇编了 Gilbreth 夫妇、Alan Mogensen、Ralph Barnes 与他自己的解释。
历史定义以该汇编的各小节为依据，引用中的页码是 PDF 的页码。
本文的机器人边界、信息模态、轨道、访问方式和系统归属均为本设计补充。
[Ferguson 汇编](https://web.mit.edu/allanmc/www/Therblgs.pdf)

Ferguson 分别谈到空手移动的生产性、持续静持的工效代价、延迟的成因与休息的用途。
本文按时间形态与实现层投影，不采用一套据称来自 Ferguson 的有效/无效分类。
Ferguson 的 Simo Chart 分开画每只参与动作的手，脚用于踩踏板时也可画一轨。
机器人沿用同一时间轴，并细分关节控制和传感观察。 [Simo Chart 的来源](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=1)

`SOURCE` 表示目录沿用原小节给出的边界或明确的瞬时分界。
`SUPPLEMENT` 表示目录使用设计补出的可复现边界。
原文给定主边界也可有局部补充，例如搜索放弃、静持插入和程序完成标记。
正文分别交代原文、补充理由和机器人效果，目录的 `source.notes` 保存相关说明。

## 轨道与属性表

| 轨 | G1 + Inspire 对应部位 | 使用规则 |
|---|---|---|
| `E` | 头部相机，0 个驱动自由度 | 只读 `OBSERVE`，主动视角变化由腰或腿完成 |
| `LA`、`RA` | 左臂、右臂，各 7 个自由度 | 可独立派发，需要检查扫掠包络和身体相容性 |
| `LH`、`RH` | 左手、右手，各 6 个驱动器 | 每手六路电缸尾部轴向载荷计数，另有六路独立电流。`g1-inspire@3` 的指端、指腹均无表面传感器。 |
| `W` | 腰，3 个自由度 | 独立资源，多分支有需求时显式仲裁 |
| `L` | 双腿，合计 12 个自由度，含浮动基座的支撑状态 | S0 负责平衡，行走时可另给 S1 跟踪目标的授权 |
| `S2` | 决策轨 | 记录意图绑定、计划与验证判定 |
| `MON` | 事件轨 | 记录检测、保护信号与中断 |

`V` 为视觉语义，`G` 为几何或位姿，`F` 为力或触觉，`P` 为本体感受，`T` 为任务上下文，`Q` 为预定比较标准。
`P` 作为信息代码时表示本体感受，作为动素码时表示 Position。
目录的观察模态描述能力条件，实际可用性由选定本体和现场证据确定。
在 G、H、TL、P、A、U、DA、PP、RL 中，F 的首选证据是已绑定手的 `hand-actuator-axial-force@1`。四根长指、拇指弯曲与拇指旋转各有一路 `FORCE_ACT`。连杆把接触负载传到电缸尾部，接触位置和姿态都会改变轴向读数；这六路只能报告通道载荷，不能定位触点。身份、触点几何和最终支撑分别从视觉或其他独立观测验证。
食指、中指、拇指弯曲有第三方参考标定。使用绝对 N 阈值前，须从通道模型的 `validation_record_ref` 核实本机该手、模型修订和接触工况已获批准。无名指、小指和拇指旋转在取得本机标定前只用相对计数。ST 的计量、I 的质量比较仍需各自的标准。

轨道单元格使用 `轨:访问方式`，尾随 `?` 表示可选。
同一轨出现两个访问方式时，根据目录中的 `when` 及能力模板选择允许的分支。
`+` 连接同一主层字段的多个候选或共同参与项。
表中 `temporal_form` 是主形态，条件变体留在目录 `temporal_variants`。
表的轨列展示基准动作。具体模板可组合多行，例如双工具操作 U 与手轨 H；目录的 `template_variants` 给出这一实例的精确轨和访问。
`MAINTAINED` 记录由 S0 持有的轨，`DEPEND` 记录 S1 对这种状态的依赖。
[机读目录](../therbligs/catalog.v0.yaml) · [目录结构](../therbligs/catalog.schema.json)

| code | temporal_form | primary | tracks | 动素 | 来源边界 | 辅层 | 信息 | 接触 / 载荷 | 实现与标注 |
|---|---|---|---|---|---|---|---|---|---|
| `SH` | `TRANSIENT` | `S1` | `E:OBSERVE, W:DRIVE?, L:DRIVE?, LA:DRIVE?, RA:DRIVE?, LH:DRIVE?, RH:DRIVE?` | Search／寻找 | `SOURCE` 眼或手开始寻物 → 定位所需物体 | S2+MON | V G T | NONE / NONE | S1_CAPABILITY / locate_candidates / ATOMIC / BODY:SH (INTERVAL) |
| `FD` | `EVENT` | `S1` | `E:OBSERVE` | Find／发现 | `SOURCE` 搜索成功定位的瞬间 → 同一时刻 | MON+S2 | V G | NONE / NONE | MONITOR_EVENT / BODY:FD (MARKER) |
| `ST` | `DELIBERATIVE` | `S2` | `E:OBSERVE, LA:DRIVE?, RA:DRIVE?, LH:DRIVE?, RH:DRIVE?` | Select／选定 | `SUPPLEMENT` 候选可区分并开始对照 → 绑定所需实例或数量 | S1 | V T Q F? | NONE / NONE | S2_INTERNAL / resolve_target / ATOMIC / S2:ST (INTERVAL) |
| `G` | `TRANSIENT` | `S1` | `LA:DRIVE, RA:DRIVE, LH:DRIVE, RH:DRIVE, E:OBSERVE` | Grasp／抓取 | `SOURCE` 手开始取得控制 → Use 或 Transport Loaded 开始 | S0+MON | V G F P T | MAKING / ACQUIRE | S1_CAPABILITY / acquire_object / COMPLIANCE / RETENTION / ATOMIC / BODY:G (INTERVAL) |
| `H` | `SUSTAINED` | `S0` | `LH:MAINTAINED, RH:MAINTAINED, LA:MAINTAINED?, RA:MAINTAINED?` | Hold／保持 | `SOURCE` 抓稳后静态持物 → 静态保持结束 | MON+S2 | F P | SUSTAINED / CARRY | S0_MODE / RETENTION / POSE_HOLD / BODY:H (INTERVAL) |
| `TL` | `TRANSIENT` | `S1` | `LA:DRIVE, RA:DRIVE, W:DRIVE?, LH:DEPEND, RH:DEPEND, L:MAINTAINED, E:OBSERVE` | Transport Loaded／载物移动 | `SOURCE` 抓稳后开始移动载荷 → 紧接 Release Load、Use 或 Assemble 之前 | S0 | G P V F | SUSTAINED / CARRY | S1_CAPABILITY / move_payload / move_payload_guarded_drawer / RETENTION / BALANCE / POSE_HOLD / ATOMIC / BODY:TL (INTERVAL) |
| `TE` | `TRANSIENT` | `S1` | `LA:DRIVE, RA:DRIVE, W:DRIVE?, LH:DRIVE?, RH:DRIVE?, E:OBSERVE` | Transport Empty／空手移动 | `SOURCE` 放手后或选定目标后开始空手移动 → 到达下一动作的起点 | S0 | G V P | NONE / NONE | S1_CAPABILITY / move_unloaded / ATOMIC / BODY:TE (INTERVAL) |
| `P` | `TRANSIENT` | `S1` | `LA:DRIVE, RA:DRIVE, LH:TAKEOVER, LH:DRIVE, RH:TAKEOVER, RH:DRIVE, LH:DEPEND, RH:DEPEND, E:OBSERVE` | Position／对位 | `SUPPLEMENT` 开始调整当前使用姿态 → 对准进入当前用途的容差 | S0 | G F P Q | CONSTRAINED / CARRY | S1_CAPABILITY / align_for_use / COMPLIANCE / RETENTION / ATOMIC / BODY:P (INTERVAL) |
| `A` | `TRANSIENT` | `S2+S1` | `LA:DRIVE, RA:DRIVE, LH:DRIVE, RH:DRIVE, W:DRIVE?, E:OBSERVE?` | Assemble／装配 | `SOURCE` 两个或多个部件开始接合 → 装配体被运走或手伸向下一件 | S0 | G F P T Q | CONSTRAINED / CARRY | S1_COMPOSITE / join_parts / COMPLIANCE / PROVIDER_COMPOSITE / EXPANDABLE / BODY:A (INTERVAL) |
| `U` | `TRANSIENT` | `S1+S2` | `LA:DRIVE, RA:DRIVE, LH:DRIVE, RH:DRIVE, W:DRIVE?, L:DRIVE?, E:OBSERVE?` | Use／操作 | `SUPPLEMENT` 工具或控件开始发挥预定功能 → 功能效果已记录并脱离操作 | S0 | T Q G F P V | CONSTRAINED / CARRY | S1_COMPOSITE / open_drawer / sweep_into_pan / COMPLIANCE / POSE_HOLD / RETENTION / BALANCE / PROVIDER_COMPOSITE / EXPANDABLE / BODY:U (INTERVAL) |
| `DA` | `TRANSIENT` | `S1+S2` | `LA:DRIVE, RA:DRIVE, LH:DRIVE, RH:DRIVE, W:DRIVE?, E:OBSERVE?` | Disassemble／拆卸 | `SUPPLEMENT` 对接合件或夹持件开始解离 → 测得分离或取出 | S0 | G F P T Q | BREAKING / RELEASE | S1_COMPOSITE / separate_parts / COMPLIANCE / RETENTION / PROVIDER_COMPOSITE / EXPANDABLE / BODY:DA (INTERVAL) |
| `I` | `TRANSIENT` | `S2` | `E:OBSERVE, LA:DRIVE?, RA:DRIVE?, LH:DRIVE?, RH:DRIVE?, W:DRIVE?` | Inspect／检验 | `SOURCE` 物品首次被拿起或看到 → 被释放或用于装配 | S1+MON | Q V G F? | NONE / NONE | S2_INTERNAL / measure_condition / ATOMIC / S2:I (INTERVAL) |
| `PP` | `TRANSIENT` | `S1` | `LA:DRIVE, RA:DRIVE, LH:DEPEND, RH:DEPEND, LH:TAKEOVER, LH:DRIVE, RH:TAKEOVER, RH:DRIVE, E:OBSERVE` | Pre-Position／预置 | `SUPPLEMENT` 为下一次使用开始摆放 → 物品处于下一用途的就绪姿态 | S0 | T G F P Q | CONSTRAINED / CARRY | S1_CAPABILITY / stage_for_next_use / stage_for_next_use_guarded_drawer / COMPLIANCE / RETENTION / POSE_HOLD / BALANCE / ATOMIC / BODY:PP (INTERVAL) |
| `RL` | `TRANSIENT` | `S1` | `LH:TAKEOVER, RH:TAKEOVER, LH:DRIVE, RH:DRIVE, LA:DRIVE?, RA:DRIVE?, E:OBSERVE` | Release Load／卸载 | `SUPPLEMENT` 到达目的地并开始减小握持 → 确认分离且支撑已转移 | S0 | F G P Q | BREAKING / RELEASE | S1_CAPABILITY / release_to_support / release_to_support_guarded_drawer / POSE_HOLD / RETENTION / BALANCE / ATOMIC / BODY:RL (INTERVAL) |
| `UD` | `IDLE` | `S2` | `LA:MAINTAINED?, RA:MAINTAINED?, LH:MAINTAINED?, RH:MAINTAINED?, W:MAINTAINED?, L:MAINTAINED?` | Unavoidable Delay／不可避免的等待 | `SOURCE` 某轨停止活动 → 该轨恢复另一项活动 | S0+MON | T P | NONE / NONE | NONE / POSE_HOLD / BODY:UD (INTERVAL) |
| `AD` | `IDLE` | `S2` | `LA:OBSERVE?, RA:OBSERVE?, LH:OBSERVE?, RH:OBSERVE?, W:OBSERVE?, L:OBSERVE?` | Avoidable Delay／可避免的等待 | `SOURCE` 可控原因使该轨停滞 → 该轨恢复活动 | MON | T P | NONE / NONE | NONE / BODY:AD (INTERVAL) |
| `PN` | `DELIBERATIVE` | `S2` | `—` | Plan／规划 | `SUPPLEMENT` 出现待决问题 → 决定被记录 | — | T | NONE / NONE | S2_INTERNAL / POSE_HOLD / S2:PN (INTERVAL) |
| `R` | `SUSTAINED` | `S0` | `LA:MAINTAINED?, RA:MAINTAINED?, LH:MAINTAINED?, RH:MAINTAINED?, W:MAINTAINED?, L:MAINTAINED?` | Rest for overcoming fatigue／休息恢复 | `SUPPLEMENT` 开始安排或主动休息 → 获准恢复活动 | MON+S2 | P | NONE / NONE | S0_MODE / REST / BODY:R (INTERVAL) |
| `x.locomote` | `TRANSIENT` | `S1` | `L:DRIVE, W:DRIVE?` | Locomotion／行走 | `SUPPLEMENT` 受理步态目标后启动位移 → 到达步态终点并恢复稳定支撑 | S0 | G P F | SUSTAINED / NONE | S1_CAPABILITY / locomote / LOCOMOTION_TRACKING / BALANCE / ATOMIC / BODY:LO (INTERVAL) |

## 逐项释义

### 1. Search · `SH`

**原文边界。** 眼或手开始寻找所需对象，定位到对象时结束。结束语使用 “the object is located”。
[Ferguson，第 3 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=3)

**原文提示。** 视觉对比与物料按作业顺序摆放可减少寻找。
原文也允许手参与搜索，寻找范围会影响观察和动作需求。

**本体解释。** S2 给检索条件，S1 获取候选，Monitor 提供观察流。
头部相机可直接读。换视角时驱动腰或腿。受约束的触探模板才授权所选臂手。

**补充边界。** 搜索预算耗尽或接到取消，可结束一次寻找而不发定位点标记。
目录使用瞬态能力，默认视觉搜索的非接触属性。触探必须另声明接触条件。

### 2. Find · `FD`

**原文边界。** Ferguson 用 “demarcation line” 描述寻找成功的分界。
Barnes 将它删去，认为它是寻找末尾极短的心理反应，Ferguson 保留了图示用途。
[Ferguson，第 3 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=3)

**本体解释。** S1 带证据报告 `target_localized`，Monitor 可补证，S2 更新 Context。
图上在观察轨放一个 `FD@t`，来源是符合定位条件的观测时刻。

**实现边界。** 标记位置可与 Select 的开始或完成同刻。
搜索失败、遮挡且无定位证据时省去该点。
事件没有驱动动作和动作损失。

### 3. Select · `ST`

**原文含义。** 从 “similar objects” 中辨出所需对象，也可以按数量挑选。
原文以不同颜色铅笔和数钉为例，重量可作为计数代理。
[Ferguson，第 3–4 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=3)

**补充边界。** 候选可见并进入辨别后开始，实例或数量的有效绑定被记录后结束。
这个判据区分已看见候选和已解析用户所指。

**本体解释。** S2 结合任务和观察绑定目标，S1 可运行 `resolve_target` 验证候选。
视觉、上下文与比较标准是默认依赖。称重计量加入经声明的力测量。
主形态是决策过程。若有翻拣、计量等身体动作，以相应 S1 有界窗口另记瞬态。

### 4. Grasp · `G`

**原文边界。** 从 “hand grabs” 到下一个 Use 或 Transport Loaded 开始。
原文提醒首次抓法会限制后续使用或装配，因此抓法选择与定姿有关。
[Ferguson，第 4 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=4)

**本体解释。** S1 先根据身份和几何接近，在预计接触前转低速闭合，限制高速碰触的力超调。S0 结合承载通道的轴向计数变化和物手相对运动确认握稳，然后交给保持模式。
Monitor 检查趋向邻近物、接触错物和持续滑移。

**补充分界。** S0 接管且有对象身份与稳定控制证据时记 `acquired@t`。桌面仍可提供支撑；任务所需离桌效果在后续提升检查点确认。
若随后是静持，`H` 可以紧接 `G`，而载物移动在独立的臂轨边界开始。
该分界为留给后继能力的保持令牌提供可审计的起点。

### 5. Hold · `H`

**原文边界。** 已抓住对象后维持，Ferguson 引 Barnes 说明 “no movement”。
Mogensen 与 Barnes 把静持从 Grasp 中分出，固定夹具是可替代手持的实例。
[Ferguson，第 2、4 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=4)

**本体解释。** S0 持有手轨，按逐通道标定或相对空载计数检查承载变化，再结合开度、物手相对运动判断滑移。手当夹具时，同侧臂可由 S0 维持姿态。
S2 可在已有状态上请求有限期保持，S1 继续使用匹配的状态令牌。

**本设计偏离。** 原义中的对象保持静止，机器人沿手轨的局部职责把 `H(owner=S0)` 延伸到载物移动期间。
这时臂轨标 `TL`，手轨标 `H` 并保留控制所有权和负载证据。

### 6. Transport Loaded · `TL`

**原文边界。** “begins after Grasp” 指抓取之后才开始搬动物体，在 Release Load、Use 或 Assemble 之前结束。
原文列出重量和搬运距离的工效意义。
[Ferguson，第 5 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=5)

**本体解释。** S1 驱动所选臂，所需时才申请腰。S0 维持手的握持与腿的平衡。
视觉和位姿帮助跟踪目标区域，本体状态、接触与负载观测用于安全和稳定。

**分轨理由。** 手对 S1 只开放 `DEPEND`，S1 输出不包含工具手的动作轴。
数据在 TL 窗口监督获批的臂与腰；保持手的六路轴向原始计数、标定修订和有效位仍进入观测，用于发现疑似失载。

### 7. Transport Empty · `TE`

**原文边界。** 放手后把 “the unloaded hand” 移到下一动作，也包括选定目标后到抓取前的接近。
Ferguson 认为可通过缩短工位间距减少空手搬移。
[Ferguson，第 5 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=5)

**本体解释。** S1 放置空末端到交接位姿，S0 限幅跟踪。
手形准备和腰部协助是模板选项。空手预成形可有手写入权限，但进入目标接触要越过 TE 的交接边界。

**补充判据。** 接到可测的预抓取姿态时关闭本窗口。
实际闭合和取得对象控制由单独的 `G` 记录与受理。

### 8. Position · `P`

**原文含义。** 把对象调至当前用途的 “proper orientation”，可以和载物搬运同时发生。
若初次拿取方向就适用，原文指出该调整可省略。
[Ferguson，第 5 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=5)

**补充边界。** 开始有意调整姿态，达到声明参考系下的位姿和接触公差时结束。
公差判据给 VLA 完成头、控制器与验证证据一个共同的交接条件。

**本体解释。** 外部对位变体要求所选手的 `DEPEND`；手内调整要求该手的 `TAKEOVER`。取得新 grant 并原子消费旧握持令牌后，局部阶段才可写手指。
柔顺参数随接触工况选择。手内调整时，接触点在指腹上移动会改变力臂。对位用几何观测检查位置和公差；轴向读数只在匹配的标定工况下换算载荷。

### 9. Assemble · `A`

**原文边界。** 从 “parts are placed together” 到装配体被搬动或手伸向下一零件。
原文以销入孔、倒角引导和定位结构为例。
[Ferguson，第 5–6 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=5)

**本体解释。** 目标宽泛时 S2 分解，对已验证的接合类型可由 S1 运行封装技能。
臂手可按模板选单侧或双侧，腰由需要决定。S0 做接触适配与力限。

**补充证据。** 单独记录落座、锁止或对合的效果点，即使历史区间到下一动作才结束。
参与手的力读数用于约束握持和辨认接触变化。接合轴上的载荷、部件是否落座还须由配合几何与装配标准验证。

### 10. Use · `U`

**原文含义。** 对象或机器控件按预期功能 “being operated”，其中也包括工具工作。
Ferguson 用使用钻头钻孔与安装钻头的例子说明边界。
[Ferguson，第 6 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=6)

**补充边界。** 工具或机构开始按预期产生作用时起算，声明的功能效果达到且本次工作段结束时收束。
若效果留下稳定接触，证据须指明处置，工作段结束与手部松开分别记。

**本体解释。** 开抽屉是操作受约束机构，归入此码。
S1 可封装开抽屉或扫拢动作，S2 可分解宽泛的任务。
抽屉拉手或扫具的持握可由相应手的六路轴向计数供证。机构开度、工具作用位置及扫入效果需另行观测，满码后的载荷大小记为未知。

### 11. Disassemble · `DA`

**原文含义。** Ferguson 用 “opposite of Assemble” 概括拆开接合件，也提到从加工夹具取出零件。
原文举出松卡盘取钻头，并建议检查是否可用工序安排或夹具改进减少拆卸。
[Ferguson，第 6 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=6)

**补充边界。** 开始解除既有接合或夹持时起算，有分离或取出证据时结束。
完成条件必须可区别已松动、仍卡住和已分离。

**本体解释。** 单臂或双臂根据所需支撑选相容模板。
S0 处理力限和卸载后的回弹趋势。接触力下降可触发复查；结合几何分离及仍握住部件的身份，才能区分拆开、滑脱和单纯换了接触点。

### 12. Inspect · `I`

**原文边界。** 首次拾起或看到物品开始，释放或用于装配时结束。
原文的 “predetermined standard” 可对应数量或质量，也可以靠多种感官比较。
[Ferguson，第 6–7 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=6)

**本体解释。** S1 可移动相机载体或翻看对象主动取证。Monitor 可提供观察流。
S2 Verifier 用标准版本、测量与目标引用判定所需效果。
取证窗口是瞬态，比较和判定是决策轨上的活动。

**补充证据。** 在历史区间里另记采样和判定时点。
判定较早完成时仍可从证据追溯当时使用的标准。

### 13. Pre-Position · `PP`

**原文含义。** 把对象放成适于 “next Use” 的方向，例如把笔放回容易下次拿取的笔座。
Ferguson 指出也可在载物搬运中完成。
[Ferguson，第 7 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=7)

**补充边界。** 开始为后续用途摆放时起算，满足就绪位姿或夹具标准时结束。
记录下一次用途或下一能力的入口条件，给出与当前用途对准不同的可判定目标。

**本体解释。** S1 布置下一次接手所需的位姿与约束，S0 提供保持和柔顺。用参与手的力检查摆放过程中仍有握持，用目标位姿和支撑观测验证就绪。
与 `TL` 合并时把 `PP` 记为附加语义标签。外部调整依赖已有手部令牌，手内操作在接管成功后才有写权；两个变体各需要一个手部入口。

### 14. Release Load · `RL`

**原文含义。** 对象 “reaches its destination” 时解除手的控制。
Ferguson 提醒放手所花时间只是局部指标，目标位姿会影响下一工位。
[Ferguson，第 7 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=7)

**补充边界。** 对象到达目的地后开始降低握持，测得分离并确认支撑转移时结束。
仅从手指开始运动无法判断对象是否已放稳。

**本体解释。** `release_to_support` 检查支撑并在原子接管时消费旧手部令牌。微退臂只有选用且获授权时才参与，完成时记录分离与实际处置。
释放后承载通道回到空载计数区间是卸载线索。另需证实目标面持续支撑且物手分离，才能判定 RL 结束。
放手属于 S1 能力主路径。S0 的直接模式请求只接受有界保持、减速、停止或切换 profile。

### 15. Unavoidable Delay · `UD`

**原文边界。** 从 “a hand is inactive” 到该手重新进入另一个动素。
Ferguson 提到缺料或维修等由操作者控制以外的条件引发的等待。
[Ferguson，第 8 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=8)

**本体解释。** 某一轨等待外部条件或计划中必需的同步屏障，S0 可保持该轨的安全位姿。
Monitor 提供阻塞证据，S2 记录屏障与归因。其他轨可继续工作。

**归因边界。** 暂时缺少可归因证据时保留未定状态。
低速或无新关节目标可以辅助定位时间片，具体原因来自事件与执行记录。

### 16. Avoidable Delay · `AD`

**原文含义。** 与上一类等待相对应，操作者对闲置原因 “has control”。
Ferguson 举出一只手在另一只手忙碌时可以承担工作，以及可通过维护避免的停顿。
[Ferguson，第 8 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=8)

**本体解释。** 从某轨闲置到重新活动，且有证据表明该时间片存在可派发分支或可处理的策略停滞。
Monitor 提供停滞观测，需要重新评估时发中断，S2 判定成因并调整调度。

**实现边界。** 这是规划效率或负样本记录，活动窗口的 S1 动作监督来自实际获得的写权限。
与 UD 使用同一种可观察闲置边界，区别由因果证据给出。

### 17. Plan · `PN`

**原文含义。** Ferguson 称之为 “mental function”，可在装配或检查前决定次序或检查内容。
身体可以在这一期间休息。
[Ferguson，第 8 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=8)

**补充边界。** S2 收到明确的待决事项时开始，在计划记录选择及其依据时结束。
这让时长和派发因果关系可以从决策轨重建。

**本体解释。** 只标 `S2` 决策轨。
某些身体轨可在 S0 保持，未受影响的 S1 调用仍可继续执行。

### 18. Rest for overcoming fatigue · `R`

**原文含义。** 人可以按规定或主动休息，此时呈 “lack of motion”。
原文建议在整体作业测量中计入休息时间。
[Ferguson，第 8–9 页](https://web.mit.edu/allanmc/www/Therblgs.pdf#page=8)

**补充边界。** 受理约定的休息段时开始，满足身体安全条件且获准恢复时结束。
机器人使用温度、电量和姿态等遥测定义进入和恢复条件。

**本体解释。** S0 按兼容的低功耗或阻尼 profile 维持，Monitor 提供健康观测，命中需复核的规则时发中断，S2 安排暂停。
REST profile 进入依赖安全支撑条件。已有必要的握持与平衡先按权限处置。

## 容易混淆的单元格

- **动态手轨的 `H`。** 这是与历史含义的第一处偏离。
  手内部维持相对约束时载荷可以随臂移动，标签的参考系、owner 和臂轨给出区分。
- **操作化起止。** 第二处偏离明确涉及 Select、Use、Disassemble、Pre-Position、Release Load、Plan 和 Rest。
  Position 的位姿公差同样是补充判据。Search 放弃、Grasp 后进入静持等局部补充单列。
- **点事件。** 第三处偏离是为 Find 分配点标记，成功定位时附在观察轨或事件流。
  区间训练依照 Search、Select 等实际窗口，点事件单独提供定位证据。
- **`ST` 与 `I`。** 前者在候选集里绑定对象，后者检查已定义标准。两者可以读同一传感帧，也可能复用 S1 感知证据。
  绑定和判定留在决策轨，实际取证动作按获批资源标注。
- **`P` 与 `PP`。** 两者都可与 `TL` 重叠，区别在目标谓词指向当前使用或下一次接手。
  操作中同时改变移动位置和朝向时，一个着力控制轨只有一个写授权。
- **`UD` 与 `AD`。** 分轨允许另一只手继续工作。原因依据任务屏障、外部事件与当时可行动集合归因。
  运动学信号只能帮助圈定闲置区间。

### 跨场景判界

M01 · 在同一时间窗先分轨，再判即时目的。S2 推理、选实例、对标检验分别记 PN、ST、I；主动搜索与定位瞬间拆作 SH、FD。保持、受阻、可调度空闲和主动恢复分别记 H（即使父链在动）、UD、AD、R。基座位移在 L 轨记 LO。上肢按空载移位、建立控制、交出支撑、部件接合或解离区分 TE、G、RL、A、DA；工具产生功能效果记 U，单纯载物位移记 TL。当前用途对准记 P，后续用途预置记 PP。柔性物体按可见地标和标准 Q 判界，遮挡保留 UNKNOWN。递物给人时给予侧 TL→PP→UD→RL 可与接收方 G 重叠。新增标签仍须用留出数据证明现有表示无法区分重要动作分布、边界可一致标注、能力特化不足。

## 唯一扩展

`x.locomote` 使用标注码 `LO`，覆盖腿与基座的行走策略。
开始于被受理的步态目标产生基座运动，结束于到达或安全停止证据。
`L` 由 S1 提供行走目标，腰协助须另获授权，S0 持续监督步态与平衡。
载荷状态通过参数和保持依赖表达，手轨可继续保持载荷。
正常退出只归还一次腿部步态 grant；S0 持续控制平衡。随附身体档案未批准边走边搬，需要另行验证动态支撑能力及兼容组合。

注视由 `SH` 的腰或腿分量表达，铰接机构操作归 `U`。
双手搬运用两个臂轨的 `TL` 和耦合条件表达。
手递手用一侧 `RL` 与另一侧 `G` 的时间重叠表达，支撑属于 S0 profile。
新分类要有可标注边界及数据分布差异的证据，扩展标识使用 `x.` 前缀。
发布能力时只投影通用语义，提供者的码留在其目录或协议允许的扩展字段中。

## 下游阅读

- 资源访问、四类投影、训练掩码与轨迹回放见 [推导文档](derivations.md)。
- 受理、布局选择、局部停止和证据返回见 [S1 设计](s1-design.md)。
- 跨仓执行与撤销示例见 [系统走通](../../docs/design/walkthroughs.md)。


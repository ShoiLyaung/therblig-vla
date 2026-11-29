[根目录](../CLAUDE.md) > **therbligs**

# therbligs 模块：动素目录与 schema

## 模块职责

- 设计职责：目录数据、语义边界和模板关联。输入和输出为目录修订、实现形态、分轨掩码（[S1 设计](../docs/s1-design.md)「组件和端口」）。
- `catalog.v0.yaml` 首行自注："机读事实源。具体变体按 when 绑定侧别和可选轨，同一轨的候选访问不同时生效。"
- [动素分析](../docs/therblig-analysis.md)的属性表由本目录提供。[推导](../docs/derivations.md)规定本目录如何投影为 S2 工具集、分轨标注与训练掩码、S0 维持状态和阶段监测需求。

## 修改须知

- 修改目录或 schema 前，先按根级「契约变更」与「验证」两节回总仓处理，并运行总仓检查。
- 九个手部 F 条目共用同一证据块。`G` 行用 YAML 锚点 `&hand_force_evidence` 定义 `information_evidence`，`H`、`TL`、`P`、`A`、`U`、`DA`、`PP`、`RL` 用 `*hand_force_evidence` 引用它。改动 `G` 行中的这一块会同时影响上述九行。
- 解释版本按 `catalog_revision + body_profile + capability_revision` 固定（derivations.md）。

## 入口与启动

本目录是纯数据，没有入口。本仓没有目录加载器或校验脚本（尚未实现），校验由总仓的 `python3 tools/checks/run_all.py` 完成（见根级「验证」）。

## 对外接口：catalog.v0.yaml

### 顶层

| 字段 | 当前值 |
|---|---|
| `catalog_revision` | `"0.2.0"` |
| `body_profile` | `g1-inspire@3` |
| `global_modes.continuous` | `["BALANCE"]` |
| `global_modes.on_protection` | `["PROTECTIVE"]` |
| `rows` | 19 行：18 个历史动素加唯一扩展 `x.locomote` |

### 条目一览

| code | 名称 | `temporal_form`（变体） | `layers.primary` | `realization.kind` | `capability_templates` | `composition_options` | `label` |
|---|---|---|---|---|---|---|---|
| `SH` | 寻找 / Search | `TRANSIENT` | S1 | `S1_CAPABILITY` | `locate_candidates` | `ATOMIC` | SH · INTERVAL · BODY |
| `FD` | 发现 / Find | `EVENT` | S1 | `MONITOR_EVENT` | — | — | FD · MARKER · BODY |
| `ST` | 选定 / Select | `DELIBERATIVE`（`TRANSIENT`） | S2 | `S2_INTERNAL` | `resolve_target` | `ATOMIC` | ST · INTERVAL · S2 |
| `G` | 抓取 / Grasp | `TRANSIENT` | S1 | `S1_CAPABILITY` | `acquire_object` | `ATOMIC` | G · INTERVAL · BODY |
| `H` | 保持 / Hold | `SUSTAINED` | S0 | `S0_MODE` | — | — | H · INTERVAL · BODY |
| `TL` | 载物移动 / Transport Loaded | `TRANSIENT` | S1 | `S1_CAPABILITY` | `move_payload`、`move_payload_guarded_drawer` | `ATOMIC` | TL · INTERVAL · BODY |
| `TE` | 空手移动 / Transport Empty | `TRANSIENT` | S1 | `S1_CAPABILITY` | `move_unloaded` | `ATOMIC` | TE · INTERVAL · BODY |
| `P` | 对位 / Position | `TRANSIENT` | S1 | `S1_CAPABILITY` | `align_for_use` | `ATOMIC` | P · INTERVAL · BODY |
| `A` | 装配 / Assemble | `TRANSIENT` | S2、S1 | `S1_COMPOSITE` | `join_parts` | `PROVIDER_COMPOSITE`、`EXPANDABLE` | A · INTERVAL · BODY |
| `U` | 操作 / Use | `TRANSIENT` | S1、S2 | `S1_COMPOSITE` | `open_drawer`、`sweep_into_pan` | `PROVIDER_COMPOSITE`、`EXPANDABLE` | U · INTERVAL · BODY |
| `DA` | 拆卸 / Disassemble | `TRANSIENT` | S1、S2 | `S1_COMPOSITE` | `separate_parts` | `PROVIDER_COMPOSITE`、`EXPANDABLE` | DA · INTERVAL · BODY |
| `I` | 检验 / Inspect | `TRANSIENT`（`DELIBERATIVE`） | S2 | `S2_INTERNAL` | `measure_condition` | `ATOMIC` | I · INTERVAL · S2 |
| `PP` | 预置 / Pre-Position | `TRANSIENT` | S1 | `S1_CAPABILITY` | `stage_for_next_use`、`stage_for_next_use_guarded_drawer` | `ATOMIC` | PP · INTERVAL · BODY |
| `RL` | 卸载 / Release Load | `TRANSIENT` | S1 | `S1_CAPABILITY` | `release_to_support`、`release_to_support_guarded_drawer` | `ATOMIC` | RL · INTERVAL · BODY |
| `UD` | 不可避免的等待 / Unavoidable Delay | `IDLE` | S2 | `NONE` | — | — | UD · INTERVAL · BODY |
| `AD` | 可避免的等待 / Avoidable Delay | `IDLE` | S2 | `NONE` | — | — | AD · INTERVAL · BODY |
| `PN` | 规划 / Plan | `DELIBERATIVE` | S2 | `S2_INTERNAL` | — | — | PN · INTERVAL · S2 |
| `R` | 休息恢复 / Rest for overcoming fatigue | `SUSTAINED` | S0 | `S0_MODE` | — | — | R · INTERVAL · BODY |
| `x.locomote` | 行走 / Locomotion | `TRANSIENT` | S1 | `S1_CAPABILITY` | `locomote` | `ATOMIC` | LO · INTERVAL · BODY |

各行的轨、信息、接触与 S0 模式类见 therblig-analysis.md「轨道与属性表」，下表只补充目录中的结构性特征：

| 特征 | 出现位置 |
|---|---|
| `monitoring.mode` 非 `TEMPLATES` | `FD` 为 `PARENT`，`PN` 为 `BASELINE` |
| `template_variants`（`compose_codes`） | `TL`：`move_payload_guarded_drawer`（TL、H）；`U`：`open_drawer`（U）、`sweep_into_pan`（U、H）；`PP`：`stage_for_next_use_guarded_drawer`（PP、H）；`RL`：`release_to_support_guarded_drawer`（RL、H） |
| `monitoring.variant_overrides` | `TL`、`PP`、`RL` 的抽屉扶持变体 |
| `required_feature_choices` | `P`、`PP`：`[["external_alignment", "in_hand_alignment"]]` |
| `realization.active_s0_profile` | 仅 `G`：`hand.acquire_slow` |
| `information_evidence`（`hand-actuator-axial-force@1`，`DATASHEET_DECLARED`） | `G H TL P A U DA PP RL` |
| `information_alternatives`（均为 `NEEDS_VALIDATION`） | `G H TL P A U DA PP RL x.locomote` |

## 数据模型：catalog.schema.json

JSON Schema 2020-12，`$id` 为 `catalog.schema.json`，各对象均为 `additionalProperties: false`。

- 顶层必需字段：`catalog_revision`、`body_profile`、`global_modes`（`continuous`、`on_protection`）、`rows`。
- `Row` 必需字段：`code`、`name`、`source`、`temporal_form`、`temporal_variants`、`layers`、`information`、`information_optional`、`tracks`、`contact`、`monitoring`、`realization`、`label`、`train_mask`、`state_left`。
- `Row` 可选字段：`information_evidence`、`information_alternatives`、`template_variants`、`required_feature_choices`。

### 枚举

| 定义 | 取值 |
|---|---|
| `source.defined_by` | `SOURCE` `SUPPLEMENT` |
| `TemporalForm` | `EVENT` `TRANSIENT` `SUSTAINED` `DELIBERATIVE` `IDLE` |
| `Layer` | `S1` `S2` `S0` `MON` |
| `InfoCode` | `V` `G` `F` `P` `T` `Q` |
| `TrackId` | `E` `LA` `RA` `LH` `RH` `W` `L` |
| `TrackRule.access` | `OBSERVE` `DRIVE` `DEPEND` `TAKEOVER` `MAINTAINED` |
| `TrackRule.when` | `side`（`LEFT` `RIGHT`）、`phase`、`feature`（后两项为小写蛇形） |
| `Contact.regime` | `NONE` `MAKING` `SUSTAINED` `CONSTRAINED` `BREAKING` |
| `Contact.payload` | `NONE` `ACQUIRE` `CARRY` `RELEASE` |
| `realization.kind` | `S1_CAPABILITY` `S1_COMPOSITE` `S2_INTERNAL` `S0_MODE` `MONITOR_EVENT` `NONE` |
| `realization.composition_options` | `ATOMIC` `PROVIDER_COMPOSITE` `EXPANDABLE` |
| `label.form` / `label.lane` | `INTERVAL` `MARKER` / `BODY` `S2` `MON` |
| `ResourceExit.disposition` | `RELEASED` `KEEP_MAINTAINED` `TRANSFERRED` `RECOVERY_REQUIRED` |
| `monitoring.mode` | `TEMPLATES` `PARENT` `BASELINE` |
| 监测 `kind_id` | `generic/target_identity@1` `generic/motion_envelope@1` `generic/posture_balance@1` `generic/contact_force_envelope@1` `generic/people_workspace@1` `generic/progress_duration@1` |
| `EvidenceValidationStatus` | `DATASHEET_DECLARED` `NEEDS_VALIDATION` `VALIDATED` |

### 条件约束

- `code` 须匹配 `^(?:[A-Z][A-Z0-9]*|x\.[a-z][a-z0-9_.-]*)$`，扩展条目使用 `x.` 前缀。`label.code` 只允许大写码，所以 `x.locomote` 的标注码是 `LO`。
- `track` 为 `E` 时，`access` 只能是 `OBSERVE`。
- `disposition` 为 `KEEP_MAINTAINED` 时必须带 `mode_class`，其他处置不得带。
- `validation_status` 为 `VALIDATED` 时必须带 `validation_record_ref`。
- `monitoring.mode` 为 `TEMPLATES` 时至少要有一个模板，其他模式下 `templates` 必须为空。
- `sensor_requirement.sensing_location` 为 `ACTUATOR_AXIAL` 或 `JOINT_TORQUE` 时必须给出 `channel_axis_roles`。`raw_type` 为 `INTEGER` 时，`raw_range` 须为整数。`available` 恒为 `true`。
- `state_left` 每项是 `ResourceExit`（`tracks`、`when`、`disposition`）或 `FactExit`（`fact`）之一。
- `required_feature_choices` 的每组至少两项。

## 字段如何被消费

完整对照见 derivations.md「目录字段与输出」，要点摘录如下。

- `tracks[].when`：`side` 按能力选侧绑定，`feature` 启用变体，`phase` 选择局部阶段。`required_feature_choices` 的每组恰选一项。
- `handoff: TAKEOVER` 与 `post_handoff: DRIVE` 合并为一个必需的 `semantics.resources[].access=TAKEOVER`。后者只决定原子接管成功后的局部写掩码。
- `train_mask.active` 是基准行的候选集合。若存在变体轨表，先从变体重算，再由实际获准的资源访问收窄。`maintained` 记录该调用使用的维持状态；`observed` 与传感器可用性一起生成条件输入的有效性。
- `state_left` 将资源交接和事实分开编码，`note` 仅供人阅读，实际处置以本次 Result 为准。

## 测试与质量

本仓没有针对目录的测试或校验脚本（尚未实现）。总仓的 `tools/checks/run_all.py` 负责核对目录、训练掩码、D12 用例与公共契约（见根级「验证」）。

## 常见问题 (FAQ)

- **为什么 `H` 会和 `TL` 同时出现？** therblig-analysis.md 说明这是本设计的偏离：机器人沿手轨的局部职责把 `H(owner=S0)` 延伸到载物移动期间，这时臂轨标 `TL`，手轨标 `H`。
- **为什么 `FD` 没有能力模板？** derivations.md：`realization.kind=MONITOR_EVENT` 表示可传递的点标记，该类不分配工具或驱动。它的 `label.form` 为 `MARKER`。
- **如何新增动素？** therblig-analysis.md 要求新分类有可标注边界及数据分布差异的证据，扩展标识使用 `x.` 前缀；新增标签还须用留出数据证明现有表示无法区分重要动作分布、边界可一致标注、能力特化不足。
- **手部力读数能换算为 N 吗？** 目录 `caveats` 写明：参考标定未报告小指、无名指和拇指旋转的系数，现场标定前只允许相对空载基线的计数阈值。这六路是电缸尾端轴向载荷，不能定位接触。

## 相关文件清单

- `therbligs/catalog.v0.yaml`
- `therbligs/catalog.schema.json`
- `therbligs/.gitkeep`

## 变更记录 (Changelog)

- 2026-11-29 04:32:03：初始化架构扫描时创建本文件。

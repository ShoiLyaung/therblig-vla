[根目录](../../CLAUDE.md) > src > **therblig_vla**

# therblig_vla 包：S1 策略服务与局部运行时

## 现状

本包版本为 `0.1.0`。第一阶段已实现 `semantics/` 的目录加载与四类离线投影，以及 `protocol/` 的 v1 契约读取与锁校验。其余八个子包保留 [S1 设计](../../docs/s1-design.md) 中的接口位置。

## 模块职责

S1 设计「组件和端口」原文：S1 接收结构化子任务，将其转为局部技能，根据观测控制已获授权的轨。S2 授予目标与约束，S0 授予实际写资源并负责最终控制。S1 每次启动将策略版本、本体、资源和证据要求固定到一次执行。

## 子包索引

S1 设计「组件和端口」表按目录名列出设计职责，下表按名称对应到本包子包。该表的 `therbligs/` 一行对应仓库根的 [therbligs/](../../therbligs/CLAUDE.md)，不在本包内。

| 子包 | 设计职责 | 输入和输出 | 现状 |
|---|---|---|---|
| `semantics/` | 模板与目录投影 | 目录、本体与选择条件 → 卡片语义、分轨、维持状态和监测需求 | 已实现 A–D 投影 |
| `policies/` | `BaseVLAPolicy` 适配与注册 | 模型版本、动作表示、可用能力和模态 | 空 `__init__.py` |
| `inference/` | 条件编码和动作块解码 | 目标、观察、有效掩码和局部进度 | 空 `__init__.py` |
| `runtime/` | 执行账本、S0 控制会话、停止和终态回报 | Invocation、grant、控制器处置和 Result | 空 `__init__.py` |
| `protocol/` | 公共契约读取 | 契约目录、OpenAPI 版本与 SHA-256 锁 | 已实现按需读取和整树校验 |
| `api/` | HTTP 服务入口 | 能力发现、受理、状态、取消与可选预测 | 空 `__init__.py` |
| `environments/` | 设备、仿真和 S0 接口适配 | 已授权控制目标、实测状态和本体特性 | 空 `__init__.py` |
| `datasets/`、`training/`、`evaluation/` | 研究入口 | 离线轨迹、策略训练条件及闭环评估记录 | 均为空 `__init__.py` |

S1 设计中适用于整个包的约束（原文摘录）：

- 可导入的研究组件与独立执行服务使用同一语义投影和动作表示。
- 研究入口可用观测快照评价一个策略，控制入口还要求 S0 会话与已验证授权。
- 宿主和任务记忆在 S2。S1 的工作会话按调用创建，结束后丢弃推理隐状态、分块队列和局部路由状态。
- 跨调用可以共享模型权重和不可变索引。持久幂等账本按协议保存请求摘要、句柄、终态及证据，用于查询与对账。
- S1 的新推理会话只以当前结构化调用、观察和有效保持依赖建立条件，不从账本继承目标或策略隐状态。

## 入口与启动

从本仓根目录运行 `.venv/bin/python -m therblig_vla.protocol.lock --check` 可核对全部 49 个契约文件。Python 调用方用 `protocol.load_contracts()` 读取 schema 和示例。HTTP 服务与训练入口留在后续阶段。

## 对外接口

当前 Python 接口包括 `load_catalog`、`parse_body_profile`、`project_toolset`、`project_card_semantics`、`bind_invocation`、`project_s0_modes`、`project_monitoring`。本体通过参数传入投影函数。以下 HTTP 接口为设计约定，以[协议 v1](../../../policy-harness/docs/protocol-v1.md)为准。

- S2 → S1 API：capability discovery / invocation / cancel / lookup（s1-design.md「数据与命令方向」）。
- s1-design.md 正文中明确出现的 HTTP 端点只有 `POST /v1/executions`。它在预留前拒绝 `PREDICTION` 及 `EXPANDABLE`，并保存拒绝原因（「受理顺序」第 4 步）。
- 受理顺序、资源角色映射、运行中守卫、取消与终态规则见 s1-design.md「调用和授权」与「分块执行与局部停止」。
- 已实现且通过适用性验证的能力才进入对外发现列表（s1-design.md「自目录生成」）。

## 关键依赖与配置

依赖与工具配置见 [pyproject.toml](../../pyproject.toml)。本包要求 Python ≥3.11，运行时使用 PyYAML 和 jsonschema。`load_catalog()` 默认从源码树查找目录，调用方也可显式传入文件路径。下列策略和仿真框架仍为设计候选。

- 策略基线：计划选 openpi π0.5 为基线，Isaac-GR00T N1.7 为备选（s1-design.md「模型适配端口」）。
- 仿真接口候选为 Isaac Sim 6.2 与 Isaac Lab 3.0（s1-design.md「验收用例」）。
- 解释版本按 `catalog_revision + body_profile + capability_revision` 固定（derivations.md）。
- `.gitignore` 中的本地配置 `/configs/local.json` 不入库。

## 数据模型

`Catalog`、`Row` 和投影结果使用冻结的数据类。卡片级 `CardSelection` 指定组合形态和特征，调用级 `InvocationBinding` 选择侧别与特征。以下策略适配与动作块结构属于后续设计。

模型适配端口（s1-design.md「模型适配端口」）：

```text
BaseVLAPolicy descriptor:
  backend_id, policy_version, supported_capabilities
  body_profile_selectors, input_modalities
  action_representation, axis_order, action_horizon

infer(conditioning, observation_window, latent_state) ->
  local_action_chunk, local_completion_hint, next_latent_state
```

动作块概念字段（s1-design.md「动作块」）：

```text
local_chunk (概念字段)
  execution_id, body_id, controller_epoch, sequence
  grants: [{resource_id, grant_generation}, ...]
  action_axis_ids, action_representation, frame_id, units
  observed_revision, valid_from, valid_until, targets
```

- `observation_window` 固定六路顺序、原始整数计数、标定修订及逐路有效／饱和位。策略张量输入 `L_raw / 1000` 及相同掩码，策略输入不以 `F_est` 替换原始计数（s1-design.md、derivations.md「共轭和 trace→simo」）。
- `latent_state` 限于当前调用，可在同一模型批中按执行句柄隔离。

## 测试与质量

在本仓根目录运行 `.venv/bin/pytest -ra`。单测覆盖严格 YAML、目录不变量、变体与四类投影。跨仓测试读取契约卡片、本体和场景 SIMO 表，逐项核对派生字段与掩码。监测证据角色须取自卡内资源角色，另可引用 `invocation`（见 policy-harness 契约测试）。后续运行时与训练测试可参考：

- s1-design.md「验收用例」的 8 个用例。
- derivations.md「训练方案和 openpi 掩码位置」：在固定 noise 和有效输入时扰动无效示范通道，比较有效维损失及梯度；测试窗口拼接处终止，以及携带时对手部输出轴的拒绝。

开发环境、Ruff 命令及总仓联合检查见[根级验证说明](../../CLAUDE.md#验证)。

## 常见问题 (FAQ)

- **可以先在本包里定义协议对象吗？** 协议对象以协议 v1 为准。改公共契约须按根级「契约变更」回总仓登记，不在子仓直接改。
- **子包的设计细节去哪里找？** `semantics/` 与目录投影看 derivations.md；`policies/`、`inference/` 看 s1-design.md「模型适配端口」；`runtime/` 看「调用和授权」「分块执行与局部停止」；`training/` 看 derivations.md「训练方案和 openpi 掩码位置」。
- **由谁来写实现？** 按根级末行，模型选择和调用预算遵循 `~/.claude/rules/model-budget.md`。

## 相关文件清单

以下包内路径相对于 `src/therblig_vla/`。设计文档路径相对于仓库根目录。

- `__init__.py`
- `_paths.py`、`_yaml.py`：源码目录定位与严格 YAML 读取。
- `protocol/contracts.py`、`protocol/lock.py`：契约定位、版本与摘要校验。
- `protocol/contracts_v1.lock.json`：公共契约的标签、提交、版本和文件摘要。
- `semantics/{model,errors,loader,body,variants}.py`：冻结模型、错误层级、目录加载、本体解析与模板选择。
- `semantics/{capability,masks,s0_modes,monitoring}.py`：A、B、C、D 的投影实现。
- 设计依据：`docs/s1-design.md`、`docs/derivations.md`

## 变更记录 (Changelog)

- 2026-11-30：补充第一阶段已实现的 Python 接口、模块索引与离线验证命令。
- 2026-11-29 04:32:03：初始化架构扫描时创建本文件，记录各子包均为空骨架。

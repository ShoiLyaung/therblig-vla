[根目录](../../CLAUDE.md) > src > **therblig_vla**

# therblig_vla 包：S1 策略服务与局部运行时

## 现状

本包版本为 `0.1.0`。目录投影和部署包共同生成脚本能力卡。局部运行时通过内存 S0 执行脚本，分发器和 WSGI 应用提供六个核心操作。

## 模块职责

S1 设计「组件和端口」原文：S1 接收结构化子任务，将其转为局部技能，根据观测控制已获授权的轨。S2 授予目标与约束，S0 授予实际写资源并负责最终控制。S1 每次启动将策略版本、本体、资源和证据要求固定到一次执行。

## 子包索引

S1 设计「组件和端口」表按目录名列出设计职责，下表按名称对应到本包子包。该表的 `therbligs/` 一行对应仓库根的 [therbligs/](../../therbligs/CLAUDE.md)，不在本包内。

| 子包 | 设计职责 | 输入和输出 | 现状 |
|---|---|---|---|
| `semantics/` | 模板与目录投影 | 目录、本体与选择条件 → 卡片语义、分轨、维持状态和监测需求 | 已实现 A–D 投影 |
| `policies/` | 策略注册与调用会话 | `BasePolicy`、`ScriptedPolicy`、动作块与完成记录 | 按模板和版本执行离线脚本 |
| `inference/` | 条件编码和动作块解码 | 目标、观察、有效掩码和局部进度 | 空 `__init__.py` |
| `runtime/` | 执行账本、取消与终态回报 | Invocation、grant、控制器处置和 Result | SQLite 持久受理与回查，`Runtime.step()` 逐次推进 |
| `protocol/` | 契约校验与能力发布 | 契约锁、OpenAPI、部署包和目录投影 | RFC 8785 摘要、逐操作校验、卡片装配与发布阻断 |
| `api/` | 核心执行服务入口 | 健康、能力列表、创建、读取、取消、回查 | `dispatcher.py` 分发原始报文，`wsgi.py` 提供带鉴权的 HTTP 绑定 |
| `environments/` | S0 端口与确定性假体 | 预留、激活、轴目标、保持令牌与控制器记录 | `InMemoryS0` 实现仲裁，`SceneHook` 在动作块被接受后更新场景 |
| `datasets/`、`training/`、`evaluation/` | 研究入口 | 离线轨迹、策略训练条件及闭环评估记录 | 均为空 `__init__.py` |

S1 设计中适用于整个包的约束（原文摘录）：

- 可导入的研究组件与独立执行服务使用同一语义投影和动作表示。
- 研究入口可用观测快照评价一个策略，控制入口还要求 S0 会话与已验证授权。
- 宿主和任务记忆在 S2。S1 的工作会话按调用创建，结束后丢弃推理隐状态、分块队列和局部路由状态。
- 跨调用可以共享模型权重和不可变索引。持久幂等账本按协议保存请求摘要、句柄、终态及证据，用于查询与对账。
- S1 的新推理会话只以当前结构化调用、观察和有效保持依赖建立条件，不从账本继承目标或策略隐状态。

## 入口与启动

从本仓根目录运行 `.venv/bin/python -m therblig_vla.protocol.lock --check` 可核对全部 49 个契约文件。Python 调用方用 `protocol.load_contracts()` 读取 schema 和示例。环回 HTTP 用 `api.wsgi.make_wsgi_app(runtime, publication, credential=...)` 装配，配合 `RawTargetRequestHandler` 保留转义路径段。凭据由调用方提供。

环回绑定只从收到的请求头读取 bearer 凭据、幂等键和报文类型。请求体上限 `max_body_bytes` 默认 1 MiB，超限返回 413，提前读到 EOF 返回 400。处理器的套接字空闲超时默认为 5 秒。这些数值和状态码是本地 HTTP 绑定的选择。

## 对外接口

投影接口包括 `load_catalog`、`parse_body_profile`、`project_toolset`、`project_card_semantics`、`bind_invocation`、`project_s0_modes`、`project_monitoring` 和 `project_state_left`。本体通过参数传入投影函数。HTTP 接口以[协议 v1](../../../policy-harness/docs/protocol-v1.md)为准。

- S2 通过 `/v1/health` 与 `/v1/capabilities` 探活和发现，经 `/v1/executions` 创建，按执行 ID 读取或取消。创建回执丢失时，经 `/v1/invocations/{invocation_id}` 回查原执行。
- s1-design.md 正文中明确出现的 HTTP 端点只有 `POST /v1/executions`。它在预留前拒绝 `PREDICTION` 及 `EXPANDABLE`，并保存拒绝原因（「受理顺序」第 4 步）。
- 受理顺序、资源角色映射、运行中守卫、取消与终态规则见 s1-design.md「调用和授权」与「分块执行与局部停止」。
- 已实现且通过适用性验证的能力才进入对外发现列表（s1-design.md「自目录生成」）。

## 关键依赖与配置

本包要求 Python ≥3.11。PyYAML 读取目录与部署包，jsonschema、referencing 和 jsonschema-specifications 校验契约，rfc8785 生成规范 JSON 供摘要计算使用。`load_catalog()` 默认从源码树查找目录，调用方也可显式传入文件路径。版本约束与开发工具见 [pyproject.toml](../../pyproject.toml)。

- 策略基线：计划选 openpi π0.5 为基线，Isaac-GR00T N1.7 为备选（s1-design.md「模型适配端口」）。
- 仿真接口候选为 Isaac Sim 6.2 与 Isaac Lab 3.0（s1-design.md「验收用例」）。
- 解释版本按 `catalog_revision + body_profile + capability_revision` 固定（derivations.md）。
- `.gitignore` 中的本地配置 `/configs/local.json` 不入库。

## 数据模型

`Catalog`、`Row` 和投影结果使用冻结的数据类。卡片级 `CardSelection` 指定组合形态和特征，调用级 `InvocationBinding` 选择侧别与特征。脚本策略通过 `PolicyContext` 接收授权，输出 `ActionChunk` 或 `Completion`。以下为学习策略适配端口与动作块的设计草案。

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

在本仓根目录运行 `.venv/bin/pytest -ra`。单测覆盖严格 YAML、目录投影、卡片与报文校验、脚本策略、S0 仲裁，以及 SQLite 受理、取消、重启回查与分发。黄金测试用公共卡片、本体和场景 SIMO 表核对派生字段与掩码。

HTTP 集成测试覆盖六个操作、鉴权、报文边界及账本或控制器不可用。端到端测试在进程内和环回 HTTP 上使用固定修订的 harness-core，核对 A01 保持链、独立 S0 记录、终态篡改与 F01 回执丢失后的对账。两道验收门槛及要求模式命令见[根级验证说明](../../CLAUDE.md#验证)。

后续训练与策略评估可参考：

- s1-design.md「验收用例」的 8 个用例。
- derivations.md「训练方案和 openpi 掩码位置」：在固定 noise 和有效输入时扰动无效示范通道，比较有效维损失及梯度；测试窗口拼接处终止，以及携带时对手部输出轴的拒绝。


## 常见问题 (FAQ)

- **可以先在本包里定义协议对象吗？** 协议对象以协议 v1 为准。改公共契约须按根级「契约变更」回总仓登记，不在子仓直接改。
- **子包的设计细节去哪里找？** `semantics/` 与目录投影看 derivations.md；`policies/`、`inference/` 看 s1-design.md「模型适配端口」；`runtime/` 看「调用和授权」「分块执行与局部停止」；`training/` 看 derivations.md「训练方案和 openpi 掩码位置」。
- **由谁来写实现？** 按根级末行，模型选择和调用预算遵循 `~/.claude/rules/model-budget.md`。

## 相关文件清单

以下包内路径相对于 `src/therblig_vla/`。设计文档路径相对于仓库根目录。

- `__init__.py`
- `_paths.py`、`_yaml.py`：源码目录定位与严格 YAML 读取。
- `protocol/{contracts,lock,canonical,validation,deployment,cards}.py`：契约定位与锁校验、规范 JSON 与摘要、逐操作校验、部署包加载和能力发布。
- `protocol/contracts_v1.lock.json`：公共契约的标签、提交、版本和文件摘要。
- `semantics/{model,errors,loader,body,variants}.py`：冻结模型、错误层级、目录加载、本体解析与模板选择。
- `semantics/{capability,masks,s0_modes,monitoring,state_left}.py`：A–D 投影与成功退出后的资源处置。
- `policies/{base,registry,scripted}.py`：策略接口、注册表与离线脚本会话。
- `environments/{clock,port,memory}.py`：手工时钟、S0 端口与内存控制器。
- `runtime/{ids,timing,ledger,runtime}.py`：执行 ID、时间窗口、SQLite 账本与执行推进。
- `api/{dispatcher,wsgi}.py`：六个核心操作的分发器与 WSGI 绑定。
- 设计依据：`docs/s1-design.md`、`docs/derivations.md`

## 变更记录 (Changelog)

- 2026-11-30：补充第一阶段已实现的 Python 接口、模块索引与离线验证命令。
- 2026-11-29 04:32:03：初始化架构扫描时创建本文件，记录各子包均为空骨架。

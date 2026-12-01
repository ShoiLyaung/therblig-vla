# Therblig VLA 工作约定

## 设计依据

跨层职责、场景基线和研究边界以总仓的[决策登记](../docs/design/README.md#决策登记)为准。
策略实现遵循 [S1 设计](docs/s1-design.md)，目录标签与训练掩码见[动素分析](docs/therblig-analysis.md)及[推导](docs/derivations.md)。
对接 S2 时，以[协议 v1](../policy-harness/docs/protocol-v1.md)核对能力卡、调用、执行与证据。

## 契约变更

改公共契约（schemas、examples、openapi）不得在子仓直接改，须回总仓登记 D13+，裁决后再升契约版本、两端更新钉住的修订。

## 验证

在本仓根目录使用 Python 3.12 创建独立开发环境并验证：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest -ra
.venv/bin/python -m therblig_vla.protocol.lock --check
```

契约默认从 `../policy-harness/contracts/v1` 读取，也可用 `THERBLIG_VLA_CONTRACTS_DIR` 指定目录。单独检出本仓时可运行单测，依赖缺失兄弟目录的测试会说明跳过原因。显式设置的契约路径无效时，检查报错。

A01 端到端测试使用兄弟仓 main 的 `0ebeaecc4e714e3cccd605c03f56188586841116`。从本仓根目录运行：

```bash
.venv/bin/pip install -e ../policy-harness/packages/harness-core
git -C ../policy-harness rev-parse HEAD
git -C ../policy-harness diff --exit-code contracts-v1.0-alpha HEAD -- contracts/
THERBLIG_VLA_REQUIRE_E2E=1 .venv/bin/pytest -ra tests/integration tests/e2e
```

pytest 在报告中列出预期与实际修订、git describe、契约树和导入路径。默认模式下，缺少兄弟仓、场景、安装包或修订不符时跳过 e2e；要求模式下这些情况直接失败。已安装包的导入错误及接口不兼容均报错。

当前门槛是五相子图在进程内与环回 HTTP 下均通过正常执行、终态证据篡改和 F01 创建回执丢失三种用例。S2 直接从 S0 读取独立控制器记录；S1 由夹具显式调用 `Runtime.step()` 推进，GET 与 lookup 只读。完整七相测试仅在实际发布失败与 ISSUE-21 登记精确吻合时跳过。目录与部署包解除 TE 阻断后，最终门槛要求七相用例也在两种传输下通过。

总仓检查使用总仓独立虚拟环境和 Node.js。
在总仓运行 `python3 tools/checks/run_all.py`，核对目录、训练掩码、D12 用例与公共契约。
仅验证公共契约时，在总仓执行 `python3 -m pytest policy-harness/tests/contract`。

模型选择和调用预算遵循 `~/.claude/rules/model-budget.md`。

---

> 变更记录：2026-11-29 04:32:03 初始化架构扫描，在上文三节之后追加以下栏目；上文内容未改动。
> 2026-11-29 将 `docs/` 导读并入本文件「文档导读」一节，不再单设 `docs/CLAUDE.md`。
> 2026-11-30 更新第一阶段目录投影、契约锁、开发环境和验证命令。

## 项目概览

本仓为 S1 子仓。按 [S1 设计](docs/s1-design.md)，S1 接收结构化子任务，将其转为局部技能，根据观测控制已获授权的轨；S2 授予目标与约束，S0 授予实际写资源并负责最终控制。
[机读目录](therbligs/catalog.v0.yaml)是动素属性的事实源，[推导](docs/derivations.md)规定它如何投影为 S2 能力发现、训练分轨标签、S0 维持状态与阶段监测需求。

当前实现涵盖 A–D 目录投影、脚本能力卡发布、S0 内存控制器、SQLite 执行账本和六个核心操作的 HTTP 绑定。学习策略的训练与推理仍处于设计阶段。

## 模块结构图

```mermaid
graph TD
    A["(根) therblig-vla"] --> B["docs"];
    A --> C["therbligs"];
    A --> D["src"];
    D --> E["therblig_vla（投影、发布与执行）"];
    A --> F["examples（仅 .gitkeep）"];
    A --> G["tests（单测、契约、黄金样例与端到端）"];
    A --> H["deployments（脚本部署包）"];

    click B "#文档导读" "查看文档导读"
    click C "./therbligs/CLAUDE.md" "查看 therbligs 模块文档"
    click E "./src/therblig_vla/CLAUDE.md" "查看 therblig_vla 包文档"
```

## 模块索引

| 路径 | 职责 | 现状 | 文档 |
|---|---|---|---|
| `docs/` | S1 接口设计、18 个动素的原文边界与系统映射、目录四类投影的推导 | 三份中文设计文档，验收清单均未勾选 | [文档导读](#文档导读) |
| `therbligs/` | 目录数据、语义边界和模板关联 | `catalog.v0.yaml`（修订 `0.2.0`，本体 `g1-inspire@3`，19 行）与 `catalog.schema.json` | [therbligs/CLAUDE.md](therbligs/CLAUDE.md) |
| `src/therblig_vla/` | S1 Python 包 | 目录投影、能力发布、脚本策略和局部执行服务 | [包内模块索引](src/therblig_vla/CLAUDE.md) |
| `deployments/` | 部署包结构与 A01 脚本配置 | `deployment.schema.json` 校验部署包结构。脚本包的 manifest 固定本体、版本与模板选择，templates 记录冻结字段及来源，monitoring-binding 给出逐项监测绑定 | [结构定义](deployments/deployment.schema.json)、[部署清单](deployments/scripted-a01/manifest.yaml) |
| `examples/` | 仓库文档未说明 | 仅 `.gitkeep` | 无 |
| `tests/unit/` | 目录投影与脚本执行核心 | 覆盖部署与报文校验、脚本策略、S0 仲裁、SQLite 账本、保持交接及 API 分发 | [包内测试说明](src/therblig_vla/CLAUDE.md#测试与质量) |
| `tests/contract/` | 核对契约锁、版本与路径 | 对照兄弟仓契约树 | [契约锁](src/therblig_vla/protocol/contracts_v1.lock.json) |
| `scripts/update_contracts_lock.py` | 从指定 tag 的 Git 对象生成契约锁 | `--dry-run` 输出供比较的锁内容 | [更新脚本](scripts/update_contracts_lock.py) |
| `tests/golden/` | 核对能力卡、场景分轨和资源组合 | 两张卡的相机必需性差异登记为 ISSUE-01 | [差异登记](tests/golden/known_divergences.yaml) |
| `tests/integration/`、`tests/e2e/` | 环回 HTTP 与真实 harness-core 装配 | 六个操作、A01 保持链与回执丢失对账 | [验证](#验证) |

## 文档导读

`docs/` 下三份中文设计文档各以一句定位开篇，随后是「验收清单」，目前均未勾选。
总仓 `catalog` 检查要求 `docs/` 中每个 `.md` 的前 20 行含未勾选清单，因此导读放在本节，不在 `docs/` 内单设文件。

| 文档 | 定位 | 主要章节 |
|---|---|---|
| [S1 设计](docs/s1-design.md) | 能力发布、策略适配、授权内执行、终止和证据回传的 S1 接口 | 组件和端口；能力卡与策略注册；调用和授权；分块执行与局部停止；证据规范；原子、封装和专家路由；与训练窗口一致的输入输出；8 个验收用例 |
| [动素分析](docs/therblig-analysis.md) | 每个动素的历史来源、机器人标注边界和实现形态 | 来源和读法；轨道与 19 行属性表；18 个动素逐项释义；容易混淆的单元格；唯一扩展 `x.locomote` |
| [推导](docs/derivations.md) | 同一目录如何投影为 S2 能力发现、训练分轨标签、S0 维持状态与阶段监测需求 | A. S2 工具集；B. 分轨标注与训练接口（含轨迹回放实例、openpi 掩码位置）；C. S0 维持状态；D. 阶段监测需求 |

阅读顺序：从动素入手先读动素分析，其「下游阅读」指向推导与 S1 设计；从实现入手先读 S1 设计「组件和端口」，目录与通用字段的逐层约定见推导。

常见误读：

- 文档中的数值阈值不能直接用于实现。`max_age_ms: 250` 是说明契约形状的占位值；推导中的 100 ms 与 0.5 s 是待标定的标注时长和候选窗口。所有阈值须按本体、接触对象、传感器噪声与控制周期标定。
- 使用绝对 N 需要本机该手、通道、校准模型和接触工况匹配的 `validation_record_ref`；未标定的手指只用相对空载的计数判据。
- `P` 作信息代码时表示本体感受，作动素码时表示 Position。

## 目录说明

- `.gitignore` 排除的本地路径：`/datasets/`、`/outputs/`、`/baselines/`、`/checkpoints/`、`/external/`、`/configs/local.json` 为本地数据与实验产物；`.venv*/`、各类缓存与 `build/`、`dist/` 为环境与构建产物；`.claude/plan/` 为本地规划笔记。
- `docs/` 中以 `../../` 开头的链接指向总仓，`../../policy-harness/` 指向 S2 子仓；本仓不复制其内容。
- `pyproject.toml` 声明包依赖及 Ruff、pytest 配置。开发环境和命令见上文「验证」。

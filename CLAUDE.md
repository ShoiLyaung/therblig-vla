# Therblig VLA 工作约定

## 设计依据

跨层职责、场景基线和研究边界以总仓的[决策登记](../docs/design/README.md#决策登记)为准。
策略实现遵循 [S1 设计](docs/s1-design.md)，目录标签与训练掩码见[动素分析](docs/therblig-analysis.md)及[推导](docs/derivations.md)。
对接 S2 时，以[协议 v1](../policy-harness/docs/protocol-v1.md)核对能力卡、调用、执行与证据。

## 契约变更

改公共契约（schemas、examples、openapi）不得在子仓直接改，须回总仓登记 D13+，裁决后再升契约版本、两端更新钉住的修订。

## 验证

在总仓使用独立虚拟环境安装 `tools/checks/requirements.txt`，并准备 Node.js。
在总仓运行 `python3 tools/checks/run_all.py`，核对目录、训练掩码、D12 用例与公共契约。
仅验证公共契约时，在总仓执行 `python3 -m pytest policy-harness/tests/contract`。

模型选择和调用预算遵循 `~/.claude/rules/model-budget.md`。

---

> 变更记录：2026-11-29 04:32:03 初始化架构扫描，在上文三节之后追加以下栏目；上文内容未改动。
> 2026-11-29 将 `docs/` 导读并入本文件「文档导读」一节，不再单设 `docs/CLAUDE.md`。

## 项目概览

本仓为 S1 子仓。按 [S1 设计](docs/s1-design.md)，S1 接收结构化子任务，将其转为局部技能，根据观测控制已获授权的轨；S2 授予目标与约束，S0 授予实际写资源并负责最终控制。
[机读目录](therbligs/catalog.v0.yaml)是动素属性的事实源，[推导](docs/derivations.md)规定它如何投影为 S2 能力发现、训练分轨标签、S0 维持状态与阶段监测需求。

当前仓内只有设计文档、动素目录及其 schema。`src/therblig_vla/` 各子包均为空 `__init__.py`，`examples/`、`tests/contract/` 只有 `.gitkeep`。依赖声明（如 `pyproject.toml`）、运行入口和测试用例均尚未实现。

## 模块结构图

```mermaid
graph TD
    A["(根) therblig-vla"] --> B["docs"];
    A --> C["therbligs"];
    A --> D["src"];
    D --> E["therblig_vla（空骨架）"];
    A --> F["examples（仅 .gitkeep）"];
    A --> G["tests/contract（仅 .gitkeep）"];

    click B "#文档导读" "查看文档导读"
    click C "./therbligs/CLAUDE.md" "查看 therbligs 模块文档"
    click E "./src/therblig_vla/CLAUDE.md" "查看 therblig_vla 包文档"
```

## 模块索引

| 路径 | 职责 | 现状 | 文档 |
|---|---|---|---|
| `docs/` | S1 接口设计、18 个动素的原文边界与系统映射、目录四类投影的推导 | 三份中文设计文档，验收清单均未勾选 | [文档导读](#文档导读) |
| `therbligs/` | 目录数据、语义边界和模板关联 | `catalog.v0.yaml`（修订 `0.2.0`，本体 `g1-inspire@3`，19 行）与 `catalog.schema.json` | [therbligs/CLAUDE.md](therbligs/CLAUDE.md) |
| `src/therblig_vla/` | S1 Python 包，10 个子包与 S1 设计「组件和端口」中的同名目录对应 | 空骨架，尚未实现 | [src/therblig_vla/CLAUDE.md](src/therblig_vla/CLAUDE.md) |
| `examples/` | 仓库文档未说明 | 仅 `.gitkeep` | 无 |
| `tests/contract/` | 仓库文档未说明 | 仅 `.gitkeep` | 无 |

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
- 本仓暂无运行、构建或单测命令，验证按上文「验证」一节在总仓执行。

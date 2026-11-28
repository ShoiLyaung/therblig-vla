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

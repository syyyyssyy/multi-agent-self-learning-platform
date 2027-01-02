# 实验与验收记录

本目录保存 2027-01-02 这次更新的最终实验材料，原始输出也已一并归档，方便复查数值和失败案例。

## 报告

- [动态调度 vs 固定轮询：对比实验报告（最终版）](fixed-polling-final-20270102.md)：五个案例、严格判定口径、逐例结果、汇总和结论。
- [六角色真实单测记录](six-role-tests-20270102.md)：导学、规划、讲解、测评、诊断、学伴各一条真实输入与通过条件。
- [本次更新汇报（相对原仓库）](update-summary-20270102.md)：相对 `main@5eb1e250` 的改动清单、提交、PR 和实测结果。

## 原始结果

`raw/` 下是平台返回的 JSON，包含每次调用的阶段、角色、Token 用量、产物和判定：

| 文件 | 对应实验 |
|---|---|
| `normal-dynamic.json` / `normal-fixed.json` | 正常学习：动态 / 固定轮询 |
| `direct-dynamic.json` / `direct-fixed.json` | 只问答、不要计划、不出题 |
| `off-topic-dynamic.json` / `off-topic-fixed.json` | 无关信息：今天天气 |
| `condition-change-dynamic.json` / `condition-change-fixed.json` | 只剩 4 分钟、不出题 |
| `condition-change-dynamic-fix.json` | 条件变化重排修复后的追加验证（2 分钟） |
| `error-answer-dynamic.json` / `error-answer-fixed.json` | 错误作答 |
| `six-role/*.json` | 六角色真实单测 |

## 判定说明

实验先看用户硬约束是否被遵守，再看质量、范围和成本。固定轮询在常规任务上可能更快更便宜，这是有效结果；没有单智能体基线，因此这些记录不能证明“多智能体分工一定必要”。

# 最终回归报告

> 时间：2026-12-06 14:25　分支：`feat/agentarts-http-bridge`　commit：`e6e981df4d5f00462c8508a10a4495aed380ec01`
> 工作区：有未提交改动
> 结论：**全部通过**

## 结果

| 检查 | 结果 | 说明 | 原始日志 |
|---|---|---|---|
| 后端单元测试 | PASS | 274 个用例 | `backend-tests.log` |
| 桥单元测试 | PASS | 32 个用例 | `bridge-tests.log` |
| 本地全链路 | PASS | 13 项通过 / 0 项失败 | `local-e2e.log` |
| 边界场景 | PASS | 20/20 通过 | `boundary.log` |
| 30 条场景评测 | PASS | 断言 30/30 通过 | `eval.log` |
| Fingerprint 一致性 | PASS | 三项一致 | `fingerprint.log` |

## 冻结记录（候选）

- 代码提交：`e6e981df4d5f00462c8508a10a4495aed380ec01`
- 后端测试：274 个用例
- 桥测试：32 个用例
- 备份包：`dist/regression-20261206-e6e981d.tar.gz`

> 11/15 功能冻结时只需重新运行本脚本，用新的 commit 覆盖此记录；不再新增功能。

## 复现

```bash
python backend/tools/final_regression.py
```

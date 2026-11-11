# 最终回归报告

> 时间：2026-11-09 16:56　分支：`main`　commit：`0bf0b1b4ede8e42da79753594e530251acb94241`
> 工作区：干净
> 结论：**全部通过**

## 结果

| 检查 | 结果 | 说明 | 原始日志 |
|---|---|---|---|
| 后端单元测试 | PASS | 156 个用例 | `backend-tests.log` |
| 桥单元测试 | PASS | 10 个用例 | `bridge-tests.log` |
| 本地全链路 | PASS | 13 项通过 / 0 项失败 | `local-e2e.log` |
| 边界场景 | PASS | 20/20 通过 | `boundary.log` |
| Fingerprint 一致性 | PASS | 三项一致 | `fingerprint.log` |

## 冻结记录（候选）

- 代码提交：`0bf0b1b4ede8e42da79753594e530251acb94241`
- 后端测试：156 个用例
- 桥测试：10 个用例
- 备份包：`dist/regression-20261109-0bf0b1b.tar.gz`

> 11/15 功能冻结时只需重新运行本脚本，用新的 commit 覆盖此记录；不再新增功能。

## 复现

```bash
python backend/tools/final_regression.py
```

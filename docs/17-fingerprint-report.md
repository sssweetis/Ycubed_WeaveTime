# Fingerprint 一致性报告

> 生成日期：2026-11-03　工具：`backend/tools/fingerprint_report.py`
> 目的：证明「相同输入 → 相同输出」，并给出可复现的命令与指纹。

## 1. 同一请求重复运行

每个样例连续运行 **5** 次，比对完整计划的 canonical 指纹。

| 样例 | 运行次数 | 不同指纹数 | 指纹 | 结论 |
|---|---|---|---|---|
| case_a | 5 | 1 | `5aaccd763e0c1d6b` | 一致 |
| case_b | 5 | 1 | `efbe5d807b0a9701` | 一致 |
| case_c | 5 | 1 | `dd7da6bf7e55784f` | 一致 |
| case_d | 5 | 1 | `37b0aa9589e40094` | 一致 |
| case_e | 5 | 1 | `c8b6f4ca89c0babe` | 一致 |

## 2. 打乱输入顺序

把 `tasks`、`events` 数组顺序随机打乱（固定种子 20261103），结果必须不变——排序由代码保证。

| 样例 | 原始指纹 | 打乱后指纹 | 结论 |
|---|---|---|---|
| case_a | `5aaccd763e0c1d6b` | `5aaccd763e0c1d6b` | 一致 |
| case_b | `efbe5d807b0a9701` | `efbe5d807b0a9701` | 一致 |
| case_c | `dd7da6bf7e55784f` | `dd7da6bf7e55784f` | 一致 |
| case_d | `37b0aa9589e40094` | `37b0aa9589e40094` | 一致 |
| case_e | `c8b6f4ca89c0babe` | `c8b6f4ca89c0babe` | 一致 |

## 3. 契约层 `/api/plan`（local 模式）

同一契约请求连续调用两次，比较 `plan_fingerprint`（week_start 取该样例自身周期）。

| 样例 | 第一次 | 第二次 | 块数 | 结论 |
|---|---|---|---|---|
| case_a | `340f064d6a59d5b3` | `340f064d6a59d5b3` | 12 | 一致 |
| case_b | `7f0aaf010a512a3a` | `7f0aaf010a512a3a` | 14 | 一致 |
| case_c | `17a61f8035046d5a` | `17a61f8035046d5a` | 17 | 一致 |
| case_d | `d3e9d2e7bd6fa27b` | `d3e9d2e7bd6fa27b` | 4 | 一致 |
| case_e | `74b2cc03725dfd67` | `74b2cc03725dfd67` | 1 | 一致 |

## 4. 结论

- 三项全部一致：
  - 重复运行：通过
  - 输入顺序无关：通过
  - 契约层指纹：通过

## 5. 复现命令

```bash
cd backend
python tools/fingerprint_report.py --out ../docs/17-fingerprint-report.md
python -m unittest discover -s tests -t .
```

> 说明：proxy 模式下的指纹由上游决定，本地无法保证；本报告只承诺**工具层与本地编排层**的确定性，
> 这也是答辩时应使用的口径。

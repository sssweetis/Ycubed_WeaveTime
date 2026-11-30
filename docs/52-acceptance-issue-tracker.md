# 验收问题跟踪表使用说明

> 表格文件：`docs/acceptance-issue-tracker.csv`
> 负责人：方可圆
> 规则：任何未通过项由对应负责人继续修，直到复测通过。

## 1. 什么时候记录

以下情况必须记录：

- 验收表任一项失败；
- 后端返回 500 或不符合契约；
- 前端显示成功但后端没有写入；
- 删除、修改、附件或定位行为与预期不符；
- 移动端无法操作；
- 发现新的 P0/P1 问题。

纯文案、间距等非阻塞问题可记录为 P2。

## 2. 严重程度

### P0

- 删除错误数据；
- 同 ID 跨 Session 误删；
- 确认前写入日历；
- PDF 候选任务直接自动写入；
- 页面完全无法使用；
- 真实敏感信息泄露。

### P1

- 主要流程可以绕过，但结果明显错误；
- 输入框丢失、定位失败、警告无法关闭；
- 文档提取缺字段或误导用户。

### P2

- 文案、间距、图标、非关键提示。

## 3. 状态

```text
open
fixing
ready_for_retest
passed
closed
wontfix
```

规则：

- `open`：已确认问题，尚未开始修。
- `fixing`：负责人正在修。
- `ready_for_retest`：负责人自测完成，等待方可圆复测。
- `passed`：复测通过，可以关闭。
- `closed`：已归档。
- `wontfix`：明确不修，必须写明理由并获得队长同意。

## 4. 字段说明

```text
issue_id       问题编号
opened_at      发现日期
reported_by    发现人
owner          修复负责人
area           backend/frontend/attachment/deployment
priority       P0/P1/P2
status         当前状态
environment    本地/公网/浏览器宽度/测试环境
steps          最短复现步骤
expected       预期结果
actual         实际结果
blocking       是否阻塞发布
fix_commit     修复提交
retest_at      复测时间
retest_result  复测结果
notes          备注
```

## 5. 退出标准

- P0/P1 必须为 `passed` 或 `closed`。
- `wontfix` 必须有明确理由和队长确认。
- 每个问题都有负责人、修复提交和复测记录。
- 未关闭问题不能进入最终发布说明。
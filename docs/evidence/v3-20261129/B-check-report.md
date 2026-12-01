# B-01–B-06 自检记录（李丹阳，2026-11-30）

> 环境：http://1.95.90.149/ ，真实模式，Chromium 152
> 截图目录：`docs/evidence/v3-20261129/`
> 说明：截图上沿已叠加实际 URL 与时间，页面结果保持原样。

## 结果

| 项 | 结果 | 证据 | 说明 |
|---|---|---|---|
| B-01 多任务解析 | ✅ PASS | `20261129_李丹阳_多任务解析_01.png` | “先健身再训练，各1小时，明天晚上”生成 2 个任务、2 段安排、1 个待确认 proposal；确认前任务清单为 0 |
| B-02 删除一个时间段 | ✅ PASS | `20261129_李丹阳_删除单个时间段_02.png` | 选择“只删除这个时间段”；任务保留，显示剩余未排 90 分钟，计划过期 |
| B-03 删除整个任务 | ✅ PASS | `20261129_李丹阳_删除整个任务_03.png` | 任务和 3 个时间段消失；其他 2 个任务仍在；计划过期 |
| B-04 修改最后一条消息 | ✅ PASS | `20261129_李丹阳_修改最后一条消息_04.png` | 原文 4 小时改为 2 小时；旧 proposal 失效，新 proposal 为 1 件事/2 段；未静默覆盖 |
| B-05 PDF 转候选任务 | ❌ 当前部署仍不通过 | `20261129_李丹阳_文档候选任务_05_failed.png` | 新 bundle 已能显示后端 2 个候选（第三章习题/英语听力训练），但截止时间输入框为空（ISO 带时区未转 `datetime-local`）；已修，待再次部署 |
| B-06 扫描图片 OCR | ❌ 当前部署仍不通过（候选数量已正确） | `20261129_李丹阳_扫描件提示_06_failed.png` | 新 bundle 已显示后端 OCR 的 3 个候选（作品说明PDF/演示视频/线下答辩），但截止时间输入框同样为空；已修，待再次部署 |

## B-05/B-06 根因与修复

- 根因：`src/components/AttachmentButton.tsx` 始终调用客户端 `extractTaskCandidates(parsed.text)`，没有使用后端 `candidates` 和 `ocr_required`。
- 已修：
  - `ParsedAttachment` 增加 `candidates / ocr_required / document_type`；
  - 有后端候选时直接使用，不再客户端拆分；
  - `ocr_required=true` 时明确提示无法识别，不生成假任务；
  - 无时长显示“待确认”，确认前校验时长/截止。
- 需要：**重新部署 `release-20261129` 前端**后复测 B-05/B-06。
- 第二轮复测发现截止时间输入为空：后端 `resolved_deadline` 带 `+08:00`，`datetime-local` 只接受 `YYYY-MM-DDTHH:mm`；已在 `1f90f26` 增加格式化。**需要再次部署后复测。**

## 后端实测

`POST /api/attachments/parse`：

- case-01 PDF：`candidates=2`（第三章习题 120 分钟、英语听力 60 分钟），`ocr_required=false`；
- case-03 PNG：`ocr_required=false`、`candidates=3`（作品说明PDF/演示视频/线下答辩），图片 OCR 已返回文字；
- 两者均未写日历。
## 第三轮复测（2026-12-01）

- 公网 bundle 仍是 `index-ZddNMVcM.js`；脚本中不存在 `toDateTimeLocal`，说明 `1f90f26` 的截止时间格式化没有部署。
- B-05 候选数量已正确（2 个：第三章习题/英语听力训练），但截止时间仍为空（输入框年=0）。
- B-06 候选数量已正确（3 个：作品说明PDF/演示视频/线下答辩），截止时间同样为空。
- 因此 B-05/B-06 **仍不能标 PASS**；需要重新构建并部署 `release-20261129` 的 `cc5f825`（至少包含 `1f90f26`），bundle hash 应变化。

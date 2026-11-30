# 文档转候选任务测试集交付说明

> 日期：2026-11-27
> 测试集目录：`docs/fixtures/document-extraction/`
> 适用：李丹阳后端实现、任俊瑶候选任务界面、方可圆验收

## 1. 这套测试集包含什么

```text
case-01-course-notice.pdf
case-02-course-syllabus.docx
case-03-scanned-competition-notice.png
case-03-scanned-competition-notice.pdf
case-04-social-practice-no-duration.pdf
case-05-ambiguous-project-deadline.pdf
expected-results.json
generate_fixtures.py
sources/
```

这些文件均为匿名构造，不包含真实手机号、学号、姓名或群聊信息。

## 2. 李丹阳需要怎么用

李丹阳负责：

- 判断文件类型；
- 提取文字或 OCR；
- 将文档转为候选任务；
- 返回来源页码、原文、置信度和缺失字段；
- 保证确认前不写日历。

验收时逐项对照：

```text
docs/fixtures/document-extraction/expected-results.json
```

重点检查：

- PDF 是否能提取文字；
- DOCX 表格是否只提取有效内容；
- 图片或扫描 PDF 是否明确返回 OCR 状态；
- 没有时长的任务是否为 `estimated_minutes=null`；
- “下周五”是否标记为需要确认；
- 确认前写入数是否始终为 0。

## 3. 任俊瑶需要怎么用

任俊瑶不需要解析文件，只需要用这些文件测试候选任务界面：

- 上传后是否显示“找到 N 件事”；
- 每条候选任务是否可以勾选；
- 是否可以修改标题、时长和截止日期；
- 是否能显示来源页码和原文；
- 低置信或缺少字段是否有提示；
- 点击“确认这些任务”前是否没有写入；
- OCR 失败时是否有明确提示；
- 多个候选任务是否能一次确认。

## 4. 推荐交付方式：GitHub 分支/PR

这是推荐方式，方便版本一致，不会出现每个人手上的 PDF 不同。

在本地仓库执行：

```powershell
cd <你的本地仓库目录>
git switch -c docs/experience-v3-fixtures
git add docs/43-experience-v3-contract.md
git add docs/44-experience-v3-acceptance.md
git add docs/45-document-extraction-test-corpus.md
git add docs/46-intent-rules-human-review.md
git add docs/47-demo-script-v3.md
git add docs/48-experience-v3-index.md
git add docs/49-document-test-handoff.md
git add docs/50-demo-shot-list-v3.md
git add docs/51-natural-language-acceptance-cases.md
git add docs/52-acceptance-issue-tracker.md
git add docs/acceptance-issue-tracker.csv
git add docs/fixtures/document-extraction
git add backend/data/intent_rules.example.json
git add backend/data/v3_acceptance_cases.json
git commit -m "docs: add v3 contracts, acceptance and document fixtures"
git push -u origin docs/experience-v3-fixtures
```

然后在 GitHub 发起 Pull Request。合并到 `main` 后，通知李丹阳和任俊瑶：

```powershell
git switch main
git pull origin main
```

她们从 `main` 再创建自己的功能分支，就能拿到同一套测试文件。

> 注意：`<你的本地仓库目录>` 是每个人自己克隆仓库的位置，不要把某一个人的本地路径发给其他成员。

## 5. 备用交付方式：压缩包

如果暂时不想提交仓库，可以只把测试集发到群里或私下发送：

```powershell
$source = Join-Path <你的本地仓库目录> "docs\fixtures\document-extraction"
$zip = "$env:USERPROFILE\Desktop\weavetime-document-fixtures-20261127.zip"
Compress-Archive -Path "$source\*" -DestinationPath $zip -Force
```

发送给李丹阳和任俊瑶即可。

但压缩包会产生版本漂移，最终仍建议将测试集提交到仓库。

## 6. 群里通知模板

### 发给李丹阳

> 后端文档转任务测试集已放到 `docs/fixtures/document-extraction/`。请先看 `docs/45-document-extraction-test-corpus.md` 和 `expected-results.json`。你需要实现文档转候选任务接口，确认前不能写入日历。当前样例包含文字 PDF、表格 DOCX、扫描图片、无时长通知和模糊日期通知。你用这些文件逐项自测，结果填入 `docs/44-experience-v3-acceptance.md`。

### 发给任俊瑶

> 前端文档候选任务测试集已放到 `docs/fixtures/document-extraction/`。请用这些文件实现并测试候选任务列表：多任务勾选、修改标题/时长/截止日期、查看来源、低置信提示、确认前不写入。接口契约看 `docs/43-experience-v3-contract.md`，自然语言验收看 `docs/51-natural-language-acceptance-cases.md`，验收项看 `docs/44-experience-v3-acceptance.md`。录屏前请拉取 `docs/50-demo-shot-list-v3.md` 作为演示分镜参考。

### 发到群里

> v3 契约、验收表、人工规则和文档测试集已经放到 `docs/`。所有人先看 `docs/48-experience-v3-index.md`。功能和接口以 `docs/43-experience-v3-contract.md` 为准，自然语言验收看 `docs/51-natural-language-acceptance-cases.md`，验收以 `docs/44-experience-v3-acceptance.md` 为准。任俊瑶录屏时拉取 `docs/50-demo-shot-list-v3.md` 作为分镜参考。任何一项验收没通过，由对应负责人继续修，修完通知我复测。

## 7. 不要做的事

- 不要修改 PDF 或预期结果来让测试“通过”。
- 不要把真实课程群截图直接提交到公开仓库。
- 不要把附件解析成功等同于任务写入成功。
- 不要在候选任务确认前调用排程器或写日历。
- 不要使用不同版本的测试文件互相对比结果。
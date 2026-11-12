# 11/11 第二次上传材料包 v2 清单

> 目标：在 2026-11-11 17:00 前上传一版比 11/04 更新、可覆盖旧版本的材料包。
> 原则：宁可提前 3 天形成候选版，不要在 11/11 下午临时拼包。

## 1. 时间节点

| 时间 | 动作 | 验收 |
|---|---|---|
| 11/09 周二 | 确认正式信息、作品名称、队伍信息和提交入口 | 信息无误 |
| 11/10 周二 | 冻结代码候选版，跑完整测试和前端构建 | 有 commit、有测试输出 |
| 11/11 10:00 | 组装 v2 材料包并解压复验 | ZIP 可打开，文件齐全 |
| 11/11 14:00 | 检查隐私、文件名、照片、截图和链接 | 无 AK/SK、手机号、真实日历 |
| 11/11 16:00 | 上传到官方附件入口 | 页面显示新文件 |
| 11/11 16:30 | 保存上传成功截图并核对记录 | 上传时间早于 17:00 |

## 2. 必须放入的材料

- [ ] `赛题2-陕西师范大学-Ycubed-<队长姓名>-<手机号>.zip`，文件名按官方要求（真实信息只在本地填写，不提交仓库）；
- [ ] 作品信息收集表 Word，学校、队伍、指导教师、队长电话和邮箱正确；
- [ ] 团队合照已嵌入 Word，清晰且约 2 MB；
- [ ] 作品名称和 500 字以内介绍；
- [ ] 架构图 v1.1 和设计说明；
- [ ] AgentArts 智能体、运行时、GLM-5.3、工具配置截图；
- [ ] 本地或真实调用截图，明确标注 Mock/local/proxy；
- [ ] 完整 Demo 视频或当前可用候选视频；
- [ ] PPT / 设计文件（若官方模板要求）；
- [ ] 测试与效果验证材料：148 后端测试、10 桥测试、E2E 13/13、边界场景 20/20；
- [ ] GitHub 开源链接和 README（若要求）。

## 3. 截图最低清单

| 编号 | 内容 | 要求 |
|---|---|---|
| S1 | AgentArts 智能体配置 | 模型显示 GLM-5.3 |
| S2 | 运行时版本和状态 | 版本、Latest、运行正常 |
| S3 | 工具配置 | `schedule_week`、`/v1/schedule`、请求头字段 |
| S4 | 工具调用成功 | 有 blocks 或结构化结果 |
| S5 | Trace / 观测 | 能看到工具节点或运行链路 |
| S6 | 前端计划页 | 任务、计划、未排项、validation |
| S7 | 官方上传成功记录 | 文件名、队伍名、时间 |

无法在 11/11 前完成的真实云端截图，不能伪造；用本地 Mock 截图时必须在文件名或说明中标注“本地 Mock”。

## 3.1 真实链路边界（提交材料必须保留）

- 前端可视化页面默认使用 Mock 数据，提供完整交互和计划展示；
- 前端“真实”模式当前只验证 `/api/plan` 的契约校验与错误兜底，后端 local 模式要求结构化请求，不能直接把自然语言请求转成排程结果；
- AgentArts 侧已通过内置 bash 调用 ECS `/v1/schedule` 并成功返回结构化结果；这不等于“前端 → AgentArts”的完整代理链路已经验收；
- 提交材料和答辩不得写成“前端已完整调用 AgentArts”；应写明“可视化前端 Mock/local 演示 + AgentArts 工具调用证据”。

## 4. 打包前检查

> 以下 `<repo-root>`、`<队长姓名>`、`<手机号>` 为占位符；实际执行时替换为本地值，不要把真实路径和个人信息提交到仓库。

```powershell
cd <repo-root>
git pull --ff-only
git status
python -m unittest discover -s backend\tests -t backend
python -m unittest discover -s bridge\tests -t bridge
python backend\tools\local_e2e.py --token e2e-token
python backend\tools\boundary_report.py
$env:SUBMISSION_PATH="<repo-root>\private\赛题2-陕西师范大学-Ycubed-<队长姓名>-<手机号>.zip"
python backend\tools\submission_audit.py --path $env:SUBMISSION_PATH --strict
```

- [ ] `git status` 干净；
- [ ] 记录最新 commit；
- [ ] 后端、桥、E2E 和 20 条边界场景通过；
- [ ] 前端构建通过（Node 22+）；
- [ ] `npm.cmd run lint` 无阻断错误；
- [ ] 打包目录不包含 `.env`、`private/`、账单、AK/SK、手机号；
- [ ] ZIP 内没有临时文件、缓存和 `node_modules`；
- [ ] 解压后 Word、图片和截图都能打开；
- [ ] 运行 `submission_audit.py --strict` 并保存报告；
- [ ] 生成 SHA256，保存到私有目录。

## 5. 上传后

- [ ] 保存官方上传成功截图到 `private/submission-20261111/upload-success.png`；
- [ ] 记录文件名、上传时间、队伍名和账号；
- [ ] 不覆盖已确认的旧版本，除非新版本确实更完整；
- [ ] 11/14 再检查一次白名单和附件记录；
- [ ] 最终版本仍以官方截止时间前系统保存的最新版本为准。

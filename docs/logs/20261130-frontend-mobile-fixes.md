# 前端移动端修复开发日志（2026-11-30）

- 负责人：任俊瑶
- 分支：`feat/frontend-delete-doc-review`
- 范围：390px 移动端附件候选任务列表、三段式固定布局、候选任务操作按钮、附件失败提示关闭、日历周视图横向滚动、删除时间段异常处理
- 代码基线：已同步 `release-20261129` 的文档候选任务渲染逻辑（本地合并提交 `c59b611`）
- 验证方式：390 × 844 视口实操，Playwright 测量页面宽度与滚动位置，`npm run lint` / `npm run build`

## 1. 390px 附件候选列表横向溢出修复

问题：上传附件后，候选任务卡片、标题输入框、时长输入框、截止日期和来源提示会超出屏幕右边缘，出现横向滚动条。

修复内容：

- 候选任务面板、列表、卡片、输入框统一增加 `min-width: 0`、`max-width: 100%`、`box-sizing: border-box`。
- 标题行改为 `flex-wrap: wrap`，窄屏下标题输入框自适应宽度。
- 「分钟」文字和删除按钮收进独立的时长分组，避免被挤到屏幕外。
- 截止日期在 390px 下独占一行，宽度 100%。
- 原文、来源页码、低置信提示允许 `overflow-wrap: anywhere` / `word-break: break-word`，不再用省略号硬截断。
- 候选面板增加 `overflow-x: hidden`，禁止横向滚动。

实测结果：

```text
viewportWidth   = 390
htmlScrollWidth = 390
bodyScrollWidth = 390
横向越界元素数量 = 0
```

## 2. 页面无法上下滑动修复

问题：移动端仍使用固定 `100vh + overflow: hidden` 的聊天壳层，内容变高后页面被锁死，底部输入框和帮助按钮被挤出屏幕。

修复内容：

- 移动端不再固定 `app-main` 高度，改为整页纵向滚动。
- `html / body / #root / .app-shell / .app-body / .app-main` 改为自适应高度。
- `.chat-stage / .chat-panel / .chat-list` 允许内容撑开，不再使用内部固定高度裁切。
- 输入区改为正常文档流，页面可滚动到输入框。
- 新消息产生后，桌面端继续滚动消息区；移动端自动滚动到页面底部。
- 帮助按钮固定在右下角，并在页面底部预留安全区，避免遮挡输入框。

实测结果：

```text
页面 scrollHeight = 1282
页面 clientHeight = 844
滚动后 scrollY    = 438
输入框可见         = true
```

## 3. 候选任务弹窗新增【取消】按钮

- 在候选任务面板左下角新增【取消】按钮。
- 右下角保留【确认这些任务（N）】按钮。
- 【取消】改为只要候选面板存在就渲染，不再依赖 `candidates.length > 0`；解析失败、无法识别、未找到任务时也能关闭面板。
- 【确认这些任务】仍只在存在候选任务时显示。
- 两个按钮使用 `space-between + flex-wrap + gap` 布局，390px 下不重叠：
  - 取消：left 19px / right 83px（min-width 64px）
  - 确认：left 235px / right 371px
- 无候选任务的失败状态下，取消按钮仍在左下角，位置 left 19px / right 83px。
- 点击【取消】后：
  - 关闭候选任务面板
  - 清空候选任务列表
  - 清空附件上传与解析状态
  - 重置文件选择值
  - 保留聊天输入框和用户已输入草稿
- 候选面板改为「头部 + 中间列表滚动 + 底部按钮固定」，即使有 6 个候选任务，底部按钮也始终可见。

## 4. 移动端卡片排版对齐

- 任务标题、待确认时长、分钟单位、删除图标统一按行内基线对齐。
- 时长未识别时保留「待确认」占位，输入框宽度固定，不再挤压标题。
- 待确认/编辑类输入框在窄屏下自动换行，避免图标和文字互相覆盖。
- 候选卡片取消压缩：列表滚动时每张卡片保持完整高度，不再被 flex 压扁。

## 5. 附件解析失败提示关闭

- 「无法识别文件内容」提示框右上角新增【X】关闭按钮。
- 点击后关闭提示框，同时清空红色失败附件状态、解析 Toast、候选任务列表和文件选择值。
- 保留聊天输入框和用户已输入草稿。
- 解析进行中不显示关闭按钮，避免中断正在解析的任务。
- 390px 实测：X 按钮位置 left 345px / right 371px，尺寸 26 × 26，未超出屏幕。
- 点击后候选面板、失败附件状态和 Toast 均消失，页面横向宽度仍为 390px。

## 6. 390px 日历周视图横向滚动修复

问题：日历底部出现横向滚动条但鼠标拖不动，右侧日期和「完成 / 删除」按钮无法到达。

修复内容：

- `.week-scroll` 明确设置 `overflow-x: auto`、`overflow-y: auto`、`min-width: 0`、`width: 100%`。
- 增加 `touch-action: pan-x pan-y`、`overscroll-behavior-x: contain`、`-webkit-overflow-scrolling: touch`。
- 移动端横向滚动条加粗到 10px，并提高轨道与滑块对比度。
- 七天列改为 `repeat(7, 84px)` + `width: max-content`，不再被压缩或隐藏。
- 新增鼠标按住日历左右拖拽滚动；拖动超过 5px 才判定为拖拽，结束后抑制误触卡片点击。
- 「完成 / 删除」按钮不参与拖拽，仍可正常点击。

390px 实测：

```text
week-scroll clientWidth = 364
week-scroll scrollWidth = 654
最大横向滚动距离        = 290
横向滚动后 scrollLeft   = 180
鼠标拖拽后 scrollLeft   = 240
最右侧最后一天 right    = 365px
页面横向溢出            = 0
```

## 7. 390px 三段式固定布局重构

问题：移动端页眉、Agent 运行轨迹和底部输入框会跟随中间内容一起滚动，页面整体出现乱滚。

修复内容：

- `html / body / #root` 固定为 `100%` 高度并 `overflow: hidden`，禁止整页滚动。
- `.app-main` 固定为 `100dvh`，使用 `flex-direction: column`。
- 页眉 `.chat-topbar` 设为 `flex: none`。
- Agent 运行轨迹、提示条、计划过期条保持 `flex: none`。
- `.chat-stage` 占满剩余高度并 `overflow: hidden`。
- `.chat-stage-inner` 改为纵向 flex，`.chat-panel` 占满剩余高度。
- `.chat-list` 使用 `flex: 1 1 auto; min-height: 0; overflow-y: auto`，只有消息区独立滚动。
- `.chat-compose` 保持 `flex: none`，固定在聊天面板底部。
- 候选任务面板最大高度限制为 `46dvh`，打开时输入框仍固定在底部。
- 候选面板打开时隐藏右下角帮助按钮，避免遮挡操作区。
- 欢迎页改为自身内部滚动。

390px 实测：

```text
viewportHeight        = 844
window.scrollY        = 0
htmlScrollHeight      = 844
bodyScrollHeight      = 844

顶栏                  = top 0 / bottom 51
Agent 运行轨迹        = top 57 / bottom 134
聊天列表              = top 142 / bottom 734
输入框                = top 734 / bottom 844

聊天列表 clientHeight = 592
聊天列表 scrollHeight = 1494
聊天列表 overflow-y   = auto
```

打开候选任务面板后，输入区仍固定在 `bottom 844`，页面整体 `scrollY` 保持 `0`。

## 8. 删除时间段时任务不在已提交计划的修复

问题：删除未确认 proposal 中的时间段时，弹窗能打开，但点击删除后顶部报错：

```text
没有当前会话的任务 task_id=Tf98a_1
```

根因：

- `Tf98a_1` 只存在于未确认的 proposal 中，`session.plan` 仍为空。
- `/api/tasks/{task_id}/blocks/delete` 只处理已提交到 store 的计划，因此 `_task_in_session` 返回 `TASK_NOT_FOUND`。
- 前端之前无论计划是否确认都会调用该接口，导致未确认方案删除失败。

修复内容：

- 只有计划已确认（`phase=confirmed`、全部块已确认或存在确认记录）时，才调用后端删除接口。
- 未确认 proposal 的删除只在本地草稿执行，不请求 `/blocks/delete`。
- 删除草稿后清空旧 `proposalId` / `proposalVersion`，并同步清理会话中的 proposal 元数据，避免确认时把已删时段写回来。
- 提示用户重新生成方案后再确认。
- 捕获 `404` / `TASK_NOT_FOUND` 时，统一提示「该任务已失效，请刷新页面后重试。」，同时关闭删除弹窗并将计划标记为过期，不再暴露原始 `task_id` 错误。
- 删除整个任务时同样跳过未确认 proposal 的后端请求。

390px 实测：

```text
未确认 proposal 删除时间段：
  blocks 2 → 1
  未发出 /blocks/delete 请求
  提示：已从当前方案草稿中移除该时间段……
  无 task_id 红色报错

已确认计划 + 后端返回 404：
  warning：该任务已失效，请刷新页面后重试。
  删除弹窗自动关闭
```

## 9. 附件失败提示去掉冗余取消按钮

问题：「无法识别文件内容」提示框右上角已有【X】，左下角又显示【取消】，两个入口功能重复。

修复内容：

- 失败 / 无法识别 / 未找到任务等没有候选任务的提示框，不再渲染底部操作区。
- 这类提示框只保留右上角【X】关闭。
- 只有存在候选任务时，才显示左下角【取消】和右下角【确认这些任务】。
- 【X】仍调用统一的 `resetAttachmentPanel`，清空候选任务、失败附件状态、解析 Toast 和文件选择值。

390px 实测：

```text
无法识别提示框：
  右上角 X：left 345px / right 371px
  左下角取消：不存在

点击 X 后：
  候选提示框消失       = true
  红色失败附件状态消失 = true
  附件状态列表消失     = true
  输入框保留           = true
  页面横向溢出         = 0
```

有候选任务时，取消和确认按钮仍正常显示，位置不变。

## 10. 修改文件

```text
src/App.css
src/App.tsx
src/components/AttachmentButton.tsx
src/components/ChatPanel.tsx
src/components/WeekPlanBoard.tsx
docs/logs/20261130-frontend-mobile-fixes.md
```

## 11. 验证结果

```text
npm run lint   → 通过
npm run build  → 通过
BUILD_EXIT=0
```

未修改后端 candidates 解析逻辑。

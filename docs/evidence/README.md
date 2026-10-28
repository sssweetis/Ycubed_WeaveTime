# 证据归档规范

本目录用于存放参赛材料的截图、录屏、测试输出等证据，**只放可公开的脱敏内容**。

## 目录结构

```
docs/evidence/
├── cloud/        华为云、AgentArts、MaaS、代金券截图
├── agentarts/    工作流、编排、工具调用 Trace、知识库、评估器截图
├── test/         测试结果表、基线对比、原始输出
├── demo/         Demo 页面截图、演示数据快照
└── user/         同学试用与访谈记录（匿名化）
```

## 命名规则

`<日期>-<编号>-<内容>.<扩展名>`

示例：

- `20261028-c01-realname.png`
- `20261030-a03-single-agent-flow.png`
- `20261115-t01-baseline-compare.png`

## 硬性要求

1. **禁止**出现：API Key、密码、手机号、身份证号、学号、真实姓名、真实课表、真实成绩。
2. 截图中如含 Key 或手机号，必须打码后再提交。
3. 截图分辨率 ≥ 1280×720，保留页面标题或地址栏，便于评委确认来源。
4. 大文件（视频、录屏）不进 Git 仓库，放网盘或对象存储，在 `docs/` 中记录链接与提取码。
5. 每张证据图在对应文档里被引用一次，避免“有图但不知道用在哪”。

## 提交前自检

```bash
git ls-files | Select-String -Pattern "\.(env|pem|key)$"
git grep -n -i -E "(api[_-]?key|secret|password|token)\s*[=:]" -- . 2>$null
```

（Windows PowerShell 环境；第二条在 Git Bash 下更顺手。）

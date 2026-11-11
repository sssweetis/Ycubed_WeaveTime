# 知识库语料目录

这里放 WeaveTime 的检索语料，每个 `.md` 会被切成带编号的片段（`文件名#序号`）。

## 当前文件

| 文件 | 内容 | 状态 |
|---|---|---|
| `校历.md` | 学期安排、考试周、调课规则 | 示例数据，待替换 |
| `课程规则.md` | 作业、实验报告、补交与缓考 | 示例规则，待替换 |
| `比赛规则.md` | 赛题要求、提交截止、材料清单 | 赛题说明整理 |

## 替换规范

见 `docs/33-knowledge-corpus-template.md`，要点：

1. 文件名不要改（会作为引用来源展示）；
2. 每个 `##` 是一个片段，标题写清主题；
3. 日期用 `YYYY-MM-DD`；
4. 去掉学号、姓名、手机号、私人课表；
5. 替换后**重启服务**（语料有缓存）。

## 自检

```bash
cd backend
python -c "from weavetime.knowledge import search, stats; print(stats()); print(search('期中考试周'))"
python -m unittest tests.test_knowledge -v
```

# SprintBoard

面向课程项目团队的轻量级 Scrum 敏捷项目管理平台：产品待办列表、拖拽看板、迭代管理、基于事件回放的燃尽图、速率统计，以及按课程模板一键导出《用户故事文档》。

技术栈：Python 3.10+ / Flask 3 / SQLite 3（标准库）/ 原生 JavaScript（无前端框架）/ python-docx。

## 快速开始

```bash
pip install -r requirements.txt
python scripts/seed_demo.py     # 首次生成演示库，会重建指定的数据库文件
python run.py                   # 打开 http://127.0.0.1:5000
```

使用 `demo` 和密码 `demo1234` 登录。已有旧版演示库时，运行 `python scripts/seed_demo.py --append` 即可补充缺少的案例，重复执行会跳过同代号项目。已有完整数据时直接运行 `python run.py`。

## 课堂演示

左侧“我的项目”提供五个项目。以下三个校园案例均为模拟数据，日期按生成当天安排。

| 项目 | 演示操作 | 观察结果 |
|---|---|---|
| 社团招新 · CLUB | 在“产品待办”筛选未纳入迭代的故事，打开 CLUB-1007，为面试通知估算故事点。 | 8 条需求中有 5 条已纳入首轮报名，另外 3 条可用于现场排期。 |
| 图书馆座位预约 · SEAT | 查看 SEAT-1003 的变更历史，再打开“迭代与燃尽图”。 | 四列各有 2 张卡片。超时释放功能上线后返工，剩余工作从 13 点回升到 18 点。 |
| 宿舍报修 · FIX | 对比两轮燃尽图和“统计”，在产品待办中打开 FIX-1008。 | 两轮分别完成 12 点和 11 点，平均速率为 11.5 点。第二轮计划 16 点，未完成的 5 点已退回待办。 |

原有的 SprintBoard（SB）展示平台自身的需求，校园二手书交易平台（BOOK）展示四轮迭代。进入任一项目的“产品待办”可导出该项目全部用户故事的 Word 文档。

## 运行配置

| 配置 | 说明 | 默认值 |
|---|---|---|
| `python run.py --host --port` | 监听地址与端口 | `127.0.0.1:5000` |
| `SPRINTBOARD_DB` | 数据库文件 | `instance/sprintboard.db` |
| `SPRINTBOARD_STORY_TEMPLATE` | 导出用户故事文档时使用的 Word 模板 | 不设置则用内置版式 |

## 目录结构

```
sprintboard/            后端与前端
  __init__.py           应用工厂 create_app
  schema.sql, db.py     数据库结构、连接、索引
  validators.py         输入校验（黑盒测试对象）
  workflow.py           状态流转与“完成的定义”（白盒测试对象）
  burndown.py           燃尽图：状态事件回放
  exporter.py           按课程模板导出 Word
  common.py             统一响应、错误码、鉴权
  api_*.py              REST 接口（auth / projects / stories / sprints / export）
  static/               单页前端（index.html、app.js、style.css）
tests/                  138 个 pytest 用例
scripts/
  seed_demo.py          演示数据（固定随机种子，可复现）
  course_cases.py       三个课堂案例的需求、分工与迭代历史
  benchmark.py          三组性能实验 → experiments/results/*.json
  make_figures.py       由实验结果生成图表 → docs/figures
  screenshots.py        无头 Edge/Chrome 自动截图 → docs/screenshots
  build_agile_docs.py   按课程模板生成 6 份敏捷报告文档
  update_fields.ps1     用 WPS/Word 更新目录并导出 PDF
experiments/results/    原始实验数据、junit.xml、coverage.json
```

## 测试与实验

```bash
python -m pytest --cov=sprintboard --cov-branch \
  --cov-report=json:experiments/results/coverage.json --junitxml=experiments/results/junit.xml
python scripts/benchmark.py        # 约 3~5 分钟，运行期间请勿执行其他任务
python scripts/make_figures.py
```

## 接口约定

所有接口以 `/api` 开头，除注册与登录外均需 `Authorization: Bearer <token>`，响应格式为
`{code, success, message, data}`。业务码：20000 成功、40001 参数错误、40002 违反业务规则、40100 未登录、
40300 无权限、40400 不存在、40900 冲突。完整规范见《接口设计文档》。

## 关于 AI 辅助

本项目由作者带领 AI Agent（Claude Code，模型 Claude Opus 5.5）完成，详见论文中的“大模型使用说明与选题过程”。

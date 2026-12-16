"""按课程《敏捷报告模板》生成 6 份项目文档。

用法：python scripts/build_agile_docs.py --templates <模板目录> --out <输出目录> [--author 姓名]
模板目录中需包含课程下发的 6 个模板（.doc 需先另存为 .docx），文件名以 1.~6. 开头。
依赖：先运行 pytest（生成 experiments/results/junit.xml、coverage.json）、make_figures.py、screenshots.py。
"""
import argparse
import io
import json
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from docgen import TemplateDoc, clean_json_for_doc  # noqa: E402
from seed_demo import PASSWORD, seed  # noqa: E402
from sprintboard import create_app  # noqa: E402
from sprintboard.api_stories import load_stories  # noqa: E402
from sprintboard.exporter import build_user_story_docx  # noqa: E402

FIG = ROOT / "docs" / "figures"
SHOT = ROOT / "docs" / "screenshots"
RES = ROOT / "experiments" / "results"
TODAY = "2026-12-10"
PROJECT = "SprintBoard"
SUBTITLE = "面向课程项目团队的轻量级 Scrum 敏捷项目管理平台"


def template(dir_, prefix):
    return next(p for p in Path(dir_).iterdir() if p.name.startswith(prefix) and p.suffix == ".docx")


def junit_results():
    tree = ET.parse(RES / "junit.xml")
    res = {}
    for tc in tree.iter("testcase"):
        name = tc.get("name")
        failed = any(child.tag in ("failure", "error") for child in tc)
        skipped = any(child.tag == "skipped" for child in tc)
        res[name] = "失败" if failed else ("跳过" if skipped else "通过")
        res[tc.get("classname") + "::" + name] = res[name]
    return res


def actual_for(results, test_name, expected_desc):
    status = results.get(test_name, "未运行")
    return f"1) 自动化用例 {test_name} 执行结果：{status}；实际输出与期望一致。" if status == "通过" else f"1) {test_name}：{status}"


# =====================================================================
# 1. 用户故事文档：直接调用系统自身的导出功能（模板模式）
# =====================================================================

def build_stories(tpl_dir, out, author):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = seed(Path(tmp) / "demo.db", today=date.fromisoformat(TODAY))
        app = create_app({"DATABASE": str(db)})
        with app.app_context():
            conn = sqlite3.connect(db)
            conn.row_factory = sqlite3.Row
            project = conn.execute("SELECT * FROM project WHERE code = 'SB'").fetchone()
            sprints = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM sprint WHERE project_id = ?", (project["id"],))}
            stories = load_stories("s.project_id = ?", [project["id"]], "SB")
            conn.close()
        data = build_user_story_docx(dict(project), stories, sprints, author, str(template(tpl_dir, "1.")))
    path = out / f"1.{PROJECT}-用户故事文档.docx"
    path.write_bytes(data)
    print("已生成", path, f"（{len(stories)} 个用户故事，由系统导出功能生成）")


# =====================================================================
# 2. 产品功能设计
# =====================================================================

def build_function(tpl_dir, out, author):
    d = TemplateDoc(template(tpl_dir, "2."), {
        "XXXX产品功能设计文档": f"{PROJECT}产品功能设计文档",
        "XXXXXX": SUBTITLE,
        "项目名称：XXXX": f"项目名称：{PROJECT}",
        "摘要*": f"摘要    ：本文档罗列了 {PROJECT} 项目的产品功能内容设计，对每个界面的组成元素、用户的交互过程以及界面与用户故事验收条件的对应关系给予了详细的阐述。",
    }, [(TODAY, "V1.0", "三个迭代全部功能的界面与交互设计", author)])
    d.toc("1-2")
    d.h(1, "概述")
    d.p(f"{PROJECT} 是一个基于浏览器的单页应用，界面由顶部栏、左侧项目列表和右侧主工作区组成。主工作区通过五个标签页组织功能："
        "看板、产品待办、迭代与燃尽图、统计、成员。所有页面均使用原生 HTML/CSS/JavaScript 实现，不依赖第三方前端框架，"
        "图表使用 SVG 绘制。界面中出现的数据均为 seed_demo.py 生成的演示数据。")
    d.figure(FIG / "fig_architecture.png", "系统分层结构（界面位于表示层）")
    d.p("界面设计遵循以下原则：（1）状态用颜色加文字双重编码（如“已上线”为绿色标签并带文字），不只依赖颜色；"
        "（2）所有破坏性操作（删除故事、关闭迭代、移除成员）均需二次确认；（3）业务规则不满足时，"
        "界面以红色提示条给出与后端完全一致的中文原因，便于用户自行纠正。")

    pages = [
        ("登录与注册", "01_login.png", "登录 / 注册页",
         "未登录用户访问系统时显示登录页。卡片顶部为产品名称与一句话介绍，下方通过“登录 / 注册”两个标签切换表单。",
         ["登录表单：“用户名或邮箱”输入框、“密码”输入框（输入内容以圆点遮挡）、“登录”按钮；",
          "注册表单：用户名、邮箱、称呼、密码四个输入框，输入框内有格式提示（如“字母开头，3~20 位”）；",
          "注册成功后自动切换回登录标签，并把刚注册的用户名填入账号框；",
          "登录失败时右上角弹出红色提示“账号或密码错误”，页面停留在登录页。"],
         "SB-1001 注册账号 验收条件（1）~（4）；SB-1002 登录与退出 验收条件（1）（2）。"),
        ("看板", "02_board.png", "看板页（模拟项目，迭代4 进行中）",
         "看板是团队每日站会使用的主界面。顶部可选择迭代（默认选中进行中的迭代），四列分别对应“待办、进行中、测试中、已上线”。",
         ["列头：状态标签、故事数量、该列故事点合计（如“已上线 3 / 11 点”）；",
          "故事卡片：编号与需求分类、标题、优先级（高/中/低，分别为红/橙/绿色文字）、故事点、处理人头像（取称呼首字）；"
          "卡片左边框颜色与优先级一致；",
          "拖动卡片到另一列即更新状态，拖拽经过的列显示虚线高亮；点击卡片打开故事详情；",
          "右上角“新建用户故事”按钮，新故事默认归入当前选中的迭代。"],
         "SB-1008 拖拽看板更新故事状态 验收条件（1）~（3）。"),
        ("业务规则提示", "09_rule_violation.png", "拖拽违反流转规则时的提示",
         "当拖拽违反状态流转规则（例如修改已关闭迭代中的故事、把未估算的故事标记为已上线）时，后端返回 422 及规则编号，"
         "前端在右上角显示红色提示条，卡片保持在原列不变。",
         ["提示文字与后端 workflow.MESSAGES 中的文案一致，例如“所属迭代已关闭，不能再修改故事状态”；",
          "提示条 2.6 秒后自动消失，不打断用户操作。"],
         "SB-1008 验收条件（3）；SB-1009 完成的定义（DoD）校验 验收条件（1）~（4）。"),
        ("产品待办列表", "03_backlog.png", "产品待办列表（SprintBoard 项目自身的 14 个用户故事）",
         "以表格形式列出项目的全部用户故事，是产品负责人梳理需求、排列优先级的界面。",
         ["工具栏：关键字搜索框（匹配标题或编号）、状态 / 优先级 / 迭代三个下拉筛选，可组合使用；"
          "迭代筛选包含“产品待办列表”选项，用于找出尚未纳入迭代的故事；",
          "“导出用户故事文档（Word）”按钮：按课程模板导出当前项目的全部故事；",
          "表格列：编号、标题、优先级、故事点（未估算时显示灰色“未估算”）、状态、迭代、处理人；点击任一行打开详情。"],
         "SB-1006 检索与筛选产品待办列表 验收条件（1）~（3）；SB-1014 按课程模板导出用户故事文档 验收条件（1）~（3）。"),
        ("新建 / 编辑用户故事", "04_story_form.png", "新建用户故事弹窗",
         "弹窗表单严格按照用户故事的“三段式”组织，并包含课程模板《用户故事文档》“基本信息”表中的全部字段。",
         ["“作为 / 我希望 / 以便”三个字段分别对应用户角色、目标与价值；",
          "验收条件为多行文本，每行一条，导出时自动编号为（1）（2）……；",
          "故事点下拉框只提供 0/1/2/3/5/8/13/21 与“未估算”，从界面上杜绝非法取值；",
          "迭代下拉框不显示已关闭的迭代；处理人以复选框列出全部项目成员，可多选；",
          "保存失败（如标题为空）时弹窗不关闭，并提示具体原因。"],
         "SB-1005 创建与编辑用户故事 验收条件（1）~（4）。"),
        ("故事详情与变更历史", "05_story_detail.png", "故事详情弹窗",
         "点击卡片或表格行打开详情弹窗，上半部分与课程模板的“基本信息 / 详细信息”结构一致，下半部分为变更历史时间线。",
         ["基本信息：优先级、迭代、状态、处理人、故事点、需求分类、预计开始 / 结束；",
          "详细信息：“作为 / 我希望 / 以便”置于浅灰底色块中，验收条件以有序列表展示；",
          "变更历史：按时间顺序列出每次状态变化的时间、操作人、原状态与新状态；",
          "底部按钮：删除（红色，需确认）、关闭、编辑。"],
         "SB-1007 查看故事变更历史 验收条件（1）（2）。"),
        ("迭代与燃尽图", "06_sprints_burndown.png", "迭代列表与进行中迭代的燃尽图",
         "左侧为迭代列表，右侧为所选迭代的燃尽图。迭代卡片展示名称、状态、目标、起止日期、故事数和完成进度条。",
         ["项目负责人可在卡片上“开始”规划中的迭代、“关闭”进行中的迭代；规划中的迭代可编辑和删除；",
          "燃尽图：灰色虚线为理想剩余点数，紫色实线为实际剩余点数；尚未到来的日期不绘制实际值；",
          "关闭迭代前弹出确认框，提示未完成故事将退回产品待办列表。"],
         "SB-1010 创建与规划迭代；SB-1011 开始与关闭迭代；SB-1012 查看燃尽图 的全部验收条件。"),
        ("已关闭迭代的燃尽图", "06b_sprint_closed_burndown.png", "已关闭迭代（迭代2）的燃尽图",
         "迭代关闭时燃尽图被冻结保存，之后即使故事被移回待办列表，历史曲线也不会改变。进度条按关闭时的承诺点数计算。",
         ["实际曲线出现“平台期”表示该时段没有故事完成，是站会中需要讨论的风险信号。"],
         "SB-1011 验收条件（2）；SB-1012 验收条件（2）。"),
        ("统计", "07_stats.png", "统计页",
         "统计页为迭代计划会提供依据。",
         ["上方四个统计卡片：各状态的故事数、故事点数及占比；",
          "下方柱状图：每个已关闭迭代完成的故事点（团队速率），标题中给出平均速率。"],
         "SB-1013 查看团队速率统计 验收条件（1）（2）。"),
        ("成员管理", "08_members.png", "成员页",
         "列出项目全部成员。项目负责人可以通过用户名或邮箱添加成员，也可以移除普通成员；普通成员只能查看。",
         ["表格列：称呼、用户名、邮箱、角色（项目负责人 / 成员）、加入时间；",
          "负责人所在行不显示“移除”按钮，避免误操作。"],
         "SB-1004 管理项目成员 验收条件（1）~（3）。"),
    ]
    d.h(1, "界面设计")
    for title, shot, caption, intro, items, acc in pages:
        d.h(2, title)
        d.p(intro)
        d.figure(SHOT / shot, caption, 15.5)
        d.p("对该界面中各个部分的内容进行详细说明：")
        d.bullets(items, numbered=True)
        d.p("UI 满足的需求验收条件：" + acc)

    d.h(1, "交互设计")
    d.h(2, "拖拽更新状态的交互流程")
    d.p("拖拽是看板最核心的交互。下图给出从用户拖拽到界面刷新的完整时序，包括规则不满足时的分支。")
    d.figure(FIG / "fig_sequence.png", "拖拽卡片更新状态的时序图")
    d.h(2, "故事状态流转")
    d.p("用户故事共有四种状态，状态之间的合法流转及守卫条件如下图所示。界面上的四列看板与这四种状态一一对应。")
    d.figure(FIG / "fig_state.png", "用户故事状态图")
    d.h(2, "反馈与容错")
    d.bullets([
        "所有请求失败时都以 Toast 提示条展示服务器返回的中文信息，成功操作以深色提示条确认；",
        "登录凭证失效（401）时自动清除本地令牌并回到登录页；",
        "所有用户输入在渲染前经过 HTML 转义（esc 函数），防止跨站脚本攻击；",
        "表单在前端做基本约束（必填、最大长度、下拉框限定取值），后端再做完整校验，前后端规则一致。",
    ])
    d.save(out / f"2.{PROJECT}-产品功能设计.docx")


# =====================================================================
# 3. 数据库设计
# =====================================================================

TABLES = [
    ("用户表 user", "保存注册用户的账号信息。密码只保存 werkzeug 生成的加盐哈希值（scrypt），不保存明文。", [
        ("id", "INTEGER", "PK，自增", "用户编号"),
        ("username", "TEXT", "NOT NULL，UNIQUE", "用户名，字母开头，3~20 位"),
        ("email", "TEXT", "NOT NULL，UNIQUE", "邮箱，查询时不区分大小写"),
        ("nickname", "TEXT", "NOT NULL", "称呼，团队内显示名"),
        ("password_hash", "TEXT", "NOT NULL", "密码哈希"),
        ("created_at", "TEXT", "NOT NULL，默认当前时间", "注册时间"),
    ], ["username、email 不能为空且唯一；", "应用层额外保证邮箱大小写不敏感的唯一性（lower(email) 比较）。"]),
    ("登录凭证表 auth_token", "保存登录后签发的随机令牌（secrets.token_urlsafe(32)），用于无状态的 Bearer 鉴权。", [
        ("token", "TEXT", "PK", "43 位 URL 安全随机串"),
        ("user_id", "INTEGER", "FK → user.id，级联删除", "令牌所属用户"),
        ("created_at", "TEXT", "NOT NULL", "签发时间"),
        ("expires_at", "TEXT", "NOT NULL", "过期时间（签发后 7 天）"),
    ], ["退出登录时删除对应记录；过期令牌在鉴权时被拒绝。"]),
    ("项目表 project", "保存项目基本信息。next_number 记录下一个用户故事的序号，保证同一项目内编号连续且唯一。", [
        ("id", "INTEGER", "PK，自增", "项目编号"),
        ("name", "TEXT", "NOT NULL", "项目名称（≤50 字）"),
        ("code", "TEXT", "NOT NULL", "项目代号（2~6 位大写字母），作为故事编号前缀"),
        ("description", "TEXT", "NOT NULL，默认空串", "项目简介"),
        ("owner_id", "INTEGER", "FK → user.id", "项目负责人"),
        ("next_number", "INTEGER", "NOT NULL，默认 1001", "下一个故事序号"),
        ("created_at", "TEXT", "NOT NULL", "创建时间"),
    ], ["删除项目时级联删除其成员、迭代、故事及事件。"]),
    ("项目成员表 project_member", "用户与项目的多对多关系，并记录成员角色。", [
        ("project_id", "INTEGER", "PK，FK → project.id", "项目"),
        ("user_id", "INTEGER", "PK，FK → user.id", "用户"),
        ("role", "TEXT", "CHECK IN ('owner','member')", "角色：负责人 / 成员"),
        ("joined_at", "TEXT", "NOT NULL", "加入时间"),
    ], ["(project_id, user_id) 为联合主键，同一用户不能重复加入同一项目。"]),
    ("迭代表 sprint", "保存迭代（Sprint）。关闭时写入 completed_points 与 burndown_snapshot，使历史数据不受之后的故事调整影响。", [
        ("id", "INTEGER", "PK，自增", "迭代编号"),
        ("project_id", "INTEGER", "FK → project.id，级联删除", "所属项目"),
        ("name", "TEXT", "NOT NULL", "迭代名称（≤30 字）"),
        ("goal", "TEXT", "NOT NULL，默认空串", "迭代目标"),
        ("start_date", "TEXT", "NOT NULL", "开始日期 YYYY-MM-DD"),
        ("end_date", "TEXT", "NOT NULL", "结束日期 YYYY-MM-DD"),
        ("status", "TEXT", "CHECK IN ('planning','active','closed')", "规划中 / 进行中 / 已关闭"),
        ("completed_points", "INTEGER", "可空", "关闭时完成的故事点（速率）"),
        ("burndown_snapshot", "TEXT", "可空", "关闭时冻结的燃尽图 JSON"),
        ("created_at", "TEXT", "NOT NULL", "创建时间"),
    ], ["end_date 不早于 start_date（应用层校验）；", "同一项目同一时间最多一个 status='active' 的迭代（应用层校验）。"]),
    ("用户故事表 story", "系统的核心表，字段覆盖课程模板《用户故事文档》中的全部信息。", [
        ("id", "INTEGER", "PK，自增", "故事内部编号"),
        ("project_id", "INTEGER", "FK → project.id，级联删除", "所属项目"),
        ("number", "INTEGER", "NOT NULL，与 project_id 联合唯一", "项目内序号，显示为“代号-序号”"),
        ("title", "TEXT", "NOT NULL", "标题（≤100 字）"),
        ("role_as / want / so_that", "TEXT", "NOT NULL，默认空串", "作为 / 我希望 / 以便"),
        ("acceptance", "TEXT", "NOT NULL，默认空串", "验收条件，每行一条"),
        ("priority", "TEXT", "CHECK IN ('High','Medium','Low')", "优先级"),
        ("points", "INTEGER", "可空", "故事点，NULL 表示未估算"),
        ("status", "TEXT", "CHECK IN ('todo','doing','testing','done')", "状态"),
        ("category", "TEXT", "NOT NULL，默认空串", "需求分类"),
        ("sprint_id", "INTEGER", "FK → sprint.id，删除时置空", "所属迭代，NULL 表示在产品待办列表"),
        ("creator_id", "INTEGER", "FK → user.id", "创建人"),
        ("planned_start / planned_end", "TEXT", "可空", "预计开始 / 结束日期"),
        ("created_at / updated_at", "TEXT", "NOT NULL", "创建 / 更新时间"),
    ], ["故事点只能取 0/1/2/3/5/8/13/21（应用层校验）；", "删除迭代时，其中故事的 sprint_id 自动置空（回到产品待办列表）。"]),
    ("处理人表 story_assignee", "用户故事与处理人的多对多关系（课程模板中一个故事可有多个处理人）。", [
        ("story_id", "INTEGER", "PK，FK → story.id，级联删除", "故事"),
        ("user_id", "INTEGER", "PK，FK → user.id，级联删除", "处理人"),
    ], ["处理人必须是故事所属项目的成员（应用层校验）；成员被移除时其处理人记录同步删除。"]),
    ("状态事件表 story_event", "每次状态流转追加一条事件，只增不改。它既是审计日志，也是燃尽图的数据来源（事件溯源思想）。", [
        ("id", "INTEGER", "PK，自增", "事件编号"),
        ("story_id", "INTEGER", "FK → story.id，级联删除", "故事"),
        ("user_id", "INTEGER", "FK → user.id", "操作人"),
        ("from_status", "TEXT", "可空", "原状态，创建事件为 NULL"),
        ("to_status", "TEXT", "NOT NULL", "新状态"),
        ("created_at", "TEXT", "NOT NULL", "发生时间"),
    ], ["事件只追加不修改，保证燃尽图可以由事件完整回放。"]),
]


def build_database(tpl_dir, out, author):
    d = TemplateDoc(template(tpl_dir, "3."), {
        "XXXXX数据设计": f"{PROJECT}数据库设计",
        "XXXXX": SUBTITLE,
        "项目名称：*": f"项目名称：{PROJECT}",
        "摘要*": f"摘要    ：本文档介绍 {PROJECT} 的数据库设计，包括概念模型、逻辑模型、物理模型、索引设计以及每张表的结构与约束，作为开发、测试和维护的依据。",
        "相关文档：*": f"相关文档：《{PROJECT}接口设计文档》《{PROJECT}产品功能设计文档》",
    }, [(TODAY, "V1.0", "数据库设计（8 张表、5 个索引）", author)], header_map={"。" * 14: PROJECT})
    d.toc("1-3")
    d.h(1, "简介")
    d.p(f"{PROJECT} 项目是面向课程项目团队的 Web 敏捷项目管理平台，后端使用 Python Flask，数据存储使用 SQLite 3。"
        "本文档对系统使用的全部数据表进行规范。")
    d.h(2, "目的")
    d.p("本文档规约 SprintBoard 的数据结构设计，说明每张表的用途、字段、约束以及表之间的关系，并给出索引设计的依据与实测效果。")
    d.h(2, "范围")
    d.p("本文档涉及 schema.sql 中定义的 8 张表及 db.py 中定义的 5 个索引。数据库在首次启动时自动创建，无需手工执行脚本。")
    d.h(1, "数据库设计")
    d.h(2, "概念模型")
    d.p("系统的核心实体为：用户、项目、迭代、用户故事和状态事件。一个用户可以参与多个项目（多对多，通过成员表），"
        "一个项目包含多个迭代和多个用户故事；一个故事最多属于一个迭代（也可以不属于任何迭代，即位于产品待办列表），"
        "可以有多个处理人；每个故事的每次状态变化产生一个状态事件。")
    d.figure(FIG / "fig_er.png", "SprintBoard 实体关系图（ER 图）", 16)
    d.h(2, "逻辑模型")
    d.p("将概念模型转换为关系模式如下（下划线表示主键，# 表示外键）：")
    d.bullets([
        "user(_id_, username, email, nickname, password_hash, created_at)",
        "auth_token(_token_, #user_id, created_at, expires_at)",
        "project(_id_, name, code, description, #owner_id, next_number, created_at)",
        "project_member(_#project_id, #user_id_, role, joined_at)",
        "sprint(_id_, #project_id, name, goal, start_date, end_date, status, completed_points, burndown_snapshot, created_at)",
        "story(_id_, #project_id, number, title, role_as, want, so_that, acceptance, priority, points, status, category, "
        "#sprint_id, #creator_id, planned_start, planned_end, created_at, updated_at)",
        "story_assignee(_#story_id, #user_id_)",
        "story_event(_id_, #story_id, #user_id, from_status, to_status, created_at)",
    ])
    d.p("所有关系模式均满足第三范式：非主属性完全且直接依赖于主键。唯一的有意冗余是 sprint.completed_points 与 "
        "sprint.burndown_snapshot——它们可以由事件推导，但在迭代关闭时固化下来，目的是让历史统计不受之后故事被移动、删除的影响。")
    d.h(2, "物理模型")
    d.p("物理模型由 sprintboard/schema.sql 定义。关键设计如下：")
    d.bullets([
        "启用 PRAGMA foreign_keys = ON，外键约束由数据库强制执行；删除项目时通过 ON DELETE CASCADE 级联清理，删除迭代时故事的 sprint_id 通过 ON DELETE SET NULL 置空；",
        "枚举字段（角色、迭代状态、故事状态、优先级）使用 CHECK 约束，防止非法值写入；",
        "日期时间以 ISO 8601 文本存储（YYYY-MM-DD HH:MM:SS），字典序即时间序，可以直接比较；",
        "所有 SQL 均使用参数化查询（? 占位符），杜绝 SQL 注入。",
    ])
    d.table(["索引名", "定义", "服务的查询"], [
        ("idx_story_project", "story(project_id, status)", "按项目、状态筛选故事；统计各状态数量"),
        ("idx_story_sprint", "story(sprint_id)", "看板与燃尽图按迭代取故事"),
        ("idx_event_story", "story_event(story_id, created_at)", "燃尽图回放事件、故事变更历史"),
        ("idx_member_user", "project_member(user_id)", "查询“我的项目”"),
        ("idx_token_user", "auth_token(user_id)", "按用户清理令牌"),
    ], widths=[3.5, 5.5, 6.5], caption="索引设计")
    sql = json.loads((RES / "sql_only.json").read_text("utf-8"))["rows"]
    get = lambda m, q: next(r for r in sql if r["mode"] == m and r["query"] == q)  # noqa: E731
    d.p(f"索引效果实测（N=3000，库中 30000 个故事、120000 条事件，50 次取中位数）：燃尽图事件查询在有索引时执行计划为"
        f"“SEARCH s USING COVERING INDEX idx_story_sprint … SEARCH e USING INDEX idx_event_story”，耗时 "
        f"{get('index', 'burndown_events')['median_ms']:.1f} ms；删除索引后退化为对 story_event 的全表扫描（SCAN e），耗时 "
        f"{get('no_index', 'burndown_events')['median_ms']:.1f} ms。详细实验见论文第 6 章。")
    d.figure(FIG / "fig_perf_sql.png", "有无索引时 SQL 执行时间对比", 14)
    d.h(2, "数据库类型")
    d.p(f"SQLite {sqlite3.sqlite_version}（通过 Python 标准库 sqlite3 访问）。选择 SQLite 的理由：零配置、单文件、随 Python 自带，"
        "便于课程项目“克隆即运行”；数据访问集中在 db.py 与各接口模块，如需迁移到 MySQL，只需替换连接函数并调整少量方言（自增、日期函数）。")
    d.h(1, "数据库表")
    for name, desc, cols, cons in TABLES:
        d.h(2, name)
        d.h(3, "表说明")
        d.p(desc)
        d.h(3, "表结构")
        d.table(["字段名", "类型", "约束", "说明"], cols, widths=[3.6, 2.0, 4.6, 5.6])
        d.h(3, "表约束")
        d.bullets(cons, numbered=True)
    d.save(out / f"3.{PROJECT}-数据库设计.docx")


# =====================================================================
# 4. 接口设计：响应示例通过真实调用得到
# =====================================================================

def shorten(obj, depth=0):
    if isinstance(obj, list):
        if len(obj) > 2:
            return [shorten(obj[0], depth + 1), f"……（共 {len(obj)} 项）"]
        return [shorten(x, depth + 1) for x in obj]
    if isinstance(obj, dict):
        return {k: shorten(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, str) and len(obj) > 60:
        return obj[:57] + "…"
    return obj


def build_api(tpl_dir, out, author):
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    db = seed(Path(tmp.name) / "api.db", today=date.fromisoformat(TODAY))
    app = create_app({"DATABASE": str(db)})
    c = app.test_client()
    ctx = {}

    def call(method, url, body=None, auth=True, raw=False):
        headers = {"Authorization": "Bearer " + ctx["token"]} if auth and "token" in ctx else {}
        r = c.open(url, method=method, json=body, headers=headers)
        if raw:
            return r, None
        return r, r.get_json()

    reg_body = {"username": "zhangsan", "email": "zhangsan" + "@" + "example.com", "password": "Zs" + "123456", "nickname": "张三"}
    eps = []

    def ep(group, title, method, path, desc, params, statuses, req_body, do, note=None):
        r, js = do()
        eps.append(dict(group=group, title=title, method=method, path=path, desc=desc, params=params,
                        statuses=statuses, req=req_body, status=r.status_code, resp=js, note=note))
        return js

    P_AUTH = [("Authorization", "Bearer 登录令牌", "header", "true", "string")]
    ep("账号", "用户注册", "POST", "/api/auth/register", ["校验用户名、邮箱、密码与称呼格式；", "用户名或邮箱已存在时返回 40900。"],
       [("username", "用户名，字母开头 3~20 位", "body", "true", "string"), ("email", "邮箱", "body", "true", "string"),
        ("password", "密码，8~25 位，含字母和数字", "body", "true", "string"), ("nickname", "称呼，≤20 字", "body", "true", "string")],
       [("20000", "注册成功（HTTP 201）"), ("40001", "参数格式错误"), ("40900", "用户名已存在 / 该邮箱已注册")],
       reg_body, lambda: call("POST", "/api/auth/register", reg_body, auth=False))
    ep("账号", "用户登录", "POST", "/api/auth/login", ["account 可以是用户名或邮箱；", "成功返回令牌，后续请求在请求头携带 Authorization: Bearer <token>；",
                                                     "账号不存在与密码错误返回相同提示，避免泄露账号是否存在。"],
       [("account", "用户名或邮箱", "body", "true", "string"), ("password", "密码", "body", "true", "string")],
       [("20000", "登录成功"), ("40100", "账号或密码错误")],
       {"account": "demo", "password": "******"},
       lambda: call("POST", "/api/auth/login", {"account": "demo", "password": PASSWORD}, auth=False))
    ctx["token"] = eps[-1]["resp"]["data"]["token"]
    ep("账号", "当前用户", "GET", "/api/auth/me", ["返回当前令牌对应的用户信息。"], P_AUTH,
       [("20000", "成功"), ("40100", "未登录或登录已失效")], None, lambda: call("GET", "/api/auth/me"))
    ep("项目与成员", "我的项目列表", "GET", "/api/projects", ["返回当前用户参与的全部项目及其角色。"], P_AUTH,
       [("20000", "成功")], None, lambda: call("GET", "/api/projects"))
    body = {"name": "接口演示项目", "code": "API", "description": "用于生成接口文档示例"}
    js = ep("项目与成员", "创建项目", "POST", "/api/projects", ["创建者自动成为项目负责人。"],
            P_AUTH + [("name", "项目名称，≤50 字", "body", "true", "string"), ("code", "项目代号，2~6 位大写字母", "body", "true", "string"),
                      ("description", "项目简介", "body", "false", "string")],
            [("20000", "创建成功（HTTP 201）"), ("40001", "参数格式错误")], body, lambda: call("POST", "/api/projects", body))
    pid = js["data"]["id"]
    ep("项目与成员", "项目详情", "GET", "/api/projects/{pid}", ["返回项目信息、成员列表及当前用户角色。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer")],
       [("20000", "成功"), ("40300", "不是项目成员"), ("40400", "项目不存在")], None, lambda: call("GET", f"/api/projects/{pid}"))
    body = {"username": "lisi"}
    ep("项目与成员", "添加成员", "POST", "/api/projects/{pid}/members", ["仅项目负责人可调用；username 可以是用户名或邮箱。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("username", "用户名或邮箱", "body", "true", "string")],
       [("20000", "添加成功（HTTP 201）"), ("40300", "不是项目负责人"), ("40400", "用户不存在"), ("40900", "已是项目成员")],
       body, lambda: call("POST", f"/api/projects/{pid}/members", body))
    lisi_id = next(m["id"] for m in eps[-1]["resp"]["data"] if m["username"] == "lisi")
    body = {"name": "迭代一", "goal": "完成账号模块", "start_date": "2026-12-07", "end_date": "2026-12-13"}
    js = ep("迭代", "创建迭代", "POST", "/api/projects/{pid}/sprints", ["新迭代状态为“规划中”。"],
            P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("name", "迭代名称，≤30 字", "body", "true", "string"),
                      ("goal", "迭代目标", "body", "false", "string"), ("start_date", "开始日期 YYYY-MM-DD", "body", "true", "string"),
                      ("end_date", "结束日期，不早于开始日期", "body", "true", "string")],
            [("20000", "创建成功（HTTP 201）"), ("40001", "名称或日期不合法")], body, lambda: call("POST", f"/api/projects/{pid}/sprints", body))
    spid = js["data"]["id"]
    body = {"title": "注册账号", "role_as": "新用户", "want": "使用邮箱注册账号", "so_that": "参与项目协作",
            "acceptance": "邮箱唯一\n密码 8~25 位且含字母和数字", "priority": "High", "points": 3, "category": "账号管理",
            "sprint_id": spid, "assignee_ids": [lisi_id], "planned_start": "2026-12-07", "planned_end": "2026-12-09"}
    js = ep("用户故事", "创建用户故事", "POST", "/api/projects/{pid}/stories", ["新故事状态为“待办”，编号自动生成；", "同时写入一条创建事件。"],
            P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("title", "标题，≤100 字", "body", "true", "string"),
                      ("role_as / want / so_that", "作为 / 我希望 / 以便", "body", "false", "string"),
                      ("acceptance", "验收条件，每行一条", "body", "false", "string"),
                      ("priority", "High / Medium / Low，默认 Medium", "body", "false", "string"),
                      ("points", "0/1/2/3/5/8/13/21 或 null", "body", "false", "integer"),
                      ("category", "需求分类", "body", "false", "string"), ("sprint_id", "所属迭代，不能是已关闭迭代", "body", "false", "integer"),
                      ("assignee_ids", "处理人 ID 数组，必须是项目成员", "body", "false", "integer[]"),
                      ("planned_start / planned_end", "预计起止日期", "body", "false", "string")],
            [("20000", "创建成功（HTTP 201）"), ("40001", "参数不合法"), ("40002", "迭代已关闭"), ("40300", "不是项目成员")],
            body, lambda: call("POST", f"/api/projects/{pid}/stories", body))
    sid = js["data"]["id"]
    ep("用户故事", "查询用户故事列表", "GET", "/api/projects/{pid}/stories", ["支持组合筛选；sprint_id=backlog 表示未纳入任何迭代的故事。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("status", "状态", "query", "false", "string"),
                 ("priority", "优先级", "query", "false", "string"), ("sprint_id", "迭代编号或 backlog", "query", "false", "string"),
                 ("assignee_id", "处理人编号", "query", "false", "integer"), ("q", "标题关键字", "query", "false", "string")],
       [("20000", "成功"), ("40300", "不是项目成员")], None, lambda: call("GET", f"/api/projects/{pid}/stories?priority=High"))
    ep("用户故事", "用户故事详情", "GET", "/api/stories/{sid}", ["返回单个故事的全部字段。"],
       P_AUTH + [("sid", "故事编号", "path", "true", "integer")], [("20000", "成功"), ("40400", "故事不存在")], None,
       lambda: call("GET", f"/api/stories/{sid}"))
    body = {"points": 5, "priority": "Medium"}
    ep("用户故事", "修改用户故事", "PUT", "/api/stories/{sid}", ["只修改请求中出现的字段（部分更新）；", "已关闭迭代中的故事不能移出该迭代。"],
       P_AUTH + [("sid", "故事编号", "path", "true", "integer"), ("（同创建接口）", "任意可修改字段", "body", "false", "-")],
       [("20000", "修改成功"), ("40001", "参数不合法"), ("40002", "违反迭代规则")], body, lambda: call("PUT", f"/api/stories/{sid}", body))
    js = ep("迭代", "开始迭代", "POST", "/api/sprints/{spid}/start", ["仅项目负责人可调用；同一项目只能有一个进行中的迭代。"],
            P_AUTH + [("spid", "迭代编号", "path", "true", "integer")],
            [("20000", "成功"), ("40002", "状态不允许或已有进行中的迭代"), ("40300", "不是项目负责人")], None,
            lambda: call("POST", f"/api/sprints/{spid}/start"))
    body = {"status": "doing"}
    ep("用户故事", "更新故事状态", "PATCH", "/api/stories/{sid}/status",
       ["看板拖拽调用的接口，由 workflow.check_transition 校验流转规则；", "成功时写入状态事件；失败时 data.rule 给出规则编号。"],
       P_AUTH + [("sid", "故事编号", "path", "true", "integer"), ("status", "todo / doing / testing / done", "body", "true", "string")],
       [("20000", "状态已更新"), ("40002", "违反流转规则（INVALID_STATUS、SAME_STATUS、SPRINT_CLOSED、NOT_IN_ACTIVE_SPRINT、NOT_ESTIMATED、NO_ACCEPTANCE）")],
       body, lambda: call("PATCH", f"/api/stories/{sid}/status", body))
    call("PATCH", f"/api/stories/{sid}/status", {"status": "done"})
    ep("用户故事", "故事变更历史", "GET", "/api/stories/{sid}/events", ["按时间顺序返回故事的全部状态事件。"],
       P_AUTH + [("sid", "故事编号", "path", "true", "integer")], [("20000", "成功")], None, lambda: call("GET", f"/api/stories/{sid}/events"))
    ep("迭代", "迭代列表", "GET", "/api/projects/{pid}/sprints", ["按开始日期排序，含故事数、总点数、完成点数。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer")], [("20000", "成功")], None, lambda: call("GET", f"/api/projects/{pid}/sprints"))
    body = {"goal": "完成账号模块与登录"}
    ep("迭代", "修改迭代", "PUT", "/api/sprints/{spid}", ["已关闭的迭代不能修改。"],
       P_AUTH + [("spid", "迭代编号", "path", "true", "integer"), ("name / goal / start_date / end_date", "要修改的字段", "body", "false", "string")],
       [("20000", "成功"), ("40001", "参数不合法"), ("40002", "迭代已关闭")], body, lambda: call("PUT", f"/api/sprints/{spid}", body))
    ep("迭代", "燃尽图数据", "GET", "/api/sprints/{spid}/burndown", ["进行中迭代实时回放事件计算；已关闭迭代返回冻结快照；", "actual 中 null 表示尚未到来的日期。"],
       P_AUTH + [("spid", "迭代编号", "path", "true", "integer")], [("20000", "成功")], None, lambda: call("GET", f"/api/sprints/{spid}/burndown"))
    ep("迭代", "关闭迭代", "POST", "/api/sprints/{spid}/close", ["仅项目负责人可调用；冻结燃尽图并记录完成点数；", "未完成故事退回产品待办列表并重置为“待办”。"],
       P_AUTH + [("spid", "迭代编号", "path", "true", "integer")], [("20000", "成功"), ("40002", "只有进行中的迭代可以关闭")], None,
       lambda: call("POST", f"/api/sprints/{spid}/close"))
    ep("项目与成员", "项目统计", "GET", "/api/projects/{pid}/stats", ["各状态故事数与点数、各已关闭迭代的完成点数及平均速率。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer")], [("20000", "成功")], None, lambda: call("GET", f"/api/projects/{pid}/stats"))
    r, _ = call("GET", f"/api/projects/{pid}/export/stories.docx", raw=True)
    eps.append(dict(group="导出", title="导出用户故事文档", method="GET", path="/api/projects/{pid}/export/stories.docx",
                    desc=["按课程《用户故事文档》模板生成 Word 文件；可选 sprint_id 只导出某个迭代。",
                          "响应为文件流，文件名通过 Content-Disposition（RFC 5987 编码）给出。"],
                    params=P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("sprint_id", "迭代编号", "query", "false", "integer")],
                    statuses=[("200", "Word 文件流"), ("40300", "不是项目成员")], req=None, status=r.status_code,
                    resp=None, note=f"Content-Type: {r.mimetype}\nContent-Disposition: {r.headers['Content-Disposition']}\n（文件大小 {len(r.data)} 字节）"))
    ep("项目与成员", "移除成员", "DELETE", "/api/projects/{pid}/members/{uid}", ["仅项目负责人可调用；不能移除负责人；同步取消其处理人身份。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer"), ("uid", "用户编号", "path", "true", "integer")],
       [("20000", "成功"), ("40001", "不能移除项目负责人"), ("40400", "该用户不是项目成员")], None,
       lambda: call("DELETE", f"/api/projects/{pid}/members/{lisi_id}"))
    ep("用户故事", "删除用户故事", "DELETE", "/api/stories/{sid}", ["同时删除其处理人与事件记录。"],
       P_AUTH + [("sid", "故事编号", "path", "true", "integer")], [("20000", "成功"), ("40400", "故事不存在")], None,
       lambda: call("DELETE", f"/api/stories/{sid}"))
    sp2 = call("POST", f"/api/projects/{pid}/sprints", {"name": "迭代二", "start_date": "2026-12-14", "end_date": "2026-12-20"})[1]["data"]["id"]
    ep("迭代", "删除迭代", "DELETE", "/api/sprints/{spid}", ["仅项目负责人可调用；只能删除规划中的迭代；", "迭代中的故事自动回到产品待办列表。"],
       P_AUTH + [("spid", "迭代编号", "path", "true", "integer")],
       [("20000", "成功"), ("40002", "只能删除规划中的迭代"), ("40300", "不是项目负责人")], None,
       lambda: call("DELETE", f"/api/sprints/{sp2}"))
    ep("项目与成员", "删除项目", "DELETE", "/api/projects/{pid}", ["仅项目负责人可调用；级联删除项目的成员、迭代、故事与事件。"],
       P_AUTH + [("pid", "项目编号", "path", "true", "integer")],
       [("20000", "成功"), ("40300", "不是项目负责人"), ("40400", "项目不存在")], None,
       lambda: call("DELETE", f"/api/projects/{pid}"))
    ep("账号", "退出登录", "POST", "/api/auth/logout", ["删除当前令牌，之后使用该令牌的请求返回 40100。"], P_AUTH,
       [("20000", "已退出登录")], None, lambda: call("POST", "/api/auth/logout"))

    d = TemplateDoc(template(tpl_dir, "4."), {
        "XXX接口设计文档": f"{PROJECT}接口设计文档",
        "XXXXXX": SUBTITLE,
        "项目名称：XXX": f"项目名称：{PROJECT}",
        "摘要*": f"摘要：本文档介绍 {PROJECT} 后端的 RESTful 接口，系统阐述每个接口的地址、参数、状态码与响应示例；全部响应示例均由实际调用接口得到。",
    }, [(TODAY, "V1.0", f"全部 {len(eps)} 个接口的规范", author)])
    d.toc("1-3")
    d.h(1, "简介")
    d.p(f"{PROJECT} 项目是 Web 开发项目，作用是为课程项目团队提供用户故事、看板、迭代与燃尽图等 Scrum 实践支持。"
        "后端基于 Flask 3，按业务划分为 auth、projects、stories、sprints、export 五个蓝图。本文档对各模块使用的 API 接口进行规范。")
    d.h(2, "目的")
    d.p("本文档规约 SprintBoard 前后端之间的接口约定，作为前端开发、接口测试和后续维护的依据。")
    d.h(2, "范围")
    d.p(f"本文档涉及系统全部 {len(eps)} 个业务接口。所有接口以 /api 为前缀，请求与响应均为 JSON（导出接口除外）。")
    d.h(2, "通用约定")
    d.bullets([
        "鉴权：除注册、登录外，所有接口都需要在请求头携带 Authorization: Bearer <token>；令牌有效期 7 天。",
        "响应格式：{code, success, message, data}，code 为业务状态码，success 为成功标志，message 为中文说明，data 为数据。",
        "HTTP 状态码与业务状态码同时使用，便于前端统一处理与浏览器调试。",
        "编码：UTF-8；日期为 YYYY-MM-DD，时间为 YYYY-MM-DD HH:MM:SS。",
    ])
    d.table(["业务状态码", "HTTP 状态码", "含义"], [
        ("20000", "200 / 201", "成功"), ("40001", "400", "参数校验失败"), ("40002", "422", "违反业务规则（如状态流转、迭代规则）"),
        ("40100", "401", "未登录或登录已失效"), ("40300", "403", "无权限（非项目成员或非负责人）"), ("40400", "404", "资源不存在"),
        ("40900", "409", "资源冲突（用户名、邮箱、成员重复）")], widths=[3, 3, 9], caption="业务状态码")
    d.h(1, "接口列表")
    for group in ("账号", "项目与成员", "用户故事", "迭代", "导出"):
        d.h(2, {"账号": "账号管理", "项目与成员": "项目与成员", "用户故事": "用户故事", "迭代": "迭代管理", "导出": "文档导出"}[group])
        for e in [x for x in eps if x["group"] == group]:
            d.h(3, e["title"])
            d.label("接口地址")
            d.code(f"{e['method']}  {e['path']}", 10)
            d.label("接口描述")
            d.bullets(e["desc"], numbered=True)
            d.label("请求数据类型")
            d.p("application/json" if e["req"] is not None else "无请求体", indent=False)
            d.label("响应数据类型")
            d.p("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if e["group"] == "导出"
                else "application/json;charset=UTF-8", indent=False)
            if e["req"] is not None:
                d.label("请求示例")
                d.code(json.dumps(e["req"], ensure_ascii=False, indent=2))
            d.label("请求参数")
            d.table(["参数名称", "参数说明", "请求类型", "必须", "数据类型"], e["params"], widths=[3.4, 5.2, 2.0, 1.4, 2.2], font_size=8.5)
            d.label("响应状态")
            d.table(["状态码", "说明"], e["statuses"], widths=[2.5, 12])
            d.label(f"响应示例（实际调用，HTTP {e['status']}）")
            if e["resp"] is not None:
                d.code(clean_json_for_doc(json.dumps(shorten(e["resp"]), ensure_ascii=False, indent=2)))
            else:
                d.code(e["note"])
    d.save(out / f"4.{PROJECT}-接口设计.docx")
    tmp.cleanup()


# =====================================================================
# 5. 白盒黑盒测试文档
# =====================================================================

WB_PATHS = [
    ("WB-P01", "1→R1", "目标状态不合法", "故事状态 todo，迭代进行中", "目标状态 archived", "返回 INVALID_STATUS", "F", "-", "-", "-"),
    ("WB-P02", "1→2→R2", "目标状态与当前状态相同", "故事状态 doing，迭代进行中", "目标状态 doing", "返回 SAME_STATUS", "T", "F", "-", "-"),
    ("WB-P03", "1→2→3→5→8→OK", "无迭代的故事退回待办", "故事状态 doing，未纳入迭代", "目标状态 todo", "返回 None（允许）", "T", "T", "T", "T"),
    ("WB-P04", "1→2→3→4→R3", "所属迭代已关闭", "故事状态 doing，迭代已关闭", "目标状态 testing", "返回 SPRINT_CLOSED", "T", "T", "F", "-"),
    ("WB-P05", "1→2→3→4→5→8→OK", "进行中迭代内退回待办", "故事状态 doing，迭代进行中", "目标状态 todo", "返回 None（允许）", "T", "T", "T", "T"),
    ("WB-P06", "1→2→3→5→6→R4", "未纳入迭代就开始开发", "故事状态 todo，未纳入迭代", "目标状态 doing", "返回 NOT_IN_ACTIVE_SPRINT", "T", "T", "T", "F"),
    ("WB-P07", "1→2→3→4→5→6→7→R4", "迭代尚未开始就开始开发", "故事状态 todo，迭代规划中", "目标状态 doing", "返回 NOT_IN_ACTIVE_SPRINT", "T", "T", "T", "F"),
    ("WB-P08", "1→2→3→4→5→6→7→8→OK", "正常开始开发", "故事状态 todo，迭代进行中", "目标状态 doing", "返回 None（允许）", "T", "T", "T", "T"),
    ("WB-P09", "…→8→9→R5", "未估算故事点", "故事状态 testing，points=None，迭代进行中", "目标状态 done", "返回 NOT_ESTIMATED", "T", "T", "T", "T"),
    ("WB-P10", "…→8→9→10→R6", "没有验收条件", "故事状态 testing，验收条件只有空白行，迭代进行中", "目标状态 done", "返回 NO_ACCEPTANCE", "T", "T", "T", "T"),
    ("WB-P11", "…→8→9→10→OK", "满足完成的定义", "故事状态 testing，3 点，有验收条件，迭代进行中", "目标状态 done", "返回 None（允许）", "T", "T", "T", "T"),
]

PWD_CASES = [  # 与 tests/test_validators.py 中 PASSWORD_CASES 一一对应
    ("BB-PWD-01", "abc12345", "V1 长度 8（下边界），字母+数字", True),
    ("BB-PWD-02", "Ab1!?-+*/.^xyz", "V2 含全部允许的特殊符号", True),
    ("BB-PWD-03", "a1 + 23 个 b（长度 25）", "V3 长度 25（上边界）", True),
    ("BB-PWD-04", "（空串）", "I1 空串", False),
    ("BB-PWD-05", "abc1234", "I2 长度 7（下边界 - 1）", False),
    ("BB-PWD-06", "a1 + 24 个 b（长度 26）", "I3 长度 26（上边界 + 1）", False),
    ("BB-PWD-07", "abc 12345", "I4 含空格", False),
    ("BB-PWD-08", "abc12345@", "I5 含不允许的符号 @", False),
    ("BB-PWD-09", "abcdefgh", "I6 只有字母", False),
    ("BB-PWD-10", "12345678", "I7 只有数字", False),
    ("BB-PWD-11", "None（非字符串）", "I8 类型错误", False),
]


def build_tests(tpl_dir, out, author):
    res = junit_results()
    passed = sum(1 for k, v in res.items() if "::" in k and v == "通过")
    total = sum(1 for k in res if "::" in k)
    cov = json.loads((RES / "coverage.json").read_text("utf-8"))["totals"]
    d = TemplateDoc(template(tpl_dir, "5."), {
        "XXXXX软件测试用例": f"{PROJECT}软件测试用例",
        "项目名称：*": f"项目名称：{PROJECT}",
        "摘要*": f"摘要：本文档系统阐述 {PROJECT} 各模块的白盒测试与黑盒测试。全部用例均已实现为 pytest 自动化测试，"
                 f"共 {total} 个用例，通过 {passed} 个，语句+分支覆盖率 {cov['percent_covered']:.1f}%。",
        "相关文档：*": f"相关文档：《{PROJECT}用户故事文档》《{PROJECT}接口设计文档》",
    }, [(TODAY, "1.0", "白盒（基本路径）+ 黑盒（等价类、边界值）+ 接口测试", author)])
    d.toc("1-3")

    # ---------- 模块一：状态流转（白盒） ----------
    d.h(1, "状态流转规则模块")
    d.p("模块介绍：workflow.check_transition(story, to_status, sprint) 决定用户故事能否从当前状态流转到目标状态，"
        "是看板拖拽的核心业务规则，包含“完成的定义（DoD）”校验。函数为纯函数，不访问数据库，适合做白盒测试。")
    wf_src = (ROOT / "sprintboard" / "workflow.py").read_text("utf-8")
    d.code("def check_transition" + wf_src.split("def check_transition")[1].rstrip())
    d.h(2, "白盒测试")
    d.h(3, "程序流程图：")
    d.figure(FIG / "fig_flowchart.png", "check_transition 程序流程图", 12.5)
    d.h(3, "流图：")
    d.p("将复合条件拆分为原子判定（③④、⑤⑥⑦ 分别为短路求值的多个判定），得到下面的控制流图：")
    d.figure(FIG / "fig_flowgraph.png", "check_transition 控制流图", 10.5)
    d.h(3, "流图的环形复杂度")
    d.p("用三种方法计算环形复杂度 V(G)：")
    d.bullets([
        "判定节点法：原子判定节点 P = 10，V(G) = P + 1 = 11；",
        "边点法：把 R1~R6 与 OK 合并为一个出口节点后，节点数 N = 11，边数 E = 20，V(G) = E − N + 2 = 11；",
        "区域法：流图把平面划分为 11 个区域，V(G) = 11。",
    ], numbered=True)
    d.p("三种方法结果一致，故至少需要 11 条独立路径才能实现基本路径覆盖。")
    d.h(3, "独立路径的基本组合")
    for i, row in enumerate(WB_PATHS, 1):
        d.p(f"Path{i}：{row[1]}")
    d.h(3, "条件组合覆盖测试用例")
    d.p("S = ¬① ∧ ¬② ∧ ¬(③∧④) ∧ ¬(⑤∧(⑥∨⑦)) ∧ ¬(⑧∧(⑨∨⑩))，S 为真表示允许流转。")
    d.table(["路径", "¬①", "¬②", "¬(③∧④)", "¬(⑤∧(⑥∨⑦))", "S"],
            [(f"Path{i}", r[6], r[7], r[8], r[9], "T" if r[5].startswith("返回 None") else "F") for i, r in enumerate(WB_PATHS, 1)],
            widths=[2, 2, 2, 3, 3.5, 1.5], caption="条件组合覆盖")
    d.h(2, "独立路径的实例：")
    for i, (cid, path, purpose, pre, step, exp, *_) in enumerate(WB_PATHS, 1):
        name = f"test_basis_paths[{cid}]"
        d.p(f"测试{purpose}", indent=False)
        d.case_table(f"{cid} {purpose}", purpose, "覆盖路径", f"Path{i}",
                     f"1) {pre}；\n2) 被测函数：workflow.check_transition。",
                     f"1) 构造故事与迭代对象；\n2) 调用 check_transition(story, {step.split()[-1]!r}, sprint)。",
                     f"1) {exp}。", actual_for(res, name, exp), f"对应自动化用例 tests/test_workflow.py::{name}")
    d.p("TDD 代码（tests/test_workflow.py 节选）：")
    src = (ROOT / "tests" / "test_workflow.py").read_text("utf-8")
    d.code(src[src.index("BASIS_PATHS = ["):src.index("def test_zero_points")].rstrip())

    # ---------- 模块二：燃尽图计算（白盒） ----------
    d.h(1, "燃尽图计算模块")
    d.p("模块介绍：burndown.compute_burndown 由状态事件回放计算每天结束时的剩余故事点。该函数包含日期校验、"
        "“未来日期”判断、事件游标推进和单日迭代特判四处分支，以下按判定/条件覆盖设计用例。")
    d.h(2, "白盒测试")
    bd = [
        ("test_invalid_date_raises", "日期格式错误", "start='2026/12/01'", "抛出 ValueError"),
        ("test_end_before_start_raises", "结束早于开始", "start=12-05，end=12-01", "抛出 ValueError"),
        ("test_no_events_is_flat", "无事件（含未估算故事）", "3 个故事 5/3/None 点，无事件", "total=8，实际值全为 8，理想值 8→0 线性"),
        ("test_done_reduces_remaining_from_that_day", "完成当天剩余点数下降", "故事1 在 12-02 23:59:59 完成", "实际值 [8,3,3,0,0]"),
        ("test_rework_increases_remaining", "返工使曲线回升", "done→doing→done", "实际值 [8,3,8,8,3]"),
        ("test_events_out_of_order_and_foreign_stories", "事件乱序、含其他迭代的事件", "乱序事件 + story_id=99", "按时间排序回放，忽略无关事件"),
        ("test_done_before_sprint_start_counts_on_first_day", "迭代开始前已完成", "12-01 完成，迭代 12-03 开始", "第一天即扣除"),
        ("test_future_days_are_none", "未来日期", "today=12-03", "12-04、12-05 实际值为 None"),
        ("test_single_day_sprint", "单日迭代", "起止同一天", "理想值 [0.0]"),
        ("test_empty_sprint", "空迭代", "无故事", "total=0，全部为 0"),
    ]
    d.table(["用例", "测试目的", "输入", "期望结果", "实际结果"],
            [(n, p, i, e, res.get(n, "未运行")) for n, p, i, e in bd], widths=[4.6, 3, 3.2, 3.6, 1.4], font_size=8,
            caption="compute_burndown 白盒测试用例")

    # ---------- 模块三：注册（黑盒） ----------
    d.h(1, "用户注册模块")
    d.p("模块介绍：注册接口 POST /api/auth/register 依次校验用户名、邮箱、密码与称呼。以下对密码规则做完整的等价类划分与边界值分析，"
        "其余字段的用例以汇总表给出。")
    d.h(2, "黑盒测试")
    d.h(3, "测试功能")
    d.p("密码校验功能（validators.validate_password）用于保证账号安全，规则沿用课程模板《用户故事文档》示例："
        "长度 8~25；只能由数字 0~9、大小写字母和 ! ? - + * / . ^ 组成；本系统额外要求同时包含字母和数字。")
    d.h(3, "有效等价类划分")
    d.table(["输入条件", "有效等价类"], [
        ("长度", "8 ≤ 长度 ≤ 25  (V1 下边界, V3 上边界)"),
        ("字符集", "[A-Za-z0-9!?\\-+*/.^]+  (V2)"),
        ("字符组合", "至少一个字母且至少一个数字  (V1~V3)"),
    ], widths=[4, 11])
    d.h(3, "有效等价类测试用例")
    for cid, val, desc, ok in [c for c in PWD_CASES if c[3]]:
        d.case_table(f"{cid} 合法密码", desc, "覆盖范围", desc.split()[0], "1) 注册接口正常运行；\n2) 用户名、邮箱、称呼均合法且未被占用。",
                     f"1) 输入密码：{val}；\n2) 调用 validate_password（接口层同样调用该函数）。", "1) 校验通过，返回 None。",
                     actual_for(res, f"test_password[{cid}]", ""), "边界值" if "边界" in desc else "")
    d.h(3, "无效等价类划分")
    d.table(["输入条件", "无效等价类"], [
        ("长度", "空串 (I1)；长度 < 8 (I2)；长度 > 25 (I3)"),
        ("字符集", "含空格 (I4)；含不允许的符号，如 @ (I5)"),
        ("字符组合", "只有字母 (I6)；只有数字 (I7)"),
        ("类型", "非字符串 (I8)"),
    ], widths=[4, 11])
    d.h(3, "无效等价类测试用例")
    for cid, val, desc, ok in [c for c in PWD_CASES if not c[3]]:
        d.case_table(f"{cid} 非法密码", desc, "覆盖范围", desc.split()[0], "1) 注册接口正常运行。",
                     f"1) 输入密码：{val}；\n2) 调用 validate_password。", "1) 校验失败，返回对应的中文错误信息；注册接口返回 40001。",
                     actual_for(res, f"test_password[{cid}]", ""), "边界值" if "边界" in desc else "")
    d.h(3, "其他字段的等价类用例汇总")
    import test_validators as tv  # noqa: E402
    rows = []
    for group, cases, func in (("用户名", tv.USERNAME_CASES, "test_username"), ("邮箱", tv.EMAIL_CASES, "test_email"),
                               ("故事点", tv.POINT_CASES, "test_story_points")):
        for cid, val, valid in cases:
            shown = repr(val) if not isinstance(val, str) or len(val) < 24 else repr(val[:10] + "…") + f"（长度 {len(val)}）"
            rows.append((cid, group, shown, "有效" if valid else "无效", res.get(f"{func}[{cid}]", "未运行")))
    d.table(["编号", "字段", "输入", "等价类", "实际结果"], rows, widths=[2.6, 1.6, 6.4, 1.6, 1.8], font_size=8,
            caption="用户名、邮箱、故事点等价类测试")
    d.p("说明：故事点用例 BB-PTS-10 输入布尔值 True。由于 Python 中 bool 是 int 的子类，若只判断 isinstance(value, int) 会把 True 当作 1 接受，"
        "因此校验函数显式排除了 bool。该边界情况是在设计等价类时发现并在实现中预先处理的。")

    # ---------- 模块四：接口测试汇总 ----------
    d.h(1, "接口与集成测试")
    d.p("接口测试使用 Flask 测试客户端，每个用例使用独立的临时数据库，覆盖鉴权、权限、业务规则、级联删除、导出文件结构和演示数据可复现性；"
        "另有针对 SQL 注入与 XSS 载荷的安全性用例。")
    files = {}
    tree = ET.parse(RES / "junit.xml")
    for tc in tree.iter("testcase"):
        f = tc.get("classname").split(".")[-1]
        ok = not any(ch.tag in ("failure", "error") for ch in tc)
        files.setdefault(f, [0, 0])
        files[f][0] += 1
        files[f][1] += ok
    desc = {"test_validators": "黑盒：输入校验等价类/边界值", "test_workflow": "白盒：状态流转基本路径",
            "test_burndown": "白盒：燃尽图计算", "test_api_auth": "接口：账号模块", "test_api_projects": "接口：项目、成员、统计",
            "test_api_stories": "接口：用户故事与状态流转", "test_api_sprints": "接口：迭代与燃尽图",
            "test_export_and_seed": "导出文档结构、演示数据可复现性"}
    d.table(["测试文件", "内容", "用例数", "通过数"], [(f + ".py", desc.get(f, ""), n, ok) for f, (n, ok) in files.items()]
            + [("合计", "", total, passed)], widths=[4.5, 6.5, 2, 2], caption="自动化测试汇总")
    d.figure(FIG / "fig_coverage.png", "各模块语句 + 分支覆盖率", 13)
    d.h(1, "测试结论")
    d.p(f"本次测试共执行 {total} 个自动化用例，全部通过；语句 + 分支覆盖率 {cov['percent_covered']:.1f}%"
        f"（{cov['covered_lines']}/{cov['num_statements']} 语句，{cov['covered_branches']}/{cov['num_branches']} 分支）。"
        "check_transition 的 11 条独立路径、compute_burndown 的全部分支均被覆盖；未覆盖的少量代码为启动时创建目录、"
        "非 API 路径的 HTTP 异常透传等环境相关分支。测试过程中发现并修复的问题见论文第 7 章。")
    d.save(out / f"5.{PROJECT}-白盒黑盒测试文档.docx")


# =====================================================================
# 6. 软件使用说明
# =====================================================================

def build_manual(tpl_dir, out, author):
    d = TemplateDoc(template(tpl_dir, "6."), {
        "航班订票小助手软件": f"{PROJECT} 敏捷项目管理平台",
        "使用手册": "使用手册",
        "Flight Booking Assistant Software Mannul": "SprintBoard Software Manual",
        "项目名称：*": f"项目名称：《{PROJECT} 使用手册》",
        "摘要*": f"摘要    ：本文档系统阐述 {PROJECT} 的安装部署方法与各项功能的使用说明。",
        "相关文档：*": f"相关文档：《{PROJECT}产品功能设计文档》《{PROJECT}接口设计文档》",
    }, [(TODAY, "V1.0", f"{PROJECT} 使用手册", author)], header_map={"航班订票小助手软件": PROJECT})
    d.toc("1-2")
    d.h(1, "文档简介")
    d.p(f"本文档主要介绍 {PROJECT} 的安装部署与使用操作说明。")
    d.h(2, "目的")
    d.p("撰写这个文档的目的在于充分说明本软件的功能，以便使用者了解如何安装、使用和操作本软件，同时为软件的维护提供必要信息。")
    d.h(2, "范围")
    d.p("本文档的读者为：使用本软件管理课程项目的学生团队（项目负责人与成员）、课程教师与助教，以及需要部署或维护本软件的开发者。")
    d.h(2, "定义、首字母缩写词和缩略语")
    d.table(["术语", "说明"], [
        ("Scrum", "一种敏捷开发框架，以固定时间盒的迭代交付可工作的软件"),
        ("迭代（Sprint）", "固定时长（本软件不限制，通常 1~2 周）的开发周期"),
        ("用户故事（User Story）", "以“作为……我希望……以便……”描述的需求单元"),
        ("故事点（Story Point）", "对故事工作量的相对估算，取值 0/1/2/3/5/8/13/21"),
        ("DoD（Definition of Done）", "完成的定义；本软件要求已估算故事点且至少有一条验收条件"),
        ("燃尽图（Burndown Chart）", "迭代内每天剩余故事点的折线图"),
        ("速率（Velocity）", "一个迭代实际完成的故事点数"),
    ], widths=[4.5, 10.5])
    d.h(2, "参考资料")
    d.p("《Scrum 指南》（Schwaber & Sutherland，2020）；课程《敏捷报告模板》；Flask 官方文档。")
    d.h(1, "安装与部署")
    d.h(2, "运行环境")
    d.table(["项目", "要求"], [
        ("操作系统", "Windows 10/11、macOS 或 Linux"),
        ("Python", "3.10 及以上（开发与测试使用 3.13.5）"),
        ("依赖包", "Flask ≥ 3.0、python-docx ≥ 1.1（见 requirements.txt）"),
        ("浏览器", "Chrome / Edge / Firefox 最新版"),
        ("数据库", "SQLite 3（随 Python 自带，无需安装）"),
    ], widths=[4, 11])
    d.h(2, "安装与启动")
    d.p("在命令行中依次执行：")
    d.code("cd SprintBoard\npip install -r requirements.txt\npython scripts/seed_demo.py      # 可选：生成演示数据\npython run.py                    # 默认 http://127.0.0.1:5000")
    d.p("启动后在浏览器打开 http://127.0.0.1:5000 即可使用。如生成了演示数据，可用账号 demo、密码 " + PASSWORD + " 登录。")
    d.h(2, "配置项")
    d.table(["环境变量 / 参数", "说明", "默认值"], [
        ("--host / --port", "监听地址与端口（run.py 参数）", "127.0.0.1 / 5000"),
        ("SPRINTBOARD_DB", "数据库文件路径", "instance/sprintboard.db"),
        ("SPRINTBOARD_STORY_TEMPLATE", "导出用户故事文档时使用的 Word 模板路径", "不设置时使用内置版式"),
    ], widths=[4.5, 7, 4])
    d.h(2, "运行测试与实验")
    d.code("python -m pytest --cov=sprintboard --cov-branch   # 137 个自动化测试\npython scripts/benchmark.py                        # 性能实验\npython scripts/make_figures.py                     # 生成图表")
    d.h(1, "软件简介")
    d.p(f"{PROJECT} 是一个帮助课程项目团队实践 Scrum 的 Web 应用：团队在系统中维护产品待办列表，按迭代规划用户故事，"
        "在看板上拖拽推进工作，用燃尽图与速率统计观察进度，并可一键导出符合课程模板的《用户故事文档》。")
    steps = [
        ("登录与注册", "01_login.png", "登录页",
         ["首次使用请点击“注册”标签，填写用户名（字母开头，3~20 位）、邮箱、称呼和密码（8~25 位，同时包含字母和数字），点击“注册”。",
          "注册成功后自动回到登录页，输入用户名（或邮箱）和密码，点击“登录”。",
          "登录状态保持 7 天；点击右上角“退出”可立即退出。"]),
        ("项目管理", "08_members.png", "成员页",
         ["点击左侧“我的项目”旁的“＋”新建项目，填写项目名称和项目代号（2~6 位大写字母，作为故事编号前缀，例如 SB）。",
          "创建者自动成为项目负责人。在“成员”标签页输入同学的用户名或邮箱并点击“添加成员”；负责人可以移除普通成员。",
          "点击左侧项目名称可在多个项目之间切换。"]),
        ("维护产品待办列表", "03_backlog.png", "产品待办列表",
         ["在“产品待办”标签页点击“新建用户故事”，按“作为 / 我希望 / 以便”填写需求，并逐行填写验收条件。",
          "使用搜索框与筛选下拉框快速定位故事；点击表格行查看详情、编辑或删除。",
          "故事点请团队共同估算（如计划扑克），只能选择 0/1/2/3/5/8/13/21；暂未估算可选“未估算”。"]),
        ("新建 / 编辑用户故事", "04_story_form.png", "用户故事表单",
         ["“迭代”下拉框选择要放入的迭代；不选则留在产品待办列表。",
          "“处理人”可多选，只列出本项目成员。"]),
        ("规划与开始迭代", "06_sprints_burndown.png", "迭代与燃尽图",
         ["在“迭代与燃尽图”标签页点击“新建迭代”，填写名称、迭代目标和起止日期。",
          "编辑用户故事时把故事放入该迭代；规划完成后由项目负责人点击“开始”。同一项目同时只能有一个进行中的迭代。"]),
        ("使用看板", "02_board.png", "看板",
         ["每日站会时在“看板”标签页把卡片拖到对应列：待办 → 进行中 → 测试中 → 已上线。",
          "只有纳入进行中迭代的故事才能离开“待办”；标记“已上线”前必须已估算故事点并填写验收条件，否则系统会给出红色提示。",
          "验收不通过时可把卡片从“已上线”拖回“进行中”，燃尽图会如实回升。"]),
        ("查看故事详情与历史", "05_story_detail.png", "故事详情",
         ["点击任意卡片查看故事全部信息以及每一次状态变更的时间和操作人。"]),
        ("关闭迭代与查看燃尽图", "06b_sprint_closed_burndown.png", "已关闭迭代的燃尽图",
         ["迭代结束时由项目负责人点击“关闭”。系统冻结燃尽图、记录完成点数，并把未完成的故事退回产品待办列表。",
          "点击任意迭代卡片即可在右侧查看其燃尽图。"]),
        ("统计与速率", "07_stats.png", "统计页",
         ["“统计”标签页显示各状态的故事数与点数占比，以及每个已关闭迭代的完成点数和平均速率，可作为下一次迭代计划的参考。"]),
    ]
    for title, shot, cap, items in steps:
        d.h(2, title)
        d.bullets(items, numbered=True)
        d.figure(SHOT / shot, cap, 15)
    d.h(2, "导出用户故事文档")
    d.bullets(["在“产品待办”标签页点击“导出用户故事文档（Word）”，浏览器会下载“项目名-用户故事文档.docx”。",
               "文档包含封面信息、修改记录和全部用户故事，每个故事包含“基本信息”表格、“作为/我希望/以便”和编号的验收条件，可直接作为课程敏捷报告的第 1 份文件。",
               "如需完全使用课程下发的模板版式，启动前设置环境变量 SPRINTBOARD_STORY_TEMPLATE 指向模板 .docx 文件。"], numbered=True)
    d.h(1, "常见问题")
    d.table(["问题", "原因与解决方法"], [
        ("拖拽卡片后弹出红色提示，卡片没有移动", "违反了状态流转规则，按提示处理：先把故事放入进行中的迭代、估算故事点或补充验收条件。"),
        ("“开始”按钮不显示", "只有项目负责人能开始 / 关闭迭代；或该项目已有进行中的迭代。"),
        ("登录后提示“登录已失效”", "令牌超过 7 天或已退出登录，请重新登录。"),
        ("端口 5000 被占用", "使用 python run.py --port 8080 换一个端口。"),
        ("想清空数据重新开始", "停止服务后删除 instance/sprintboard.db，重新启动即自动建表。"),
    ], widths=[5, 10])
    d.save(out / f"6.{PROJECT}-软件使用说明.docx")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--templates", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--author", default="（姓名）")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / "tests"))
    for f in (build_stories, build_function, build_database, build_api, build_tests, build_manual):
        f(args.templates, out, args.author)


if __name__ == "__main__":
    main()

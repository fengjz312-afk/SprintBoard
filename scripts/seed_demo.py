"""生成演示数据。

用法：python scripts/seed_demo.py [--db instance/sprintboard.db]
已有演示库只追加课堂案例：python scripts/seed_demo.py --append
登录账号：demo / demo1234

项目一“SprintBoard”：本系统自身的用户故事（即《用户故事文档》的来源，“自举”使用）。
项目二“校园二手书交易平台（模拟数据）”：用固定随机种子模拟的 4 个迭代，用于展示燃尽图与团队速率。
其余三个课堂案例分别演示需求规划、看板协作和迭代复盘。
"""
import argparse
import json
import random
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from werkzeug.security import generate_password_hash  # noqa: E402

from scripts.course_cases import CASES  # noqa: E402
from sprintboard.burndown import compute_burndown  # noqa: E402
from sprintboard.db import connect, init_schema  # noqa: E402

USERS = [  # (用户名, 邮箱, 称呼)；邮箱均为 example.com 演示地址
    (name, name + "@" + "example.com", nick)
    for name, nick in (("demo", "作者"), ("claude", "Claude Agent"), ("lisi", "李同学"), ("wangwu", "王同学"))
]
PASSWORD = "demo" + "1234"   # 演示账号的密码
DEV_DAY = "2026-12-10"

# (标题, 分类, 优先级, 点数, 迭代序号, 作为, 我希望, 以便, [验收条件])
SPRINTBOARD_STORIES = [
    ("注册账号", "账号管理", "High", 3, 0, "课程项目团队的成员",
     "使用用户名、邮箱和密码注册一个属于自己的账号",
     "以个人身份加入项目、认领用户故事",
     ["用户名以字母开头，由字母、数字、下划线组成，长度 3~20，且不能与已有用户重复",
      "邮箱格式合法，一个邮箱只能注册一个账号",
      "密码长度 8~25，只能由字母、数字和 ! ? - + * / . ^ 组成，且同时包含字母和数字",
      "注册成功后提示“注册成功”，并自动切换到登录页"]),
    ("登录与退出", "账号管理", "High", 2, 0, "已注册的用户",
     "通过用户名或邮箱加密码登录，并能随时退出",
     "安全地访问我参与的项目",
     ["用户名或邮箱任一正确且密码正确即可登录，进入最近访问的项目",
      "账号不存在或密码错误时统一提示“账号或密码错误”",
      "登录凭证 7 天内有效，过期后需要重新登录",
      "点击“退出”后凭证立即失效"]),
    ("创建项目", "项目管理", "High", 2, 0, "项目组长",
     "创建一个项目并设置 2~6 位大写字母的项目代号",
     "让项目内的用户故事拥有统一的编号前缀（如 SB-1001）",
     ["项目名称不能为空且不超过 50 个字符",
      "项目代号必须为 2~6 位大写字母",
      "创建者自动成为项目负责人"]),
    ("管理项目成员", "项目管理", "Medium", 3, 0, "项目负责人",
     "通过用户名或邮箱添加、移除项目成员",
     "让组员可以协作维护同一个产品待办列表",
     ["只有项目负责人可以添加或移除成员",
      "添加不存在的用户时提示“用户不存在”，重复添加时提示“该用户已是项目成员”",
      "不能移除项目负责人；移除成员后其处理人身份同步取消"]),
    ("创建与编辑用户故事", "用户故事", "High", 5, 1, "项目成员",
     "按“作为……我希望……以便……”的格式录入用户故事，并填写验收条件、优先级、故事点和处理人",
     "让需求描述以用户价值为中心，并可直接用于验收",
     ["标题必填且不超过 100 个字符",
      "故事点只能取 0/1/2/3/5/8/13/21，也可以暂不估算",
      "处理人必须是项目成员，可以多选",
      "新故事自动获得“项目代号-序号”形式的编号，状态为“待办”"]),
    ("检索与筛选产品待办列表", "用户故事", "Medium", 3, 1, "产品负责人",
     "按关键字、状态、优先级和迭代筛选用户故事",
     "在故事数量较多时快速找到目标需求",
     ["支持按标题或编号模糊搜索",
      "状态、优先级、迭代筛选条件可以组合使用",
      "可筛选出尚未纳入任何迭代的产品待办故事"]),
    ("查看故事变更历史", "用户故事", "Low", 2, 1, "项目成员",
     "查看用户故事每一次状态变化的时间和操作人",
     "追溯需求的推进过程",
     ["故事详情中按时间顺序列出全部状态变更",
      "每条记录包含时间、操作人、原状态和新状态"]),
    ("拖拽看板更新故事状态", "看板", "High", 5, 1, "开发人员",
     "在看板上把故事卡片拖到“待办/进行中/测试中/已上线”列",
     "直观地同步每日工作进展",
     ["看板按四种状态分列，列头显示故事数和故事点合计",
      "拖拽卡片后状态立即保存，并记录一条变更事件",
      "违反流转规则时卡片回到原列，并提示具体原因"]),
    ("完成的定义（DoD）校验", "看板", "Medium", 3, 1, "Scrum Master",
     "系统在故事标记为“已上线”前自动检查完成的定义",
     "避免未估算或没有验收条件的故事被计入完成",
     ["未估算故事点的故事不能标记为已上线",
      "没有验收条件的故事不能标记为已上线",
      "只有纳入进行中迭代的故事才能离开“待办”状态",
      "已关闭迭代中的故事不能再修改状态"]),
    ("创建与规划迭代", "迭代管理", "High", 3, 2, "项目组长",
     "创建带有起止日期和迭代目标的迭代，并把故事纳入迭代",
     "以固定时间盒组织开发工作",
     ["迭代名称必填，结束日期不能早于开始日期",
      "故事可以在编辑时选择所属迭代，不能加入已关闭的迭代",
      "只能删除尚未开始的迭代，删除后其中的故事回到产品待办列表"]),
    ("开始与关闭迭代", "迭代管理", "High", 5, 2, "项目负责人",
     "开始一个迭代，并在迭代结束时关闭它",
     "让团队专注于当前迭代并沉淀迭代数据",
     ["同一项目同一时间只能有一个进行中的迭代",
      "关闭迭代时记录完成的故事点数，并冻结燃尽图",
      "未完成的故事自动退回产品待办列表并重置为“待办”"]),
    ("查看燃尽图", "迭代管理", "High", 5, 2, "项目成员",
     "查看迭代的燃尽图（理想剩余点数与实际剩余点数）",
     "及早发现进度风险",
     ["横轴为迭代内每一天，纵轴为剩余故事点",
      "实际曲线由状态变更事件回放得到，故事被拖回时曲线相应回升",
      "尚未到来的日期不绘制实际值"]),
    ("查看团队速率统计", "统计", "Medium", 3, 2, "项目组长",
     "查看各状态故事分布与每个已关闭迭代完成的故事点",
     "为下一次迭代规划提供依据",
     ["统计页显示四种状态的故事数和故事点占比",
      "以柱状图展示每个已关闭迭代的完成点数及平均速率"]),
    ("按课程模板导出用户故事文档", "文档", "High", 5, 2, "参加软件工程课程的学生",
     "把项目中的用户故事一键导出为课程要求格式的 Word 文档",
     "减少手工整理敏捷报告的时间，保证文档与系统数据一致",
     ["导出文档包含封面信息、修改记录和全部用户故事",
      "每个故事包含“基本信息”表格（优先级、迭代、状态、处理人、预计起止、需求分类、创建人）",
      "每个故事包含“作为/我希望/以便”和编号的验收条件",
      "可以通过配置使用课程下发的模板文件作为封面与样式"]),
]

DEMO_TITLES = [
    ("学号实名认证", "账号"), ("发布二手书", "商品"), ("上传书籍封面照片", "商品"), ("按 ISBN 自动填充书目", "商品"),
    ("按课程名搜索教材", "搜索"), ("按学院筛选", "搜索"), ("收藏书籍", "商品"), ("站内私信", "沟通"),
    ("下单预约面交", "交易"), ("确认收货", "交易"), ("交易评价", "交易"), ("卖家信用分", "交易"),
    ("举报违规商品", "管理"), ("管理员审核", "管理"), ("消息通知", "沟通"), ("我的发布", "商品"),
    ("价格建议", "商品"), ("毕业季专区", "运营"), ("轮播公告", "运营"), ("浏览历史", "搜索"),
    ("求购发布", "商品"), ("求购匹配提醒", "沟通"), ("数据看板", "管理"), ("黑名单", "管理"),
    ("书籍品相标注", "商品"), ("面交地点推荐", "交易"), ("交易取消", "交易"), ("热门榜单", "运营"),
]


def ts(d, hour, minute=0):
    return datetime(d.year, d.month, d.day, hour, minute).strftime("%Y-%m-%d %H:%M:%S")


def add_story(conn, pid, number, creator, title, category, priority, points, sprint_id, status,
              role_as="", want="", so_that="", acceptance="", planned=None, created_at=None):
    cur = conn.execute(
        "INSERT INTO story (project_id, number, title, role_as, want, so_that, acceptance, priority, points,"
        " status, category, sprint_id, creator_id, planned_start, planned_end, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, number, title, role_as, want, so_that, acceptance, priority, points, status, category,
         sprint_id, creator, *(planned or (None, None)), created_at, created_at),
    )
    return cur.lastrowid


def event(conn, sid, uid, frm, to, at):
    conn.execute("INSERT INTO story_event (story_id, user_id, from_status, to_status, created_at) VALUES (?,?,?,?,?)",
                 (sid, uid, frm, to, at))


def seed_sprintboard(conn, uid):
    owner, agent = uid["demo"], uid["claude"]
    cur = conn.execute("INSERT INTO project (name, code, description, owner_id, next_number, created_at) VALUES (?,?,?,?,?,?)",
                       ("SprintBoard", "SB", "面向课程项目团队的轻量级 Scrum 敏捷项目管理平台（本系统自身的产品待办列表）",
                        owner, 1001 + len(SPRINTBOARD_STORIES), f"{DEV_DAY} 09:00:00"))
    pid = cur.lastrowid
    for u, role in ((owner, "owner"), (agent, "member")):
        conn.execute("INSERT INTO project_member (project_id, user_id, role, joined_at) VALUES (?,?,?,?)",
                     (pid, u, role, f"{DEV_DAY} 09:00:00"))
    names = [("迭代一", "账号与项目管理"), ("迭代二", "用户故事与看板"), ("迭代三", "迭代、统计与文档导出")]
    sprint_ids, done_pts = [], [0, 0, 0]
    for name, goal in names:
        c = conn.execute("INSERT INTO sprint (project_id, name, goal, start_date, end_date, status, created_at)"
                         " VALUES (?,?,?,?,?, 'closed', ?)", (pid, name, goal, DEV_DAY, DEV_DAY, f"{DEV_DAY} 09:05:00"))
        sprint_ids.append(c.lastrowid)
    d = date.fromisoformat(DEV_DAY)
    for i, (title, cat, prio, pts, sp, role_as, want, so_that, acc) in enumerate(SPRINTBOARD_STORIES):
        sid = add_story(conn, pid, 1001 + i, owner, title, cat, prio, pts, sprint_ids[sp], "done",
                        role_as, want, so_that, "\n".join(acc), (DEV_DAY, DEV_DAY), ts(d, 9, 10))
        conn.executemany("INSERT INTO story_assignee VALUES (?,?)", [(sid, owner), (sid, agent)])
        h = 10 + sp * 2
        event(conn, sid, owner, None, "todo", ts(d, 9, 10))
        event(conn, sid, agent, "todo", "doing", ts(d, h, 5))
        event(conn, sid, agent, "doing", "testing", ts(d, h + 1, 0))
        event(conn, sid, owner, "testing", "done", ts(d, h + 1, 40))
        done_pts[sp] += pts
    for k, spid in enumerate(sprint_ids):
        stories = conn.execute("SELECT id, points FROM story WHERE sprint_id = ?", (spid,)).fetchall()
        evs = conn.execute("SELECT e.story_id, e.to_status, e.created_at FROM story_event e JOIN story s ON s.id = e.story_id"
                           " WHERE s.sprint_id = ?", (spid,)).fetchall()
        snap = compute_burndown(DEV_DAY, DEV_DAY, stories, evs)
        conn.execute("UPDATE sprint SET completed_points = ?, burndown_snapshot = ? WHERE id = ?",
                     (done_pts[k], json.dumps(snap, ensure_ascii=False), spid))
    return pid


def seed_simulated(conn, uid, today):
    """用固定随机种子模拟 4 个迭代（前 3 个已关闭，第 4 个进行中）。"""
    rng = random.Random(2026)
    team = [uid["demo"], uid["lisi"], uid["wangwu"]]
    cur = conn.execute("INSERT INTO project (name, code, description, owner_id, next_number) VALUES (?,?,?,?,?)",
                       ("校园二手书交易平台（模拟数据）", "BOOK", "用固定随机种子生成的模拟项目，用于演示燃尽图与团队速率。",
                        uid["demo"], 1001 + len(DEMO_TITLES)))
    pid = cur.lastrowid
    for u in team:
        conn.execute("INSERT INTO project_member (project_id, user_id, role) VALUES (?,?,?)",
                     (pid, u, "owner" if u == uid["demo"] else "member"))
    # 迭代时间：最后一个迭代包含今天（第 4 天）
    start4 = today - timedelta(days=3)
    starts = [start4 - timedelta(days=7 * k) for k in (3, 2, 1, 0)]
    created = starts[0] - timedelta(days=2)
    stories = []
    for i, (title, cat) in enumerate(DEMO_TITLES):
        pts = rng.choice([1, 2, 3, 3, 5, 5, 8])
        prio = rng.choice(["High", "High", "Medium", "Medium", "Low"])
        sid = add_story(conn, pid, 1001 + i, uid["demo"], title, cat, prio, pts, None, "todo",
                        "在校学生", f"使用“{title}”功能", "更方便地买卖二手教材",
                        f"{title}功能可正常使用\n异常输入有明确提示", None, ts(created, 9))
        conn.execute("INSERT INTO story_assignee VALUES (?,?)", (sid, rng.choice(team)))
        event(conn, sid, uid["demo"], None, "todo", ts(created, 9))
        stories.append({"id": sid, "points": pts})
    pool = list(stories)
    for k, s0 in enumerate(starts):
        end = s0 + timedelta(days=6)
        active = k == 3
        spid = conn.execute("INSERT INTO sprint (project_id, name, goal, start_date, end_date, status) VALUES (?,?,?,?,?,?)",
                            (pid, f"迭代{k + 1}", ["账号与发布", "搜索与收藏", "交易闭环", "社区与运营"][k],
                             s0.isoformat(), end.isoformat(), "active" if active else "closed")).lastrowid
        take, cap = [], rng.choice([20, 22, 24])
        while pool and sum(s["points"] for s in take) + pool[0]["points"] <= cap:
            take.append(pool.pop(0))
        for s in take:
            conn.execute("UPDATE story SET sprint_id = ? WHERE id = ?", (spid, s["id"]))
        last_day = min(today, end) if active else end
        unfinished = []
        for s in take:
            who = rng.choice(team)
            d_start = s0 + timedelta(days=rng.randint(0, 2))
            d_done = d_start + timedelta(days=rng.randint(1, 4) + (s["points"] >= 8))
            status = "todo"
            if d_start <= last_day:
                event(conn, s["id"], who, "todo", "doing", ts(d_start, 10, rng.randint(0, 59)))
                status = "doing"
            if status == "doing" and d_done <= last_day:
                event(conn, s["id"], who, "doing", "testing", ts(d_done, 14, rng.randint(0, 59)))
                event(conn, s["id"], uid["demo"], "testing", "done", ts(d_done, 17, rng.randint(0, 59)))
                status = "done"
                # 偶尔出现验收不通过被打回的情况
                if rng.random() < 0.12 and d_done + timedelta(days=1) <= last_day:
                    event(conn, s["id"], uid["demo"], "done", "doing", ts(d_done + timedelta(days=1), 9, 30))
                    status = "doing"
                    if d_done + timedelta(days=2) <= last_day:
                        event(conn, s["id"], who, "doing", "done", ts(d_done + timedelta(days=2), 16, 0))
                        status = "done"
            conn.execute("UPDATE story SET status = ? WHERE id = ?", (status, s["id"]))
            if status != "done":
                unfinished.append((s, status))
        if not active:
            rows = conn.execute("SELECT id, points FROM story WHERE sprint_id = ?", (spid,)).fetchall()
            evs = conn.execute("SELECT e.story_id, e.to_status, e.created_at FROM story_event e JOIN story s"
                               " ON s.id = e.story_id WHERE s.sprint_id = ?", (spid,)).fetchall()
            snap = compute_burndown(s0.isoformat(), end.isoformat(), rows, evs)
            done = sum(s["points"] for s in take) - sum(s["points"] for s, _ in unfinished)
            conn.execute("UPDATE sprint SET completed_points = ?, burndown_snapshot = ? WHERE id = ?",
                         (done, json.dumps(snap, ensure_ascii=False), spid))
            for s, st in unfinished:
                if st != "todo":
                    event(conn, s["id"], uid["demo"], st, "todo", ts(end, 18))
                conn.execute("UPDATE story SET sprint_id = NULL, status = 'todo' WHERE id = ?", (s["id"],))
            pool = [s for s, _ in unfinished] + pool
    return pid


def add_case_story(conn, pid, number, uid, story, created, sprint_id=None, start=None):
    owner = uid["demo"]
    planned = (start.isoformat(), (start + timedelta(days=6)).isoformat()) if start else None
    sid = add_story(conn, pid, number, owner, story.title, story.category, story.priority,
                    story.points, sprint_id, "todo", story.role, story.want, story.benefit,
                    story.acceptance, planned, created)
    conn.executemany("INSERT INTO story_assignee VALUES (?, ?)",
                     [(sid, uid[name]) for name in story.assignees])
    event(conn, sid, owner, None, "todo", created)
    status = "todo"
    for day, target in story.history:
        actor = owner if target == "done" or status == "done" else uid[story.assignees[0]]
        at = ts(start + timedelta(days=day), {"doing": 9, "testing": 14, "done": 17}[target])
        event(conn, sid, actor, status, target, at)
        status = target
        conn.execute("UPDATE story SET status = ?, updated_at = ? WHERE id = ?", (status, at, sid))


def close_case_sprint(conn, sprint_id, owner, start, end):
    # 和网站关闭迭代的顺序一致，先冻结当时的范围，再退回未完成项。
    rows = conn.execute("SELECT id, points, status FROM story WHERE sprint_id = ?", (sprint_id,)).fetchall()
    events = conn.execute(
        "SELECT e.story_id, e.to_status, e.created_at FROM story_event e "
        "JOIN story s ON s.id = e.story_id WHERE s.sprint_id = ?", (sprint_id,))
    snapshot = compute_burndown(start.isoformat(), end.isoformat(), rows, events)
    done = sum(row["points"] for row in rows if row["status"] == "done")
    conn.execute("UPDATE sprint SET completed_points = ?, burndown_snapshot = ? WHERE id = ?",
                 (done, json.dumps(snapshot), sprint_id))
    for row in rows:
        if row["status"] == "done":
            continue
        if row["status"] != "todo":
            event(conn, row["id"], owner, row["status"], "todo", ts(end, 18))
        conn.execute("UPDATE story SET sprint_id = NULL, status = 'todo', updated_at = ? WHERE id = ?",
                     (ts(end, 18), row["id"]))


def seed_course_cases(conn, uid, today):
    owner = uid["demo"]
    existing = {row["code"] for row in conn.execute("SELECT code FROM project WHERE owner_id = ?", (owner,))}
    added = []
    for case in CASES:
        if case.code in existing:
            continue
        created = ts(today + timedelta(days=case.sprints[0].start_offset - 1), 9)
        pid = conn.execute(
            "INSERT INTO project (name, code, description, owner_id, created_at) VALUES (?,?,?,?,?)",
            (case.name, case.code, case.description, owner, created)).lastrowid
        for name in ("demo", "lisi", "wangwu"):
            conn.execute("INSERT INTO project_member (project_id, user_id, role, joined_at) VALUES (?,?,?,?)",
                         (pid, uid[name], "owner" if name == "demo" else "member", created))
        number = 1001
        for sprint in case.sprints:
            start = today + timedelta(days=sprint.start_offset)
            end = start + timedelta(days=6)
            spid = conn.execute(
                "INSERT INTO sprint (project_id, name, goal, start_date, end_date, status, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (pid, sprint.name, sprint.goal, start.isoformat(), end.isoformat(), sprint.status, created)).lastrowid
            for story in sprint.stories:
                add_case_story(conn, pid, number, uid, story, created, spid, start)
                number += 1
            if sprint.status == "closed":
                close_case_sprint(conn, spid, owner, start, end)
        for story in case.backlog:
            add_case_story(conn, pid, number, uid, story, created)
            number += 1
        conn.execute("UPDATE project SET next_number = ? WHERE id = ?", (number, pid))
        added.append(case.code)
    return added


def append_cases(db_path, today=None):
    if not Path(db_path).is_file():
        raise ValueError("没有找到已有演示库，请先生成演示数据")
    with closing(connect(str(db_path))) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        uid = {}
        for name in ("demo", "lisi", "wangwu"):
            user = conn.execute("SELECT id FROM user WHERE username = ? AND email = ?",
                                (name, f"{name}@example.com")).fetchone()
            if user is None:
                raise ValueError(f"演示库缺少预设账号 {name}，已取消追加")
            uid[name] = user["id"]
        return seed_course_cases(conn, uid, today or date.today())


def seed(db_path, today=None):
    today = today or date.today()
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = connect(str(db_path))
    init_schema(conn)
    uid = {}
    for username, email, nick in USERS:
        uid[username] = conn.execute(
            "INSERT INTO user (username, email, nickname, password_hash, created_at) VALUES (?,?,?,?,?)",
            (username, email, nick, generate_password_hash(PASSWORD), f"{DEV_DAY} 09:00:00")).lastrowid
    seed_sprintboard(conn, uid)
    seed_simulated(conn, uid, today)
    seed_course_cases(conn, uid, today)
    conn.commit()
    conn.close()
    return db_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(ROOT / "instance" / "sprintboard.db"))
    parser.add_argument("--today", help="模拟“今天”的日期（YYYY-MM-DD），默认为系统日期")
    parser.add_argument("--append", action="store_true", help="只向已有演示库追加缺少的课堂案例")
    args = parser.parse_args()
    day = date.fromisoformat(args.today) if args.today else date.today()
    if args.append:
        try:
            added = append_cases(args.db, day)
        except ValueError as exc:
            parser.error(str(exc))
        print("已追加 " + "、".join(added) if added else "所有课堂案例均已存在")
    else:
        path = seed(args.db, day)
        print(f"演示数据已写入 {path}\n登录账号：demo  密码：{PASSWORD}")

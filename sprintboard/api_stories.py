"""用户故事接口：增删改查、状态流转、变更历史。"""
from flask import Blueprint, g, request

from . import validators as v
from .common import (NOT_FOUND, RULE_VIOLATION, VALIDATION_ERROR, ApiError, check,
                     get_project_for_member, json_body, login_required, now_str, ok)
from .db import get_db
from .workflow import MESSAGES, check_transition

bp = Blueprint("stories", __name__, url_prefix="/api")

STORY_COLUMNS = ("id", "project_id", "number", "title", "role_as", "want", "so_that",
                 "acceptance", "priority", "points", "status", "category", "sprint_id",
                 "creator_id", "planned_start", "planned_end", "created_at", "updated_at")


def load_stories(where, params, project_code):
    """按条件查询故事，并批量加载处理人（两次查询，避免 N+1 问题）。"""
    db = get_db()
    rows = db.execute(
        "SELECT s.*, sp.name AS sprint_name, u.nickname AS creator_name "
        "FROM story s LEFT JOIN sprint sp ON sp.id = s.sprint_id "
        "JOIN user u ON u.id = s.creator_id "
        f"WHERE {where} ORDER BY s.number",
        params,
    ).fetchall()
    stories = []
    for r in rows:
        d = {k: r[k] for k in STORY_COLUMNS}
        d["key"] = f"{project_code}-{r['number']}"
        d["sprint_name"] = r["sprint_name"]
        d["creator_name"] = r["creator_name"]
        d["assignees"] = []
        stories.append(d)
    if stories:
        by_id = {s["id"]: s for s in stories}
        marks = ",".join("?" * len(by_id))
        for a in db.execute(
            "SELECT a.story_id, u.id, u.nickname FROM story_assignee a "
            f"JOIN user u ON u.id = a.user_id WHERE a.story_id IN ({marks}) ORDER BY u.id",
            list(by_id),
        ):
            by_id[a["story_id"]]["assignees"].append({"id": a["id"], "nickname": a["nickname"]})
    return stories


def get_story_or_404(story_id):
    row = get_db().execute("SELECT * FROM story WHERE id = ?", (story_id,)).fetchone()
    if row is None:
        raise ApiError(NOT_FOUND, "用户故事不存在")
    project = get_project_for_member(row["project_id"])
    return row, project


def get_sprint(sprint_id, project_id):
    if sprint_id is None:
        return None
    row = get_db().execute(
        "SELECT * FROM sprint WHERE id = ? AND project_id = ?", (sprint_id, project_id)
    ).fetchone()
    if row is None:
        raise ApiError(VALIDATION_ERROR, "迭代不存在或不属于本项目")
    return row


def parse_story_fields(body, project_id, partial=False):
    """校验并整理故事字段。partial=True 时只处理请求中出现的字段（用于修改）。"""
    fields = {}

    def has(name):
        return (not partial) or name in body

    if has("title"):
        check(v.validate_title(body.get("title")))
        fields["title"] = body["title"].strip()
    for name, limit in (("role_as", 100), ("want", 500), ("so_that", 500),
                        ("acceptance", 2000), ("category", 30)):
        if has(name):
            val = body.get(name) or ""
            if not isinstance(val, str) or len(val) > limit:
                raise ApiError(VALIDATION_ERROR, f"{name} 必须是不超过 {limit} 个字符的字符串")
            fields[name] = val.strip()
    if has("priority"):
        pr = body.get("priority", "Medium")
        check(v.validate_choice(pr, v.PRIORITIES, "优先级"))
        fields["priority"] = pr
    if has("points"):
        check(v.validate_story_points(body.get("points")))
        fields["points"] = body.get("points")
    if has("planned_start") or has("planned_end"):
        ps, pe = body.get("planned_start") or None, body.get("planned_end") or None
        if ps or pe:
            check(v.validate_date_range(ps, pe))
        fields["planned_start"], fields["planned_end"] = ps, pe
    if has("sprint_id"):
        sprint = get_sprint(body.get("sprint_id"), project_id)
        if sprint is not None and sprint["status"] == "closed":
            raise ApiError(RULE_VIOLATION, "不能把故事加入已关闭的迭代")
        fields["sprint_id"] = body.get("sprint_id")
    assignees = None
    if has("assignee_ids"):
        assignees = body.get("assignee_ids") or []
        if not isinstance(assignees, list) or not all(isinstance(x, int) for x in assignees):
            raise ApiError(VALIDATION_ERROR, "assignee_ids 必须是用户 ID 数组")
        assignees = sorted(set(assignees))
        if assignees:
            marks = ",".join("?" * len(assignees))
            n = get_db().execute(
                f"SELECT COUNT(*) FROM project_member WHERE project_id = ? AND user_id IN ({marks})",
                [project_id, *assignees],
            ).fetchone()[0]
            if n != len(assignees):
                raise ApiError(VALIDATION_ERROR, "处理人必须是项目成员")
    return fields, assignees


def save_assignees(story_id, assignees):
    db = get_db()
    db.execute("DELETE FROM story_assignee WHERE story_id = ?", (story_id,))
    db.executemany("INSERT INTO story_assignee (story_id, user_id) VALUES (?, ?)",
                   [(story_id, uid) for uid in assignees])


@bp.get("/projects/<int:pid>/stories")
@login_required
def list_stories(pid):
    project = get_project_for_member(pid)
    where, params = ["s.project_id = ?"], [pid]
    args = request.args
    if args.get("status"):
        where.append("s.status = ?")
        params.append(args["status"])
    if args.get("priority"):
        where.append("s.priority = ?")
        params.append(args["priority"])
    if args.get("sprint_id") == "backlog":
        where.append("s.sprint_id IS NULL")
    elif args.get("sprint_id"):
        where.append("s.sprint_id = ?")
        params.append(args.get("sprint_id", type=int))
    if args.get("assignee_id"):
        where.append("s.id IN (SELECT story_id FROM story_assignee WHERE user_id = ?)")
        params.append(args.get("assignee_id", type=int))
    if args.get("q"):
        where.append("(s.title LIKE ? OR s.want LIKE ?)")
        params += [f"%{args['q']}%"] * 2
    return ok(load_stories(" AND ".join(where), params, project["code"]))


@bp.post("/projects/<int:pid>/stories")
@login_required
def create_story(pid):
    project = get_project_for_member(pid)
    fields, assignees = parse_story_fields(json_body(), pid)
    db = get_db()
    number = db.execute("SELECT next_number FROM project WHERE id = ?", (pid,)).fetchone()[0]
    db.execute("UPDATE project SET next_number = next_number + 1 WHERE id = ?", (pid,))
    now = now_str()
    cols = ["project_id", "number", "creator_id", "status", "created_at", "updated_at", *fields]
    vals = [pid, number, g.user["id"], "todo", now, now, *fields.values()]
    cur = db.execute(
        f"INSERT INTO story ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals
    )
    save_assignees(cur.lastrowid, assignees or [])
    db.execute(
        "INSERT INTO story_event (story_id, user_id, from_status, to_status, created_at) "
        "VALUES (?, ?, NULL, 'todo', ?)",
        (cur.lastrowid, g.user["id"], now),
    )
    db.commit()
    return ok(load_stories("s.id = ?", [cur.lastrowid], project["code"])[0], "用户故事已创建", http=201)


@bp.get("/stories/<int:sid>")
@login_required
def story_detail(sid):
    _, project = get_story_or_404(sid)
    return ok(load_stories("s.id = ?", [sid], project["code"])[0])


@bp.put("/stories/<int:sid>")
@login_required
def update_story(sid):
    row, project = get_story_or_404(sid)
    body = json_body()
    old_sprint = get_sprint(row["sprint_id"], project["id"])
    if ("sprint_id" in body and body.get("sprint_id") != row["sprint_id"]
            and old_sprint is not None and old_sprint["status"] == "closed"):
        raise ApiError(RULE_VIOLATION, "已关闭迭代中的故事不能移出")
    fields, assignees = parse_story_fields(body, project["id"], partial=True)
    db = get_db()
    if fields:
        fields["updated_at"] = now_str()
        sets = ", ".join(f"{k} = ?" for k in fields)
        db.execute(f"UPDATE story SET {sets} WHERE id = ?", [*fields.values(), sid])
    if assignees is not None:
        save_assignees(sid, assignees)
    db.commit()
    return ok(load_stories("s.id = ?", [sid], project["code"])[0], "用户故事已更新")


@bp.delete("/stories/<int:sid>")
@login_required
def delete_story(sid):
    get_story_or_404(sid)
    db = get_db()
    db.execute("DELETE FROM story WHERE id = ?", (sid,))
    db.commit()
    return ok(None, "用户故事已删除")


@bp.patch("/stories/<int:sid>/status")
@login_required
def change_status(sid):
    row, project = get_story_or_404(sid)
    to_status = json_body().get("status")
    sprint = get_sprint(row["sprint_id"], project["id"])
    rule = check_transition(row, to_status, sprint)
    if rule is not None:
        raise ApiError(RULE_VIOLATION, MESSAGES[rule], {"rule": rule})
    db = get_db()
    now = now_str()
    db.execute("UPDATE story SET status = ?, updated_at = ? WHERE id = ?", (to_status, now, sid))
    db.execute(
        "INSERT INTO story_event (story_id, user_id, from_status, to_status, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (sid, g.user["id"], row["status"], to_status, now),
    )
    db.commit()
    return ok(load_stories("s.id = ?", [sid], project["code"])[0], "状态已更新")


@bp.get("/stories/<int:sid>/events")
@login_required
def story_events(sid):
    get_story_or_404(sid)
    rows = get_db().execute(
        "SELECT e.id, e.from_status, e.to_status, e.created_at, u.nickname "
        "FROM story_event e JOIN user u ON u.id = e.user_id "
        "WHERE e.story_id = ? ORDER BY e.created_at, e.id",
        (sid,),
    ).fetchall()
    return ok([dict(r) for r in rows])

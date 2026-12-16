"""迭代（Sprint）接口：创建、修改、开始、关闭、燃尽图。"""
import json
from datetime import date

from flask import Blueprint, current_app, g

from . import validators as v
from .burndown import compute_burndown
from .common import (NOT_FOUND, RULE_VIOLATION, VALIDATION_ERROR, ApiError, check,
                     get_project_for_member, json_body, login_required, now_str, ok)
from .db import get_db

bp = Blueprint("sprints", __name__, url_prefix="/api")


def sprint_dict(row):
    d = {k: row[k] for k in ("id", "project_id", "name", "goal", "start_date", "end_date",
                             "status", "completed_points", "created_at")}
    stats = get_db().execute(
        "SELECT COUNT(*) AS c, COALESCE(SUM(points), 0) AS p, "
        "COALESCE(SUM(CASE WHEN status = 'done' THEN points ELSE 0 END), 0) AS dp "
        "FROM story WHERE sprint_id = ?",
        (row["id"],),
    ).fetchone()
    d["story_count"], d["total_points"], d["done_points"] = stats["c"], stats["p"], stats["dp"]
    if row["status"] == "closed" and row["burndown_snapshot"]:
        # 关闭时未完成的故事已退回待办列表，承诺点数以冻结的燃尽图为准
        d["total_points"] = json.loads(row["burndown_snapshot"])["total"]
        d["done_points"] = row["completed_points"] or 0
    return d


def get_sprint_or_404(sprint_id, owner_only=False):
    row = get_db().execute("SELECT * FROM sprint WHERE id = ?", (sprint_id,)).fetchone()
    if row is None:
        raise ApiError(NOT_FOUND, "迭代不存在")
    get_project_for_member(row["project_id"], owner_only=owner_only)
    return row


def today():
    """可在测试中通过配置 FAKE_TODAY 固定“今天”。"""
    fake = current_app.config.get("FAKE_TODAY")
    return date.fromisoformat(fake) if fake else date.today()


def burndown_for(sprint_row):
    db = get_db()
    stories = db.execute("SELECT id, points FROM story WHERE sprint_id = ?", (sprint_row["id"],)).fetchall()
    events = db.execute(
        "SELECT e.story_id, e.to_status, e.created_at FROM story_event e "
        "JOIN story s ON s.id = e.story_id WHERE s.sprint_id = ?",
        (sprint_row["id"],),
    ).fetchall()
    return compute_burndown(sprint_row["start_date"], sprint_row["end_date"], stories, events, today())


@bp.get("/projects/<int:pid>/sprints")
@login_required
def list_sprints(pid):
    get_project_for_member(pid)
    rows = get_db().execute(
        "SELECT * FROM sprint WHERE project_id = ? ORDER BY start_date, id", (pid,)
    ).fetchall()
    return ok([sprint_dict(r) for r in rows])


@bp.post("/projects/<int:pid>/sprints")
@login_required
def create_sprint(pid):
    get_project_for_member(pid)
    body = json_body()
    name = (body.get("name") or "").strip()
    if not name or len(name) > 30:
        raise ApiError(VALIDATION_ERROR, "迭代名称不能为空且不超过 30 个字符")
    check(v.validate_date_range(body.get("start_date"), body.get("end_date")))
    db = get_db()
    cur = db.execute(
        "INSERT INTO sprint (project_id, name, goal, start_date, end_date) VALUES (?, ?, ?, ?, ?)",
        (pid, name, (body.get("goal") or "").strip(), body["start_date"], body["end_date"]),
    )
    db.commit()
    row = db.execute("SELECT * FROM sprint WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ok(sprint_dict(row), "迭代已创建", http=201)


@bp.put("/sprints/<int:spid>")
@login_required
def update_sprint(spid):
    row = get_sprint_or_404(spid)
    if row["status"] == "closed":
        raise ApiError(RULE_VIOLATION, "已关闭的迭代不能修改")
    body = json_body()
    name = (body.get("name", row["name"]) or "").strip()
    if not name or len(name) > 30:
        raise ApiError(VALIDATION_ERROR, "迭代名称不能为空且不超过 30 个字符")
    start, end = body.get("start_date", row["start_date"]), body.get("end_date", row["end_date"])
    check(v.validate_date_range(start, end))
    db = get_db()
    db.execute(
        "UPDATE sprint SET name = ?, goal = ?, start_date = ?, end_date = ? WHERE id = ?",
        (name, (body.get("goal", row["goal"]) or "").strip(), start, end, spid),
    )
    db.commit()
    return ok(sprint_dict(db.execute("SELECT * FROM sprint WHERE id = ?", (spid,)).fetchone()), "迭代已更新")


@bp.post("/sprints/<int:spid>/start")
@login_required
def start_sprint(spid):
    row = get_sprint_or_404(spid, owner_only=True)
    if row["status"] != "planning":
        raise ApiError(RULE_VIOLATION, "只有规划中的迭代可以开始")
    db = get_db()
    active = db.execute(
        "SELECT name FROM sprint WHERE project_id = ? AND status = 'active'", (row["project_id"],)
    ).fetchone()
    if active:
        raise ApiError(RULE_VIOLATION, f"迭代“{active['name']}”正在进行中，同一项目同时只能有一个进行中的迭代")
    db.execute("UPDATE sprint SET status = 'active' WHERE id = ?", (spid,))
    db.commit()
    return ok(sprint_dict(db.execute("SELECT * FROM sprint WHERE id = ?", (spid,)).fetchone()), "迭代已开始")


@bp.post("/sprints/<int:spid>/close")
@login_required
def close_sprint(spid):
    """关闭迭代：冻结燃尽图、记录完成点数，未完成的故事退回产品待办列表并重置为“待办”。"""
    row = get_sprint_or_404(spid, owner_only=True)
    if row["status"] != "active":
        raise ApiError(RULE_VIOLATION, "只有进行中的迭代可以关闭")
    db = get_db()
    snapshot = burndown_for(row)
    done_points = db.execute(
        "SELECT COALESCE(SUM(points), 0) FROM story WHERE sprint_id = ? AND status = 'done'", (spid,)
    ).fetchone()[0]
    unfinished = db.execute(
        "SELECT id, status FROM story WHERE sprint_id = ? AND status != 'done'", (spid,)
    ).fetchall()
    now = now_str()
    for s in unfinished:
        if s["status"] != "todo":
            db.execute(
                "INSERT INTO story_event (story_id, user_id, from_status, to_status, created_at) "
                "VALUES (?, ?, ?, 'todo', ?)",
                (s["id"], g.user["id"], s["status"], now),
            )
    db.execute(
        "UPDATE story SET sprint_id = NULL, status = 'todo', updated_at = ? "
        "WHERE sprint_id = ? AND status != 'done'",
        (now, spid),
    )
    db.execute(
        "UPDATE sprint SET status = 'closed', completed_points = ?, burndown_snapshot = ? WHERE id = ?",
        (done_points, json.dumps(snapshot, ensure_ascii=False), spid),
    )
    db.commit()
    data = sprint_dict(db.execute("SELECT * FROM sprint WHERE id = ?", (spid,)).fetchone())
    data["returned_to_backlog"] = len(unfinished)
    return ok(data, f"迭代已关闭，{len(unfinished)} 个未完成故事已退回产品待办列表")


@bp.delete("/sprints/<int:spid>")
@login_required
def delete_sprint(spid):
    row = get_sprint_or_404(spid, owner_only=True)
    if row["status"] != "planning":
        raise ApiError(RULE_VIOLATION, "只能删除规划中的迭代")
    db = get_db()
    db.execute("DELETE FROM sprint WHERE id = ?", (spid,))  # 故事的 sprint_id 自动置空
    db.commit()
    return ok(None, "迭代已删除")


@bp.get("/sprints/<int:spid>/burndown")
@login_required
def sprint_burndown(spid):
    row = get_sprint_or_404(spid)
    if row["status"] == "closed" and row["burndown_snapshot"]:
        data = json.loads(row["burndown_snapshot"])
    else:
        data = burndown_for(row)
    data["sprint"] = {"id": row["id"], "name": row["name"], "status": row["status"]}
    return ok(data)

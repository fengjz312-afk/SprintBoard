"""项目与成员接口，以及项目统计。"""
from flask import Blueprint, g

from . import validators as v
from .common import (CONFLICT, NOT_FOUND, VALIDATION_ERROR, ApiError, check,
                     get_project_for_member, json_body, login_required, ok)
from .db import get_db

bp = Blueprint("projects", __name__, url_prefix="/api/projects")


def project_dict(row, role=None):
    d = {k: row[k] for k in ("id", "name", "code", "description", "owner_id", "created_at")}
    if role is not None:
        d["role"] = role
    return d


def list_members(project_id):
    rows = get_db().execute(
        "SELECT u.id, u.username, u.nickname, u.email, m.role, m.joined_at "
        "FROM project_member m JOIN user u ON u.id = m.user_id "
        "WHERE m.project_id = ? ORDER BY m.role DESC, m.joined_at",
        (project_id,),
    ).fetchall()
    return [dict(r) for r in rows]


@bp.get("")
@login_required
def my_projects():
    rows = get_db().execute(
        "SELECT p.*, m.role FROM project p JOIN project_member m ON m.project_id = p.id "
        "WHERE m.user_id = ? ORDER BY p.id",
        (g.user["id"],),
    ).fetchall()
    return ok([project_dict(r, r["role"]) for r in rows])


@bp.post("")
@login_required
def create_project():
    body = json_body()
    name = (body.get("name") or "").strip()
    code = body.get("code")
    if not name or len(name) > 50:
        raise ApiError(VALIDATION_ERROR, "项目名称不能为空且不超过 50 个字符")
    check(v.validate_project_code(code))
    db = get_db()
    cur = db.execute(
        "INSERT INTO project (name, code, description, owner_id) VALUES (?, ?, ?, ?)",
        (name, code, (body.get("description") or "").strip(), g.user["id"]),
    )
    db.execute(
        "INSERT INTO project_member (project_id, user_id, role) VALUES (?, ?, 'owner')",
        (cur.lastrowid, g.user["id"]),
    )
    db.commit()
    row = db.execute("SELECT * FROM project WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ok(project_dict(row, "owner"), "项目创建成功", http=201)


@bp.get("/<int:pid>")
@login_required
def project_detail(pid):
    project = get_project_for_member(pid)
    data = project_dict(project)
    data["members"] = list_members(pid)
    data["role"] = next(m["role"] for m in data["members"] if m["id"] == g.user["id"])
    return ok(data)


@bp.delete("/<int:pid>")
@login_required
def delete_project(pid):
    get_project_for_member(pid, owner_only=True)
    db = get_db()
    db.execute("DELETE FROM project WHERE id = ?", (pid,))
    db.commit()
    return ok(None, "项目已删除")


@bp.post("/<int:pid>/members")
@login_required
def add_member(pid):
    get_project_for_member(pid, owner_only=True)
    account = (json_body().get("username") or "").strip()
    db = get_db()
    user = db.execute(
        "SELECT id FROM user WHERE username = ? OR lower(email) = lower(?)", (account, account)
    ).fetchone()
    if user is None:
        raise ApiError(NOT_FOUND, "用户不存在")
    exists = db.execute(
        "SELECT 1 FROM project_member WHERE project_id = ? AND user_id = ?", (pid, user["id"])
    ).fetchone()
    if exists:
        raise ApiError(CONFLICT, "该用户已是项目成员")
    db.execute(
        "INSERT INTO project_member (project_id, user_id, role) VALUES (?, ?, 'member')",
        (pid, user["id"]),
    )
    db.commit()
    return ok(list_members(pid), "成员已添加", http=201)


@bp.delete("/<int:pid>/members/<int:uid>")
@login_required
def remove_member(pid, uid):
    project = get_project_for_member(pid, owner_only=True)
    if uid == project["owner_id"]:
        raise ApiError(VALIDATION_ERROR, "不能移除项目负责人")
    db = get_db()
    cur = db.execute("DELETE FROM project_member WHERE project_id = ? AND user_id = ?", (pid, uid))
    if cur.rowcount == 0:
        raise ApiError(NOT_FOUND, "该用户不是项目成员")
    # 同时取消其在本项目故事上的处理人身份
    db.execute(
        "DELETE FROM story_assignee WHERE user_id = ? AND story_id IN "
        "(SELECT id FROM story WHERE project_id = ?)",
        (uid, pid),
    )
    db.commit()
    return ok(list_members(pid), "成员已移除")


@bp.get("/<int:pid>/stats")
@login_required
def project_stats(pid):
    get_project_for_member(pid)
    db = get_db()
    by_status = {s: {"count": 0, "points": 0} for s in v.STATUSES}
    for r in db.execute(
        "SELECT status, COUNT(*) AS c, COALESCE(SUM(points), 0) AS p "
        "FROM story WHERE project_id = ? GROUP BY status",
        (pid,),
    ):
        by_status[r["status"]] = {"count": r["c"], "points": r["p"]}
    velocity = [
        {"sprint_id": r["id"], "name": r["name"], "completed_points": r["completed_points"]}
        for r in db.execute(
            "SELECT id, name, completed_points FROM sprint "
            "WHERE project_id = ? AND status = 'closed' ORDER BY start_date",
            (pid,),
        )
    ]
    avg = round(sum(x["completed_points"] or 0 for x in velocity) / len(velocity), 1) if velocity else 0
    return ok({"by_status": by_status, "velocity": velocity, "average_velocity": avg})

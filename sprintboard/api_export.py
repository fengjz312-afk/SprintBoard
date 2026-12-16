"""导出接口：按课程模板导出用户故事文档。"""
from urllib.parse import quote

from flask import Blueprint, Response, current_app, g, request

from .api_stories import load_stories
from .common import get_project_for_member, login_required
from .db import get_db
from .exporter import build_user_story_docx

bp = Blueprint("export", __name__, url_prefix="/api")

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@bp.get("/projects/<int:pid>/export/stories.docx")
@login_required
def export_stories(pid):
    project = get_project_for_member(pid)
    where, params = "s.project_id = ?", [pid]
    sprint_id = request.args.get("sprint_id", type=int)
    if sprint_id:
        where += " AND s.sprint_id = ?"
        params.append(sprint_id)
    stories = load_stories(where, params, project["code"])
    sprint_names = {r["id"]: r["name"] for r in get_db().execute(
        "SELECT id, name FROM sprint WHERE project_id = ?", (pid,))}
    data = build_user_story_docx(dict(project), stories, sprint_names, g.user["nickname"],
                                 current_app.config.get("STORY_TEMPLATE"))
    filename = quote(f"{project['name']}-用户故事文档.docx")
    return Response(data, mimetype=DOCX_MIME, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{filename}"})

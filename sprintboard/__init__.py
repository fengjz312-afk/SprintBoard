"""SprintBoard —— 面向课程项目团队的轻量级 Scrum 敏捷项目管理平台。"""
import os
from pathlib import Path

from flask import Flask, send_from_directory
from werkzeug.exceptions import HTTPException

from . import db
from .common import ApiError, error_response

__version__ = "1.0.0"


def create_app(config=None):
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    instance = Path(app.root_path).parent / "instance"
    app.config.update(
        DATABASE=os.environ.get("SPRINTBOARD_DB", str(instance / "sprintboard.db")),
        TOKEN_HOURS=24 * 7,
        STORY_TEMPLATE=os.environ.get("SPRINTBOARD_STORY_TEMPLATE") or None,
        FAKE_TODAY=None,
        JSON_AS_ASCII=False,
    )
    if config:
        app.config.update(config)
    if app.config["DATABASE"] != ":memory:":
        Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.json.ensure_ascii = False

    db.init_app(app)

    from . import api_auth, api_export, api_projects, api_sprints, api_stories
    for module in (api_auth, api_projects, api_stories, api_sprints, api_export):
        app.register_blueprint(module.bp)

    app.register_error_handler(ApiError, error_response)

    @app.errorhandler(HTTPException)
    def http_error(e):
        from flask import jsonify, request
        if request.path.startswith("/api/"):
            return jsonify({"code": e.code * 100, "success": False, "message": e.name, "data": None}), e.code
        return e

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/health")
    def health():
        return {"code": 20000, "success": True, "message": "ok", "data": {"version": __version__}}

    return app

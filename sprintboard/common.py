"""统一响应格式、业务错误码、鉴权与权限检查。

所有接口返回 {code, success, message, data}，与课程《接口设计文档》模板一致。
"""
from datetime import datetime
from functools import wraps

from flask import g, jsonify, request

from .db import get_db

OK = 20000
VALIDATION_ERROR = 40001
RULE_VIOLATION = 40002
UNAUTHORIZED = 40100
FORBIDDEN = 40300
NOT_FOUND = 40400
CONFLICT = 40900

HTTP_STATUS = {
    OK: 200,
    VALIDATION_ERROR: 400,
    RULE_VIOLATION: 422,
    UNAUTHORIZED: 401,
    FORBIDDEN: 403,
    NOT_FOUND: 404,
    CONFLICT: 409,
}


class ApiError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def ok(data=None, message="操作成功", http=200):
    return jsonify({"code": OK, "success": True, "message": message, "data": data}), http


def error_response(err):
    body = {"code": err.code, "success": False, "message": err.message, "data": err.data}
    return jsonify(body), HTTP_STATUS.get(err.code, 400)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(VALIDATION_ERROR, "请求体必须是 JSON 对象")
    return data


def check(error_message):
    """校验函数返回错误信息时抛出 ApiError。"""
    if error_message:
        raise ApiError(VALIDATION_ERROR, error_message)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else ""
        if not token:
            raise ApiError(UNAUTHORIZED, "请先登录")
        row = get_db().execute(
            "SELECT u.id, u.username, u.email, u.nickname, t.expires_at "
            "FROM auth_token t JOIN user u ON u.id = t.user_id WHERE t.token = ?",
            (token,),
        ).fetchone()
        if row is None or row["expires_at"] < now_str():
            raise ApiError(UNAUTHORIZED, "登录已失效，请重新登录")
        g.user = {k: row[k] for k in ("id", "username", "email", "nickname")}
        g.token = token
        return view(*args, **kwargs)

    return wrapper


def get_project_for_member(project_id, owner_only=False):
    """返回项目行；当前用户不是成员（或需要组长权限但不是组长）时抛出异常。"""
    db = get_db()
    project = db.execute("SELECT * FROM project WHERE id = ?", (project_id,)).fetchone()
    if project is None:
        raise ApiError(NOT_FOUND, "项目不存在")
    member = db.execute(
        "SELECT role FROM project_member WHERE project_id = ? AND user_id = ?",
        (project_id, g.user["id"]),
    ).fetchone()
    if member is None:
        raise ApiError(FORBIDDEN, "你不是该项目成员")
    if owner_only and member["role"] != "owner":
        raise ApiError(FORBIDDEN, "只有项目负责人可以执行该操作")
    return project

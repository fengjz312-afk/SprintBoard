"""账号接口：注册、登录、退出、当前用户。"""
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, current_app, g
from werkzeug.security import check_password_hash, generate_password_hash

from . import validators as v
from .common import (CONFLICT, UNAUTHORIZED, ApiError, check, json_body,
                     login_required, now_str, ok)
from .db import get_db

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/register")
def register():
    body = json_body()
    username = body.get("username")
    email = body.get("email")
    password = body.get("password")
    nickname = body.get("nickname")
    check(v.validate_username(username))
    check(v.validate_email(email))
    check(v.validate_password(password))
    check(v.validate_nickname(nickname))

    db = get_db()
    if db.execute("SELECT 1 FROM user WHERE username = ?", (username,)).fetchone():
        raise ApiError(CONFLICT, "用户名已存在")
    if db.execute("SELECT 1 FROM user WHERE lower(email) = lower(?)", (email,)).fetchone():
        raise ApiError(CONFLICT, "该邮箱已注册")
    cur = db.execute(
        "INSERT INTO user (username, email, nickname, password_hash) VALUES (?, ?, ?, ?)",
        (username, email, nickname.strip(), generate_password_hash(password)),
    )
    db.commit()
    return ok({"id": cur.lastrowid, "username": username}, "注册成功", http=201)


@bp.post("/login")
def login():
    body = json_body()
    account = body.get("account") or ""
    password = body.get("password") or ""
    if not account or not password:
        raise ApiError(UNAUTHORIZED, "账号或密码错误")
    db = get_db()
    user = db.execute(
        "SELECT * FROM user WHERE username = ? OR lower(email) = lower(?)", (account, account)
    ).fetchone()
    # 无论账号不存在还是密码错误都返回同一提示，避免泄露账号是否存在
    if user is None or not check_password_hash(user["password_hash"], password):
        raise ApiError(UNAUTHORIZED, "账号或密码错误")

    token = secrets.token_urlsafe(32)
    expires = datetime.now() + timedelta(hours=current_app.config["TOKEN_HOURS"])
    db.execute(
        "INSERT INTO auth_token (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user["id"], now_str(), expires.strftime("%Y-%m-%d %H:%M:%S")),
    )
    db.commit()
    return ok(
        {
            "token": token,
            "user": {"id": user["id"], "username": user["username"],
                     "email": user["email"], "nickname": user["nickname"]},
        },
        "登录成功",
    )


@bp.post("/logout")
@login_required
def logout():
    db = get_db()
    db.execute("DELETE FROM auth_token WHERE token = ?", (g.token,))
    db.commit()
    return ok(None, "已退出登录")


@bp.get("/me")
@login_required
def me():
    return ok(g.user)

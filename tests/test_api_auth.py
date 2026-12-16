"""接口测试：账号模块。"""
from conftest import PASSWORD, mail


def test_register_success(api):
    r = api.register("alice")
    assert r.status_code == 201
    assert r.json == {"code": 20000, "success": True, "message": "注册成功",
                      "data": {"id": 1, "username": "alice"}}


def test_register_duplicate_username(api):
    api.register("alice")
    r = api.register("alice", email=mail("another"))
    assert r.status_code == 409 and r.json["message"] == "用户名已存在"


def test_register_duplicate_email_case_insensitive(api):
    api.register("alice", email=mail("alice"))
    r = api.register("bob", email=mail("ALICE", "EXAMPLE.COM"))
    assert r.status_code == 409 and r.json["message"] == "该邮箱已注册"


def test_register_invalid_password(api):
    r = api.register("alice", password="short1")
    assert r.status_code == 400 and r.json["code"] == 40001


def test_register_requires_json(client):
    r = client.post("/api/auth/register", data="not json")
    assert r.status_code == 400 and r.json["message"] == "请求体必须是 JSON 对象"


def test_login_with_username_and_email(api):
    api.register("alice", email=mail("alice"))
    assert api.login("alice").json["success"]
    assert api.login(mail("Alice", "Example.com")).json["success"]   # 邮箱不区分大小写


def test_login_wrong_password_same_message(api):
    api.register("alice")
    wrong = api.login("alice", PASSWORD + "x")
    missing = api.login("nobody", PASSWORD)
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json["message"] == missing.json["message"] == "账号或密码错误"


def test_login_empty(api):
    assert api.login("", "").status_code == 401


def test_me_and_logout(api, client):
    h = api.user("alice")
    assert client.get("/api/auth/me", headers=h).json["data"]["username"] == "alice"
    assert client.post("/api/auth/logout", headers=h).json["success"]
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_missing_and_bad_token(client):
    assert client.get("/api/auth/me").json["message"] == "请先登录"
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json["code"] == 40100


def test_expired_token(api, app, client):
    h = api.user("alice")
    from sprintboard.db import connect
    conn = connect(app.config["DATABASE"])
    conn.execute("UPDATE auth_token SET expires_at = '2000-01-01 00:00:00'")
    conn.commit()
    conn.close()
    assert client.get("/api/auth/me", headers=h).json["message"] == "登录已失效，请重新登录"


def test_password_is_hashed(api, app):
    api.register("alice")
    from sprintboard.db import connect
    conn = connect(app.config["DATABASE"])
    stored = conn.execute("SELECT password_hash FROM user").fetchone()[0]
    conn.close()
    assert PASSWORD not in stored and stored.startswith(("scrypt:", "pbkdf2:"))


def test_unknown_api_returns_json_404(client):
    r = client.get("/api/not-exist")
    assert r.status_code == 404 and r.json["success"] is False


def test_health_and_index(client):
    assert client.get("/api/health").json["data"]["version"]
    assert b"SprintBoard" in client.get("/").data

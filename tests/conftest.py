import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sprintboard import create_app  # noqa: E402

PASSWORD = "Passw0rd!"


def mail(name, domain="example.com"):
    """拼出测试邮箱地址。"""
    return name + "@" + domain


@pytest.fixture
def app(tmp_path):
    return create_app({"DATABASE": str(tmp_path / "test.db"), "TESTING": True})


@pytest.fixture
def client(app):
    return app.test_client()


class Api:
    """测试辅助：封装注册、登录和带令牌的请求。"""

    def __init__(self, client):
        self.c = client

    def register(self, username, email=None, password=PASSWORD, nickname=None):
        return self.c.post("/api/auth/register", json={
            "username": username, "email": email or mail(username),
            "password": password, "nickname": nickname or username})

    def login(self, account, password=PASSWORD):
        return self.c.post("/api/auth/login", json={"account": account, "password": password})

    def user(self, username):
        """注册并登录，返回请求头。"""
        self.register(username)
        token = self.login(username).json["data"]["token"]
        return {"Authorization": f"Bearer {token}"}

    def req(self, method, url, headers, json=None):
        return self.c.open(url, method=method, headers=headers, json=json)

    def project(self, headers, name="测试项目", code="TP"):
        return self.req("POST", "/api/projects", headers, {"name": name, "code": code}).json["data"]

    def sprint(self, headers, pid, start=None, end=None, name="迭代一"):
        today = date.today()
        start = start or (today - timedelta(days=2)).isoformat()
        end = end or (today + timedelta(days=2)).isoformat()
        return self.req("POST", f"/api/projects/{pid}/sprints", headers,
                        {"name": name, "start_date": start, "end_date": end}).json["data"]

    def story(self, headers, pid, **fields):
        body = {"title": "示例故事", "points": 3, "acceptance": "条件一\n条件二"}
        body.update(fields)
        return self.req("POST", f"/api/projects/{pid}/stories", headers, body)

    def move(self, headers, sid, status):
        return self.req("PATCH", f"/api/stories/{sid}/status", headers, {"status": status})


@pytest.fixture
def api(client):
    return Api(client)

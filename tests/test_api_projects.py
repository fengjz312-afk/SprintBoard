"""接口测试：项目与成员模块、权限控制。"""


def test_create_and_list_projects(api, client):
    h = api.user("alice")
    r = api.req("POST", "/api/projects", h, {"name": "SprintBoard", "code": "SB", "description": "d"})
    assert r.status_code == 201 and r.json["data"]["role"] == "owner"
    data = client.get("/api/projects", headers=h).json["data"]
    assert [p["code"] for p in data] == ["SB"]


def test_create_project_validation(api):
    h = api.user("alice")
    assert api.req("POST", "/api/projects", h, {"name": "", "code": "SB"}).status_code == 400
    assert api.req("POST", "/api/projects", h, {"name": "x", "code": "sb"}).status_code == 400
    assert api.req("POST", "/api/projects", h, {"name": "x" * 51, "code": "SB"}).status_code == 400


def test_non_member_forbidden(api, client):
    owner = api.user("alice")
    other = api.user("bob")
    pid = api.project(owner)["id"]
    r = client.get(f"/api/projects/{pid}", headers=other)
    assert r.status_code == 403 and r.json["code"] == 40300
    assert client.get(f"/api/projects/{pid}/stories", headers=other).status_code == 403


def test_project_not_found(api, client):
    h = api.user("alice")
    assert client.get("/api/projects/999", headers=h).status_code == 404


def test_member_management(api, client):
    owner = api.user("alice")
    bob = api.user("bob")
    pid = api.project(owner)["id"]
    r = api.req("POST", f"/api/projects/{pid}/members", owner, {"username": "bob"})
    assert r.status_code == 201 and len(r.json["data"]) == 2
    # 重复添加 / 用户不存在
    assert api.req("POST", f"/api/projects/{pid}/members", owner, {"username": "bob"}).status_code == 409
    assert api.req("POST", f"/api/projects/{pid}/members", owner, {"username": "ghost"}).status_code == 404
    # 普通成员可以查看但不能管理成员
    detail = client.get(f"/api/projects/{pid}", headers=bob).json["data"]
    assert detail["role"] == "member"
    assert api.req("POST", f"/api/projects/{pid}/members", bob, {"username": "alice"}).status_code == 403


def test_remove_member_clears_assignee(api, client):
    owner = api.user("alice")
    api.user("bob")
    pid = api.project(owner)["id"]
    members = api.req("POST", f"/api/projects/{pid}/members", owner, {"username": "bob"}).json["data"]
    bob_id = next(m["id"] for m in members if m["username"] == "bob")
    sid = api.story(owner, pid, assignee_ids=[bob_id]).json["data"]["id"]
    r = api.req("DELETE", f"/api/projects/{pid}/members/{bob_id}", owner)
    assert r.status_code == 200 and len(r.json["data"]) == 1
    assert client.get(f"/api/stories/{sid}", headers=owner).json["data"]["assignees"] == []
    # 再次移除 / 移除负责人
    assert api.req("DELETE", f"/api/projects/{pid}/members/{bob_id}", owner).status_code == 404
    owner_id = client.get("/api/auth/me", headers=owner).json["data"]["id"]
    assert api.req("DELETE", f"/api/projects/{pid}/members/{owner_id}", owner).status_code == 400


def test_delete_project_cascades(api, client):
    owner = api.user("alice")
    pid = api.project(owner)["id"]
    api.story(owner, pid)
    assert api.req("DELETE", f"/api/projects/{pid}", owner).status_code == 200
    assert client.get("/api/projects", headers=owner).json["data"] == []


def test_stats(api, client):
    h = api.user("alice")
    pid = api.project(h)["id"]
    sp = api.sprint(h, pid)
    a = api.story(h, pid, points=5, sprint_id=sp["id"]).json["data"]["id"]
    api.story(h, pid, points=3)
    api.req("POST", f"/api/sprints/{sp['id']}/start", h)
    api.move(h, a, "done")
    api.req("POST", f"/api/sprints/{sp['id']}/close", h)
    data = client.get(f"/api/projects/{pid}/stats", headers=h).json["data"]
    assert data["by_status"]["done"] == {"count": 1, "points": 5}
    assert data["by_status"]["todo"] == {"count": 1, "points": 3}
    assert data["velocity"][0]["completed_points"] == 5 and data["average_velocity"] == 5

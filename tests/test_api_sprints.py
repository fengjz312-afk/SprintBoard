"""接口测试：迭代模块与燃尽图。"""
from datetime import date

import pytest


@pytest.fixture
def ctx(api):
    h = api.user("alice")
    pid = api.project(h)["id"]
    return api, h, pid


def test_create_sprint_validation(ctx):
    api, h, pid = ctx
    url = f"/api/projects/{pid}/sprints"
    assert api.req("POST", url, h, {"name": "", "start_date": "2026-12-01", "end_date": "2026-12-07"}).status_code == 400
    assert api.req("POST", url, h, {"name": "S", "start_date": "2026-12-08", "end_date": "2026-12-07"}).status_code == 400
    r = api.req("POST", url, h, {"name": "S", "start_date": "2026-12-01", "end_date": "2026-12-07", "goal": "目标"})
    assert r.status_code == 201 and r.json["data"]["status"] == "planning"


def test_only_one_active_sprint(ctx):
    api, h, pid = ctx
    s1, s2 = api.sprint(h, pid, name="一"), api.sprint(h, pid, name="二")
    assert api.req("POST", f"/api/sprints/{s1['id']}/start", h).status_code == 200
    r = api.req("POST", f"/api/sprints/{s2['id']}/start", h)
    assert r.status_code == 422 and "正在进行中" in r.json["message"]
    assert api.req("POST", f"/api/sprints/{s1['id']}/start", h).status_code == 422


def test_close_sprint_returns_unfinished(ctx, client):
    api, h, pid = ctx
    sp = api.sprint(h, pid)
    done = api.story(h, pid, sprint_id=sp["id"], points=5).json["data"]["id"]
    doing = api.story(h, pid, sprint_id=sp["id"], points=3).json["data"]["id"]
    assert api.req("POST", f"/api/sprints/{sp['id']}/close", h).status_code == 422  # 未开始不能关闭
    api.req("POST", f"/api/sprints/{sp['id']}/start", h)
    api.move(h, done, "done")
    api.move(h, doing, "doing")
    r = api.req("POST", f"/api/sprints/{sp['id']}/close", h).json["data"]
    assert r["status"] == "closed" and r["completed_points"] == 5 and r["returned_to_backlog"] == 1
    assert r["total_points"] == 8 and r["done_points"] == 5     # 关闭后仍按承诺点数展示进度
    s = client.get(f"/api/stories/{doing}", headers=h).json["data"]
    assert s["sprint_id"] is None and s["status"] == "todo"
    # 已关闭迭代：故事不能再流转、不能移出、迭代不能修改
    assert api.move(h, done, "doing").json["data"]["rule"] == "SPRINT_CLOSED"
    assert api.req("PUT", f"/api/stories/{done}", h, {"sprint_id": None}).status_code == 422
    assert api.req("PUT", f"/api/sprints/{sp['id']}", h, {"name": "x"}).status_code == 422
    assert api.req("PUT", f"/api/stories/{doing}", h, {"sprint_id": sp["id"]}).status_code == 422


def test_burndown_live_and_frozen(ctx, client):
    api, h, pid = ctx
    sp = api.sprint(h, pid)          # 今天-2 ~ 今天+2
    a = api.story(h, pid, sprint_id=sp["id"], points=5).json["data"]["id"]
    api.story(h, pid, sprint_id=sp["id"], points=3)
    api.req("POST", f"/api/sprints/{sp['id']}/start", h)
    api.move(h, a, "done")
    live = client.get(f"/api/sprints/{sp['id']}/burndown", headers=h).json["data"]
    assert live["total"] == 8 and live["actual"][:3] == [8, 8, 3] and live["actual"][3:] == [None, None]
    api.req("POST", f"/api/sprints/{sp['id']}/close", h)
    frozen = client.get(f"/api/sprints/{sp['id']}/burndown", headers=h).json["data"]
    assert frozen["total"] == 8 and frozen["actual"][2] == 3 and frozen["sprint"]["status"] == "closed"


def test_fake_today_config(app, api, client):
    app.config["FAKE_TODAY"] = "2026-12-03"
    h = api.user("alice")
    pid = api.project(h)["id"]
    sp = api.sprint(h, pid, start="2026-12-01", end="2026-12-05")
    data = client.get(f"/api/sprints/{sp['id']}/burndown", headers=h).json["data"]
    assert data["actual"] == [0, 0, 0, None, None]


def test_update_and_delete_sprint(ctx, client):
    api, h, pid = ctx
    sp = api.sprint(h, pid)
    sid = api.story(h, pid, sprint_id=sp["id"]).json["data"]["id"]
    r = api.req("PUT", f"/api/sprints/{sp['id']}", h, {"name": "改名", "goal": "新目标"})
    assert r.json["data"]["name"] == "改名" and r.json["data"]["goal"] == "新目标"
    assert api.req("PUT", f"/api/sprints/{sp['id']}", h, {"end_date": "2000-01-01"}).status_code == 400
    assert api.req("DELETE", f"/api/sprints/{sp['id']}", h).status_code == 200
    assert client.get(f"/api/stories/{sid}", headers=h).json["data"]["sprint_id"] is None
    assert api.req("DELETE", f"/api/sprints/{sp['id']}", h).status_code == 404


def test_member_cannot_start_sprint(ctx):
    api, h, pid = ctx
    bob = api.user("bob")
    api.req("POST", f"/api/projects/{pid}/members", h, {"username": "bob"})
    sp = api.sprint(bob, pid)                         # 成员可以创建迭代
    assert api.req("POST", f"/api/sprints/{sp['id']}/start", bob).status_code == 403
    assert api.req("POST", f"/api/sprints/{sp['id']}/start", h).status_code == 200
    assert api.req("DELETE", f"/api/sprints/{sp['id']}", h).status_code == 422   # 进行中不能删除


def test_list_sprints(ctx, client):
    api, h, pid = ctx
    api.sprint(h, pid, start="2026-12-08", end="2026-12-14", name="二")
    api.sprint(h, pid, start="2026-12-01", end="2026-12-07", name="一")
    names = [s["name"] for s in client.get(f"/api/projects/{pid}/sprints", headers=h).json["data"]]
    assert names == ["一", "二"]
    assert date.fromisoformat("2026-12-01")

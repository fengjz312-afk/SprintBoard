"""接口测试：用户故事模块与状态流转。"""
import pytest


@pytest.fixture
def ctx(api):
    h = api.user("alice")
    pid = api.project(h)["id"]
    return api, h, pid


def test_create_story_numbering(ctx):
    api, h, pid = ctx
    a = api.story(h, pid, title="注册").json["data"]
    b = api.story(h, pid, title="登录").json["data"]
    assert (a["key"], b["key"]) == ("TP-1001", "TP-1002")
    assert a["status"] == "todo" and a["creator_name"] == "alice"


@pytest.mark.parametrize("field,value", [
    ("title", ""), ("points", 4), ("priority", "Urgent"), ("want", 123),
    ("planned_start", "2026-12-10"), ("assignee_ids", "1"), ("assignee_ids", [999]), ("sprint_id", 999),
])
def test_create_story_validation(ctx, field, value):
    api, h, pid = ctx
    body = {field: value}
    if field == "planned_start":
        body["planned_end"] = "2026-12-01"   # 结束早于开始
    r = api.story(h, pid, **body)
    assert r.status_code == 400, r.json


def test_update_story_partial(ctx, client):
    api, h, pid = ctx
    sid = api.story(h, pid, title="旧标题", category="账号").json["data"]["id"]
    r = api.req("PUT", f"/api/stories/{sid}", h, {"title": "新标题", "points": 8})
    d = r.json["data"]
    assert (d["title"], d["points"], d["category"]) == ("新标题", 8, "账号")
    assert api.req("PUT", f"/api/stories/{sid}", h, {"points": 7}).status_code == 400


def test_filters(ctx, client):
    api, h, pid = ctx
    sp = api.sprint(h, pid)
    api.story(h, pid, title="登录页面", priority="High", sprint_id=sp["id"])
    api.story(h, pid, title="导出文档", priority="Low")
    url = f"/api/projects/{pid}/stories"

    def titles(qs):
        return [s["title"] for s in client.get(url + qs, headers=h).json["data"]]

    assert titles("?q=登录") == ["登录页面"]
    assert titles("?priority=Low") == ["导出文档"]
    assert titles("?sprint_id=backlog") == ["导出文档"]
    assert titles(f"?sprint_id={sp['id']}") == ["登录页面"]
    assert titles("?status=todo") == ["登录页面", "导出文档"]
    assert titles("?assignee_id=1") == []


def test_status_flow_and_events(ctx, client):
    api, h, pid = ctx
    sp = api.sprint(h, pid)
    sid = api.story(h, pid, sprint_id=sp["id"]).json["data"]["id"]
    # 迭代未开始：不能开始开发
    r = api.move(h, sid, "doing")
    assert r.status_code == 422 and r.json["data"]["rule"] == "NOT_IN_ACTIVE_SPRINT"
    api.req("POST", f"/api/sprints/{sp['id']}/start", h)
    for st in ("doing", "testing", "done"):
        assert api.move(h, sid, st).json["data"]["status"] == st
    assert api.move(h, sid, "done").json["data"]["rule"] == "SAME_STATUS"
    events = client.get(f"/api/stories/{sid}/events", headers=h).json["data"]
    assert [(e["from_status"], e["to_status"]) for e in events] == [
        (None, "todo"), ("todo", "doing"), ("doing", "testing"), ("testing", "done")]


def test_definition_of_done_via_api(ctx):
    api, h, pid = ctx
    sp = api.sprint(h, pid)
    a = api.story(h, pid, sprint_id=sp["id"], points=None).json["data"]["id"]
    b = api.story(h, pid, sprint_id=sp["id"], acceptance="").json["data"]["id"]
    api.req("POST", f"/api/sprints/{sp['id']}/start", h)
    assert api.move(h, a, "done").json["data"]["rule"] == "NOT_ESTIMATED"
    assert api.move(h, b, "done").json["data"]["rule"] == "NO_ACCEPTANCE"
    assert api.move(h, b, "nonsense").json["data"]["rule"] == "INVALID_STATUS"


def test_delete_story(ctx, client):
    api, h, pid = ctx
    sid = api.story(h, pid).json["data"]["id"]
    assert api.req("DELETE", f"/api/stories/{sid}", h).status_code == 200
    assert client.get(f"/api/stories/{sid}", headers=h).status_code == 404


def test_other_project_story_forbidden(ctx, client):
    api, h, pid = ctx
    sid = api.story(h, pid).json["data"]["id"]
    other = api.user("mallory")
    assert client.get(f"/api/stories/{sid}", headers=other).status_code == 403
    assert api.move(other, sid, "doing").status_code == 403


def test_xss_payload_is_stored_verbatim(ctx, client):
    """后端原样存储，由前端 esc() 转义输出；这里确认数据未被篡改。"""
    api, h, pid = ctx
    payload = "<img src=x onerror=alert(1)>"
    sid = api.story(h, pid, title=payload).json["data"]["id"]
    assert client.get(f"/api/stories/{sid}", headers=h).json["data"]["title"] == payload


def test_sql_injection_in_search_is_harmless(ctx, client):
    api, h, pid = ctx
    api.story(h, pid, title="正常故事")
    r = client.get(f"/api/projects/{pid}/stories?q=' OR 1=1 --", headers=h)
    assert r.status_code == 200 and r.json["data"] == []

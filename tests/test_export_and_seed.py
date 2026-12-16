"""导出功能与演示数据脚本测试。"""
import io
import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def doc_text(data):
    d = Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.extend(c.text for c in row.cells)
    return "\n".join(parts), d


def test_export_docx_structure(api, client):
    h = api.user("alice")
    pid = api.project(h, name="演示项目")["id"]
    sp = api.sprint(h, pid, name="迭代一")
    api.story(h, pid, title="注册账号", role_as="新用户", want="注册", so_that="登录",
              acceptance="邮箱唯一\n密码合规", sprint_id=sp["id"], assignee_ids=[1], category="账号管理")
    api.story(h, pid, title="未估算故事", points=None, acceptance="")
    r = client.get(f"/api/projects/{pid}/export/stories.docx", headers=h)
    assert r.status_code == 200 and r.mimetype.endswith("wordprocessingml.document")
    assert "filename*=UTF-8''" in r.headers["Content-Disposition"]
    text, d = doc_text(r.data)
    for expected in ("演示项目用户故事", "【TP-1001】注册账号", "基本信息", "迭代一", "作为：新用户",
                     "（1）邮箱唯一", "（2）密码合规", "账号管理", "未估算", "（暂无）", "产品待办列表"):
        assert expected in text, expected
    assert len(d.tables) == 3      # 修改记录 + 两个故事的基本信息表


def test_export_with_template(api, client, app, tmp_path):
    tpl = Document()
    tpl.sections[0].header.paragraphs[0].text = "XXXXX 项目"
    tpl.add_paragraph("XXX用户故事")
    tpl.add_paragraph("项目名称：XXXX")
    t = tpl.add_table(rows=2, cols=4)
    t.cell(0, 0).text = "日期"
    tpl.add_paragraph("【ID1000226】示例故事（应被删除）")
    tpl.add_paragraph("示例内容（应被删除）")
    path = tmp_path / "tpl.docx"
    tpl.save(path)
    app.config["STORY_TEMPLATE"] = str(path)
    h = api.user("alice")
    pid = api.project(h, name="模板项目")["id"]
    api.story(h, pid, title="真实故事")
    text, d = doc_text(client.get(f"/api/projects/{pid}/export/stories.docx", headers=h).data)
    assert "模板项目用户故事" in text and "项目名称：模板项目" in text
    assert "示例故事" not in text and "【TP-1001】真实故事" in text
    assert "由 SprintBoard 导出用户故事" in text
    assert d.sections[0].header.paragraphs[0].text == "模板项目 项目"      # 页眉占位符被替换
    title = next(p for p in d.paragraphs if p.text.startswith("【TP-1001】"))
    assert title._p.pPr.find(qn("w:outlineLvl")) is not None             # 故事标题进入目录


def test_export_filtered_by_sprint(api, client):
    h = api.user("alice")
    pid = api.project(h)["id"]
    sp = api.sprint(h, pid)
    api.story(h, pid, title="在迭代中", sprint_id=sp["id"])
    api.story(h, pid, title="在待办中")
    text, _ = doc_text(client.get(f"/api/projects/{pid}/export/stories.docx?sprint_id={sp['id']}", headers=h).data)
    assert "在迭代中" in text and "在待办中" not in text


def test_seed_script_is_reproducible(tmp_path):
    import seed_demo
    from sprintboard.db import connect
    results = []
    for i in range(2):
        path = seed_demo.seed(tmp_path / f"demo{i}.db", today=date(2026, 12, 10))
        conn = connect(str(path))
        results.append(conn.execute(
            "SELECT name, status, completed_points FROM sprint ORDER BY id").fetchall())
        n = conn.execute("SELECT COUNT(*) FROM story").fetchone()[0]
        conn.close()
        assert n == len(seed_demo.SPRINTBOARD_STORIES) + len(seed_demo.DEMO_TITLES) + 25
    assert [tuple(r) for r in results[0]] == [tuple(r) for r in results[1]]
    assert sum(1 for r in results[0] if r["status"] == "active") == 2


def test_append_course_cases_preserves_existing_projects(tmp_path):
    import json
    import seed_demo
    from sprintboard.db import connect

    day = date(2026, 12, 16)
    path = seed_demo.seed(tmp_path / "demo.db", today=day)
    conn = connect(str(path))
    with conn:
        conn.execute("DELETE FROM project WHERE code IN ('CLUB', 'SEAT', 'FIX')")
        conn.execute("UPDATE story SET title = '保留修改' WHERE id = 1")
    assert seed_demo.append_cases(path, day) == ["CLUB", "SEAT", "FIX"]
    assert seed_demo.append_cases(path, day) == []
    assert conn.execute("SELECT title FROM story WHERE id = 1").fetchone()[0] == "保留修改"
    assert conn.execute("SELECT COUNT(*) FROM project").fetchone()[0] == 5
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert not conn.execute(
        "SELECT 1 FROM project p WHERE next_number != "
        "(SELECT MAX(number) + 1 FROM story WHERE project_id = p.id)").fetchall()
    seat = conn.execute("SELECT status FROM story WHERE project_id = (SELECT id FROM project WHERE code='SEAT')")
    assert {s["status"] for s in seat} == {"todo", "doing", "testing", "done"}
    closed = conn.execute("SELECT * FROM sprint WHERE name = '完工验收'").fetchone()
    snapshot = json.loads(closed["burndown_snapshot"])
    assert (snapshot["total"], closed["completed_points"], snapshot["actual"][-1]) == (16, 11, 5)
    returned = conn.execute("SELECT * FROM story WHERE title = '逾期工单提醒'").fetchone()
    assert returned["sprint_id"] is None and returned["status"] == "todo"
    conn.close()

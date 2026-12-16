"""白盒测试：check_transition 的基本路径覆盖。

流图中共有 10 个原子判定，环形复杂度 V(G) = 10 + 1 = 11，下面 11 条独立路径逐一覆盖。
"""
import pytest

from sprintboard import workflow as wf


def story(status="todo", points=3, acceptance="条件一"):
    return {"status": status, "points": points, "acceptance": acceptance}


ACTIVE, PLANNING, CLOSED = {"status": "active"}, {"status": "planning"}, {"status": "closed"}

BASIS_PATHS = [
    # 编号, 故事, 目标状态, 迭代, 期望结果
    ("WB-P01", story(), "archived", ACTIVE, wf.INVALID_STATUS),           # 判定1 真
    ("WB-P02", story("doing"), "doing", ACTIVE, wf.SAME_STATUS),         # 判定2 真
    ("WB-P03", story("doing"), "todo", None, None),                      # 无迭代，退回待办
    ("WB-P04", story("doing"), "testing", CLOSED, wf.SPRINT_CLOSED),     # 判定3、4 真
    ("WB-P05", story("doing"), "todo", ACTIVE, None),                    # 进行中迭代内退回待办
    ("WB-P06", story(), "doing", None, wf.NOT_IN_ACTIVE_SPRINT),         # 判定5、6 真
    ("WB-P07", story(), "doing", PLANNING, wf.NOT_IN_ACTIVE_SPRINT),     # 判定7 真
    ("WB-P08", story(), "doing", ACTIVE, None),                          # 正常开始开发
    ("WB-P09", story("testing", points=None), "done", ACTIVE, wf.NOT_ESTIMATED),   # 判定9 真
    ("WB-P10", story("testing", acceptance=" \n "), "done", ACTIVE, wf.NO_ACCEPTANCE),  # 判定10 真
    ("WB-P11", story("testing"), "done", ACTIVE, None),                  # 满足完成的定义
]


@pytest.mark.parametrize("case_id,s,to,sprint,expected", BASIS_PATHS, ids=[p[0] for p in BASIS_PATHS])
def test_basis_paths(case_id, s, to, sprint, expected):
    assert wf.check_transition(s, to, sprint) == expected


def test_zero_points_counts_as_estimated():
    # 0 点是合法估算值，不能被当成“未估算”
    assert wf.check_transition(story("testing", points=0), "done", ACTIVE) is None


def test_every_rule_has_message():
    rules = [wf.INVALID_STATUS, wf.SAME_STATUS, wf.SPRINT_CLOSED,
             wf.NOT_IN_ACTIVE_SPRINT, wf.NOT_ESTIMATED, wf.NO_ACCEPTANCE]
    assert all(wf.MESSAGES[r] for r in rules)


def test_acceptance_items():
    assert wf.acceptance_items("a\n\n  b  \n") == ["a", "b"]
    assert wf.acceptance_items(None) == []

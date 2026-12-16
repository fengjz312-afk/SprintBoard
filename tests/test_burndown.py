"""白盒测试：燃尽图计算 compute_burndown。"""
from datetime import date

import pytest

from sprintboard.burndown import compute_burndown

STORIES = [{"id": 1, "points": 5}, {"id": 2, "points": 3}, {"id": 3, "points": None}]


def ev(sid, status, day, time="10:00:00"):
    return {"story_id": sid, "to_status": status, "created_at": f"2026-12-{day:02d} {time}"}


def test_invalid_date_raises():
    with pytest.raises(ValueError):
        compute_burndown("2026/12/01", "2026-12-05", STORIES, [])


def test_end_before_start_raises():
    with pytest.raises(ValueError):
        compute_burndown("2026-12-05", "2026-12-01", STORIES, [])


def test_no_events_is_flat():
    r = compute_burndown("2026-12-01", "2026-12-05", STORIES, [])
    assert r["total"] == 8          # None 点数按 0 计
    assert r["actual"] == [8] * 5
    assert r["ideal"] == [8.0, 6.0, 4.0, 2.0, 0.0]
    assert r["dates"][0] == "2026-12-01" and r["dates"][-1] == "2026-12-05"


def test_done_reduces_remaining_from_that_day():
    events = [ev(1, "doing", 1), ev(1, "done", 2, "23:59:59"), ev(2, "done", 4)]
    r = compute_burndown("2026-12-01", "2026-12-05", STORIES, events)
    assert r["actual"] == [8, 3, 3, 0, 0]


def test_rework_increases_remaining():
    # 验收不通过被打回：done -> doing，剩余点数应回升
    events = [ev(1, "done", 2), ev(1, "doing", 3), ev(1, "done", 5)]
    r = compute_burndown("2026-12-01", "2026-12-05", STORIES, events)
    assert r["actual"] == [8, 3, 8, 8, 3]


def test_events_out_of_order_and_foreign_stories():
    events = [ev(2, "done", 3), ev(99, "done", 1), ev(1, "done", 2, "09:00:00"), ev(1, "doing", 1)]
    r = compute_burndown("2026-12-01", "2026-12-03", STORIES, events)
    assert r["actual"] == [8, 3, 0]


def test_done_before_sprint_start_counts_on_first_day():
    r = compute_burndown("2026-12-03", "2026-12-04", STORIES, [ev(2, "done", 1)])
    assert r["actual"] == [5, 5]


def test_future_days_are_none():
    r = compute_burndown("2026-12-01", "2026-12-05", STORIES, [ev(1, "done", 2)], today=date(2026, 12, 3))
    assert r["actual"] == [8, 3, 3, None, None]


def test_single_day_sprint():
    r = compute_burndown("2026-12-01", "2026-12-01", STORIES, [ev(1, "done", 1)])
    assert r["ideal"] == [0.0]
    assert r["actual"] == [3]


def test_empty_sprint():
    r = compute_burndown("2026-12-01", "2026-12-02", [], [])
    assert r == {"dates": ["2026-12-01", "2026-12-02"], "ideal": [0.0, 0.0], "actual": [0, 0], "total": 0}

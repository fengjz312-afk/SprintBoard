"""燃尽图计算。

燃尽图的“实际剩余点数”不是存储出来的，而是由 story_event（状态流转事件）回放得到：
某天结束时剩余点数 = 迭代总点数 - 当天结束时状态为 done 的故事点数之和。
这样即使故事被反复拖回“进行中”，曲线也能如实反映。
"""
from datetime import timedelta

from .validators import parse_date


def compute_burndown(start, end, stories, events, today=None):
    """计算燃尽图数据。

    start, end : 'YYYY-MM-DD' 字符串，迭代起止日期（含两端）
    stories    : 可迭代对象，元素含 id、points（None 视为 0）
    events     : 可迭代对象，元素含 story_id、to_status、created_at('YYYY-MM-DD HH:MM:SS')
    today      : datetime.date，晚于 today 的日期实际值为 None（尚未发生）
    返回 dict(dates, ideal, actual, total)
    """
    d0, d1 = parse_date(start), parse_date(end)
    if d0 is None or d1 is None:
        raise ValueError("日期格式应为 YYYY-MM-DD")
    if d1 < d0:
        raise ValueError("结束日期不能早于开始日期")

    days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
    points = {s["id"]: (s["points"] or 0) for s in stories}
    total = sum(points.values())

    # 只回放本迭代内故事的事件，按时间排序
    evs = sorted((e for e in events if e["story_id"] in points), key=lambda e: e["created_at"])
    current = {}
    actual = []
    i = 0
    for day in days:
        if today is not None and day > today:
            actual.append(None)
            continue
        key = day.isoformat()
        while i < len(evs) and evs[i]["created_at"][:10] <= key:
            current[evs[i]["story_id"]] = evs[i]["to_status"]
            i += 1
        done = sum(points[sid] for sid, st in current.items() if st == "done")
        actual.append(total - done)

    n = len(days)
    if n == 1:
        ideal = [0.0]
    else:
        ideal = [round(total * (n - 1 - k) / (n - 1), 2) for k in range(n)]

    return {
        "dates": [d.isoformat() for d in days],
        "ideal": ideal,
        "actual": actual,
        "total": total,
    }

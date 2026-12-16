"""生成论文与文档用的全部图：实验结果图 + UML/架构示意图（matplotlib 绘制）。

用法：python scripts/make_figures.py
输入：experiments/results/*.json、instance/sprintboard.db（演示数据）
输出：docs/figures/*.png
"""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "experiments" / "results"
OUT = ROOT / "docs" / "figures"
DB = ROOT / "instance" / "sprintboard.db"
sys.path.insert(0, str(ROOT))

# 配色：数据可视化参考调色板（分类色按固定顺序使用，每张图不超过 3 个系列）
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FILL = {"ui": "#e8f1fc", "api": "#fdeee6", "domain": "#e3f6f1", "data": "#f2f2f2", "note": "#fff8e1"}

plt.rcParams.update({
    "font.family": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 10,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "axes.titlesize": 11,
    "axes.titlecolor": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "legend.frameon": False,
    "savefig.dpi": 200,
    "savefig.bbox": "tight",
})


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, facecolor="white")
    plt.close(fig)
    print("已生成", name)


def load(name):
    return json.loads((RES / name).read_text(encoding="utf-8"))


# ======================= 实验结果图 =======================

def fig_perf_scale():
    rows = load("scale.json")["rows"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, api, title in zip(axes, ("stories", "burndown"), ("故事列表接口", "燃尽图接口")):
        last = {}
        for idx, color, label, marker in ((True, BLUE, "有索引", "o"), (False, ORANGE, "无索引", "s")):
            pts = sorted((r["n_per_project"], r["median_ms"]) for r in rows if r["api"] == api and r["index"] == idx)
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=2, marker=marker, ms=6, label=label)
            last[idx] = pts[-1]
        hi, lo = (True, False) if last[True][1] >= last[False][1] else (False, True)
        ax.annotate(f"{last[hi][1]:.0f} ms", last[hi], textcoords="offset points", xytext=(7, 4), fontsize=9, color=INK)
        ax.annotate(f"{last[lo][1]:.0f} ms", last[lo], textcoords="offset points", xytext=(7, -12), fontsize=9, color=INK)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks([50, 200, 1000, 3000], ["50", "200", "1000", "3000"])
        ax.set_xlim(40, 5200)
        ax.set_xlabel("迭代内故事数 N（库中总故事数 = 10N）")
        ax.set_ylabel("响应时间中位数 / ms")
        ax.set_title(title)
        ax.legend(loc="upper left")
    fig.tight_layout()
    save(fig, "fig_perf_scale.png")


def fig_perf_sql():
    rows = load("sql_only.json")["rows"]
    modes = [("index", "有索引", BLUE), ("no_index", "无索引（SQLite 自动索引开启）", ORANGE),
             ("no_index_no_auto", "无索引且关闭自动索引", AQUA)]
    queries = [("stories", "故事列表查询"), ("burndown_events", "燃尽图事件查询")]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    w = 0.26
    top = 0
    for k, (mode, label, color) in enumerate(modes):
        vals = [next(r["median_ms"] for r in rows if r["mode"] == mode and r["query"] == q) for q, _ in queries]
        top = max(top, *vals)
        xs = [i + (k - 1) * (w + 0.02) for i in range(len(queries))]
        ax.bar(xs, vals, width=w, color=color, label=label, edgecolor="white", linewidth=2)
        for x, v in zip(xs, vals):
            ax.text(x, v + 1.2, f"{v:.1f}", ha="center", fontsize=9, color=INK)
    ax.set_ylim(0, top * 1.35)
    ax.set_xticks(range(len(queries)), [q[1] for q in queries])
    ax.set_ylabel("SQL 执行时间中位数 / ms")
    ax.set_title("仅 SQL 层计时（N = 3000，库中 30000 个故事、120000 条事件）")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left")
    save(fig, "fig_perf_sql.png")


def fig_perf_concurrency():
    rows = load("concurrency.json")["rows"]
    c = [r["concurrency"] for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    a1.plot(c, [r["throughput_rps"] for r in rows], color=BLUE, lw=2, marker="o", ms=6)
    for x, r in zip(c, rows):
        a1.annotate(f"{r['throughput_rps']:.0f}", (x, r["throughput_rps"]), textcoords="offset points",
                    xytext=(0, 7), ha="center", fontsize=8.5, color=INK)
    a1.set_ylim(0, max(r["throughput_rps"] for r in rows) * 1.25)
    a1.set_title("吞吐量（请求数 / 秒）")
    a1.set_ylabel("请求数 / 秒")
    a2.plot(c, [r["median_ms"] for r in rows], color=BLUE, lw=2, marker="o", ms=6, label="中位数")
    a2.plot(c, [r["p95_ms"] for r in rows], color=ORANGE, lw=2, marker="s", ms=6, label="P95")
    a2.set_title("响应时间")
    a2.set_ylabel("ms")
    a2.legend(loc="upper left")
    for ax in (a1, a2):
        ax.set_xscale("log", base=2)
        ax.set_xticks(c, [str(x) for x in c])
        ax.set_xlabel("并发客户端数")
    fig.tight_layout()
    save(fig, "fig_perf_concurrency.png")


def fig_coverage():
    data = load("coverage.json")["files"]
    items = sorted(((Path(k).stem, v["summary"]["percent_covered"]) for k, v in data.items()), key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.barh([i[0] for i in items], [i[1] for i in items], color=BLUE, height=0.6)
    for y, (_, v) in enumerate(items):
        ax.text(v + 0.8, y, f"{v:.1f}%", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, 110)
    ax.set_xlabel("语句 + 分支覆盖率 / %")
    ax.set_title("各模块测试覆盖率（coverage.py，--cov-branch）")
    ax.grid(axis="y", visible=False)
    save(fig, "fig_coverage.png")


def demo_sprints():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    pid = conn.execute("SELECT id FROM project WHERE code = 'BOOK'").fetchone()[0]
    sprints = conn.execute("SELECT * FROM sprint WHERE project_id = ? ORDER BY start_date", (pid,)).fetchall()
    return conn, sprints


def fig_burndown_demo():
    from sprintboard.burndown import compute_burndown
    conn, sprints = demo_sprints()
    fig, axes = plt.subplots(1, len(sprints), figsize=(11, 2.9), sharey=True)
    for ax, sp in zip(axes, sprints):
        if sp["burndown_snapshot"]:
            d = json.loads(sp["burndown_snapshot"])
        else:
            st = conn.execute("SELECT id, points FROM story WHERE sprint_id = ?", (sp["id"],)).fetchall()
            ev = conn.execute("SELECT e.story_id, e.to_status, e.created_at FROM story_event e JOIN story s "
                              "ON s.id = e.story_id WHERE s.sprint_id = ?", (sp["id"],)).fetchall()
            d = compute_burndown(sp["start_date"], sp["end_date"], st, ev, date.today())
        x = list(range(len(d["dates"])))
        ax.plot(x, d["ideal"], color=INK2, lw=1.5, ls="--", label="理想剩余")
        xa = [i for i, v in zip(x, d["actual"]) if v is not None]
        ya = [v for v in d["actual"] if v is not None]
        ax.plot(xa, ya, color=BLUE, lw=2, marker="o", ms=4, label="实际剩余")
        status = "进行中" if sp["status"] == "active" else "已关闭"
        ax.set_title(f"{sp['name']}（{status}，{d['total']} 点）")
        ax.set_xticks(x[::2], [s[5:] for s in d["dates"]][::2], fontsize=8)
    axes[0].set_ylabel("剩余故事点")
    axes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("模拟项目“校园二手书交易平台”各迭代燃尽图（固定随机种子生成）", fontsize=11, color=INK)
    fig.tight_layout()
    save(fig, "fig_burndown_demo.png")
    conn.close()


def fig_velocity():
    conn, sprints = demo_sprints()
    closed = [s for s in sprints if s["status"] == "closed"]
    conn.close()
    names = [s["name"] for s in closed]
    done = [s["completed_points"] for s in closed]
    committed = [json.loads(s["burndown_snapshot"])["total"] for s in closed]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    xs = list(range(len(names)))
    ax.bar([x - 0.17 for x in xs], committed, width=0.32, color=ORANGE, label="承诺点数", edgecolor="white", linewidth=2)
    ax.bar([x + 0.17 for x in xs], done, width=0.32, color=BLUE, label="完成点数（速率）", edgecolor="white", linewidth=2)
    for x, c, d in zip(xs, committed, done):
        ax.text(x - 0.17, c + 0.4, str(c), ha="center", fontsize=9)
        ax.text(x + 0.17, d + 0.4, str(d), ha="center", fontsize=9)
    avg = sum(done) / len(done)
    ax.axhline(avg, color=INK2, lw=1, ls=":")
    ax.text(xs[-1] + 0.45, avg + 0.5, f"平均速率 {avg:.1f}", ha="right", fontsize=9, color=INK2)
    ax.set_ylim(0, max(committed) * 1.35)
    ax.set_xticks(xs, names)
    ax.set_ylabel("故事点")
    ax.set_title("模拟项目已关闭迭代的承诺点数与完成点数")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=2)
    save(fig, "fig_velocity.png")


# ======================= 示意图（UML 等） =======================

def canvas(w, h, figsize):
    fig, ax = plt.subplots(figsize=figsize)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fc="#ffffff", ec=INK2, fs=9.5, bold=False, r=0.6, lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", linespacing=1.5, zorder=3)


def arrow(ax, p, q, text="", style="-|>", ls="-", color=INK2, fs=8.5, rad=0.0, off=(0, 0.6), shrink=2, z=1):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=12, color=color, lw=1.1, ls=ls,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=shrink, shrinkB=shrink, zorder=z))
    if text:
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha="center", va="bottom",
                fontsize=fs, color=INK, bbox=dict(fc="white", ec="none", pad=0.6), zorder=4)


def fig_architecture():
    fig, ax = canvas(100, 63, (9, 5.7))
    layers = [
        (50, "表示层（浏览器）", FILL["ui"], ["index.html 页面骨架", "app.js 单页应用\n看板/待办/迭代/统计/成员", "style.css 样式", "SVG 燃尽图与速率图"]),
        (36, "接口层（Flask 蓝图，REST + JSON）", FILL["api"], ["api_auth\n注册/登录/退出", "api_projects\n项目/成员/统计", "api_stories\n故事/状态流转", "api_sprints\n迭代/燃尽图", "api_export\n文档导出"]),
        (22, "领域层（纯函数，无数据库依赖）", FILL["domain"], ["validators\n输入校验", "workflow\n状态流转与 DoD", "burndown\n燃尽图回放", "exporter\nWord 文档生成"]),
        (8, "数据层", FILL["data"], ["db.py\n连接管理/建表/索引", "schema.sql\n7 张表", "SQLite 3 数据库文件"]),
    ]
    for y, title, fc, items in layers:
        ax.add_patch(FancyBboxPatch((2, y), 96, 12.5, boxstyle="round,pad=0,rounding_size=1", fc=fc, ec=AXIS, lw=1))
        ax.text(3.5, y + 11.2, title, fontsize=10, fontweight="bold", color=INK, va="center")
        n = len(items)
        bw = (92 - (n - 1) * 2) / n
        for i, t in enumerate(items):
            box(ax, 4 + i * (bw + 2), y + 1.0, bw, 8.2, t, fs=8.6)
    for y, label in ((50, "fetch + Bearer 令牌"), (36, "函数调用"), (22, "sqlite3 参数化查询")):
        arrow(ax, (50, y + 0.2), (50, y - 1.6))
        ax.text(51.5, y - 1.3, label, fontsize=8.5, color=INK2)
    box(ax, 2, 0.3, 96, 6.2, "横切关注点（common.py）：统一响应格式 {code, success, message, data} · 业务错误码 · ApiError 全局异常处理\n"
        "login_required 鉴权装饰器 · 项目成员 / 负责人权限检查", fc=FILL["note"], ec=AXIS, fs=8.5)
    save(fig, "fig_architecture.png")


def actor(ax, x, y, name):
    ax.add_patch(Ellipse((x, y + 5.2), 2.2, 2.6, fc="white", ec=INK, lw=1.2))
    ax.plot([x, x], [y + 3.9, y + 1.6], color=INK, lw=1.2)
    ax.plot([x - 1.8, x + 1.8], [y + 3.2, y + 3.2], color=INK, lw=1.2)
    ax.plot([x, x - 1.5], [y + 1.6, y - 0.6], color=INK, lw=1.2)
    ax.plot([x, x + 1.5], [y + 1.6, y - 0.6], color=INK, lw=1.2)
    ax.text(x, y - 1.6, name, ha="center", va="top", fontsize=10)


def fig_usecase():
    fig, ax = canvas(100, 80, (9, 7.0))
    ax.add_patch(FancyBboxPatch((18, 12), 64, 66, boxstyle="round,pad=0,rounding_size=1", fc="#fbfbfb", ec=AXIS))
    ax.text(50, 75.5, "SprintBoard 系统", ha="center", fontsize=11, fontweight="bold")
    member_uc = ["注册 / 登录 / 退出", "创建项目", "创建与编辑用户故事", "检索与筛选待办列表", "拖拽看板更新状态",
                 "查看故事变更历史", "创建与规划迭代", "查看燃尽图", "查看统计与速率", "导出用户故事文档"]
    owner_uc = ["添加 / 移除成员", "开始迭代", "关闭迭代", "删除项目"]
    pos = {}
    for i, t in enumerate(member_uc):
        y = 70 - i * 6
        ax.add_patch(Ellipse((37, y), 26, 4.6, fc=FILL["ui"], ec=BLUE, lw=1))
        ax.text(37, y, t, ha="center", va="center", fontsize=9)
        pos[t] = (24, y)
    for i, t in enumerate(owner_uc):
        y = 66 - i * 8
        ax.add_patch(Ellipse((68, y), 22, 4.6, fc=FILL["api"], ec=ORANGE, lw=1))
        ax.text(68, y, t, ha="center", va="center", fontsize=9)
        pos[t] = (79, y)
    dod = (68, 22)
    ax.add_patch(Ellipse(dod, 24, 4.6, fc=FILL["domain"], ec=AQUA, lw=1))
    ax.text(*dod, "校验完成的定义（DoD）", ha="center", va="center", fontsize=9)
    arrow(ax, (50, 46), (60, 24.3), ls="--")
    ax.text(57, 36, "«include»", fontsize=8, color=INK2, rotation=-62)
    actor(ax, 8, 42, "项目成员")
    actor(ax, 92, 42, "项目负责人")
    for t in member_uc:
        ax.plot([10, pos[t][0]], [46, pos[t][1]], color=AXIS, lw=0.8, zorder=0)
    for t in owner_uc:
        ax.plot([90, pos[t][0]], [46, pos[t][1]], color=AXIS, lw=0.8, zorder=0)
    # 泛化（空心三角箭头）：项目负责人 → 项目成员，从系统边界下方绕行
    ax.plot([92, 92, 8], [37.5, 6, 6], color=INK, lw=1)
    ax.plot([8, 8], [6, 35.2], color=INK, lw=1)
    ax.add_patch(FancyArrowPatch((8, 33), (8, 37.6), arrowstyle="-|>", mutation_scale=16, color=INK, fc="white", lw=1))
    ax.text(50, 6.8, "泛化：项目负责人是一种项目成员，继承其全部用例", ha="center", va="bottom", fontsize=8.5, color=INK2)
    save(fig, "fig_usecase.png")


def table_box(ax, x, y, w, title, fields, fc):
    h = 1.9 * (len(fields) + 1) + 0.4
    ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.5", fc="white", ec=INK2, lw=1.1, zorder=2))
    ax.add_patch(FancyBboxPatch((x, y - 2.2), w, 2.2, boxstyle="round,pad=0,rounding_size=0.5", fc=fc, ec=INK2, lw=1.1, zorder=2))
    ax.text(x + w / 2, y - 1.1, title, ha="center", va="center", fontsize=9.5, fontweight="bold", zorder=3)
    for i, f in enumerate(fields):
        ax.text(x + 0.6, y - 3.3 - i * 1.9, f, fontsize=7.8, va="center", family=["Consolas", "Microsoft YaHei"], zorder=3)
    return y - h


def fig_er():
    fig, ax = canvas(100, 72, (10, 7.2))
    table_box(ax, 2, 70, 21, "user 用户", ["PK id", "username UNIQUE", "email UNIQUE", "nickname", "password_hash", "created_at"], FILL["ui"])
    table_box(ax, 2, 30, 21, "auth_token 登录凭证", ["PK token", "FK user_id", "created_at", "expires_at"], FILL["data"])
    table_box(ax, 38, 70, 22, "project 项目", ["PK id", "name", "code 编号前缀", "description", "FK owner_id", "next_number"], FILL["api"])
    table_box(ax, 38, 42, 22, "project_member 成员", ["PK,FK project_id", "PK,FK user_id", "role owner/member", "joined_at"], FILL["data"])
    table_box(ax, 38, 18, 22, "story_assignee 处理人", ["PK,FK story_id", "PK,FK user_id"], FILL["data"])
    table_box(ax, 76, 70, 22, "sprint 迭代", ["PK id", "FK project_id", "name / goal", "start_date / end_date", "status", "completed_points", "burndown_snapshot"], FILL["api"])
    table_box(ax, 76, 49, 22, "story 用户故事", ["PK id", "FK project_id", "number", "title", "role_as / want / so_that", "acceptance", "priority / points", "status / category", "FK sprint_id（可空）", "FK creator_id"], FILL["domain"])
    table_box(ax, 76, 21, 22, "story_event 状态事件", ["PK id", "FK story_id", "FK user_id", "from_status", "to_status", "created_at"], FILL["domain"])

    def link(pts, la, lb, pa, pb):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=INK2, lw=1.1, zorder=1)
        ax.text(*pa, la, fontsize=8.5, color=BLUE, fontweight="bold", ha="center", va="center", zorder=4)
        ax.text(*pb, lb, fontsize=8.5, color=BLUE, fontweight="bold", ha="center", va="center", zorder=4)

    link([(23, 62), (38, 62)], "1", "N（负责）", (24.5, 63.2), (33.5, 63.2))
    link([(12.5, 56.3), (12.5, 30)], "1", "N", (13.8, 54.8), (13.8, 31.5))
    link([(23, 59), (30, 59), (30, 36), (38, 36)], "1", "N", (24.5, 60.2), (36.5, 37.2))
    link([(23, 57), (28, 57), (28, 13), (38, 13)], "1", "N", (24.5, 55.8), (36.5, 14.2))
    link([(49, 56.3), (49, 42)], "1", "N", (50.3, 54.8), (50.3, 43.5))
    link([(60, 66), (76, 66)], "1", "N", (61.5, 67.2), (74.5, 67.2))
    link([(60, 62), (68, 62), (68, 44), (76, 44)], "1", "N", (61.5, 63.2), (74.5, 45.2))
    link([(87, 54.4), (87, 49)], "0..1", "N", (89.5, 53.2), (88.5, 50.2))
    link([(87, 27.7), (87, 21)], "1", "N", (88.3, 26.2), (88.3, 22.2))
    link([(76, 30), (66, 30), (66, 15), (60, 15)], "1", "N", (74.5, 31.2), (61.5, 16.2))
    ax.text(2, 1, "注：story.creator_id、story_event.user_id 也引用 user.id，为保持图面清晰未画出连线。", fontsize=8.5, color=INK2)
    save(fig, "fig_er.png")


def fig_state():
    fig, ax = canvas(100, 40, (9.5, 3.9))
    states = {"todo": (8, "待办 todo"), "doing": (33, "进行中 doing"), "testing": (58, "测试中 testing"), "done": (83, "已上线 done")}
    for k, (x, label) in states.items():
        box(ax, x, 17, 15, 7, label, fc=FILL["domain"] if k == "done" else FILL["ui"], ec=INK2, r=2.5, fs=10)
    ax.add_patch(Ellipse((3, 20.5), 2, 2, fc=INK))
    arrow(ax, (4, 20.5), (8, 20.5))
    ax.text(5.8, 23, "创建", fontsize=8.5, ha="center")
    arrow(ax, (23, 22), (33, 22), "开始开发\n[迭代进行中]", off=(0, 0.8), fs=8)
    arrow(ax, (48, 22), (58, 22), "提交测试", off=(0, 0.8))
    arrow(ax, (73, 22), (83, 22), "验收通过\n[DoD]", off=(0, 0.8), fs=8)
    arrow(ax, (90.5, 17), (40.5, 17), "验收不通过（返工）", rad=-0.35, off=(0, -8))
    arrow(ax, (33, 19), (23, 19), "退回待办", off=(0, -3.2))
    arrow(ax, (40.5, 24), (90.5, 24), "直接完成 [DoD]", rad=-0.3, off=(0, 6.5), ls="--")
    box(ax, 1, 0.5, 98, 7, "全局守卫：所属迭代已关闭 → 拒绝任何流转；离开“待办”须纳入进行中迭代；\n"
        "进入“已上线”须已估算故事点且至少有一条验收条件（DoD）。关闭迭代时未完成故事回到“待办”并移回产品待办列表。",
        fc=FILL["note"], ec=AXIS, fs=8.2)
    save(fig, "fig_state.png")


def fig_sequence():
    fig, ax = canvas(100, 60, (9.5, 5.8))
    parts = [(8, "用户"), (28, "前端 app.js"), (50, "api_stories\nchange_status"), (72, "workflow\ncheck_transition"), (92, "SQLite")]
    for x, name in parts:
        box(ax, x - 7.5, 53, 15, 5.5, name, fc=FILL["ui"], fs=8.8)
        ax.plot([x, x], [53, 2], color=AXIS, lw=1, ls="--", zorder=0)
    msgs = [
        (8, 28, 49, "拖拽卡片到“已上线”列"),
        (28, 50, 45, "PATCH /api/stories/{id}/status"),
        (50, 92, 41, "校验令牌、查询故事与所属迭代"),
        (92, 50, 37.5, "story, sprint", True),
        (50, 72, 34, "check_transition(story, 'done', sprint)"),
        (72, 50, 30.5, "None（允许）或规则编号", True),
        (50, 92, 27, "UPDATE story；INSERT story_event；COMMIT"),
        (50, 28, 23, "200 {code: 20000, data: story}", True),
        (28, 92, 19, "重新拉取迭代与故事列表"),
        (28, 8, 15, "刷新看板 + 提示“已上线”", True),
    ]
    for m in msgs:
        a, b, y, text = m[:4]
        arrow(ax, (a, y), (b, y), text, ls="--" if len(m) > 4 else "-", off=(0, 0.3), fs=8.2)
    box(ax, 30, 3, 62, 8.5, "alt：规则不满足（如未估算故事点）\n接口返回 422 {code: 40002, message: “故事尚未估算故事点…”}\n前端弹出红色提示，卡片留在原列，不写事件",
        fc=FILL["note"], ec=AXIS, fs=8.3)
    save(fig, "fig_sequence.png")


def fig_flowchart():
    """check_transition 程序流程图（节点编号用于白盒测试流图）。"""
    fig, ax = canvas(100, 104, (7.8, 9.8))
    dec = [  # (y, 文字, 真分支返回, 到下一节点的分支标签)
        (92, "① to_status 不在合法状态中？", "INVALID_STATUS", "否"),
        (82, "② 当前状态 == 目标状态？", "SAME_STATUS", "否"),
        (72, "③ sprint 非空 且 ④ 已关闭？", "SPRINT_CLOSED", "否"),
        (60, "⑤ 目标 ≠ todo 且（⑥ sprint 为空\n或 ⑦ sprint 未进行中）？", "NOT_IN_ACTIVE\n_SPRINT", "否"),
        (47, "⑧ 目标 == done？", None, "是"),
        (36, "⑨ 故事点未估算？", "NOT_ESTIMATED", "否"),
        (25, "⑩ 无验收条件？", "NO_ACCEPTANCE", "否"),
    ]
    for y, text, ret, _ in dec:
        box(ax, 15, y - 3.6, 46, 7.2, text, fc=FILL["ui"], ec=BLUE, r=3.4, fs=8.8)
        if ret:
            box(ax, 70, y - 3.0, 28, 6.0, f"return\n{ret}", fc=FILL["api"], ec=ORANGE, fs=8.0)
            arrow(ax, (61, y), (70, y), "是", off=(0, 0.2))
    for (y1, _, _, lab), (y2, *_) in zip(dec, dec[1:]):
        arrow(ax, (38, y1 - 3.6), (38, y2 + 3.6))
        ax.text(39.5, (y1 + y2) / 2 - 0.6, lab, fontsize=8.5, color=INK)
    box(ax, 22, 9, 32, 5.5, "return None（允许流转）", fc=FILL["domain"], ec=AQUA, fs=9)
    arrow(ax, (38, 21.4), (38, 14.5))
    ax.text(39.5, 17.4, "否", fontsize=8.5)
    ax.plot([15, 10, 10], [47, 47, 11.75], color=INK2, lw=1.1)
    arrow(ax, (10, 11.75), (22, 11.75), shrink=0)
    ax.text(8.6, 30, "否", fontsize=8.5)
    box(ax, 26, 98, 24, 3.6, "开始 check_transition", fc="white", ec=INK2, r=1.7, fs=8.8)
    arrow(ax, (38, 98), (38, 95.6))
    save(fig, "fig_flowchart.png")


def fig_flowgraph():
    """控制流图：圆形节点 = 判定，椭圆 = 出口。"""
    fig, ax = canvas(100, 104, (6.5, 8.3))
    nodes = {1: (40, 94), 2: (40, 84), 3: (40, 74), 4: (54, 68), 5: (40, 60), 6: (54, 54), 7: (64, 47),
             8: (40, 40), 9: (40, 30), 10: (40, 20), "R1": (84, 94), "R2": (84, 84), "R3": (84, 68),
             "R4": (84, 52), "R5": (84, 30), "R6": (84, 20), "OK": (40, 9)}
    edges = [(1, "R1"), (1, 2), (2, "R2"), (2, 3), (3, 4), (3, 5), (4, "R3"), (4, 5), (5, 6), (5, 8), (6, "R4"), (6, 7),
             (7, "R4"), (7, 8), (8, 9), (8, "OK"), (9, "R5"), (9, 10), (10, "R6"), (10, "OK")]
    for a, b in edges:
        arrow(ax, nodes[a], nodes[b], rad=0.35 if (a, b) == (8, "OK") else 0, shrink=13)
    for k, (x, y) in nodes.items():
        is_exit = not isinstance(k, int)
        ax.add_patch(Ellipse((x, y), 8 if is_exit else 6, 4.6, fc=FILL["api"] if is_exit else FILL["ui"],
                             ec=ORANGE if is_exit else BLUE, lw=1.2, zorder=3))
        ax.text(x, y, str(k), ha="center", va="center", fontsize=9, fontweight="bold", zorder=4)
    ax.text(2, 1, "判定节点 P = 10（编号 1~10），V(G) = P + 1 = 11；R1~R6 为规则返回出口，OK 为允许流转", fontsize=8.2, color=INK2)
    save(fig, "fig_flowgraph.png")


def fig_class():
    fig, ax = canvas(100, 66, (10, 6.6))

    def cls(x, y, w, name, attrs, ops, fc):
        rows = len(attrs) + len(ops)
        h = 2.6 + 1.75 * rows + 1.2
        ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="square,pad=0", fc="white", ec=INK2, lw=1.1, zorder=2))
        ax.add_patch(FancyBboxPatch((x, y - 2.6), w, 2.6, boxstyle="square,pad=0", fc=fc, ec=INK2, lw=1.1, zorder=2))
        ax.text(x + w / 2, y - 1.3, name, ha="center", va="center", fontsize=9, fontweight="bold", zorder=3)
        yy = y - 3.6
        for a in attrs:
            ax.text(x + 0.6, yy, a, fontsize=7.6, va="center", zorder=3)
            yy -= 1.75
        ax.plot([x, x + w], [yy + 0.9, yy + 0.9], color=AXIS, lw=0.8, zorder=3)
        for o in ops:
            ax.text(x + 0.6, yy, o, fontsize=7.6, va="center", zorder=3)
            yy -= 1.75
        return y - h

    b1 = cls(1, 64, 31, "«module» validators", ["STORY_POINTS = (0,1,2,3,5,8,13,21)", "STATUSES / PRIORITIES"],
             ["validate_username(v) / validate_email(v)", "validate_password(v)", "validate_story_points(v)", "validate_date_range(s, e)"], FILL["domain"])
    b2 = cls(35, 64, 31, "«module» workflow", ["MESSAGES: dict[规则, 提示]"],
             ["check_transition(story, to, sprint)", "acceptance_items(text)"], FILL["domain"])
    b3 = cls(69, 64, 30, "«module» burndown", [], ["compute_burndown(start, end,", "    stories, events, today)"], FILL["domain"])
    cls(1, 40, 31, "«module» common", ["OK=20000, VALIDATION_ERROR=40001 …"],
        ["ok(data, message)", "login_required(view)", "get_project_for_member(pid, owner_only)"], FILL["api"])
    cls(35, 40, 31, "«blueprint» api_stories", [], ["list_stories / create_story", "update_story / delete_story", "change_status / story_events"], FILL["ui"])
    cls(69, 40, 30, "«blueprint» api_sprints", [], ["create / start / close_sprint", "sprint_burndown"], FILL["ui"])
    cls(1, 19, 31, "«module» db", ["INDEXES: dict"], ["get_db() / close_db()", "init_schema(conn, with_indexes)"], FILL["data"])
    cls(35, 19, 31, "«exception» ApiError", ["code / message / data"], ["__init__(code, message, data)"], FILL["api"])
    cls(69, 19, 30, "«module» exporter", [], ["build_user_story_docx(project,", "    stories, sprints, author, template)"], FILL["domain"])
    dep = dict(ls="--")
    arrow(ax, (50.5, 40), (50.5, b2), **dep)               # api_stories → workflow
    arrow(ax, (40, 40), (24, b1), **dep)                   # api_stories → validators
    arrow(ax, (35, 34), (32, 34), **dep, shrink=0)         # api_stories → common
    arrow(ax, (50.5, 29.5), (50.5, 19), **dep)             # api_stories → ApiError
    arrow(ax, (62, 29.5), (74, 19), **dep)                 # api_stories → exporter（导出接口同理）
    arrow(ax, (84, 40), (84, b3), **dep)                   # api_sprints → burndown
    arrow(ax, (16.5, 27.5), (16.5, 19), **dep)             # common → db
    arrow(ax, (28, 27.5), (38, 19), **dep)                 # common → ApiError
    ax.text(1, 1.5, "虚线箭头表示依赖（«use»）。领域层模块（绿色）均为纯函数，不依赖 Flask 与数据库，可直接单元测试。", fontsize=8.5, color=INK2)
    save(fig, "fig_class.png")


def fig_process():
    fig, ax = canvas(100, 30, (10, 3.2))
    steps = [("课程要求\n与模板", FILL["data"]), ("选题与需求\n（人确认）", FILL["note"]), ("用户故事\n拆分与排期", FILL["ui"]),
             ("迭代内：\n编码 → 测试", FILL["domain"]), ("运行检查：\n浏览器走查/截图", FILL["domain"]),
             ("实验与\n数据分析", FILL["api"]), ("文档与论文\n（人审阅）", FILL["note"])]
    w = 12.4
    centers = []
    for i, (t, fc) in enumerate(steps):
        x = 1 + i * 14.1
        box(ax, x, 15, w, 10, t, fc=fc, fs=8.8)
        centers.append(x + w / 2)
        if i:
            arrow(ax, (x - 1.7, 20), (x, 20), shrink=0)
    arrow(ax, (centers[4], 15), (centers[3], 15), "发现缺陷 → 回到编码", rad=-0.5, off=(0, -6.2), fs=8.3)
    box(ax, 1, 0.3, 98, 6.5, "人：确定方向、确认选题、审阅每一步产出、对最终内容负责\n"
        "Agent（Claude Code + Claude Opus 5.5）：读写文件、运行命令、编写代码与测试、执行实验、起草文档", fc="white", ec=AXIS, fs=8.4)
    save(fig, "fig_process.png")


def main():
    for f in (fig_architecture, fig_usecase, fig_er, fig_state, fig_sequence, fig_flowchart, fig_flowgraph,
              fig_class, fig_process, fig_burndown_demo, fig_velocity):
        f()
    for f, need in ((fig_perf_scale, "scale.json"), (fig_perf_sql, "sql_only.json"),
                    (fig_perf_concurrency, "concurrency.json"), (fig_coverage, "coverage.json")):
        if (RES / need).exists():
            f()
        else:
            print("跳过（缺少结果文件）", need)


if __name__ == "__main__":
    main()

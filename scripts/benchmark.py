"""性能实验。

实验一（数据规模 × 索引）：构造 10 个项目、每个项目 1 个迭代含 N 个故事（每个故事 4 条状态事件），
   对其中一个项目测量“故事列表”和“燃尽图”两个接口在有索引 / 无索引时的响应时间。
实验二（并发）：启动真实 HTTP 服务（多线程 WSGI），用 c 个并发客户端请求看板接口，测吞吐量与延迟。

用法：python scripts/benchmark.py [--quick]
结果写入 experiments/results/*.json
"""
import argparse
import json
import platform
import random
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from sprintboard import create_app  # noqa: E402
from sprintboard.db import connect, drop_indexes, init_schema  # noqa: E402

OUT = ROOT / "experiments" / "results"
PASSWORD = "bench" + "12345"
START = date(2026, 12, 1)


def build_db(path, n_per_project, projects=10, with_indexes=True, seed=7):
    rng = random.Random(seed)
    conn = connect(str(path))
    init_schema(conn, with_indexes=with_indexes)
    conn.execute("INSERT INTO user (username, email, nickname, password_hash) VALUES (?,?,?,?)",
                 ("bench", "bench" + "@" + "example.com", "压测用户", generate_password_hash(PASSWORD)))
    for p in range(projects):
        pid = conn.execute("INSERT INTO project (name, code, owner_id) VALUES (?, 'BM', 1)", (f"P{p}",)).lastrowid
        conn.execute("INSERT INTO project_member (project_id, user_id, role) VALUES (?, 1, 'owner')", (pid,))
        spid = conn.execute("INSERT INTO sprint (project_id, name, start_date, end_date, status) VALUES (?,?,?,?, 'active')",
                            (pid, "S", START.isoformat(), (START + timedelta(days=13)).isoformat())).lastrowid
        stories = []
        for i in range(n_per_project):
            stories.append((pid, 1001 + i, f"故事{i}", rng.choice([1, 2, 3, 5, 8]), "done", spid, 1))
        conn.executemany("INSERT INTO story (project_id, number, title, points, status, sprint_id, creator_id)"
                         " VALUES (?,?,?,?,?,?,?)", stories)
        ids = [r[0] for r in conn.execute("SELECT id FROM story WHERE project_id = ?", (pid,))]
        events, assignees = [], []
        for sid in ids:
            d = START + timedelta(days=rng.randint(0, 12))
            for k, (a, b) in enumerate([(None, "todo"), ("todo", "doing"), ("doing", "testing"), ("testing", "done")]):
                events.append((sid, 1, a, b, f"{d.isoformat()} {10 + k:02d}:00:00"))
            assignees.append((sid, 1))
        conn.executemany("INSERT INTO story_event (story_id, user_id, from_status, to_status, created_at)"
                         " VALUES (?,?,?,?,?)", events)
        conn.executemany("INSERT INTO story_assignee VALUES (?,?)", assignees)
    conn.commit()
    if not with_indexes:
        drop_indexes(conn)
    conn.close()


def timed(client, url, headers, reps):
    client.get(url, headers=headers)  # 预热
    samples = []
    for _ in range(reps):
        t0 = time.perf_counter()
        r = client.get(url, headers=headers)
        samples.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200, r.json
    samples.sort()
    return {"median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(samples[int(len(samples) * 0.95) - 1], 3),
            "mean_ms": round(statistics.fmean(samples), 3)}


def experiment_scale(sizes, reps):
    rows = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for n in sizes:
            for idx in (True, False):
                path = Path(tmp) / f"bench_{n}_{idx}.db"
                build_db(path, n, with_indexes=idx)
                # 注意：必须关闭启动时自动建索引，否则“无索引”组会被悄悄补上索引
                app = create_app({"DATABASE": str(path), "FAKE_TODAY": "2026-12-14", "CREATE_INDEXES": idx})
                check_conn = connect(str(path))
                n_idx = check_conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'").fetchone()[0]
                check_conn.close()
                assert (n_idx > 0) == idx, f"索引状态与实验条件不符：{n_idx}"
                c = app.test_client()
                token = c.post("/api/auth/login", json={"account": "bench", "password": PASSWORD}).json["data"]["token"]
                h = {"Authorization": f"Bearer {token}"}
                pid, spid = 5, 5   # 取中间一个项目
                for api, url in (("stories", f"/api/projects/{pid}/stories?sprint_id={spid}"),
                                 ("burndown", f"/api/sprints/{spid}/burndown")):
                    res = timed(c, url, h, reps)
                    rows.append({"n_per_project": n, "total_stories": n * 10, "index": idx, "api": api, **res})
                    print(f"N={n:>5} index={idx!s:5} {api:9} median={res['median_ms']:.2f}ms p95={res['p95_ms']:.2f}ms")
    return rows


SQL_QUERIES = {
    "stories": "SELECT s.*, sp.name FROM story s LEFT JOIN sprint sp ON sp.id = s.sprint_id "
               "JOIN user u ON u.id = s.creator_id WHERE s.project_id = 5 AND s.sprint_id = 5",
    "burndown_events": "SELECT e.story_id, e.to_status, e.created_at FROM story_event e "
                       "JOIN story s ON s.id = e.story_id WHERE s.sprint_id = 5",
}


def experiment_sql_only(n, reps):
    """实验三：只测 SQL 执行时间，区分“有索引 / 无索引 / 无索引且关闭 SQLite 自动索引”。"""
    rows = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for mode in ("index", "no_index", "no_index_no_auto"):
            path = Path(tmp) / f"sql_{mode}.db"
            build_db(path, n, with_indexes=(mode == "index"))
            conn = connect(str(path))
            if mode == "no_index_no_auto":
                conn.execute("PRAGMA automatic_index = OFF")
            for name, sql in SQL_QUERIES.items():
                conn.execute(sql).fetchall()
                samples = []
                for _ in range(reps):
                    t0 = time.perf_counter()
                    conn.execute(sql).fetchall()
                    samples.append((time.perf_counter() - t0) * 1000)
                plan = " | ".join(r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + sql))
                samples.sort()
                row = {"n_per_project": n, "mode": mode, "query": name,
                       "median_ms": round(statistics.median(samples), 3), "plan": plan}
                rows.append(row)
                print(f"{mode:17} {name:16} median={row['median_ms']:.3f}ms  plan: {plan}")
            conn.close()
    return rows


def experiment_concurrency(levels, requests_per_client, n=200):
    rows = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        path = Path(tmp) / "bench_http.db"
        build_db(path, n, with_indexes=True)
        app = create_app({"DATABASE": str(path)})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        port = server.server_port
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{port}"
        token = requests.post(base + "/api/auth/login", json={"account": "bench", "password": PASSWORD}).json()["data"]["token"]
        h = {"Authorization": f"Bearer {token}"}
        url = base + "/api/projects/5/stories?sprint_id=5"

        def worker(_):
            s = requests.Session()
            lat = []
            for _ in range(requests_per_client):
                t0 = time.perf_counter()
                r = s.get(url, headers=h)
                lat.append((time.perf_counter() - t0) * 1000)
                assert r.status_code == 200
            return lat

        worker(0)  # 预热
        for c in levels:
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=c) as ex:
                lats = sorted(x for part in ex.map(worker, range(c)) for x in part)
            elapsed = time.perf_counter() - t0
            row = {"concurrency": c, "requests": len(lats), "throughput_rps": round(len(lats) / elapsed, 1),
                   "median_ms": round(statistics.median(lats), 2), "p95_ms": round(lats[int(len(lats) * 0.95) - 1], 2)}
            rows.append(row)
            print(f"c={c:>2} rps={row['throughput_rps']:>7} median={row['median_ms']}ms p95={row['p95_ms']}ms")
        server.shutdown()
    return rows


def main():
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # 关闭逐条请求日志
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="小规模快速运行（用于检查脚本）")
    parser.add_argument("--only", choices=["scale", "sql", "concurrency"], help="只运行某一个实验")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    env = {"python": platform.python_version(), "platform": platform.platform(),
           "processor": platform.processor(), "date": date.today().isoformat()}
    if args.only == "sql" or not args.only:
        sql = experiment_sql_only(3000, 5 if args.quick else 50)
        (OUT / "sql_only.json").write_text(json.dumps({"env": env, "rows": sql}, ensure_ascii=False, indent=1), "utf-8")
        if args.only:
            return
    sizes = [50, 200] if args.quick else [50, 200, 1000, 3000]
    reps = 5 if args.quick else 30
    levels = [1, 4] if args.quick else [1, 2, 4, 8, 16]
    suffix = "_quick" if args.quick else ""
    if args.only in (None, "scale"):
        scale = experiment_scale(sizes, reps)
        (OUT / f"scale{suffix}.json").write_text(json.dumps({"env": env, "rows": scale}, ensure_ascii=False, indent=1), "utf-8")
    if args.only in (None, "concurrency"):
        conc = experiment_concurrency(levels, 10 if args.quick else 50)
        (OUT / f"concurrency{suffix}.json").write_text(json.dumps({"env": env, "rows": conc}, ensure_ascii=False, indent=1), "utf-8")
    print("结果已写入", OUT)


if __name__ == "__main__":
    main()

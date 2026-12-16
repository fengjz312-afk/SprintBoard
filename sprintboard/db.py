"""数据库访问：连接管理、建表、索引。

使用标准库 sqlite3，每个请求一个连接（保存在 flask.g 中），请求结束时关闭。
"""
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# 索引单独维护，便于性能实验中对比“有索引 / 无索引”
INDEXES = {
    "idx_story_project": "CREATE INDEX IF NOT EXISTS idx_story_project ON story(project_id, status)",
    "idx_story_sprint": "CREATE INDEX IF NOT EXISTS idx_story_sprint ON story(sprint_id)",
    "idx_event_story": "CREATE INDEX IF NOT EXISTS idx_event_story ON story_event(story_id, created_at)",
    "idx_member_user": "CREATE INDEX IF NOT EXISTS idx_member_user ON project_member(user_id)",
    "idx_token_user": "CREATE INDEX IF NOT EXISTS idx_token_user ON auth_token(user_id)",
}


def connect(path):
    conn = sqlite3.connect(path, detect_types=0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn, with_indexes=True):
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    if with_indexes:
        create_indexes(conn)
    conn.commit()


def create_indexes(conn):
    for sql in INDEXES.values():
        conn.execute(sql)
    conn.commit()


def drop_indexes(conn):
    for name in INDEXES:
        conn.execute(f"DROP INDEX IF EXISTS {name}")
    conn.commit()


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)
    with app.app_context():
        conn = connect(app.config["DATABASE"])
        init_schema(conn, with_indexes=app.config.get("CREATE_INDEXES", True))
        conn.close()

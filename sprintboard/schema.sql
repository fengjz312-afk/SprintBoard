-- SprintBoard 数据库结构（SQLite 3）
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    email         TEXT    NOT NULL UNIQUE,
    nickname      TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS auth_token (
    token      TEXT    PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    created_at TEXT    NOT NULL,
    expires_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS project (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    code        TEXT    NOT NULL,              -- 故事编号前缀，例如 SB
    description TEXT    NOT NULL DEFAULT '',
    owner_id    INTEGER NOT NULL REFERENCES user(id),
    next_number INTEGER NOT NULL DEFAULT 1001, -- 下一个故事编号
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS project_member (
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    role       TEXT    NOT NULL CHECK (role IN ('owner', 'member')),
    joined_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (project_id, user_id)
);

CREATE TABLE IF NOT EXISTS sprint (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id         INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    name               TEXT    NOT NULL,
    goal               TEXT    NOT NULL DEFAULT '',
    start_date         TEXT    NOT NULL,       -- YYYY-MM-DD
    end_date           TEXT    NOT NULL,
    status             TEXT    NOT NULL DEFAULT 'planning'
                               CHECK (status IN ('planning', 'active', 'closed')),
    completed_points   INTEGER,                -- 关闭时写入，用于速率统计
    burndown_snapshot  TEXT,                   -- 关闭时冻结的燃尽图 JSON
    created_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS story (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    number        INTEGER NOT NULL,
    title         TEXT    NOT NULL,
    role_as       TEXT    NOT NULL DEFAULT '',  -- 作为……
    want          TEXT    NOT NULL DEFAULT '',  -- 我希望……
    so_that       TEXT    NOT NULL DEFAULT '',  -- 以便……
    acceptance    TEXT    NOT NULL DEFAULT '',  -- 验收条件，每行一条
    priority      TEXT    NOT NULL DEFAULT 'Medium' CHECK (priority IN ('High', 'Medium', 'Low')),
    points        INTEGER,                      -- 故事点，NULL 表示未估算
    status        TEXT    NOT NULL DEFAULT 'todo'
                          CHECK (status IN ('todo', 'doing', 'testing', 'done')),
    category      TEXT    NOT NULL DEFAULT '',
    sprint_id     INTEGER REFERENCES sprint(id) ON DELETE SET NULL,
    creator_id    INTEGER NOT NULL REFERENCES user(id),
    planned_start TEXT,
    planned_end   TEXT,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (project_id, number)
);

CREATE TABLE IF NOT EXISTS story_assignee (
    story_id INTEGER NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    user_id  INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    PRIMARY KEY (story_id, user_id)
);

-- 状态流转事件：既是审计日志，也是燃尽图的数据来源
CREATE TABLE IF NOT EXISTS story_event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    story_id    INTEGER NOT NULL REFERENCES story(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    from_status TEXT,
    to_status   TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

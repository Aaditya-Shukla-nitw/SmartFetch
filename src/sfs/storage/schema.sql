PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS system_meta (
    key     TEXT PRIMARY KEY,
    value   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watched_roots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL UNIQUE,
    recursive   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

-- One row per unique image content (shared automatically across duplicate file copies)
CREATE TABLE IF NOT EXISTS contents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    content_hash    TEXT NOT NULL UNIQUE,
    size_bytes      INTEGER NOT NULL,
    width           INTEGER,
    height          INTEGER,
    indexed_at      TEXT NOT NULL
);

-- One row per image path on disk, pointing to its shared content_id
CREATE TABLE IF NOT EXISTS files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    root_id         INTEGER REFERENCES watched_roots(id) ON DELETE SET NULL,
    content_id      INTEGER NOT NULL REFERENCES contents(id) ON DELETE RESTRICT,
    path            TEXT NOT NULL UNIQUE,
    parent_dir      TEXT NOT NULL,
    filename        TEXT NOT NULL,
    ext             TEXT NOT NULL,
    size_bytes      INTEGER NOT NULL,
    mtime_ns        INTEGER NOT NULL,
    volume_id       INTEGER,
    file_index      INTEGER,
    status          TEXT NOT NULL DEFAULT 'indexed'
);

CREATE INDEX IF NOT EXISTS idx_files_content ON files(content_id);
CREATE INDEX IF NOT EXISTS idx_files_ntfs ON files(volume_id, file_index);
CREATE INDEX IF NOT EXISTS idx_files_parent ON files(parent_dir);

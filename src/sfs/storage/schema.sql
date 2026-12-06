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

-- One row per unique visual image content (shared by exact & near-duplicate files)
-- Stores 64-bit perceptual dHash and compact float16 embedding (1,024 bytes for 512-d)
CREATE TABLE IF NOT EXISTS contents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    content_hash    TEXT NOT NULL UNIQUE,
    dhash           INTEGER,
    size_bytes      INTEGER NOT NULL,
    width           INTEGER,
    height          INTEGER,
    embedding_f16   BLOB NOT NULL,
    indexed_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_contents_dhash ON contents(dhash);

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

-- Saved semantic folders exposed in GUI Collections and mounted as folders on the virtual drive (e.g. S:\Suits\)
CREATE TABLE IF NOT EXISTS virtual_folders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    query       TEXT NOT NULL,
    top_k       INTEGER NOT NULL DEFAULT 25,
    created_at  TEXT NOT NULL
);

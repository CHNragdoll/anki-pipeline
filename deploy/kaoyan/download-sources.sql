CREATE TABLE IF NOT EXISTS download_source_day (
    day TEXT NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('website','legacy','readme')),
    release TEXT NOT NULL,
    asset TEXT NOT NULL,
    subject TEXT NOT NULL,
    coverage TEXT NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0 CHECK(requests >= 0),
    PRIMARY KEY(day,source,release,asset)
) WITHOUT ROWID;

-- Additive migration. Keep every existing daily total unchanged. No visitor IDs.
-- received_at is UTC at receipt. committed_at uses database time so paged reports
-- have one immutable cutoff even when an earlier request is slow to be written.
CREATE TABLE IF NOT EXISTS download_source_second (
    received_at TEXT NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('website','legacy','readme')),
    release TEXT NOT NULL,
    asset TEXT NOT NULL,
    committed_at TEXT NOT NULL,
    requests INTEGER NOT NULL CHECK(requests > 0),
    PRIMARY KEY(received_at,source,release,asset,committed_at)
) WITHOUT ROWID;

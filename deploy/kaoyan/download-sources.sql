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

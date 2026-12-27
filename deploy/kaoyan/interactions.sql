-- Dedicated INTERACTIONS_DB. Do not run on DOWNLOAD_SOURCES_DB or production
-- during local review. Resource ids are the published download slots.
CREATE TABLE IF NOT EXISTS interaction_likes (
    resource_id TEXT NOT NULL,
    voter_id TEXT NOT NULL,
    PRIMARY KEY (resource_id, voter_id)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS interaction_like_counts (
    resource_id TEXT PRIMARY KEY,
    likes INTEGER NOT NULL CHECK (likes >= 0)
) WITHOUT ROWID;

-- INSERT OR IGNORE / DELETE are idempotent; triggers execute only when a
-- unique vote actually changes, in the same SQLite transaction.
CREATE TRIGGER IF NOT EXISTS interaction_likes_insert
AFTER INSERT ON interaction_likes
BEGIN
    INSERT INTO interaction_like_counts(resource_id,likes)
    VALUES(NEW.resource_id,1)
    ON CONFLICT(resource_id) DO UPDATE SET likes=likes+1;
END;

CREATE TRIGGER IF NOT EXISTS interaction_likes_delete
AFTER DELETE ON interaction_likes
BEGIN
    UPDATE interaction_like_counts SET likes=likes-1 WHERE resource_id=OLD.resource_id;
END;

-- Short-lived HMAC rate-limit buckets (never raw IP addresses or cookies).
CREATE TABLE IF NOT EXISTS interaction_like_limits (
    bucket TEXT NOT NULL,
    window_start INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    requests INTEGER NOT NULL CHECK (requests > 0),
    PRIMARY KEY (bucket,window_start)
);
CREATE INDEX IF NOT EXISTS interaction_like_limits_expiry ON interaction_like_limits(expires_at);

-- Separate LOCAL or dedicated INTERACTIONS_DB only; never the analytics database.
CREATE TABLE IF NOT EXISTS interaction_sessions (
  token_hash TEXT PRIMARY KEY, realm TEXT NOT NULL,
  user_id TEXT NOT NULL, login TEXT NOT NULL,
  csrf_token TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS interaction_sessions_expires ON interaction_sessions(expires_at);
CREATE TABLE IF NOT EXISTS interaction_oauth_state (
  state_hash TEXT PRIMARY KEY, verifier TEXT NOT NULL, return_path TEXT NOT NULL,
  expires_at INTEGER NOT NULL, realm TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS interaction_oauth_state_expires ON interaction_oauth_state(expires_at);
CREATE TABLE IF NOT EXISTS comments (
  id TEXT PRIMARY KEY,
  resource_id TEXT NOT NULL,
  parent_id TEXT,
  user_id TEXT NOT NULL,
  user_login TEXT NOT NULL,
  body TEXT NOT NULL,
  version_json TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('question','correction','feedback','other')),
  exam_year INTEGER CHECK (exam_year BETWEEN 1900 AND 2199),
  question TEXT,
  status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published','hidden','deleted')),
  hidden_on_delete INTEGER NOT NULL DEFAULT 0 CHECK (hidden_on_delete IN (0,1)),
  pinned INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0,1)),
  resolved INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0,1)),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(resource_id,id),
  FOREIGN KEY (resource_id,parent_id) REFERENCES comments(resource_id,id)
);
CREATE INDEX IF NOT EXISTS comments_listing ON comments(resource_id,parent_id,status,pinned DESC,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS comments_summary ON comments(resource_id,status);
CREATE TABLE IF NOT EXISTS interaction_comment_reports (
  comment_id TEXT NOT NULL REFERENCES comments(id),
  reporter_id TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY(comment_id,reporter_id)
);
CREATE INDEX IF NOT EXISTS interaction_comment_reports_comment ON interaction_comment_reports(comment_id);
CREATE TABLE IF NOT EXISTS interaction_comment_rate (
  actor_id TEXT NOT NULL, bucket INTEGER NOT NULL, window_seconds INTEGER NOT NULL,
  attempts INTEGER NOT NULL, PRIMARY KEY (actor_id,bucket,window_seconds)
);

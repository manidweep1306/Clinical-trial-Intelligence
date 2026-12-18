CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS studies (
    nct_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    sponsor TEXT NOT NULL,
    phase TEXT NOT NULL,
    status TEXT NOT NULL,
    conditions TEXT[] NOT NULL,
    interventions TEXT[] NOT NULL,
    primary_outcome TEXT NOT NULL,
    secondary_outcomes TEXT[] NOT NULL,
    start_date TEXT NOT NULL,
    completion_date TEXT NOT NULL,
    results_posted BOOLEAN NOT NULL,
    enrollment INTEGER NOT NULL,
    gcs_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    nct_id TEXT NOT NULL REFERENCES studies (nct_id) ON DELETE CASCADE,
    chunk_text TEXT NOT NULL,
    embedding vector(1536) NOT NULL,
    chunk_index INTEGER NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodes (
    episode_id TEXT PRIMARY KEY,
    agent_name TEXT NOT NULL,
    nct_id TEXT,
    content TEXT NOT NULL,
    outcome TEXT,
    embedding vector(1536) NOT NULL,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS procedures (
    procedure_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_name TEXT NOT NULL,
    rule_text TEXT NOT NULL,
    rule_type TEXT NOT NULL DEFAULT 'learned',
    source TEXT NOT NULL DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT procedures_agent_rule_unique
        UNIQUE (agent_name, rule_text, rule_type, source)
);

CREATE TABLE IF NOT EXISTS sponsor_profiles (
    sponsor TEXT PRIMARY KEY,
    credibility_score DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    total_studies INTEGER NOT NULL DEFAULT 0,
    results_posted INTEGER NOT NULL DEFAULT 0,
    results_missing INTEGER NOT NULL DEFAULT 0,
    broken_promises INTEGER NOT NULL DEFAULT 0,
    avg_delay_days DOUBLE PRECISION NOT NULL DEFAULT 0,
    last_updated TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS signals (
    signal_id TEXT PRIMARY KEY,
    nct_id TEXT NOT NULL,
    agent TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('approved', 'pending', 'rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hitl_reviews (
    review_id TEXT PRIMARY KEY,
    signal_id TEXT NOT NULL REFERENCES signals (signal_id) ON DELETE CASCADE,
    decision TEXT NOT NULL CHECK (decision IN ('pending', 'approve', 'reject', 'edit')),
    reviewer TEXT,
    rejection_reason TEXT,
    edit_summary TEXT,
    reviewed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_episodes_embedding_hnsw
    ON episodes USING hnsw (embedding vector_cosine_ops);

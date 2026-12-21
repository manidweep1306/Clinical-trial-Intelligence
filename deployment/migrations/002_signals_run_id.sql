-- Add the optional run_id to signals.
-- The API writes the analysis run_id on every new signal, so repeated runs
-- on the same study show as separate batches in the Signals Registry.
-- Safe to run more than once.

ALTER TABLE signals ADD COLUMN IF NOT EXISTS run_id TEXT;

CREATE INDEX IF NOT EXISTS idx_signals_run_id ON signals (run_id);
CREATE INDEX IF NOT EXISTS idx_signals_nct_id ON signals (nct_id);

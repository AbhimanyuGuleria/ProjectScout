-- Required PostgreSQL extensions for ProjectScout.
-- Runs once when the Docker volume is first initialized.
-- UUID generation uses PostgreSQL's built-in gen_random_uuid().
CREATE EXTENSION IF NOT EXISTS vector;

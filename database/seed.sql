-- Dedalo — demo users for development and tests. Valid for MySQL and SQLite.
-- Run after the migrations (python migrate.py) on the same database:
--   mysql --default-character-set=utf8mb4 dedalo < database/seed.sql
--
-- Explicit ids keep the data deterministic: the pytest suite relies on them.
-- The desktop app never loads this file (no demo credentials in the installer).
-- Registry and problems for trying the app: database/sample_registry.csv and
-- sample_problems.csv, loaded from the Anagrafica and Knowledge base pages (or by the
-- first-start setup of the desktop app).
--
-- Demo credentials (development only):
--   expert_demo   / expert123
--   operator_demo / operator123

INSERT INTO users (id, username, password_hash, role) VALUES
    (1, 'expert_demo',   '$2b$12$Ufrmq0TLW3un3cjpJI1EgOWXjkNcoXIQkn2iW2J1rZV1QcpUBam02', 'expert'),
    (2, 'operator_demo', '$2b$12$OYQxnobvq0uEZTbtolJBmOXE7HVK82PCdwCbqRbCjCRqXqutt2DHm', 'operator');

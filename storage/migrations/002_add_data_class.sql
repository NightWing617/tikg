-- Schema v1.1 — add data_class, schema_version, needs_reindex
-- NOTE: data_class column already present in 001_initial.sql for fresh installs.
-- This migration is a no-op on fresh installs and a safe upgrade for v1.0 installs.
UPDATE fragments SET schema_version = '1.1' WHERE schema_version = '1.0';

INSERT OR IGNORE INTO schema_migrations (version, description)
VALUES ('1.1', 'Added data_class, schema_version, needs_reindex to fragments');

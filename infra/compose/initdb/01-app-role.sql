-- Local development only: runtime role used by the API.
-- Mirrors the k3s init script, which reads the password from a Secret.
CREATE ROLE secondbrain_app LOGIN PASSWORD 'secondbrain_app' NOSUPERUSER NOBYPASSRLS;

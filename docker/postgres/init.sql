-- Local Docker credentials. Change them together with the values in compose.yaml
-- before using this setup outside development/demo environments.
CREATE ROLE ab_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD 'agentic_buy_app';
CREATE ROLE ab_vault LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD 'agentic_buy_vault';

REVOKE ALL ON DATABASE agentic_buy FROM PUBLIC;
GRANT CONNECT ON DATABASE agentic_buy TO ab_admin, ab_app, ab_vault;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO ab_admin;

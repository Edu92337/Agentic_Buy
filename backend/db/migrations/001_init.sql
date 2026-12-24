-- Agentic Buy — initial schema. Run as the owner role (ab_admin) via `python -m db.migrate`.
-- Every user-scoped table has Row-Level Security keyed by the per-transaction setting app.user_id.
-- The app roles (ab_app, ab_vault) are NOSUPERUSER NOBYPASSRLS and do not own any table, so RLS
-- always applies to them. Pre-authentication lookups go through narrow SECURITY DEFINER functions.


CREATE OR REPLACE FUNCTION app_current_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT NULLIF(current_setting('app.user_id', true), '')::uuid
$$;

-- ---------------------------------------------------------------- identity
CREATE TABLE users (
  id            uuid PRIMARY KEY,
  email         text NOT NULL UNIQUE CHECK (email = lower(email) AND length(email) <= 254),
  password_hash text,                       -- Argon2id (argon2-cffi), NULL for passkey-only users
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE webauthn_credentials (
  id           bytea PRIMARY KEY,           -- credential id
  user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  public_key   bytea NOT NULL,              -- COSE public key
  sign_count   bigint NOT NULL DEFAULT 0,
  transports   text[] NOT NULL DEFAULT '{}',
  created_at   timestamptz NOT NULL DEFAULT now(),
  last_used_at timestamptz
);
CREATE INDEX ON webauthn_credentials(user_id);

CREATE TABLE auth_sessions (
  token_hash       bytea PRIMARY KEY,       -- SHA-256 of the 256-bit cookie token; raw token never stored
  user_id          uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at       timestamptz NOT NULL DEFAULT now(),
  expires_at       timestamptz NOT NULL,
  last_webauthn_at timestamptz,
  revoked          boolean NOT NULL DEFAULT false
);
CREATE INDEX ON auth_sessions(user_id);

-- ---------------------------------------------------------------- agent
CREATE TABLE chat_sessions (
  id         text PRIMARY KEY,
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  phase      text NOT NULL DEFAULT 'discover' CHECK (phase IN ('discover','cart','checkout','pay','done')),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON chat_sessions(user_id);

CREATE TABLE checkout_intents (
  id          text PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  session_id  text NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
  intent_hash text NOT NULL UNIQUE CHECK (intent_hash ~ '^[0-9a-f]{64}$'),
  canonical   text NOT NULL,                -- canonical JSON that was hashed (no PII: refs and masks only)
  status      text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','consumed','expired','failed')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL
);
CREATE INDEX ON checkout_intents(user_id);

CREATE TABLE orders (
  id          text PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  intent_id   text NOT NULL REFERENCES checkout_intents(id),
  merchant    text NOT NULL,
  domain      text NOT NULL,
  title       text NOT NULL,
  total_cents integer NOT NULL CHECK (total_cents >= 0),
  eta         text NOT NULL,
  audit_hash  text NOT NULL,
  card_last4  text NOT NULL CHECK (card_last4 ~ '^[0-9]{4}$'),
  status      text NOT NULL DEFAULT 'confirmed',
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON orders(user_id);

CREATE TABLE memory_items (
  id         text PRIMARY KEY,
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind       text NOT NULL CHECK (kind IN ('shoe_size','clothing_size','preferred_brand','avoid_store','budget_cents')),
  value      text NOT NULL CHECK (length(value) <= 64),
  source     text NOT NULL CHECK (source = 'user_turn'),
  message_id text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON memory_items(user_id);

CREATE TABLE user_policies (
  user_id            uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  per_purchase_cents integer NOT NULL DEFAULT 50000 CHECK (per_purchase_cents BETWEEN 0 AND 10000000),
  daily_cents        integer NOT NULL DEFAULT 100000 CHECK (daily_cents BETWEEN 0 AND 10000000),
  min_trust_score    integer NOT NULL DEFAULT 60 CHECK (min_trust_score BETWEEN 0 AND 100),
  min_domain_age_days integer NOT NULL DEFAULT 90 CHECK (min_domain_age_days BETWEEN 0 AND 36500),
  max_price_drift_bps integer NOT NULL DEFAULT 0 CHECK (max_price_drift_bps BETWEEN 0 AND 2000),
  updated_at         timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------- audit (append-only, hash chain per user)
CREATE TABLE audit_log (
  id         bigserial PRIMARY KEY,
  user_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  ts         bigint NOT NULL,               -- epoch ms
  event_type text NOT NULL,
  payload    jsonb NOT NULL,                -- refs, masks and hashes only
  prev_hash  text NOT NULL CHECK (prev_hash ~ '^[0-9a-f]{64}$'),
  hash       text NOT NULL UNIQUE CHECK (hash ~ '^[0-9a-f]{64}$')
);
CREATE INDEX ON audit_log(user_id, id);

CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only';
END $$;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
  FOR EACH STATEMENT EXECUTE FUNCTION audit_log_immutable();

-- ---------------------------------------------------------------- RLS
ALTER TABLE users                ENABLE ROW LEVEL SECURITY;
ALTER TABLE webauthn_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth_sessions        ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_sessions        ENABLE ROW LEVEL SECURITY;
ALTER TABLE checkout_intents     ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders               ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_items         ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_policies        ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log            ENABLE ROW LEVEL SECURITY;

CREATE POLICY users_self ON users USING (id = app_current_user_id()) WITH CHECK (id = app_current_user_id());
CREATE POLICY own_rows ON webauthn_credentials USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON auth_sessions        USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON chat_sessions        USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON checkout_intents     USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON orders               USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON memory_items         USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON user_policies        USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON audit_log            USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());

-- ---------------------------------------------------------------- pre-auth lookups (narrow, SECURITY DEFINER)
CREATE OR REPLACE FUNCTION auth_find_user_by_email(p_email text)
RETURNS TABLE (id uuid, password_hash text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT u.id, u.password_hash FROM users u WHERE u.email = lower(p_email)
$$;

CREATE OR REPLACE FUNCTION auth_find_credential_owner(p_cred_id bytea)
RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT c.user_id FROM webauthn_credentials c WHERE c.id = p_cred_id
$$;

CREATE OR REPLACE FUNCTION auth_session_lookup(p_token_hash bytea)
RETURNS TABLE (user_id uuid, expires_at timestamptz, last_webauthn_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT s.user_id, s.expires_at, s.last_webauthn_at FROM auth_sessions s
  WHERE s.token_hash = p_token_hash AND NOT s.revoked AND s.expires_at > now()
$$;

REVOKE ALL ON FUNCTION auth_find_user_by_email(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_find_credential_owner(bytea) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_session_lookup(bytea) FROM PUBLIC;

-- ---------------------------------------------------------------- vault schema (only ab_vault may touch it)
CREATE SCHEMA vault;

CREATE TABLE vault.user_keys (
  user_id     uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  wrapped_dek bytea NOT NULL,               -- DEK encrypted under the KEK (Kms.wrap)
  kek_id      text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE vault.records (
  id          text PRIMARY KEY,             -- the opaque part of vault://addr/<id> or vault://card/<id>
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  record_type text NOT NULL CHECK (record_type IN ('addr','card')),
  nonce       bytea NOT NULL,
  ciphertext  bytea NOT NULL,               -- AES-256-GCM(DEK, plaintext, AAD=user_id|record_type|id)
  blind_index bytea NOT NULL,               -- HMAC-SHA256(index_key, normalized value)
  label       text NOT NULL,
  masked      text NOT NULL,                -- display-safe mask, computed at write time
  meta        jsonb NOT NULL DEFAULT '{}',  -- non-sensitive (network, last4)
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, record_type, blind_index)
);
CREATE INDEX ON vault.records(user_id);

CREATE TABLE vault.used_intents (
  intent_hash text PRIMARY KEY,
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  card_id     text,
  used_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE vault.issued_cards (
  card_id     text PRIMARY KEY,             -- issuer id only; the PAN is never stored
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  intent_hash text NOT NULL REFERENCES vault.used_intents(intent_hash),
  network     text NOT NULL,
  last4       text NOT NULL CHECK (last4 ~ '^[0-9]{4}$'),
  created_at  timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE vault.issued_cards ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON vault.issued_cards USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
ALTER TABLE vault.user_keys    ENABLE ROW LEVEL SECURITY;
ALTER TABLE vault.records      ENABLE ROW LEVEL SECURITY;
ALTER TABLE vault.used_intents ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON vault.user_keys    USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON vault.records      USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());
CREATE POLICY own_rows ON vault.used_intents USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());

-- ---------------------------------------------------------------- grants (least privilege)
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA vault FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO ab_app, ab_vault;
GRANT SELECT, INSERT, UPDATE ON users, webauthn_credentials, auth_sessions, chat_sessions,
  checkout_intents, orders, user_policies TO ab_app;
GRANT SELECT, INSERT, DELETE ON memory_items TO ab_app;
GRANT SELECT, INSERT ON audit_log TO ab_app;           -- no UPDATE/DELETE: append-only
GRANT USAGE ON SEQUENCE audit_log_id_seq TO ab_app;
GRANT EXECUTE ON FUNCTION auth_find_user_by_email(text), auth_find_credential_owner(bytea),
  auth_session_lookup(bytea), app_current_user_id() TO ab_app;

GRANT USAGE ON SCHEMA vault TO ab_vault;
GRANT SELECT, INSERT ON vault.user_keys, vault.used_intents, vault.issued_cards TO ab_vault;
GRANT SELECT, INSERT, DELETE ON vault.records TO ab_vault;
GRANT SELECT ON webauthn_credentials TO ab_vault;       -- verifies passkey assertions independently
GRANT SELECT ON checkout_intents TO ab_vault;           -- cross-checks the intent the api stored
GRANT EXECUTE ON FUNCTION app_current_user_id() TO ab_vault;

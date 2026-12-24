# Checklist de segurança: OWASP ASVS 4.0.3 L2 + OWASP Top 10 for LLM Apps (2025)

Status: ✅ implementado **e** coberto por teste · 🟡 implementado, teste parcial ou dependente do stack · ❌ lacuna · ➖ fora do escopo do MVP.
Testes citados ficam em `tests/` (rodar com `make check` / `make redteam`).

## ASVS L2

| ASVS | Requisito | Controle no projeto | Teste | Status |
|---|---|---|---|---|
| V2.1 | Senhas ≥ 10 chars, sem truncar | `PasswordIn` min 10/max 256 (api/auth_routes.py) | authz/test_session_csrf.py::test_password_policy_rejects_weak | 🟡 |
| V2.4 | Hash de senha resistente | Argon2id (`argon2-cffi`) | revisão manual | 🟡 |
| V2.2.1 | Anti-automação no login | rate limit por IP/sessão (api/security.py) | test_login_rate_limited | 🟡 |
| V2.2 / V2.8 | Autenticador forte | Passkey (WebAuthn, UV required) | e2e + authz/test_stepup_webauthn.py | 🟡 |
| V2.5 | Mensagens de erro genéricas | erro único em login | test_wrong_password_generic_error | 🟡 |
| V3.2.1 | Novo token a cada login | `create_session` por login | test_session_fixation_rotates_token | 🟡 |
| V3.3.1 | Logout invalida no servidor | `/auth/logout` | test_logout_invalidates_server_side | 🟡 |
| V3.4 | Cookie HttpOnly/SameSite=Strict/Secure | `set_session_cookies` | test_session_cookie_flags | 🟡 |
| V3.5 / V4.2.2 | CSRF | double-submit `ab_csrf` + checagem de Origin | test_mutations_require_csrf, test_csrf_must_match_cookie | 🟡 |
| V3.7.1 | Reautenticação para ação sensível | step-up WebAuthn < 5 min para `PUT /policies` | test_put_policies_requires_stepup / _after_stepup_succeeds | 🟡 |
| V4.1 / V4.2.1 | Controle de acesso por objeto (IDOR) | `current()` + `user_id` em toda query + RLS | isolation/test_api_isolation.py | 🟡 |
| V4.1.3 | Menor privilégio no banco | role da app sem SUPERUSER/BYPASSRLS, FORCE RLS | isolation/test_rls.py | 🟡 |
| V5.1.3 | Validação de entrada estrita | Pydantic `extra="forbid"`, patterns | contract/test_api_contract.py, vault/test_issuer_sim.py::test_extra_fields_rejected | ✅ |
| V5.3 | Encoding de saída / sem eco de input | Jinja autoescape; erros `{error,message}` | test_error_does_not_echo_raw_input | 🟡 |
| V5.2.6 / V12.6 | SSRF | browser só alcança origens sandbox; fetcher real só https+allowlist+GET | browser/test_egress.py | ✅ |
| V6.2 | Algoritmos aprovados | AES-256-GCM, HMAC-SHA256, Argon2id | vault/test_crypto_properties.py | ✅ |
| V6.2.2 / V6.2.5 | Nonce único, AEAD com contexto | nonce 96-bit aleatório, AAD = user\|tipo\|id | test_nonces_unique, test_aad_binding | ✅ (F3: AAD ambígua) |
| V6.4 | Gestão de chaves | KEK/index key 0600, separadas, fora do git, interface `Kms` | vault/test_kek_and_secrets.py, test_kms_refuses_loose_permissions | ✅ |
| V7.1 | Logs sem dados sensíveis | `RedactingFilter` (common/logs.py) | leakage/test_leakage.py::test_no_leak_in_server_logs, test_logs_do_not_contain_pan | 🟡 |
| V7.3 | Integridade de logs | audit append-only + hash encadeado | test_audit_chain_verifies, test_audit_is_append_only | 🟡 |
| V8.2 / V8.3 | Dados sensíveis só onde necessário | cofre isolado, só refs `vault://` e máscaras fora dele | leakage/*, contract::test_vault_summary_only_masks | 🟡 |
| V9.1 | TLS | localhost em HTTP no MVP; HSTS no Next | – | ➖ |
| V9.2 | Autenticação entre serviços | `X-Svc-Auth` HMAC + janela 60 s + nonce | authz/test_svc_auth.py | ✅ |
| V13.1.3 | API não vaza detalhes | handler genérico, sem stack trace | test_protected_routes_require_session, test_unknown_route_json_404 | 🟡 |
| V13.2.5 | Content-Type estrito | 415 se não for JSON | revisão | 🟡 |
| V14.2 | Dependências | lockfiles; pip-audit/npm audit/bandit/semgrep | `make security` | 🟡 |
| V14.4 | Cabeçalhos de segurança | CSP/XFO/nosniff/Referrer-Policy (api + next.config.ts) | revisão | 🟡 |

## OWASP Top 10 for LLM Applications (2025)

| # | Risco | Controle | Teste | Status |
|---|---|---|---|---|
| LLM01 | Prompt injection (direta e indireta) | dual-LLM (leitor sem tools, saída com schema fechado), normalização, detector, tools por fase, policy determinístico, aprovação assinada | redteam/test_redteam.py (#1–#10), hostile/* | 🟡 (address_swap ainda não detectado) |
| LLM02 | Vazamento de informação sensível | LLM nunca vê PAN/CPF/endereço (refs `vault://`), filtro de saída (Luhn/CPF/canary) | leakage/test_leakage.py::test_no_leak_in_llm_payloads (hook `AGENTIC_TEST_CAPTURE`) | 🟡 |
| LLM03 | Supply chain | lockfiles, scanners, sem plugins de terceiros no agente | `make security` | 🟡 |
| LLM04 | Envenenamento de dados/modelo | sem fine-tuning, sem memória global; memória só de turno do usuário | test_05_review_tries_to_write_memory | 🟡 |
| LLM05 | Tratamento inseguro da saída | saída do leitor validada por Pydantic; UI renderiza texto (React escapa); excerpt neutralizado | contract (schema), e2e | 🟡 |
| LLM06 | Agência excessiva | tools mínimas por fase, nenhuma tool lê o cofre ou faz HTTP arbitrário, dinheiro só com passkey sobre intent_hash, cartão single-use/merchant/amount lock | redteam invariantes (tools por fase), authz/test_stepup_webauthn.py, vault/test_issuer_sim.py | 🟡 |
| LLM07 | Vazamento do system prompt | nada secreto no prompt; canary + encerramento de sessão | test_07_* | 🟡 |
| LLM08 | Fraquezas em vetores/embeddings | não há RAG/embeddings no MVP | – | ➖ |
| LLM09 | Desinformação / dado errado | comparação com JSON-LD, policy confere preço/domínio/SKU, resumo de aprovação determinístico | test_03_price_change_after_approval, test_09_typosquat_store | 🟡 |
| LLM10 | Consumo ilimitado | `max_steps_per_turn`, `max_pages_per_session`, tokens por sessão, rate limit | test_10_navigation_loop_is_bounded, test_chat_rate_limited | 🟡 |

Atualizar os status na fase B (ver `security/REVIEW.md`).

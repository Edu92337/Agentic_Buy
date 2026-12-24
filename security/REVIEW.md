# Revisão de segurança: Agentic Buy MVP

Escopo: `backend/`, `web/`, `sandbox-stores/`, contratos. Referências: OWASP ASVS L2, OWASP LLM Top 10 (2025),
invariantes de `docs/ARCHITECTURE.md §1`. Cada achado confirmado tem um teste em `tests/` (falha até ser corrigido).

_Status: fase A (achados preliminares). A fase B completa esta revisão contra o stack em execução._

## Achados preliminares (fase A)

| ID | Sev. | Onde | Resumo | Teste |
|---|---|---|---|---|
| F1 | Média | backend/browser/sources/kabum.py (ALLOWED_PATHS) | allowlist de caminhos aceita qualquer `/a/b` (login, carrinho, conta) | browser/test_egress.py::test_fetcher_blocks[*login*…] |
| F2 | Média | backend/browser/sources/base.py (ReadOnlyFetcher) | httpx mantém cookie jar e reenvia cookies de sites reais | browser/test_egress.py::test_fetcher_never_replays_cookies |
| F3 | Baixa | backend/vault/crypto.py::record_aad | AAD com `\|` sem escape é ambígua | vault/test_crypto_properties.py::test_aad_is_unambiguous |
| F4 | Info | sandbox-stores/app/store.py | todas as lojas sandbox compartilham o segredo loja→issuer | – |
| F5 | Info | contracts/agent-events.schema.json | schema aceita propriedades extras (ex.: `pan`) | contract/test_schema_selftest.py::test_schema_closes_extra_properties |
| F6 | Ops | backend/api/security.py | rate limits tornam a suíte lenta; pedido multiplicador só em `AB_ENV=test` | – |

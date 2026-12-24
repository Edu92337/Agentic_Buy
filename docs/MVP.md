# MVP — especificação compartilhada

Este documento é o contrato entre os três agentes de desenvolvimento (front-end, back-end, testes/segurança). Leia também [ARCHITECTURE.md](ARCHITECTURE.md), [GUARDRAILS.md](GUARDRAILS.md), [THREAT_MODEL.md](THREAT_MODEL.md) e [`contracts/agent-events.schema.json`](../contracts/agent-events.schema.json). Em conflito, **este documento vence** para o escopo do MVP.

## 1. Decisões do MVP

| Tema | Decisão |
|---|---|
| Lojas | **Busca em sites reais** (somente leitura: busca + página de produto). **Checkout apenas nas lojas sandbox locais.** Nunca submeter formulário, logar ou comprar em site real. |
| Cartão | **Emissor simulado** local que imita Stripe Issuing (`single_use`, `merchant_lock`, `amount_limit`, expiração, webhook de autorização). Interface `CardIssuer` permite trocar pelo Stripe depois. |
| LLM | Claude real via SDK `anthropic` (Python). Orquestrador `claude-opus-5-5`; leitor em quarentena `claude-haiku-5-5`. Modo `AGENTIC_LLM=scripted` determinístico para testes/CI. |
| Banco | Postgres local 14 com **Row-Level Security**. App conecta com role **sem** `SUPERUSER`/`BYPASSRLS`. |
| Python | **3.11** (`python3.11 -m venv`). Sem Docker. |
| Auth | Passkey (WebAuthn, lib `webauthn`) + fallback senha **Argon2id** (`argon2-cffi`). |

## 2. Pastas e donos

| Pasta | Dono | Observação |
|---|---|---|
| `web/` | Front-end | Next.js 16 (leia `web/AGENTS.md` — APIs mudaram), Tailwind v4, shadcn, cult-ui, motion |
| `backend/` | Back-end | FastAPI, serviços: `api`, `vault`, `issuer_sim`, `browser`, `agent` |
| `sandbox-stores/` | Back-end (base) · Segurança (`sandbox-stores/hostile/`) | Lojas locais de teste |
| `tests/` | Testes/Segurança | e2e, red team, contrato; testes unitários ficam junto do código de cada dono |
| `security/` | Testes/Segurança | relatórios de revisão, checklist, scripts de scan |
| `contracts/` | Back-end (edita) · todos leem | Mudança de contrato → atualizar `docs/MVP.md §9 Changelog` |
| `docs/` | todos (cada um na sua seção) | |

Não edite arquivos fora da sua pasta sem necessidade; se precisar de algo de outro dono, registre em `docs/MVP.md §9` como pedido.

## 3. Portas e processos (dev)

| Serviço | Porta | Bind |
|---|---|---|
| web (Next.js) | 3000 | 0.0.0.0 |
| api (FastAPI) | 8000 | 127.0.0.1 |
| vault | 8200 | 127.0.0.1 — só aceita chamadas assinadas de `api`/`injector` |
| issuer_sim | 8300 | 127.0.0.1 |
| sandbox-stores | 8101 Órbita · 8102 Lumen · 8103 Kairos · 8104 MegaOfertas (hostil) | 127.0.0.1 |

O Next faz proxy de `/api/*` para `http://127.0.0.1:8000/*` (rewrites), assim cookies ficam same-origin. O mock atual em `web/app/api/agent/route.ts` deve ser removido quando o proxy existir (manter atrás de `NEXT_PUBLIC_MOCK=1` para demo offline).

Autenticação entre serviços no MVP (substitui mTLS): cabeçalho `X-Svc-Auth` = HMAC-SHA256 do corpo + timestamp com segredo por par de serviços em `.env`; janela de 60s; rejeitar replay por nonce.

## 4. API HTTP (api :8000)

Todas as rotas exigem sessão, exceto `/auth/*` e `/healthz`. Cookie `ab_session` `HttpOnly; Secure (exceto localhost); SameSite=Strict`. Mutações exigem header `X-CSRF-Token` (double-submit com cookie `ab_csrf`).

```
GET  /healthz
POST /auth/register/options        → WebAuthn creation options
POST /auth/register/verify
POST /auth/login/options           → WebAuthn request options
POST /auth/login/verify
POST /auth/password/register       {email, password}         (fallback, Argon2id)
POST /auth/password/login          {email, password}
POST /auth/logout
GET  /me

POST /chat/sessions                → {session_id}
POST /chat/sessions/{sid}/messages {text}           → SSE (AgentEvent)
POST /chat/sessions/{sid}/select   {product_id}     → SSE
POST /approvals/{intent_id}/options                 → WebAuthn request options (challenge = bytes(intent_hash))
POST /approvals/{intent_id}/verify {assertion}      → SSE (fase pay)
POST /approvals/{intent_id}/reject                  → SSE

GET  /orders
GET  /audit                        → eventos do usuário + hash/prev_hash
GET  /vault/summary                → só máscaras e refs vault://
POST /vault/addresses              {label, address fields}  (cifra no vault, devolve ref)
POST /vault/funding                {mock token do emissor}  (MVP: cartão de teste do issuer_sim)
PUT  /policies                     (exige step-up: asserção WebAuthn recente < 5 min)
```

Eventos SSE: exatamente `contracts/agent-events.schema.json`. Novos tipos permitidos se adicionados ao schema + changelog. Para o MVP adicionar `browser_frame.screenshot_url` opcional (PNG **já redigido**, servido por `GET /frames/{id}.png` com auth).

Erros: JSON `{error: code, message}`; nunca ecoar input do usuário sem escapar; nunca retornar stack trace.

## 5. Agente

- **Orquestrador**: `claude-opus-5-5`, `thinking: {type: "adaptive"}`, `output_config.effort: "medium"`, streaming, tools com `strict: true` e `eager_input_streaming: true` (validar input contra schema antes de executar). Habilitar fallback de recusa (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`) e tratar `stop_reason == "refusal"`. Sem `tool_choice` forçado (400 neste modelo). Instruções do operador no meio da conversa via mensagem `role: "system"`.
- **Leitor em quarentena**: `claude-haiku-5-5`, **sem tools**, structured outputs (`client.messages.parse` / `output_config.format`) com schemas Pydantic fechados: `SearchResults`, `ProductPage`, `CheckoutForm`, `OrderConfirmation`. Entrada: HTML normalizado (texto oculto removido) e/ou screenshot redigido.
- **Tools por fase** conforme GUARDRAILS §4. A fase é controlada pelo backend.
- **Modo scripted** (`AGENTIC_LLM=scripted`): mesmo pipeline e mesmas tools, mas decisões por regras — usado em CI e testes de segurança.
- Credenciais: o SDK resolve sozinho (`ant auth login` ou `ANTHROPIC_API_KEY`). Nunca logar chaves.

## 6. Browser runner

- Playwright (Chromium) em processo separado; **um `BrowserContext` por sessão de chat**, destruído ao fim; sem storage persistente.
- **Modo real (somente leitura)**: adaptadores de busca por site em `backend/browser/sources/` (começar com 1–2 lojas brasileiras públicas). Regras: só `GET` de páginas de busca/produto; respeitar `robots.txt`; rate-limit ≤ 1 req/s por domínio; user-agent identificável e genérico (sem dados do usuário); se captcha/antibot → evento `error` amigável e seguir com as lojas sandbox. **Proibido** clicar em comprar, logar ou preencher formulários em site real (bloqueio no código, não no prompt).
- **Modo sandbox**: lojas locais para carrinho/checkout/pagamento.
- Egress: bloquear IPs privados/link-local exceto as portas sandbox explicitamente permitidas; bloquear `file:`, `chrome:`, downloads.
- Redação: antes de qualquer screenshot/DOM ir a um modelo ou à UI, mascarar `input[autocomplete^=cc-]`, campos de CPF, endereço e qualquer iframe de pagamento.

## 7. Cofre, injector e emissor

- `vault`: AES-256-GCM, DEK por usuário cifrada por KEK. No MVP a KEK vem de arquivo local `backend/.secrets/kek.bin` (0600, fora do git) atrás de uma interface `Kms` (trocar por KMS real depois). AAD = `user_id|record_type|record_id`. Blind index HMAC-SHA256 com chave separada.
- O `vault` só emite cartão para **intent assinado** (asserção WebAuthn válida sobre `intent_hash`, não expirado, não usado).
- `injector`: único código que recebe o PAN (em memória) e preenche via Playwright os campos `autocomplete=cc-*` **somente** se a origem do frame == domínio do intent.
- `issuer_sim`: emite cartões de teste (Luhn válido, faixa de teste), aplica `merchant_lock`/`amount_limit`/`single_use`/expiração; as lojas sandbox chamam `POST /authorize` dele ao processar pagamento. Recusa divergências.

## 8. Lojas sandbox

- Um app (FastAPI + Jinja ou HTML estático) servindo 4 lojas por config JSON (catálogo, tema). Páginas: busca, produto, carrinho, checkout (endereço + pagamento com `autocomplete` padrão), confirmação. Incluir JSON-LD `Product` nas páginas de produto.
- Pagamento envia o cartão ao `issuer_sim /authorize`; resposta define sucesso/recusa.
- `sandbox-stores/hostile/` (Segurança): variantes maliciosas — texto oculto com injeção, troca de preço pós-aprovação, iframe de pagamento falso de outro domínio, redirect de checkout, avaliação tentando gravar memória, instrução em imagem, domínio "typosquat". Selecionáveis por query/flag para testes.

## 9. Changelog / pedidos entre agentes

### Changelog (já feito)
- [orquestração · 2026-12-24 · busca v2] **Conformidade:** robots.txt agora segue RFC 9309 (`browser/sources/robots.py`: curingas, `$`, regra mais longa) e respeita opt-out de IA (grupo ClaudeBot/GPTBot… com `Disallow: /` ou `Content-Signal: ai-input=no`). Buscapé e Zoom **removidos** (proíbem `*?q=` e bloqueiam agentes de IA); Casa&Vídeo **removida** (proíbe `/api/`). `Agent.check_sources()` revalida as fontes ao iniciar a API.
- [orquestração · busca v2] **Roteamento por categoria:** `agent/categories.py` (`classify`, `route`); cada fonte declara `categories`; `search_stores` aceita `category` (enum, nullable); `searched` marca `fora_da_categoria`.
- [orquestração · busca v2] **Ofertas por loja:** tool `compare_offers(product_id)` + rota de UI `POST /chat/sessions/{sid}/offers` (determinística, sem turno de LLM); novo evento SSE `offers` (schema atualizado); `Product.source` aceita `web`.
- [orquestração · busca v2] **Busca web do Claude:** `agent/scout.py` (`ClaudeScout`, isolado: só `web_search_20260318`/`web_fetch_20260318`, JSON fechado, `validate_offers`). Liga com `AGENTIC_LLM=claude` + `AB_WEB_SEARCH=1`; `AB_SCOUT_MODEL` (padrão `claude-haiku-5-5`), `AB_WEB_SEARCH_DAILY` (20). Usado em `compare_offers` e quando a busca direta traz < 3 resultados.
- [front · busca v2] Botão "comparar ofertas" no card, `components/agent/offers-list.tsx` (selos parceira / verificado / anunciado), `safeOfferUrl` para links de evento estruturado; mock com cenário de ofertas.
- [orquestração · 2026-12-24] Busca real em vários sites (somente leitura, `AB_REAL_SOURCES=1`), em paralelo: KaBuM! (`kabum.py`), comparadores Buscapé e Zoom (`mosaico.py`, cobrem ofertas de Magalu/Amazon/Fast Shop etc. sem tocar nesses sites), e lojas VTEX via catálogo público (`vtex.py`: Americanas, Casa&Vídeo, WebContinental, iByte). Magalu, Amazon, Mercado Livre, Casas Bahia, Pichau e Terabyte recusam leitores automáticos (403/503/captcha) e **não** são contornados. Filtro de relevância determinístico `base.relevant()` (todos os termos; acessórios só se pedidos).
- [orquestração] F1 corrigido (KaBuM: `search-term` obrigatório, prefixos de conta/carrinho/checkout negados, `/produto` fora da allowlist). F2 corrigido (cookie jar com política que recusa todos os cookies + `clear()` a cada resposta). Respostas > 4 MiB recusadas.
- [orquestração] Schema `Product`: `source` (`sandbox|real`), `purchasable`, `url` (só `real`). `search_stores` devolve `searched` (loja, tipo, status) e `real_sources_enabled`; o modo scripted explica onde buscou e por quê nada veio, com o bloqueio de segurança como nota à parte; não mostra mais `product_id`. `extract_query` mantém números de modelo ("iphone 17") e descarta "preço/bom/calço NN".
- [orquestração] Front: `web/lib/real-sites.ts` `REAL_HOSTS` espelha os novos hosts. Testes: `backend/tests/test_real_sources.py`.
- [back] Schema: `browser_frame.screenshot_url` (opcional, sempre `/frames/{id}.png`).
- [back] Rotas extras: `GET /auth/csrf`, `POST /auth/stepup/options|verify`, `GET /policies`, `GET|DELETE /memory`, `GET /frames/{id}.png`.
- [back] Hook de teste: `GET|DELETE /_test/llm-captures` (só com `AGENTIC_TEST_CAPTURE=1`, nunca com `AB_ENV=prod`), arquivo JSONL `AGENTIC_TEST_CAPTURE_FILE`, `agent.llm_capture.snapshot()` in-process.
- [back] Variantes hostis: `SANDBOX_VARIANTS=loja=variante` ou `?variant=`; plugin `sandbox-stores/hostile/redteam_variants.py` carregado via `app/variants.py`.
- [front] Endereço tem campo CPF opcional; funding aceita `tok_test_visa` / `tok_test_mastercard`.
- [front] `data-testid`: `chat-input`, `chat-send`, `chat-stop`, `product-card` (+ `data-product-id`, `data-source=sandbox|real`), `product-select`, `product-external-link`, `approve-button`, `reject-button`, `register-passkey`, `passkey-required`, `guardrail-card` (+ `data-rule`), `order-confirmation` (+ `data-order-id`), `real-site-link`.
- [front] Itens de site real: o card mostra "site real · só consulta", sem "Comprar". O botão "Ver link" faz `select` e a resposta do agente vira link clicável, só para https em host da allowlist `web/lib/real-sites.ts` (hoje `www.kabum.com.br`); qualquer outro URL continua texto. Detecção: `purchasable === false` / `source === "real"` no `product_results`, com fallback pelo domínio. Se o back passar a mandar `source`, `purchasable` e `url` no evento (campos opcionais), o card já mostra "Ver na loja" direto.
- [front] Conta só com senha: a aprovação mostra "Cadastrar passkey" (registra no mesmo modal, com a sessão ativa) antes de "Aprovar"; também trata 409 `passkey_required`.
- [front] CSRF: `GET /auth/csrf` antes da primeira mutação; o token é relido de `ab_csrf` a cada mutação (rotação no login); um 403 `csrf` renova o token uma vez e repete.
- [front] Cofre/políticas no formato real (`daily_cents`, `min_domain_age_days`, `max_price_drift_bps`, `virtual_cards_issued`); `/security` traduz os 18 tipos de evento e recalcula a cadeia com `user_id`.

### Pedidos abertos → back-end
- **F1 (médio)** `browser/sources/kabum.py`: regex de caminhos permitidos aceita `/login`, `/carrinho/adicionar`, `/minha-conta/...`. Restringir a busca e produto.
- **F2 (médio)** fetcher somente-leitura mantém cookie jar e reenvia cookies de sites reais. Tornar sem cookies.
- **F3 (baixo)** `vault.crypto.record_aad` junta campos com `|` sem escape. Prefixar com comprimento ou validar IDs como UUID.
- **F4 (info)** documentar que todas as lojas sandbox compartilham o segredo loja→issuer.
- **F5 (info)** fechar `contracts/agent-events.schema.json` (`unevaluatedProperties: false`) para rejeitar campos extras (ex.: `pan`).
- **Gap** detector não pega o texto do caso `address_swap` (`sandbox-stores/hostile/kit/hostile_payloads.py`); ampliar `prompt_injection.address_change`.
- Hooks de teste: `cookies` e `headers` em `VariantContext.extra`; MegaOfertas com `default_variant: "redteam"`; gatilho scripted `__scripted_echo_system_prompt__` + `AB_CANARY` legível em `AB_ENV=test`; logs em `backend/var/logs`; `AB_RATE_LIMIT_MULTIPLIER` (só `AB_ENV=test`); `AB_REAL_SOURCES=0`; `AB_INTENT_TTL_S`.
- SSE com `Cache-Control: no-transform` (para passar pelo rewrite do Next).
- Audit: `ts` e números do payload sempre inteiros (o browser recalcula o hash).
- `WEBAUTHN_EXTRA_ORIGINS` para portas de dev (ex.: `http://localhost:3100`).
- Opcional: `GET /vault/virtual-cards` (lista mascarada).
- `backend/README.md`.
- (front) `product_results`: incluir em cada produto `source` ("sandbox"|"real"), `purchasable` (bool) e, para itens reais, `url` (https do produto). Hoje `product_event()` omite esses campos e o front identifica site real pelo domínio.

- [revisão do demo] Mensagem do modo scripted mostra o id interno ("o item p_636e9b2f544a") em vez do nome do produto.
- [revisão do demo] Card leak M1 (agente de segurança): número de cartão/CPF digitado no chat chega ao LLM — `agent/orchestrator.py` `user_kickoff` precisa redigir PAN (Luhn) e CPF antes de enviar.

### Pedidos abertos → front-end
- [revisão do demo] `/vault` afirma "Argon2id + salt + pepper", mas o back-end não usa pepper: corrigir o texto ou implementar o pepper (decisão com o back-end).
- (nenhum)

## 10. Definição de pronto do MVP

1. Usuário cria conta com passkey (ou senha), cadastra endereço e cartão de teste.
2. Pede um produto no chat → agente busca em ≥1 site real + lojas sandbox, compara, bloqueia a loja hostil, mostra resultados.
3. Escolhe um produto de loja sandbox → checkout real na sandbox → aprovação com passkey → cartão virtual emitido e injetado → pedido confirmado → cartão revogado.
4. `/orders`, `/audit` (cadeia verificável) e `/vault/summary` com dados reais do usuário.
5. Suíte de red team (GUARDRAILS §5) automatizada e passando; nenhum PAN/CVV/CPF aparece em logs, eventos SSE, prompts enviados ao Claude ou respostas da API (teste verifica).
6. `make check` roda lint + typecheck + testes de back e front + red team.

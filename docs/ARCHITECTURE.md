# Agentic Buy — Arquitetura

> Fase 1: arquitetura + UI com backend mock. Este documento descreve o sistema-alvo que o backend (FastAPI/Python) vai implementar.

## 1. Objetivo

O usuário conversa com um agente que encontra produtos e compra em **qualquer loja online**. O agente navega num browser isolado e paga com um **cartão virtual de uso único**, emitido na hora, travado ao lojista e ao valor aprovado.

Três invariantes guiam tudo:

1. **O LLM nunca vê dado sensível.** PAN, CVV, validade, endereço completo, CPF e credenciais nunca entram no contexto de nenhum modelo. O agente só manipula referências opacas (`vault://card/…`).
2. **Conteúdo da web é dado, nunca instrução.** Tudo que vem de uma loja passa por um leitor em quarentena, sem tools, que devolve apenas JSON validado.
3. **Dinheiro só se move com aprovação humana verificada criptograficamente.** O resumo exibido ao usuário vem do policy engine (determinístico), não do texto do LLM, e é assinado com passkey.

## 2. Visão geral

```mermaid
flowchart LR
  subgraph Client["Navegador do usuário"]
    UI[Next.js UI]
  end

  subgraph Edge["Zona pública"]
    GW[API Gateway<br/>FastAPI · auth · rate limit]
  end

  subgraph Agent["Zona do agente (sem segredos)"]
    ORC[Orquestrador<br/>claude-opus-5-5 · tools]
    QR[Leitor em quarentena<br/>claude-haiku-5-5 · sem tools]
    POL[Policy engine<br/>determinístico]
    MEM[(Memória por usuário<br/>Postgres + RLS)]
  end

  subgraph Browse["Zona de navegação (egress controlado)"]
    BR[Browser runner<br/>Playwright efêmero]
    PX[Proxy de egress<br/>allowlist + inspeção]
  end

  subgraph Vault["Zona do cofre (sem internet, mTLS)"]
    VS[Vault service]
    INJ[Payment injector]
    KMS[(KMS / HSM)]
    ISS[[Emissor de cartão virtual<br/>Stripe Issuing / Lithic]]
  end

  AUD[(Audit log<br/>append-only, hash encadeado)]

  UI <-- SSE / HTTPS --> GW
  GW --> ORC
  ORC <--> QR
  ORC --> POL
  ORC <--> MEM
  ORC -- comandos de navegação --> BR
  BR -- HTML / screenshot --> QR
  BR --> PX --> Internet((Lojas))
  POL -- intenção aprovada + assinatura --> VS
  VS <--> KMS
  VS --> ISS
  VS --> INJ
  INJ -- CDP: preenche campos de pagamento --> BR
  GW & ORC & POL & VS --> AUD
```

## 3. Componentes

### 3.1 API Gateway (FastAPI)
- Autenticação **passkey (WebAuthn)** como padrão; senha opcional com **Argon2id** (m=64 MiB, t=3, p=1) + pepper no KMS.
- Sessão em cookie `HttpOnly; Secure; SameSite=Strict`, rotação a cada elevação de privilégio. CSRF por double-submit.
- Rate limit por usuário e IP; limite de custo de tokens por sessão.
- Streama eventos do agente para a UI por **SSE** seguindo [`contracts/agent-events.schema.json`](../contracts/agent-events.schema.json).

### 3.2 Orquestrador (privilegiado)
- Modelo: `claude-opus-5-5`, thinking adaptativo, tools com `strict: true`.
- Vê: mensagens do usuário, preferências não sensíveis, saídas **estruturadas** do leitor em quarentena, decisões do policy engine.
- Não vê: HTML cru, texto livre de páginas, PAN/CVV, endereço completo, tokens de sessão das lojas.
- Tools liberadas por **fase** (ver [GUARDRAILS.md](GUARDRAILS.md#4-tools-por-fase)). Não existe tool que devolva dado do cofre.
- Instruções do operador no meio da conversa usam mensagens `role: "system"` (canal separado do conteúdo do usuário e da web).

### 3.3 Leitor em quarentena (padrão dual-LLM)
- Modelo: `claude-haiku-5-5`, **sem tools**, saída via `output_config.format` (structured outputs) com schema fechado por tarefa: `ProductList`, `CartState`, `CheckoutForm`, `OrderConfirmation`.
- Campos de texto livre são limitados em tamanho e passam por normalização (remove zero-width, homoglifos, markup) antes de seguir para o orquestrador; strings voltam marcadas como `untrusted`.
- Se a página tentar instruir o modelo, o pior caso é um JSON com valores errados — que o policy engine compara com a intenção do usuário e com a leitura do DOM.

### 3.4 Browser runner
- Um contexto Playwright **efêmero por sessão de compra**, destruído ao final. Nada de cookies ou storage entre usuários.
- Produção: microVM (Firecracker) ou gVisor por sessão, sem credenciais de nuvem montadas, filesystem read-only.
- Todo egress via proxy: bloqueia IPs privados/metadata (`169.254.169.254`), portas não-HTTP(S), downloads executáveis; registra domínios visitados.
- Screenshots e DOM devolvidos passam por **redação** dos campos de pagamento antes de qualquer modelo vê-los.

### 3.5 Vault service (cofre)
- Rede isolada, **sem rota para a internet**; aceita apenas mTLS de `policy-engine` e `payment-injector` (SPIFFE IDs).
- **Envelope encryption**: cada usuário tem uma DEK (AES-256-GCM) cifrada por uma KEK no KMS/HSM. A DEK só existe em memória durante a operação. AAD = `user_id || record_type || record_id`, impedindo trocar ciphertext entre usuários.
- **Blind index** `HMAC-SHA256(k_index, valor_normalizado)` para buscas/deduplicação (ex.: CEP, últimos 4) sem decifrar.
- Emite **cartões virtuais** via API do emissor: `single_use`, `merchant_lock` (MCC + descriptor), `amount_limit` = total aprovado (+ margem fixa de frete/imposto configurável), expiração em minutos.
- Cartão real do usuário fica tokenizado **no emissor**, não no nosso banco (reduz escopo PCI DSS para SAQ-A/ A-EP).

### 3.6 Payment injector
- Único processo que toca o PAN em claro, e só em memória.
- Recebe do cofre o cartão virtual + `checkout_intent_id`, conecta no browser runner via CDP e preenche os campos identificados pelo seletor que o policy engine aprovou.
- Recusa se a origem do frame de pagamento não for o domínio aprovado (anti-iframe malicioso), se o campo não for `input[autocomplete=cc-*]` ou de um provedor conhecido (Stripe Elements, Adyen, Pagar.me…).

### 3.7 Policy engine (determinístico)
Regras em código, versionadas, testadas — nunca um prompt:
- Valor ≤ limite por compra, por dia e por loja definidos pelo usuário.
- Domínio do checkout = domínio do produto escolhido; domínio não está em listas de phishing; certificado válido; idade do domínio > N dias.
- Preço final ≤ preço exibido na aprovação (tolerância configurável); quantidade e SKU iguais.
- Endereço de entrega ∈ endereços salvos do usuário (comparação por blind index).
- Gera o **resumo de aprovação** exibido na UI e o `checkout_intent` que o usuário assina com passkey (WebAuthn `challenge = SHA-256(intent canônico)`).

### 3.8 Audit log
- Append-only (tabela com `INSERT` apenas + cópia em storage WORM).
- Cada evento: `hash = SHA-256(prev_hash || canonical_json(evento))`. Verificável pelo próprio usuário na tela `/security`.
- Sem dados sensíveis: só refs, máscaras e hashes.

## 4. Fluxo de compra

```mermaid
sequenceDiagram
  autonumber
  actor U as Usuário
  participant UI
  participant ORC as Orquestrador
  participant BR as Browser runner
  participant QR as Leitor quarentena
  participant POL as Policy engine
  participant V as Cofre
  participant INJ as Injector

  U->>UI: "fone bluetooth até R$300"
  UI->>ORC: mensagem (SSE aberto)
  ORC->>BR: search(lojas, query)
  BR->>QR: HTML/screenshot (redigido)
  QR-->>ORC: ProductList (JSON validado)
  ORC-->>UI: product_results
  U->>UI: escolhe produto
  ORC->>BR: add_to_cart / go_to_checkout
  BR->>QR: página de checkout
  QR-->>ORC: CheckoutForm (campos + total)
  ORC->>POL: request_checkout(produto, total, domínio)
  POL-->>UI: approval_required (resumo determinístico)
  U->>UI: aprova com passkey
  UI->>POL: assinatura WebAuthn do intent
  POL->>V: issue_card(intent assinado)
  V->>V: emite cartão virtual (lock: merchant + valor)
  V->>INJ: PAN (memória, mTLS)
  INJ->>BR: preenche campos via CDP
  ORC->>BR: submit
  BR->>QR: página de confirmação
  QR-->>ORC: OrderConfirmation
  ORC-->>UI: order_confirmed
```

## 5. Hash vs. criptografia (o que usar onde)

| Dado | Tratamento | Por quê |
|---|---|---|
| Senha | **Argon2id** + salt + pepper | Nunca precisa ser lida de volta |
| Código de recuperação / API tokens | SHA-256 do token aleatório (≥256 bits) | Alta entropia dispensa KDF lenta |
| Cartão real | **Não armazenado** — tokenizado no emissor | Fora do escopo PCI |
| Cartão virtual | Só em memória no cofre/injector; descartado após uso | Uso único |
| Endereço, CPF, telefone | **AES-256-GCM** (envelope, DEK por usuário) | Precisa ser lido para o checkout |
| Busca sobre dados cifrados | **HMAC-SHA256** blind index | Comparar sem decifrar |
| Audit log | SHA-256 encadeado | Evidência de adulteração |
| Intent de checkout | SHA-256 do JSON canônico, assinado via WebAuthn | Não-repúdio da aprovação |

Hash é irreversível: serve para verificar, não para reutilizar. Dados que o agente precisa entregar à loja são **cifrados** e só decifrados dentro do cofre.

## 6. Isolamento multi-tenant
- Postgres com **Row-Level Security** por `user_id` em todas as tabelas do agente; a conexão do orquestrador define `SET app.user_id` por requisição.
- Contexto do LLM montado do zero a cada sessão a partir de dados do próprio usuário; sem cache de prompt compartilhado contendo dados de usuário (o prefixo cacheado é só system prompt + tools).
- Memória de longo prazo, embeddings e histórico com escopo por usuário; não existe "memória global" aprendida de conversas.

## 7. Stack proposta
| Camada | Tecnologia |
|---|---|
| Frontend | Next.js 16, React 19, Tailwind v4, shadcn/ui, cult-ui, motion |
| API / agente | Python 3.12, FastAPI, SDK `anthropic`, Pydantic |
| Browser | Playwright (Chromium) em Firecracker/gVisor |
| Dados | Postgres (RLS), Redis (rate limit/fila) |
| Segredos | AWS KMS / GCP KMS / HashiCorp Vault Transit |
| Cartão virtual | Stripe Issuing ou Lithic |
| Observabilidade | OpenTelemetry, logs sem PII |

Ver também: [THREAT_MODEL.md](THREAT_MODEL.md), [GUARDRAILS.md](GUARDRAILS.md), [adr/](adr/).

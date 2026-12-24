/**
 * Backend simulado no navegador — só carregado com NEXT_PUBLIC_MOCK=1 (demo offline).
 * Implementa o contrato de docs/MVP.md §4 com os mesmos formatos crus do FastAPI e devolve
 * `Response`s reais (inclusive SSE), para que o cliente percorra o mesmo caminho do modo real.
 */
import type { AddressInput, AgentRequest, Policies } from "@/lib/contracts";
import { scenarioFor } from "./scenario";
import { MOCK_USER_ID, appendAudit, getIntent, mockState, putIntent, saveMock, seedAudit } from "./state";

const json = (body: unknown, status = 200) =>
  new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
const err = (status: number, error: string, message: string) => json({ error, message }, status);

const hasSession = () => document.cookie.split(";").some((c) => c.trim().startsWith("ab_session="));

function startSession(email: string, viaPasskey: boolean) {
  const prev = mockState.user?.email === email ? mockState.user : null;
  mockState.user = {
    id: MOCK_USER_ID,
    email,
    has_password: prev?.has_password ?? !viaPasskey,
    passkeys: Math.max(prev?.passkeys ?? 0, viaPasskey ? 1 : 0),
  };
  // Cookies de demonstração. No backend real `ab_session` é HttpOnly e nunca acessível ao JS.
  document.cookie = "ab_session=mock; path=/; SameSite=Strict";
  document.cookie = `ab_csrf=${crypto.randomUUID()}; path=/; SameSite=Strict`;
}

const b64url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const hexBytes = (hex: string) => Uint8Array.from(hex.match(/../g) ?? [], (h) => parseInt(h, 16));
const randomChallenge = () => b64url(crypto.getRandomValues(new Uint8Array(32)));
const sleep = (ms: number, signal?: AbortSignal | null) =>
  new Promise<void>((resolve) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(t);
      resolve();
    });
  });

function sse(req: AgentRequest, signal?: AbortSignal | null): Response {
  const encoder = new TextEncoder();
  let seq = 0;
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const steps = await scenarioFor(req);
      for (const { event, delay } of steps) {
        await sleep(delay, signal);
        if (signal?.aborted) break;
        const full = { ...event, id: `evt_${Date.now().toString(36)}_${++seq}`, ts: Date.now() };
        if (full.type === "approval_required") {
          putIntent(full.intent);
          void appendAudit("intent_created", {
            intent_id: full.intent.intent_id,
            intent_hash: full.intent.intent_hash,
            merchant: full.intent.merchant,
            total_cents: full.intent.total_cents,
          });
        }
        if (full.type === "guardrail_block") {
          void appendAudit("guardrail_block", { rule: full.rule, domain: full.source_domain, severity: full.severity });
        }
        if (full.type === "order_confirmed") {
          const it = mockState.intents.map(([, v]) => v).find((i) => i.merchant === full.order.merchant);
          const last4 = it?.card.last4 ?? "4821";
          const cardId = `vc_${full.order.order_id.slice(4)}`;
          await appendAudit("intent_approved", { intent_id: it?.intent_id ?? "", intent_hash: it?.intent_hash ?? "" });
          await appendAudit("card_issued", {
            card_id: cardId,
            last4,
            merchant_lock: it?.domain ?? "",
            amount_limit_cents: full.order.total_cents,
          });
          const auditHash = await appendAudit("order_confirmed", {
            order_id: full.order.order_id,
            merchant: full.order.merchant,
            total_cents: full.order.total_cents,
            card_last4: last4,
          });
          await appendAudit("card_revoked", { card_id: cardId });
          full.order = { ...full.order, audit_hash: auditHash };
          mockState.orders.unshift({
            order_id: full.order.order_id,
            merchant: full.order.merchant,
            domain: it?.domain,
            title: it?.item.title,
            total_cents: full.order.total_cents,
            status: "processando",
            created_at: Date.now(),
            eta: full.order.eta,
            audit_hash: auditHash,
            card_last4: last4,
          });
          mockState.virtualCardsIssued += 1;
        }
        saveMock();
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(full)}\n\n`));
      }
      controller.close();
    },
  });
  return new Response(stream, { headers: { "Content-Type": "text/event-stream" } });
}

function maskAddress(a: AddressInput): string {
  const street = a.street.trim();
  const cep = a.postal_code.replace(/\D/g, "");
  return `${street.slice(0, 4)}••• , ${a.city.trim()}/${a.state.trim().toUpperCase()} · CEP ${cep.slice(0, 2)}•••-•••`;
}

const TEST_TOKENS: Record<string, { network: string; last4: string; label: string }> = {
  tok_test_visa: { network: "visa", last4: "4242", label: "Visa de teste" },
  tok_test_mastercard: { network: "mastercard", last4: "4444", label: "Mastercard de teste" },
};

let pendingEmail = "voce@exemplo.com";

export async function mockFetch(path: string, init: RequestInit): Promise<Response> {
  const res = await route(path, init);
  saveMock();
  return res;
}

async function route(path: string, init: RequestInit): Promise<Response> {
  await sleep(140 + Math.random() * 200);
  const method = init.method ?? "GET";
  const body = init.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
  const signal = init.signal;
  await seedAudit();

  if (path === "/healthz") return json({ status: "ok", env: "mock", llm: "scripted", db: true });
  if (path === "/auth/csrf") {
    document.cookie = `ab_csrf=${crypto.randomUUID()}; path=/; SameSite=Strict`;
    return json({ ok: true });
  }

  // ── auth
  if (path === "/auth/password/register" || path === "/auth/password/login") {
    const email = String(body.email ?? "").trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return err(422, "invalid_request", "Dados inválidos: email");
    if (String(body.password ?? "").length < 10) return err(422, "invalid_request", "Dados inválidos: password");
    startSession(email, false);
    void appendAudit(path.endsWith("register") ? "account_created" : "login", { method: "password" });
    return json({ ok: true });
  }
  if (path === "/auth/register/options" || path === "/auth/login/options") {
    if (typeof body.email === "string" && body.email.trim()) pendingEmail = body.email.trim().toLowerCase();
    return json({ challenge: randomChallenge(), rpId: location.hostname, timeout: 60000 });
  }
  if (path === "/auth/register/verify") {
    const adding = hasSession() && mockState.user;
    startSession(adding ? mockState.user!.email : pendingEmail, true);
    if (!adding) void appendAudit("account_created", { method: "passkey" });
    void appendAudit("passkey_registered", { credential: "mock-demo" });
    return json({ ok: true });
  }
  if (path === "/auth/login/verify") {
    startSession(mockState.user?.email ?? pendingEmail, true);
    mockState.stepUpAt = Date.now();
    void appendAudit("login", { method: "passkey" });
    return json({ ok: true });
  }
  if (path === "/auth/logout") {
    document.cookie = "ab_session=; path=/; max-age=0";
    return json({ ok: true });
  }

  if (!hasSession() || !mockState.user) return err(401, "unauthenticated", "Sessão inválida.");

  if (path === "/auth/stepup/options") {
    if (!mockState.user.passkeys) return err(409, "passkey_required", "Cadastre uma passkey primeiro.");
    return json({ challenge: randomChallenge(), rpId: location.hostname, userVerification: "required" });
  }
  if (path === "/auth/stepup/verify") {
    mockState.stepUpAt = Date.now();
    return json({ ok: true });
  }
  if (path === "/me") {
    return json({ ...mockState.user, created_at: Date.now(), stepped_up: Date.now() - mockState.stepUpAt < 300_000 });
  }

  // ── chat
  if (path === "/chat/sessions") return json({ session_id: `cs_${Date.now().toString(36)}` });
  if (/^\/chat\/sessions\/[^/]+\/messages$/.test(path) && method === "POST") {
    return sse({ action: "message", text: String(body.text ?? "").slice(0, 2000) }, signal);
  }
  if (/^\/chat\/sessions\/[^/]+\/offers$/.test(path) && method === "POST") {
    return sse({ action: "offers", product_id: String(body.product_id ?? "") }, signal);
  }
  if (/^\/chat\/sessions\/[^/]+\/select$/.test(path) && method === "POST") {
    return sse({ action: "select", product_id: String(body.product_id ?? "") }, signal);
  }

  // ── aprovação (challenge = bytes(intent_hash))
  const m = path.match(/^\/approvals\/([^/]+)\/(options|verify|reject)$/);
  if (m) {
    const intent = getIntent(decodeURIComponent(m[1]));
    if (!intent) return err(404, "intent_not_found", "Aprovação não encontrada ou já usada.");
    if (m[2] === "options") {
      if (!mockState.user.passkeys) return err(409, "passkey_required", "Cadastre uma passkey para aprovar compras.");
      return json({
        challenge: b64url(hexBytes(intent.intent_hash)),
        rpId: location.hostname,
        userVerification: "required",
        timeout: 120000,
      });
    }
    if (m[2] === "verify") {
      if (!body.assertion) return err(422, "invalid_request", "Dados inválidos: assertion");
      return sse({ action: "approve", intent_id: intent.intent_id, intent_hash: intent.intent_hash }, signal);
    }
    void appendAudit("intent_rejected", { intent_id: intent.intent_id });
    return sse({ action: "reject", intent_id: intent.intent_id }, signal);
  }

  // ── dados
  if (path === "/orders") return json({ orders: mockState.orders });
  if (path === "/audit") {
    return json({
      events: mockState.audit.map(({ seq, ...e }) => ({ id: seq, ...e })),
      chain_valid: true,
      algorithm: "sha256(prev_hash || canonical_json({user_id, ts, type, payload}))",
      genesis: "0".repeat(64),
    });
  }
  if (path === "/vault/summary") {
    return json({ addresses: mockState.addresses, funding: mockState.funding, virtual_cards_issued: mockState.virtualCardsIssued });
  }
  if (path === "/policies" && method === "GET") return json(mockState.policies);
  if (path === "/policies" && method === "PUT") {
    if (Date.now() - mockState.stepUpAt > 300_000) {
      return err(403, "step_up_required", "Confirme com sua passkey para alterar políticas.");
    }
    mockState.policies = body as unknown as Policies;
    void appendAudit("policies_updated", body);
    return json(mockState.policies);
  }
  if (path === "/vault/addresses" && method === "POST") {
    const a = body as unknown as AddressInput;
    const required: (keyof AddressInput)[] = ["label", "recipient", "postal_code", "street", "number", "city", "state"];
    const bad = required.filter((k) => !String(a[k] ?? "").trim());
    if (!/^\d{5}-?\d{3}$/.test(String(a.postal_code ?? ""))) bad.push("postal_code");
    if (!/^[A-Z]{2}$/.test(String(a.state ?? ""))) bad.push("state");
    if (bad.length) return err(422, "invalid_request", `Dados inválidos: ${[...new Set(bad)].join(", ")}`);
    const ref = `vault://addr/${crypto.randomUUID().slice(0, 12)}` as const;
    const masked = { ref, label: String(a.label).slice(0, 40), masked: maskAddress(a) };
    mockState.addresses.push(masked);
    void appendAudit("address_saved", { ref, label: masked.label });
    return json(masked);
  }
  if (path === "/vault/funding" && method === "POST") {
    const t = TEST_TOKENS[String(body.token)];
    if (!t) return err(400, "funding_rejected", "Token de cartão de teste não reconhecido pelo emissor.");
    const f = { ref: `vault://card/${crypto.randomUUID().slice(0, 12)}` as const, ...t };
    mockState.funding.push(f);
    void appendAudit("funding_saved", { ref: f.ref, network: f.network, last4: f.last4 });
    return json(f);
  }

  return err(404, "not_found", "Rota não encontrada.");
}

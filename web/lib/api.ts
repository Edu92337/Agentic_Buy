/**
 * Cliente HTTP tipado da API (docs/MVP.md §4).
 *
 * - Tudo passa por `/api/*`, que o Next reescreve para o FastAPI em 127.0.0.1:8000 → cookies same-origin.
 * - Mutações enviam `X-CSRF-Token` lido do cookie `ab_csrf` (double-submit).
 * - O cookie de sessão `ab_session` é HttpOnly: este código nunca o lê nem o guarda.
 * - Nada daqui é persistido em localStorage/sessionStorage.
 * - Com NEXT_PUBLIC_MOCK=1 as chamadas vão para um backend simulado em memória (demo offline).
 */
import type {
  AddressInput,
  AgentEvent,
  AuditEvent,
  FundingSource,
  MaskedAddress,
  Me,
  OrderRow,
  Policies,
  VaultSummary,
} from "@/lib/contracts";

/* ───────────── normalização das respostas do backend ───────────── */

type Raw = Record<string, unknown>;
const str = (v: unknown, d = "") => (typeof v === "string" ? v : typeof v === "number" ? String(v) : d);
const num = (v: unknown, d = 0) => (typeof v === "number" && Number.isFinite(v) ? v : typeof v === "string" && v.trim() && Number.isFinite(Number(v)) ? Number(v) : d);
const iso = (v: unknown) => {
  if (typeof v === "number") return new Date(v < 1e12 ? v * 1000 : v).toISOString();
  return str(v);
};

function normMe(r: Raw): Me {
  return {
    user_id: str(r.user_id ?? r.id),
    email: str(r.email),
    has_passkey: typeof r.has_passkey === "boolean" ? r.has_passkey : num(r.passkeys) > 0,
    has_password: typeof r.has_password === "boolean" ? r.has_password : undefined,
    stepped_up: typeof r.stepped_up === "boolean" ? r.stepped_up : undefined,
  };
}

function normFunding(r: unknown): FundingSource | null {
  const f = (Array.isArray(r) ? r.at(-1) : r) as Raw | null | undefined;
  if (!f || typeof f !== "object" || typeof f.ref !== "string") return null;
  return { ref: f.ref as FundingSource["ref"], network: str(f.network, "Cartão"), last4: str(f.last4, "••••"), label: str(f.label) || undefined };
}

function normOrder(r: Raw): OrderRow {
  return {
    order_id: str(r.order_id ?? r.id),
    merchant: str(r.merchant),
    domain: str(r.domain) || undefined,
    item_title: str(r.item_title ?? r.title) || undefined,
    total_cents: num(r.total_cents),
    status: str(r.status, "processando"),
    created_at: iso(r.created_at),
    eta: str(r.eta) || undefined,
    audit_hash: str(r.audit_hash) || undefined,
    card_last4: str(r.card_last4) || undefined,
  };
}

function normAudit(r: Raw, i: number): AuditEvent {
  return {
    seq: num(r.seq ?? r.id, i + 1),
    ts: num(r.ts),
    type: str(r.type ?? r.event_type),
    payload: r.payload && typeof r.payload === "object" ? (r.payload as Record<string, unknown>) : {},
    prev_hash: str(r.prev_hash),
    hash: str(r.hash),
  };
}

function normPolicies(r: unknown): Policies | null {
  const p = r as Raw | null;
  if (!p || typeof p !== "object" || p.per_purchase_cents === undefined) return null;
  return {
    per_purchase_cents: num(p.per_purchase_cents),
    daily_cents: num(p.daily_cents),
    min_trust_score: num(p.min_trust_score),
    min_domain_age_days: num(p.min_domain_age_days),
    max_price_drift_bps: num(p.max_price_drift_bps),
  };
}

export const MOCK = process.env.NEXT_PUBLIC_MOCK === "1";
const BASE = "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const FRIENDLY: Record<number, string> = {
  400: "Requisição inválida.",
  401: "Sua sessão expirou. Entre novamente.",
  403: "Ação não permitida.",
  404: "Não encontrado.",
  409: "Conflito: os dados mudaram. Recarregue e tente de novo.",
  422: "Alguns campos estão inválidos.",
  429: "Muitas tentativas. Aguarde um pouco.",
  500: "Erro interno do servidor.",
  502: "API indisponível no momento.",
  503: "API indisponível no momento.",
};

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof DOMException && err.name === "AbortError") return "Operação cancelada.";
  if (err instanceof TypeError) return "Não foi possível falar com a API. Verifique se o backend está rodando.";
  if (err instanceof Error && err.message) return err.message;
  return "Erro inesperado.";
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  for (const part of document.cookie.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return decodeURIComponent(v.join("="));
  }
  return null;
}

type Init = { method: string; body?: unknown; signal?: AbortSignal; accept?: string };

/** Garante o cookie `ab_csrf` (double-submit) antes da primeira mutação de um visitante anônimo. */
async function ensureCsrf(force = false): Promise<string | null> {
  const existing = readCookie("ab_csrf");
  if ((existing && !force) || MOCK) return existing;
  try {
    const res = await fetch(`${BASE}/auth/csrf`, { credentials: "same-origin", cache: "no-store" });
    const body = (await res.json().catch(() => null)) as { csrf_token?: unknown } | null;
    return readCookie("ab_csrf") ?? (typeof body?.csrf_token === "string" ? body.csrf_token : null);
  } catch {
    return null;
  }
}

/**
 * O backend rotaciona `ab_csrf` no login. O token é relido do cookie a cada mutação; se mesmo assim
 * vier 403 `csrf` (cookie expirado/rotacionado em outra aba), renova uma única vez e repete.
 */
async function transport(path: string, init: Init): Promise<Response> {
  const res = await send(path, init, false);
  if (res.status !== 403 || MOCK || init.method === "GET") return res;
  const code = await res
    .clone()
    .json()
    .then((b: { error?: unknown }) => b?.error)
    .catch(() => null);
  return code === "csrf" ? send(path, init, true) : res;
}

async function send(path: string, init: Init, refreshCsrf: boolean): Promise<Response> {
  const headers: Record<string, string> = { Accept: init.accept ?? "application/json" };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.method !== "GET" && init.method !== "HEAD") {
    const token = await ensureCsrf(refreshCsrf);
    if (token) headers["X-CSRF-Token"] = token;
  }
  const reqInit: RequestInit = {
    method: init.method,
    headers,
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    signal: init.signal,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
  };
  if (MOCK) {
    const { mockFetch } = await import("@/lib/mock/server");
    return mockFetch(path, reqInit);
  }
  return fetch(BASE + path, reqInit);
}

async function toError(res: Response): Promise<ApiError> {
  let code = `http_${res.status}`;
  let message = FRIENDLY[res.status] ?? `Erro ${res.status}.`;
  try {
    const body = (await res.json()) as { error?: unknown; message?: unknown };
    if (typeof body.error === "string") code = body.error.slice(0, 64);
    if (typeof body.message === "string" && body.message.trim()) message = body.message.slice(0, 300);
  } catch {
    /* corpo não-JSON: mantém a mensagem padrão */
  }
  return new ApiError(res.status, code, message);
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await transport(path, { method, body, signal });
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/* ───────────── SSE sobre POST ───────────── */

const EVENT_TYPES = new Set<AgentEvent["type"]>([
  "session",
  "thought",
  "message",
  "tool_call",
  "browser_frame",
  "product_results",
  "offers",
  "guardrail_block",
  "approval_required",
  "order_confirmed",
  "error",
  "done",
]);

function isAgentEvent(v: unknown): v is AgentEvent {
  if (!v || typeof v !== "object") return false;
  const e = v as Record<string, unknown>;
  return typeof e.type === "string" && EVENT_TYPES.has(e.type as AgentEvent["type"]) && typeof e.id === "string";
}

/** Faz POST e consome `text/event-stream`, entregando cada AgentEvent validado. */
export async function streamEvents(
  path: string,
  body: unknown,
  onEvent: (e: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await transport(path, { method: "POST", body: body ?? {}, signal, accept: "text/event-stream" });
  if (!res.ok) throw await toError(res);
  if (!res.body) throw new ApiError(502, "no_body", "Resposta sem stream.");

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const flush = (chunk: string) => {
    const data = chunk
      .split("\n")
      .filter((l) => l.startsWith("data:"))
      .map((l) => l.slice(5).replace(/^ /, ""))
      .join("\n");
    if (!data) return;
    try {
      const parsed: unknown = JSON.parse(data);
      if (isAgentEvent(parsed)) onEvent({ ...parsed, ts: typeof parsed.ts === "number" ? parsed.ts : Date.now() });
    } catch {
      /* evento malformado é descartado */
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replace(/\r\n?/g, "\n");
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      flush(buffer.slice(0, idx));
      buffer = buffer.slice(idx + 2);
    }
  }
  if (buffer.trim()) flush(buffer);
}

/* ───────────── Endpoints ───────────── */

/** Aceita `{...options}`, `{publicKey: {...}}` ou `{options: {...}}` (formatos comuns de libs WebAuthn). */
function unwrapOptions<T>(raw: unknown): T {
  const r = raw as Record<string, unknown>;
  if (r && typeof r === "object") {
    if (r.publicKey && typeof r.publicKey === "object") return r.publicKey as T;
    if (r.options && typeof r.options === "object") return r.options as T;
  }
  return raw as T;
}

function list<T>(raw: unknown, key: string): T[] {
  if (Array.isArray(raw)) return raw as T[];
  const v = (raw as Record<string, unknown> | null)?.[key];
  return Array.isArray(v) ? (v as T[]) : [];
}

export const api = {
  healthz: (signal?: AbortSignal) => request<{ status?: string }>("GET", "/healthz", undefined, signal),

  // auth
  registerOptions: async <T>(email: string) => unwrapOptions<T>(await request("POST", "/auth/register/options", { email })),
  registerVerify: (credential: unknown) => request<{ ok?: boolean }>("POST", "/auth/register/verify", { credential }),
  loginOptions: async <T>(email?: string) =>
    unwrapOptions<T>(await request("POST", "/auth/login/options", email ? { email } : {})),
  loginVerify: (credential: unknown) => request<{ ok?: boolean }>("POST", "/auth/login/verify", { credential }),
  passwordRegister: (email: string, password: string) =>
    request<{ ok?: boolean }>("POST", "/auth/password/register", { email, password }),
  passwordLogin: (email: string, password: string) =>
    request<{ ok?: boolean }>("POST", "/auth/password/login", { email, password }),
  logout: () => request<void>("POST", "/auth/logout", {}),
  me: async (signal?: AbortSignal) => normMe(await request<Raw>("GET", "/me", undefined, signal)),
  stepUpOptions: async <T>() => unwrapOptions<T>(await request("POST", "/auth/stepup/options", {})),
  stepUpVerify: (credential: unknown) => request<{ ok?: boolean }>("POST", "/auth/stepup/verify", { credential }),

  // chat
  createSession: () => request<{ session_id: string }>("POST", "/chat/sessions", {}),
  streamMessage: (sid: string, text: string, onEvent: (e: AgentEvent) => void, signal?: AbortSignal) =>
    streamEvents(`/chat/sessions/${encodeURIComponent(sid)}/messages`, { text }, onEvent, signal),
  streamSelect: (sid: string, productId: string, onEvent: (e: AgentEvent) => void, signal?: AbortSignal) =>
    streamEvents(`/chat/sessions/${encodeURIComponent(sid)}/select`, { product_id: productId }, onEvent, signal),
  streamOffers: (sid: string, productId: string, onEvent: (e: AgentEvent) => void, signal?: AbortSignal) =>
    streamEvents(`/chat/sessions/${encodeURIComponent(sid)}/offers`, { product_id: productId }, onEvent, signal),

  // aprovação
  approvalOptions: async <T>(intentId: string) =>
    unwrapOptions<T>(await request("POST", `/approvals/${encodeURIComponent(intentId)}/options`, {})),
  streamApprove: (intentId: string, assertion: unknown, onEvent: (e: AgentEvent) => void, signal?: AbortSignal) =>
    streamEvents(`/approvals/${encodeURIComponent(intentId)}/verify`, { assertion }, onEvent, signal),
  streamReject: (intentId: string, onEvent: (e: AgentEvent) => void, signal?: AbortSignal) =>
    streamEvents(`/approvals/${encodeURIComponent(intentId)}/reject`, {}, onEvent, signal),

  // dados do usuário
  orders: async (signal?: AbortSignal) => list<Raw>(await request("GET", "/orders", undefined, signal), "orders").map(normOrder),
  audit: async (signal?: AbortSignal) => list<Raw>(await request("GET", "/audit", undefined, signal), "events").map(normAudit),
  vaultSummary: async (signal?: AbortSignal): Promise<VaultSummary> => {
    const [v, pol] = await Promise.all([
      request<Raw>("GET", "/vault/summary", undefined, signal),
      request<Raw>("GET", "/policies", undefined, signal).catch(() => null),
    ]);
    return {
      funding: normFunding(v.funding),
      addresses: list<MaskedAddress>(v.addresses, "addresses").filter((a) => typeof a?.ref === "string"),
      virtual_cards_issued: num(v.virtual_cards_issued),
      policies: normPolicies(pol ?? v.policies),
    };
  },
  addAddress: (input: AddressInput) => request<MaskedAddress>("POST", "/vault/addresses", input),
  addFunding: async (token: string) => normFunding(await request<Raw>("POST", "/vault/funding", { token })),
  putPolicies: async (p: Policies) => normPolicies(await request<Raw>("PUT", "/policies", p)) ?? p,
};

/** Só aceita caminhos relativos do próprio app (evita open redirect em `?next=`). */
export function safeNext(next: string | null | undefined, fallback = "/app"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  if (next.startsWith("/api")) return fallback;
  return next;
}

/** Só aceita screenshots servidos pelo próprio backend em /frames/{id}.png. */
export function frameSrc(url: string | undefined): string | null {
  if (!url) return null;
  if (!/^\/frames\/[A-Za-z0-9_-]{1,128}\.png$/.test(url)) return null;
  return BASE + url;
}

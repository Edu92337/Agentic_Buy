/**
 * Tipos espelhando contracts/agent-events.schema.json.
 * Regra: nenhum tipo do lado do agente carrega PAN, CVV, validade, CPF ou endereço completo —
 * apenas referências opacas (vault://…) e máscaras.
 */

export type Phase = "discover" | "cart" | "checkout" | "pay" | "done";
export type Actor = "orchestrator" | "quarantine" | "policy" | "vault" | "injector";
export type BrowserView = "search" | "product" | "cart" | "checkout" | "payment" | "confirmation";

export type Product = {
  id: string;
  title: string;
  store: string;
  domain: string;
  price_cents: number;
  currency: "BRL";
  rating: number;
  reviews?: number;
  shipping_days: number;
  trust_score: number;
  highlights?: string[];
  hue?: number;
  /** "real" = site real só-leitura (ex.: KaBuM!); "web" = achado pela busca na web. O agente não compra em nenhum dos dois. */
  source?: "sandbox" | "real" | "web";
  purchasable?: boolean;
  /** link público do produto (só para itens de site real) */
  url?: string;
};

/** Uma linha da tabela "comparar ofertas". verified=false = preço anunciado na web, não lido na loja. */
export type Offer = {
  product_id: string;
  store: string;
  domain: string;
  url: string;
  price_cents: number;
  verified: boolean;
  source: "sandbox" | "real" | "web";
  checked_at: string;
};

export type PolicyCheck = { rule: string; ok: boolean; detail: string };

export type CheckoutIntent = {
  intent_id: string;
  intent_hash: string;
  merchant: string;
  domain: string;
  item: Product;
  subtotal_cents: number;
  shipping_cents: number;
  total_cents: number;
  card: { ref: `vault://card/${string}`; network: string; last4: string; locks: string[] };
  address: { ref: `vault://addr/${string}`; label: string; masked: string };
  checks: PolicyCheck[];
  expires_in_s: number;
};

export type Order = {
  order_id: string;
  merchant: string;
  total_cents: number;
  eta: string;
  audit_hash: string;
};

type Base = { id: string; ts: number };

export type AgentEvent = Base &
  (
    | { type: "session"; session_id: string; phase: Phase }
    | { type: "thought"; text: string }
    | { type: "message"; text: string }
    | {
        type: "tool_call";
        call_id: string;
        tool: string;
        phase: Phase;
        label: string;
        status: "running" | "done" | "blocked";
        actor: Actor;
      }
    | {
        type: "browser_frame";
        url: string;
        domain: string;
        title: string;
        view: BrowserView;
        redacted_fields: string[];
        /** PNG já redigido pelo backend, servido por GET /frames/{id}.png (com auth). Opcional (MVP §4). */
        screenshot_url?: string;
      }
    | { type: "product_results"; products: Product[] }
    | { type: "offers"; product_id: string; query?: string; offers: Offer[] }
    | {
        type: "guardrail_block";
        rule: string;
        source_domain: string;
        excerpt: string;
        severity: "low" | "medium" | "high";
        action: string;
      }
    | { type: "approval_required"; intent: CheckoutIntent }
    | { type: "order_confirmed"; order: Order }
    | { type: "error"; message: string }
    | { type: "done" }
  );

/* ───────────── API HTTP (docs/MVP.md §4) ───────────── */

export type ApiErrorBody = { error: string; message?: string };

/** GET /me (normalizado; o backend devolve {id, email, has_password, passkeys, stepped_up}). */
export type Me = {
  user_id: string;
  email: string;
  /** true se o usuário já tem ao menos uma passkey (necessária para aprovar compras). */
  has_passkey: boolean;
  has_password?: boolean;
  /** asserção WebAuthn recente (< 5 min) — libera PUT /policies */
  stepped_up?: boolean;
};

export type MaskedAddress = {
  ref: `vault://addr/${string}`;
  label: string;
  masked: string;
};

export type FundingSource = {
  ref: `vault://card/${string}`;
  network: string;
  last4: string;
  label?: string;
};

/** GET/PUT /policies */
export type Policies = {
  per_purchase_cents: number;
  daily_cents: number;
  min_trust_score: number;
  min_domain_age_days: number;
  /** tolerância de variação de preço entre aprovação e checkout, em basis points (100 = 1%) */
  max_price_drift_bps: number;
};

/** Composição de GET /vault/summary + GET /policies. Só máscaras e refs vault://. */
export type VaultSummary = {
  funding: FundingSource | null;
  addresses: MaskedAddress[];
  virtual_cards_issued: number;
  policies: Policies | null;
};

export type OrderRow = {
  order_id: string;
  merchant: string;
  domain?: string;
  item_title?: string;
  total_cents: number;
  status: string;
  /** ISO 8601 (normalizado a partir de epoch ms) */
  created_at: string;
  eta?: string;
  audit_hash?: string;
  card_last4?: string;
};

/**
 * Evento do audit log (GET /audit). O hash cobre `{user_id, ts, type, payload}`:
 * hash = SHA-256(prev_hash || canonical_json({user_id, ts, type, payload})).
 */
export type AuditEvent = {
  seq: number;
  ts: number;
  type: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  hash: string;
};

/** POST /vault/addresses — vai direto para o cofre; nunca é reexibido. */
export type AddressInput = {
  label: string;
  recipient: string;
  postal_code: string;
  street: string;
  number: string;
  complement?: string;
  district?: string;
  city: string;
  state: string;
  cpf?: string;
};

export type AgentRequest =
  | { action: "message"; text: string }
  | { action: "select"; product_id: string }
  | { action: "offers"; product_id: string }
  | { action: "approve"; intent_id: string; intent_hash: string }
  | { action: "reject"; intent_id: string };

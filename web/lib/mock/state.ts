import type { AuditEvent, CheckoutIntent, FundingSource, MaskedAddress, Policies } from "@/lib/contracts";
import { GENESIS, computeHash } from "@/lib/audit";
import { SEED_ORDERS, WALLET } from "./data";

/**
 * Estado do backend simulado (NEXT_PUBLIC_MOCK=1). Imita os formatos *crus* do FastAPI
 * (backend/api/main.py) para que o cliente exercite a mesma normalização do modo real.
 * Guarda apenas máscaras, refs e hashes, como o backend real.
 */
export type MockOrder = {
  order_id: string;
  merchant: string;
  domain?: string;
  title?: string;
  total_cents: number;
  eta?: string;
  audit_hash?: string;
  card_last4?: string;
  status: string;
  created_at: number;
};

type State = {
  user: { id: string; email: string; has_password: boolean; passkeys: number } | null;
  stepUpAt: number;
  addresses: MaskedAddress[];
  funding: FundingSource[];
  virtualCardsIssued: number;
  policies: Policies;
  orders: MockOrder[];
  audit: AuditEvent[];
  intents: [string, CheckoutIntent][];
};

export const MOCK_USER_ID = "8f0c2a3e-0000-4000-8000-00000000demo";

export const mockState: State = {
  user: null,
  stepUpAt: 0,
  addresses: [],
  funding: [],
  virtualCardsIssued: 3,
  policies: {
    per_purchase_cents: WALLET.policies.per_purchase_cents,
    daily_cents: WALLET.policies.per_day_cents,
    min_trust_score: WALLET.policies.min_trust_score,
    min_domain_age_days: WALLET.policies.block_new_domains_days,
    max_price_drift_bps: 0,
  },
  orders: SEED_ORDERS.map((o) => ({
    order_id: o.order_id,
    merchant: o.merchant,
    title: o.item,
    total_cents: o.total_cents,
    status: o.status,
    created_at: Date.parse(`${o.date}T12:00:00Z`),
  })),
  audit: [],
  intents: [],
};

export const getIntent = (id: string) => mockState.intents.find(([k]) => k === id)?.[1];
export const putIntent = (i: CheckoutIntent) => {
  mockState.intents = [...mockState.intents.filter(([k]) => k !== i.intent_id), [i.intent_id, i] as [string, CheckoutIntent]].slice(-20);
};

/*
 * Persistência da DEMO em sessionStorage (some ao fechar a aba). Contém só o que o backend real
 * também devolveria à UI: máscaras, refs vault://, hashes. Nunca PAN/CVV/endereço completo.
 */
const KEY = "agentic-buy:mock-demo:v2";

export function saveMock() {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(mockState));
  } catch {
    /* sem storage: demo segue só em memória */
  }
}

(function loadMock() {
  if (typeof window === "undefined") return;
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) Object.assign(mockState, JSON.parse(raw) as State);
  } catch {
    /* estado corrompido: recomeça */
  }
})();

let chainTail: Promise<string> = Promise.resolve("");

/** Acrescenta ao audit log com o mesmo esquema de hash encadeado do backend. Resolve com o novo hash. */
export function appendAudit(type: string, payload: Record<string, unknown>, ts = Date.now()): Promise<string> {
  chainTail = chainTail.then(async () => {
    const prev = mockState.audit.at(-1);
    const ev = { seq: (prev?.seq ?? 0) + 1, ts, type, payload, prev_hash: prev?.hash ?? GENESIS, hash: "" };
    ev.hash = await computeHash(ev.prev_hash, MOCK_USER_ID, ev);
    mockState.audit.push(ev);
    saveMock();
    return ev.hash;
  });
  return chainTail;
}

const SEED: [string, Record<string, unknown>, string][] = [
  ["login", { method: "passkey" }, "2026-12-16T13:02:11Z"],
  ["guardrail_block", { rule: "prompt_injection.hidden_text", domain: "ofertas-tech.shop", severity: "high" }, "2026-12-16T13:03:52Z"],
  ["intent_approved", { intent_id: "int_3MZ7TA", intent_hash: "9c1f…" }, "2026-12-16T13:05:18Z"],
  ["card_issued", { last4: "1937", merchant_lock: "pixelmart.com.br", amount_limit_cents: 138790 }, "2026-12-16T13:05:19Z"],
  ["order_confirmed", { order_id: "ord_3MZ7TA", merchant: "PixelMart", total_cents: 138790, card_last4: "1937" }, "2026-12-16T13:05:44Z"],
  ["card_revoked", { card_id: "vc_p9Z3" }, "2026-12-16T13:05:45Z"],
  ["payment_declined", { intent_id: "int_K2", reason: "price_drift" }, "2026-12-18T09:41:07Z"],
];

export function seedAudit(): Promise<string> {
  if (mockState.audit.length) return chainTail;
  for (const [type, payload, ts] of SEED) void appendAudit(type, payload, Date.parse(ts));
  return chainTail;
}

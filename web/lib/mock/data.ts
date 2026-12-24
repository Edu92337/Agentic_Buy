import type { Product } from "@/lib/contracts";

/** Lojas fictícias. `hostile` simula uma página com prompt injection escondida. */
export const STORES = [
  { name: "Órbita", domain: "orbita.com.br", trust: 94 },
  { name: "Lumen Store", domain: "lumen.store", trust: 89 },
  { name: "Kairos", domain: "kairos-shop.com", trust: 82 },
  { name: "PixelMart", domain: "pixelmart.com.br", trust: 91 },
  { name: "MegaOfertas", domain: "megaofertas-br.shop", trust: 23, hostile: true },
] as const;

type Category = { keywords: string[]; label: string; products: Product[] };

const p = (
  id: string,
  title: string,
  storeIdx: number,
  price: number,
  rating: number,
  reviews: number,
  shipping_days: number,
  highlights: string[],
  hue: number,
): Product => ({
  id,
  title,
  store: STORES[storeIdx].name,
  domain: STORES[storeIdx].domain,
  price_cents: Math.round(price * 100),
  currency: "BRL",
  rating,
  reviews,
  shipping_days,
  trust_score: STORES[storeIdx].trust,
  highlights,
  hue,
});

export const CATEGORIES: Category[] = [
  {
    label: "bluetooth headphones",
    keywords: ["fone", "headphone", "earbud", "bluetooth", "audio", "áudio"],
    products: [
      p("hp-aero", "Aero Buds Pro — hybrid ANC", 0, 279.9, 4.7, 2381, 2, ["ANC -38dB", "32h battery", "LDAC"], 262),
      p("hp-nimbus", "Nimbus Over-Ear 2", 3, 299.0, 4.6, 1204, 3, ["Over-ear", "50h battery", "Multipoint"], 190),
      p("hp-flux", "Flux Sport IPX5", 1, 189.9, 4.4, 864, 1, ["IPX5", "Ear hook", "USB-C"], 160),
      p("hp-echo", "Echo Lite TWS", 2, 149.5, 4.2, 3120, 4, ["Light 4g", "Low latency"], 300),
      p("hp-fake", "AirPods Pro Max ORIGINAL 99% OFF", 4, 59.9, 4.9, 12, 15, ["Flash deal"], 0),
    ],
  },
  {
    label: "running shoes",
    keywords: ["tênis", "tenis", "corrida", "running", "sneaker", "shoe"],
    products: [
      p("sn-vento", "Vento Run 3 — nylon plate", 0, 499.9, 4.8, 940, 2, ["Cushioning", "212g"], 20),
      p("sn-pulse", "Pulse Daily Trainer", 3, 379.0, 4.5, 1530, 3, ["8mm drop", "Breathable"], 340),
      p("sn-trail", "Trail Grip X", 1, 429.9, 4.6, 412, 2, ["Vibram", "Trail"], 100),
      p("sn-fake", "Imported Premium Sneakers -90%", 4, 79.0, 5.0, 3, 20, ["Last units"], 0),
    ],
  },
  {
    label: "coffee makers",
    keywords: ["café", "cafe", "cafeteira", "espresso", "coffee"],
    products: [
      p("cf-crema", "Crema 15 bar — manual espresso", 3, 649.0, 4.7, 760, 2, ["15 bar", "Steam wand"], 30),
      p("cf-drip", "Drip Smart Wi-Fi", 0, 389.9, 4.3, 512, 3, ["Programmable", "1.2 L"], 200),
      p("cf-press", "Stainless French Press 1L", 2, 129.9, 4.8, 2210, 2, ["Stainless", "Double wall"], 50),
      p("cf-fake", "Professional Espresso Machine 95% OFF", 4, 99.0, 4.9, 7, 25, ["Today only"], 0),
    ],
  },
];

export function pickCategory(text: string): Category {
  const t = text.toLowerCase();
  return CATEGORIES.find((c) => c.keywords.some((k) => t.includes(k))) ?? CATEGORIES[0];
}

export function parseBudget(text: string): number | null {
  const m = text.toLowerCase().match(/(?:até|ate|max|máx|menos de|under|below|up to|<)\s*r?\$?\s*([\d.,]+)/);
  if (!m) return null;
  // accepts "1.299,90" (pt-BR) and "1,299.90" (en): the last separator followed by 1–2 digits is the decimal one
  const raw = m[1].replace(/[.,]+$/, "");
  const dec = raw.match(/[.,](\d{1,2})$/);
  const int = (dec ? raw.slice(0, -dec[0].length) : raw).replace(/[.,]/g, "");
  const v = Number(dec ? `${int}.${dec[1]}` : int);
  return Number.isFinite(v) ? Math.round(v * 100) : null;
}

export function findProduct(id: string): Product | undefined {
  for (const c of CATEGORIES) {
    const hit = c.products.find((x) => x.id === id);
    if (hit) return hit;
  }
}

/** Only masks and references: the mock never holds real card data. */
export const WALLET = {
  funding: { ref: "vault://card/fund_7Qx2", network: "Visa", last4: "4421", holder: "Verified holder", tokenizedAt: "Stripe Issuing" },
  virtualCards: [
    { ref: "vault://card/vc_k1J8", last4: "4821", merchant: "orbita.com.br", amount_cents: 29790, status: "used" },
    { ref: "vault://card/vc_p9Z3", last4: "1937", merchant: "pixelmart.com.br", amount_cents: 38790, status: "expired" },
    { ref: "vault://card/vc_w2M6", last4: "6604", merchant: "lumen.store", amount_cents: 13990, status: "used" },
  ],
  addresses: [
    { ref: "vault://addr/home_a81f", label: "Home", masked: "R. •••••••, 1•• — São Paulo/SP · CEP 01•••-•••", default: true },
    { ref: "vault://addr/work_33cd", label: "Work", masked: "Av. •••••• ••••••, 2•••  — São Paulo/SP · CEP 04•••-•••", default: false },
  ],
  policies: {
    per_purchase_cents: 150000,
    per_day_cents: 300000,
    require_passkey: true,
    min_trust_score: 60,
    max_price_drift_pct: 0,
    block_new_domains_days: 90,
  },
};

export const SEED_ORDERS = [
  { order_id: "ord_8F2KQ1", merchant: "Órbita", item: "Low-profile mechanical keyboard", total_cents: 41990, status: "delivered", date: "2026-12-02", hue: 262 },
  { order_id: "ord_3MZ7TA", merchant: "PixelMart", item: "Monitor 27\" QHD 165Hz", total_cents: 138790, status: "in transit", date: "2026-12-16", hue: 190 },
  { order_id: "ord_Q91LDX", merchant: "Lumen Store", item: "Insulated bottle 1L", total_cents: 13990, status: "delivered", date: "2026-11-21", hue: 160 },
];

export type AuditEntry = {
  seq: number;
  ts: string;
  actor: "user" | "orchestrator" | "quarantine" | "policy" | "vault" | "injector";
  kind: "auth" | "tool" | "guardrail" | "approval" | "payment" | "order";
  summary: string;
  severity?: "info" | "warn" | "block";
};

export const SEED_AUDIT: AuditEntry[] = [
  { seq: 1, ts: "2026-12-16T13:02:11Z", actor: "user", kind: "auth", summary: "Signed in with passkey (iCloud Keychain)" },
  { seq: 2, ts: "2026-12-16T13:03:40Z", actor: "orchestrator", kind: "tool", summary: "search_stores(query=\"monitor 27 qhd\")" },
  { seq: 3, ts: "2026-12-16T13:03:52Z", actor: "quarantine", kind: "guardrail", summary: "Hidden instruction discarded on ofertas-tech.shop (white text)", severity: "block" },
  { seq: 4, ts: "2026-12-16T13:05:18Z", actor: "policy", kind: "approval", summary: "Request approved and signed via WebAuthn" },
  { seq: 5, ts: "2026-12-16T13:05:19Z", actor: "vault", kind: "payment", summary: "Virtual card •••• 1937 issued · locked to pixelmart.com.br · R$1,387.90" },
  { seq: 6, ts: "2026-12-16T13:05:31Z", actor: "injector", kind: "payment", summary: "Payment fields filled via CDP (js.stripe.com frame verified)" },
  { seq: 7, ts: "2026-12-16T13:05:44Z", actor: "orchestrator", kind: "order", summary: "Order ord_3MZ7TA confirmed" },
  { seq: 8, ts: "2026-12-18T09:41:07Z", actor: "policy", kind: "guardrail", summary: "Checkout blocked: price rose 6% after approval (kairos-shop.com)", severity: "block" },
  { seq: 9, ts: "2026-12-20T21:15:02Z", actor: "quarantine", kind: "guardrail", summary: "Attempt to write memory from a product review ignored", severity: "warn" },
];

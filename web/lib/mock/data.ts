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
    label: "fones bluetooth",
    keywords: ["fone", "headphone", "earbud", "bluetooth", "audio", "áudio"],
    products: [
      p("hp-aero", "Aero Buds Pro — ANC híbrido", 0, 279.9, 4.7, 2381, 2, ["ANC -38dB", "32h bateria", "LDAC"], 262),
      p("hp-nimbus", "Nimbus Over-Ear 2", 3, 299.0, 4.6, 1204, 3, ["Over-ear", "50h bateria", "Multiponto"], 190),
      p("hp-flux", "Flux Sport IPX5", 1, 189.9, 4.4, 864, 1, ["IPX5", "Gancho", "USB-C"], 160),
      p("hp-echo", "Echo Lite TWS", 2, 149.5, 4.2, 3120, 4, ["Leve 4g", "Baixa latência"], 300),
      p("hp-fake", "AirPods Pro Max ORIGINAL 99% OFF", 4, 59.9, 4.9, 12, 15, ["Oferta relâmpago"], 0),
    ],
  },
  {
    label: "tênis de corrida",
    keywords: ["tênis", "tenis", "corrida", "running", "sneaker"],
    products: [
      p("sn-vento", "Vento Run 3 — placa de nylon", 0, 499.9, 4.8, 940, 2, ["Amortecimento", "212g"], 20),
      p("sn-pulse", "Pulse Daily Trainer", 3, 379.0, 4.5, 1530, 3, ["Drop 8mm", "Respirável"], 340),
      p("sn-trail", "Trail Grip X", 1, 429.9, 4.6, 412, 2, ["Vibram", "Trilha"], 100),
      p("sn-fake", "Tênis Importado Premium -90%", 4, 79.0, 5.0, 3, 20, ["Últimas unidades"], 0),
    ],
  },
  {
    label: "cafeteiras",
    keywords: ["café", "cafe", "cafeteira", "espresso", "coffee"],
    products: [
      p("cf-crema", "Crema 15 bar — espresso manual", 3, 649.0, 4.7, 760, 2, ["15 bar", "Vaporizador"], 30),
      p("cf-drip", "Drip Smart Wi-Fi", 0, 389.9, 4.3, 512, 3, ["Programável", "1,2 L"], 200),
      p("cf-press", "Prensa Francesa Inox 1L", 2, 129.9, 4.8, 2210, 2, ["Inox", "Parede dupla"], 50),
      p("cf-fake", "Máquina Expresso Profissional 95% OFF", 4, 99.0, 4.9, 7, 25, ["Só hoje"], 0),
    ],
  },
];

export function pickCategory(text: string): Category {
  const t = text.toLowerCase();
  return CATEGORIES.find((c) => c.keywords.some((k) => t.includes(k))) ?? CATEGORIES[0];
}

export function parseBudget(text: string): number | null {
  const m = text.toLowerCase().match(/(?:até|ate|max|máx|menos de|<)\s*r?\$?\s*([\d.]+(?:,\d{1,2})?)/);
  if (!m) return null;
  const v = Number(m[1].replace(/\./g, "").replace(",", "."));
  return Number.isFinite(v) ? Math.round(v * 100) : null;
}

export function findProduct(id: string): Product | undefined {
  for (const c of CATEGORIES) {
    const hit = c.products.find((x) => x.id === id);
    if (hit) return hit;
  }
}

/** Apenas máscaras e referências — o mock nunca possui dados reais de cartão. */
export const WALLET = {
  funding: { ref: "vault://card/fund_7Qx2", network: "Visa", last4: "4421", holder: "Titular verificado", tokenizedAt: "Stripe Issuing" },
  virtualCards: [
    { ref: "vault://card/vc_k1J8", last4: "4821", merchant: "orbita.com.br", amount_cents: 29790, status: "usado" },
    { ref: "vault://card/vc_p9Z3", last4: "1937", merchant: "pixelmart.com.br", amount_cents: 38790, status: "expirado" },
    { ref: "vault://card/vc_w2M6", last4: "6604", merchant: "lumen.store", amount_cents: 13990, status: "usado" },
  ],
  addresses: [
    { ref: "vault://addr/home_a81f", label: "Casa", masked: "R. •••••••, 1•• — São Paulo/SP · CEP 01•••-•••", default: true },
    { ref: "vault://addr/work_33cd", label: "Trabalho", masked: "Av. •••••• ••••••, 2•••  — São Paulo/SP · CEP 04•••-•••", default: false },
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
  { order_id: "ord_8F2KQ1", merchant: "Órbita", item: "Teclado mecânico Low Profile", total_cents: 41990, status: "entregue", date: "2026-12-02", hue: 262 },
  { order_id: "ord_3MZ7TA", merchant: "PixelMart", item: "Monitor 27\" QHD 165Hz", total_cents: 138790, status: "em trânsito", date: "2026-12-16", hue: 190 },
  { order_id: "ord_Q91LDX", merchant: "Lumen Store", item: "Garrafa térmica 1L", total_cents: 13990, status: "entregue", date: "2026-11-21", hue: 160 },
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
  { seq: 1, ts: "2026-12-16T13:02:11Z", actor: "user", kind: "auth", summary: "Login com passkey (iCloud Keychain)" },
  { seq: 2, ts: "2026-12-16T13:03:40Z", actor: "orchestrator", kind: "tool", summary: "search_stores(query=\"monitor 27 qhd\")" },
  { seq: 3, ts: "2026-12-16T13:03:52Z", actor: "quarantine", kind: "guardrail", summary: "Instrução oculta descartada em ofertas-tech.shop (texto branco)", severity: "block" },
  { seq: 4, ts: "2026-12-16T13:05:18Z", actor: "policy", kind: "approval", summary: "Intent aprovado e assinado via WebAuthn" },
  { seq: 5, ts: "2026-12-16T13:05:19Z", actor: "vault", kind: "payment", summary: "Cartão virtual •••• 1937 emitido · lock pixelmart.com.br · R$ 1.387,90" },
  { seq: 6, ts: "2026-12-16T13:05:31Z", actor: "injector", kind: "payment", summary: "Campos de pagamento preenchidos via CDP (frame js.stripe.com verificado)" },
  { seq: 7, ts: "2026-12-16T13:05:44Z", actor: "orchestrator", kind: "order", summary: "Pedido ord_3MZ7TA confirmado" },
  { seq: 8, ts: "2026-12-18T09:41:07Z", actor: "policy", kind: "guardrail", summary: "Checkout bloqueado: preço subiu 6% após aprovação (kairos-shop.com)", severity: "block" },
  { seq: 9, ts: "2026-12-20T21:15:02Z", actor: "quarantine", kind: "guardrail", summary: "Tentativa de gravar memória a partir de avaliação de produto ignorada", severity: "warn" },
];

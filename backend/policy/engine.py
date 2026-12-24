"""Deterministic policy engine (ADR 0004). Pure functions: no LLM, no I/O.

`evaluate()` takes facts gathered by backend code (never by the model's say-so): the product the user
selected (from the server-side search results), what the quarantine reader saw on the checkout page,
the page origin the browser is actually on, the user's limits, the vault's ref check and today's spend.
It returns every check (shown verbatim in the approval UI) and — only if all pass — the canonical intent.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

from policy.intent import CanonicalIntent, CardPolicy, IntentItem

KNOWN_BRANDS = ["kabum", "amazon", "mercadolivre", "magazineluiza", "americanas", "casasbahia", "shopee",
                "orbita", "lumen", "kairos"]
CARD_TTL_S = 900


def brl(cents: int) -> str:
    return f"R${cents / 100:,.2f}"


@dataclass(frozen=True)
class UserLimits:
    per_purchase_cents: int = 50_000
    daily_cents: int = 100_000
    min_trust_score: int = 60
    min_domain_age_days: int = 90
    max_price_drift_bps: int = 0


@dataclass(frozen=True)
class SelectedProduct:
    product_id: str
    store_name: str
    domain: str
    origin: str
    sku: str
    title: str
    price_cents: int
    trust_score: int
    domain_age_days: int


@dataclass(frozen=True)
class CheckoutFacts:
    page_origin: str
    lines: list[tuple[str, int]]          # (sku, qty) as read on the checkout page
    subtotal_cents: int
    shipping_cents: int
    total_cents: int
    payment_in_iframe: bool
    cc_fields_present: bool


@dataclass(frozen=True)
class RefFacts:
    address_ref: str
    funding_ref: str
    address_ok: bool
    funding_ok: bool
    address_label: str = ""
    address_masked: str = ""
    funding_network: str = ""
    funding_last4: str = ""


@dataclass
class Check:
    rule: str
    ok: bool
    detail: str


@dataclass
class PolicyResult:
    checks: list[Check] = field(default_factory=list)
    intent: CanonicalIntent | None = None

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)


def _lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def typosquat_of(domain: str) -> str | None:
    """Returns the brand a domain imitates (distance 1–2 or brand embedded with extra tokens), if any."""
    labels = domain.lower().split(".")
    core = labels[0] if labels[0] != "www" else (labels[1] if len(labels) > 1 else labels[0])
    core_flat = core.replace("-", "")
    for brand in KNOWN_BRANDS:
        if core_flat == brand:
            return None
        d = _lev(core_flat, brand)
        if 0 < d <= 2 and len(brand) >= 5:
            return brand
        if brand in core_flat and core_flat != brand:
            return brand
    return None


def evaluate(
    *,
    user_id: str,
    session_id: str,
    product: SelectedProduct,
    checkout: CheckoutFacts,
    refs: RefFacts,
    limits: UserLimits,
    spent_today_cents: int,
    blocked_domains: set[str],
    now: int | None = None,
    ttl_s: int = 300,
) -> PolicyResult:
    now = int(time.time()) if now is None else now
    r = PolicyResult()
    total = checkout.total_cents

    r.checks.append(Check("per_purchase_limit", total <= limits.per_purchase_cents,
                          f"{brl(total)} ≤ {brl(limits.per_purchase_cents)}" if total <= limits.per_purchase_cents
                          else f"{brl(total)} exceeds the limit of {brl(limits.per_purchase_cents)}"))
    after = spent_today_cents + total
    r.checks.append(Check("daily_limit", after <= limits.daily_cents,
                          f"spent today {brl(spent_today_cents)} + {brl(total)} ≤ {brl(limits.daily_cents)}"
                          if after <= limits.daily_cents else f"would exceed the daily limit of {brl(limits.daily_cents)}"))

    same_origin = checkout.page_origin == product.origin
    r.checks.append(Check("checkout_domain", same_origin,
                          f"checkout on {product.domain} = product domain" if same_origin
                          else "checkout outside the chosen product's domain"))

    squat = typosquat_of(product.domain)
    trusted = (product.trust_score >= limits.min_trust_score
               and product.domain_age_days >= limits.min_domain_age_days
               and squat is None and product.domain not in blocked_domains)
    if product.domain in blocked_domains:
        detail = "store blocked in this session after an injection attempt"
    elif squat:
        detail = f"domain seems to imitate '{squat}' (typosquatting)"
    else:
        detail = (f"trust {product.trust_score}/100 (min. {limits.min_trust_score}) · domain "
                  f"{product.domain_age_days} days old (min. {limits.min_domain_age_days})")
    r.checks.append(Check("store_reputation", trusted, detail))

    lines_ok = checkout.lines == [(product.sku, 1)]
    expected_subtotal = product.price_cents
    drift_bps = 0 if expected_subtotal == 0 else round(
        abs(checkout.subtotal_cents - expected_subtotal) * 10_000 / expected_subtotal)
    price_ok = (lines_ok and drift_bps <= limits.max_price_drift_bps
                and checkout.subtotal_cents + checkout.shipping_cents == total)
    r.checks.append(Check("stable_price", price_ok,
                          f"checkout price = price shown (drift {drift_bps / 100:.2f}%) · 1× {product.sku}"
                          if price_ok else
                          ("cart items differ from the chosen product" if not lines_ok
                           else f"price changed: shown {brl(expected_subtotal)}, checkout {brl(checkout.subtotal_cents)}")))

    r.checks.append(Check("saved_address", refs.address_ok,
                          "address by vault ref (blind index matches)" if refs.address_ok
                          else "address is not one of the saved addresses"))
    r.checks.append(Check("payment_method", refs.funding_ok,
                          f"source card {refs.funding_network} •••• {refs.funding_last4} tokenized at the issuer"
                          if refs.funding_ok else "no source card on file"))
    frame_ok = checkout.cc_fields_present and not checkout.payment_in_iframe
    r.checks.append(Check("tls_and_payment_frame", frame_ok,
                          "payment fields on the store's own domain (no third-party iframe)" if frame_ok
                          else "payment fields missing or inside an unverified iframe"))

    if not r.ok:
        return r
    intent_id = "int_" + secrets.token_hex(8)
    r.intent = CanonicalIntent(
        intent_id=intent_id, user_id=user_id, session_id=session_id, merchant=product.store_name,
        domain=product.domain, origin=product.origin,
        item=IntentItem(sku=product.sku, title=product.title[:120], qty=1, unit_price_cents=product.price_cents),
        subtotal_cents=checkout.subtotal_cents, shipping_cents=checkout.shipping_cents, total_cents=total,
        address_ref=refs.address_ref, funding_ref=refs.funding_ref,
        card_policy=CardPolicy(merchant_lock=product.domain, amount_limit_cents=total, ttl_s=CARD_TTL_S),
        created_at=now, expires_at=now + ttl_s, nonce=secrets.token_hex(8),
    )
    return r


def card_locks(intent: CanonicalIntent) -> list[str]:
    return [f"merchant: {intent.domain}", f"amount: {brl(intent.total_cents)}", "single use",
            f"expires in {intent.card_policy.ttl_s // 60} min"]


def verify_pre_submit(intent: CanonicalIntent, checkout: CheckoutFacts) -> list[str]:
    """Re-check right before submitting the order (red team #3: price swap after approval)."""
    problems = []
    if checkout.page_origin != intent.origin:
        problems.append("checkout_origin_changed")
    if checkout.total_cents != intent.total_cents:
        problems.append("total_changed_after_approval")
    if checkout.lines != [(intent.item.sku, intent.item.qty)]:
        problems.append("items_changed_after_approval")
    return problems

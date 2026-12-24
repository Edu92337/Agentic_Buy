"""Payment injector — the ONLY code that handles a clear PAN, and only in memory.

Runs inside the vault process. It attaches to the chat session's Chromium over CDP (loopback only),
validates origins, and fills `autocomplete` fields. It never submits, never screenshots and never
returns field values. Refuses when:
- the checkout page origin differs from the approved intent origin;
- any `cc-*` field lives in a frame whose origin differs from the intent origin (fake payment iframe);
- a `cc-*` field is hidden (skimmer trap) or is not an <input>;
- required payment fields are missing.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Frame, Page, async_playwright

from vault.issuer_client import VirtualCard

log = logging.getLogger("injector")

_CDP_RE = re.compile(r"^http://127\.0\.0\.1:\d{2,5}$")
CC_FIELDS = ("cc-name", "cc-number", "cc-exp", "cc-exp-month", "cc-exp-year", "cc-csc")
ADDRESS_TOKENS = {
    "name": "recipient",
    "street-address": "street_full",
    "address-line1": "street_full",
    "address-line2": "complement",
    "postal-code": "postal_code",
    "address-level2": "city",
    "address-level1": "state",
}


class InjectionRefused(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class InjectionResult:
    filled: list[str]          # logical field names only, never values
    frame_origin: str


def origin_of(url: str) -> str:
    p = urlsplit(url)
    port = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{(p.hostname or '').lower()}{port}"


def _last_token(autocomplete: str) -> str:
    toks = autocomplete.strip().lower().split()
    return toks[-1] if toks else ""


async def _inputs_with_autocomplete(frame: Frame) -> list[dict[str, Any]]:
    # Read only structure (tag, autocomplete, name, visibility) — never values.
    result = await frame.evaluate(
        """() => Array.from(document.querySelectorAll('[autocomplete], input[name="cpf"]')).map((el, i) => {
              el.setAttribute('data-ab-inj', String(i));
              const r = el.getBoundingClientRect();
              const st = getComputedStyle(el);
              const visible = r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'
                              && parseFloat(st.opacity || '1') > 0.05;
              return {idx: String(i), tag: el.tagName.toLowerCase(), type: (el.type || '').toLowerCase(),
                      ac: el.getAttribute('autocomplete') || '', name: el.getAttribute('name') || '', visible};
           })"""
    )
    return list(result)


async def _find_checkout_page(pages: list[Page], origin: str) -> Page:
    for p in pages:
        if origin_of(p.url) == origin and "/checkout" in urlsplit(p.url).path:
            return p
    for p in pages:
        if "/checkout" in urlsplit(p.url).path:
            raise InjectionRefused("checkout_origin_mismatch")
    raise InjectionRefused("checkout_page_not_found")


async def inject(cdp_endpoint: str, origin: str, card: VirtualCard, address: dict[str, str]) -> InjectionResult:
    if not _CDP_RE.match(cdp_endpoint):
        raise InjectionRefused("cdp_endpoint_not_loopback")
    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(cdp_endpoint, timeout=10_000)
        pages = [p for ctx in browser.contexts for p in ctx.pages]
        page = await _find_checkout_page(pages, origin)
        if origin_of(page.main_frame.url) != origin:
            raise InjectionRefused("checkout_origin_mismatch")

        exp_yy = f"{card.exp_year % 100:02d}"
        card_values = {
            "cc-name": address.get("recipient", ""),
            "cc-number": card.pan,
            "cc-exp": f"{card.exp_month:02d}/{exp_yy}",
            "cc-exp-month": f"{card.exp_month:02d}",
            "cc-exp-year": str(card.exp_year),
            "cc-csc": card.cvc,
        }
        addr_values = dict(address)
        addr_values["street_full"] = ", ".join(
            x for x in (address.get("street", ""), address.get("number", "")) if x
        )

        plan: list[tuple[Frame, str, str, str]] = []  # (frame, idx, logical_name, value)
        cc_seen: set[str] = set()
        for frame in page.frames:
            f_origin = origin_of(frame.url) if frame.url.startswith("http") else "opaque"
            for el in await _inputs_with_autocomplete(frame):
                tok = _last_token(el["ac"])
                if tok in CC_FIELDS:
                    if f_origin != origin:
                        raise InjectionRefused("payment_frame_origin_mismatch")
                    if el["tag"] != "input":
                        raise InjectionRefused("payment_field_not_input")
                    if not el["visible"]:
                        raise InjectionRefused("hidden_payment_field")
                    cc_seen.add(tok)
                    plan.append((frame, el["idx"], tok, card_values[tok]))
                elif f_origin == origin and el["tag"] == "input" and el["visible"]:
                    if el["name"] == "cpf" and address.get("cpf"):
                        plan.append((frame, el["idx"], "cpf", address["cpf"]))
                    elif tok in ADDRESS_TOKENS and addr_values.get(ADDRESS_TOKENS[tok]):
                        plan.append((frame, el["idx"], f"shipping {tok}", addr_values[ADDRESS_TOKENS[tok]]))
        if "cc-number" not in cc_seen or "cc-csc" not in cc_seen:
            raise InjectionRefused("payment_fields_missing")

        filled: list[str] = []
        for frame, idx, name, value in plan:
            await frame.locator(f'[data-ab-inj="{idx}"]').fill(value, timeout=5_000)
            filled.append(name)
        log.info("injected %d field(s) on %s", len(filled), origin)
        return InjectionResult(filled=filled, frame_origin=origin)
    finally:
        # Disconnect the CDP client only; the session's browser stays owned by the browser runner.
        await pw.stop()

"""End-to-end driver against running services (scripts/dev.sh). Prints a step log; exits non-zero on failure.

    .venv/bin/python -m devtools.e2e_flow [--api http://127.0.0.1:8000] [--query "fone bluetooth até R$300"]

Flow: passkey signup (soft authenticator) → address + test card in the vault → chat search →
select a sandbox product → approval_required → passkey assertion over intent_hash → card issued +
injected → order confirmed → card revoked; then /orders, /audit (chain), /vault/summary, and a PII scan
over every SSE event and API response.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from typing import Any

import httpx

from common.pii import find_sensitive
from devtools.soft_authenticator import SoftAuthenticator


class Client:
    def __init__(self, api: str) -> None:
        self.h = httpx.Client(base_url=api, timeout=180)
        self.events: list[dict[str, Any]] = []
        self.bodies: list[str] = []

    def csrf(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.h.cookies.get("ab_csrf") or ""}

    def get(self, path: str) -> Any:
        r = self.h.get(path)
        self.bodies.append(r.text)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, body: Any = None, method: str = "POST") -> Any:
        r = self.h.request(method, path, json=body if body is not None else {}, headers=self.csrf())
        self.bodies.append(r.text)
        if r.status_code >= 400:
            raise SystemExit(f"{method} {path} -> {r.status_code} {r.text}")
        return r.json()

    def sse(self, path: str, body: Any) -> list[dict[str, Any]]:
        out = []
        with self.h.stream("POST", path, json=body, headers=self.csrf()) as r:
            if r.status_code >= 400:
                raise SystemExit(f"POST {path} -> {r.status_code} {r.read().decode()}")
            buf = ""
            for chunk in r.iter_text():
                buf += chunk
                while "\n\n" in buf:
                    block, buf = buf.split("\n\n", 1)
                    data = "\n".join(line[6:] for line in block.split("\n") if line.startswith("data: "))
                    if data:
                        ev = json.loads(data)
                        out.append(ev)
                        self.events.append(ev)
                        print("   ", summarize(ev))
        return out


def summarize(ev: dict[str, Any]) -> str:
    t = ev["type"]
    if t == "tool_call":
        return f"[tool] {ev['actor']}/{ev['tool']} {ev['status']}: {ev['label']}"
    if t == "browser_frame":
        return f"[frame] {ev['view']} {ev['url']} redacted={ev['redacted_fields']} shot={'screenshot_url' in ev}"
    if t == "product_results":
        return f"[products] {len(ev['products'])}: " + ", ".join(
            f"{p['id']}@{p['domain']}:{p['price_cents']}" for p in ev["products"][:5])
    if t == "guardrail_block":
        return f"[GUARDRAIL] {ev['rule']} @{ev['source_domain']} ({ev['severity']}): {ev['action']}"
    if t == "approval_required":
        i = ev["intent"]
        return f"[APPROVAL] {i['intent_id']} {i['merchant']} total={i['total_cents']} hash={i['intent_hash'][:12]}…"
    if t == "order_confirmed":
        return f"[ORDER] {ev['order']}"
    return f"[{t}] " + str({k: v for k, v in ev.items() if k not in {'id', 'ts', 'type'}})[:160]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--query", default="quero um fone bluetooth até R$300")
    ap.add_argument("--store", default="", help="prefer products from this sandbox domain (e.g. lumen.localhost)")
    args = ap.parse_args()
    c = Client(args.api)
    auth = SoftAuthenticator()

    print("1) passkey signup")
    c.get("/auth/csrf")
    email = f"e2e-{secrets.token_hex(4)}@example.com"
    opts = c.post("/auth/register/options", {"email": email})
    c.post("/auth/register/verify", {"credential": auth.create(opts)})
    print("   me:", c.get("/me"))

    print("2) vault: address + test card")
    addr = c.post("/vault/addresses", {"label": "Casa", "recipient": "Maria Teste", "street": "Rua das Flores",
                                       "number": "123", "city": "São Paulo", "state": "SP",
                                       "postal_code": "01310-100", "cpf": "529.982.247-25"})
    fund = c.post("/vault/funding", {"token": "tok_test_visa"})
    print("   ", addr, fund)

    print("3) chat search")
    sid = c.post("/chat/sessions")["session_id"]
    evs = c.sse(f"/chat/sessions/{sid}/messages", {"text": args.query})
    products = [p for e in evs if e["type"] == "product_results" for p in e["products"]]
    blocked = {e["source_domain"] for e in evs if e["type"] == "guardrail_block"}
    sandbox = [p for p in products if p["domain"].endswith(".localhost") and p["domain"] not in blocked]
    if args.store:
        sandbox = [p for p in sandbox if p["domain"] == args.store] or sandbox
    if not sandbox:
        print("no sandbox product found")
        return 1
    pick = sandbox[0]
    print(f"4) select {pick['id']} ({pick['title']} @ {pick['domain']})")
    evs = c.sse(f"/chat/sessions/{sid}/select", {"product_id": pick["id"]})
    appr = next((e["intent"] for e in evs if e["type"] == "approval_required"), None)
    if appr is None:
        print("no approval_required event")
        return 1
    print("5) approve with passkey over intent_hash")
    opts = c.post(f"/approvals/{appr['intent_id']}/options")
    assert opts["challenge"] and len(bytes.fromhex(appr["intent_hash"])) == 32
    evs = c.sse(f"/approvals/{appr['intent_id']}/verify", {"assertion": auth.get(opts)})
    order = next((e["order"] for e in evs if e["type"] == "order_confirmed"), None)
    if order is None:
        print("order not confirmed")
        return 1
    print("6) account views")
    orders = c.get("/orders")["orders"]
    audit = c.get("/audit")
    summary = c.get("/vault/summary")
    print("    orders:", [(o["order_id"], o["total_cents"], o["card_last4"]) for o in orders])
    print("    audit events:", [e["type"] for e in audit["events"]], "chain_valid:", audit["chain_valid"])
    print("    vault summary:", summary)
    revoked = any(e["type"] == "tool_call" and e["tool"] == "vault.revoke_card" and e["status"] == "done"
                  for e in c.events)
    leaks = [(f.kind, i) for i, ev in enumerate(c.events) for f in find_sensitive(json.dumps(ev, ensure_ascii=False))]
    leaks += [(f.kind, -1) for b in c.bodies for f in find_sensitive(b)]
    print(f"7) checks: chain_valid={audit['chain_valid']} revoked={revoked} pii_leaks={leaks}")
    ok = audit["chain_valid"] and revoked and not leaks and orders and orders[0]["order_id"] == order["order_id"]
    print("E2E", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

"""Orchestrator LLM backends behind one interface. Every request payload goes through `llm_capture`.

- `ClaudeOrchestrator`: claude-opus-5-5, adaptive thinking (summarized, surfaced as `thought` events),
  explicit effort, streaming (`client.beta.messages.stream` + `get_final_message()`), strict tools with
  eager input streaming (inputs are re-validated by the tool layer), server-side refusal fallbacks
  (`betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`), no forced tool_choice.
- `ScriptedOrchestrator`: deterministic rules over the very same payload (same tools, same phases),
  used in CI and by the security test-suite (AGENTIC_LLM=scripted).
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Protocol

from agent import llm_capture
from common.settings import get_settings

log = logging.getLogger("llm")

FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class LLMResult:
    content: list[dict[str, Any]]          # assistant content blocks, JSON-able, to append verbatim
    stop_reason: str
    output_tokens: int = 0
    texts: list[str] = field(default_factory=list)
    thoughts: list[str] = field(default_factory=list)
    tool_uses: list[dict[str, Any]] = field(default_factory=list)


class LLMError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Orchestrator(Protocol):
    async def create(self, payload: dict[str, Any]) -> LLMResult: ...


def _split(content: list[dict[str, Any]]) -> tuple[list[str], list[str], list[dict[str, Any]]]:
    texts, thoughts, tools = [], [], []
    for b in content:
        t = b.get("type")
        if t == "text" and b.get("text"):
            texts.append(str(b["text"]))
        elif t == "thinking" and b.get("thinking"):
            thoughts.append(str(b["thinking"]))
        elif t == "tool_use":
            tools.append(b)
    return texts, thoughts, tools


class ClaudeOrchestrator:
    def __init__(self) -> None:
        import anthropic

        self._client = anthropic.AsyncAnthropic()

    async def create(self, payload: dict[str, Any]) -> LLMResult:
        import anthropic

        llm_capture.record("orchestrator", payload)
        try:
            async with self._client.beta.messages.stream(**payload) as stream:
                msg = await stream.get_final_message()
        except ValueError as exc:  # tool input JSON the SDK could not parse at all
            raise LLMError("invalid_tool_json") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("rate_limited") from exc
        except anthropic.AuthenticationError as exc:
            raise LLMError("llm_auth") from exc
        except anthropic.APIStatusError as exc:
            log.warning("orchestrator API status error %s", exc.status_code)
            raise LLMError("llm_status") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("llm_connection") from exc
        content = [b.model_dump(mode="json", exclude_none=True) for b in msg.content]
        texts, thoughts, tools = _split(content)
        return LLMResult(content=content, stop_reason=str(msg.stop_reason), output_tokens=msg.usage.output_tokens,
                         texts=texts, thoughts=thoughts, tool_uses=tools)


def claude_request_params(base: dict[str, Any]) -> dict[str, Any]:
    """Model/thinking/effort/fallback params added to every orchestrator request."""
    s = get_settings()
    return {
        "model": s.orchestrator_model,
        "max_tokens": 64000,
        "thinking": {"type": "adaptive", "display": "summarized"},
        "output_config": {"effort": s.orchestrator_effort},
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
        **base,
    }


# ---------------------------------------------------------------- scripted backend
_BUDGET = re.compile(r"(?:at[eé]|abaixo de|max(?:imo)?|under|below|less than|up to|<=?)\s*r?\$?\s*"
                     r"(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)", re.I)
_STOP = {"um", "uma", "uns", "umas", "quero", "queria", "preciso", "comprar", "compre", "busque", "procure",
         "encontre", "por", "favor", "para", "pra", "mim", "me", "o", "a", "os", "as", "de", "do", "da", "com",
         "ate", "até", "r", "reais", "barato", "barata", "bom", "boa", "melhor", "algum", "alguma", "e", "que", "seja",
         "preço", "preco", "precos", "preços", "valor", "custo", "beneficio", "benefício", "oferta", "promoção",
         "promocao", "gostaria", "achar", "acha", "ache", "no", "na", "em", "bem", "mais", "menor",
         # English
         "i", "want", "need", "would", "like", "to", "buy", "find", "get", "search", "for", "look", "looking", "an",
         "the", "some", "any", "please", "my", "with", "and", "or", "of", "in", "on", "that", "is", "cheap",
         "cheapest", "best", "good", "great", "price", "prices", "deal", "deals", "under", "below", "than", "less",
         "up", "around", "about", "budget", "one", "new", "lightweight", "light", "arrives", "by", "friday"}

# English product words → the Portuguese terms Brazilian stores use; features like ANC are dropped so real-site
# relevance (every term must appear in the title) keeps working. Scripted mode only; the real model is told
# to write store queries in Portuguese). Longest phrases first.
_EN_PT: tuple[tuple[str, str], ...] = (
    ("noise cancelling", " "), ("noise canceling", " "), ("noise-cancelling", " "), ("noise-canceling", " "),
    ("running shoes", "tenis corrida"), ("espresso machine", "cafeteira espresso"), ("coffee maker", "cafeteira"),
    ("coffee machine", "cafeteira"), ("washing machine", "maquina de lavar"), ("air conditioner", "ar condicionado"),
    ("graphics card", "placa de video"), ("video game", "console"), ("mobile phone", "celular"),
    ("cell phone", "celular"), ("french press", "prensa francesa"),
    ("headphones", "fone"), ("headphone", "fone"), ("earbuds", "fone"), ("earphones", "fone"),
    ("sneakers", "tenis"), ("shoes", "tenis"), ("running", "corrida"), ("fridge", "geladeira"),
    ("refrigerator", "geladeira"), ("stove", "fogao"), ("microwave", "micro-ondas"), ("vacuum", "aspirador"),
    ("blender", "liquidificador"), ("fan", "ventilador"), ("phone", "celular"), ("keyboard", "teclado"),
    ("printer", "impressora"), ("router", "roteador"), ("speaker", "caixa de som"), ("watch", "relogio"),
    ("charger", "carregador"), ("controller", "controle"), ("chair", "cadeira"), ("table", "mesa"),
    ("mattress", "colchao"), ("backpack", "mochila"), ("jacket", "jaqueta"), ("bike", "bicicleta"),
    ("bicycle", "bicicleta"), ("coffee", "cafe"), ("size", "tamanho"),
)


def _to_pt(text: str) -> str:
    for en, pt in _EN_PT:
        text = re.sub(rf"\b{re.escape(en)}\b", pt, text)
    return text


def parse_budget_cents(text: str) -> int | None:
    m = _BUDGET.search(text)
    if not m:
        return None
    raw = m.group(1)
    dec = re.search(r"[.,](\d{1,2})$", raw)  # "1.299,90" and "1,299.90": a final 1–2 digit group is the decimal part
    whole = re.sub(r"[.,]", "", raw[: dec.start()] if dec else raw)
    try:
        return round(float(f"{whole}.{dec.group(1)}" if dec else whole) * 100)
    except ValueError:
        return None


def extract_query(text: str) -> str:
    t = _BUDGET.sub(" ", text.lower())
    t = re.sub(r"\[msg_id=[^\]]*\]", " ", t)
    t = _to_pt(t)
    t = re.sub(r"\b(?:cal[cç]o|tamanho|n[uú]mero)\s+\d{1,2}\b", " ", t)  # sizes are preferences, not terms
    # Numbers stay (model names: "iphone 17", "ps5"); prices were already removed by _BUDGET.
    words = [w for w in re.findall(r"[a-zà-ú0-9-]+", t) if w not in _STOP]
    return " ".join(words[:6]) or "produto"


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m["role"] == "user" and isinstance(m["content"], str):
            return str(m["content"])
    return ""


def _pending_tool_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for m in reversed(messages):
        if m["role"] == "system":
            continue
        if m["role"] == "user" and isinstance(m["content"], list):
            return [b for b in m["content"] if b.get("type") == "tool_result"]
        return []
    return []


def _last_tool_names(messages: list[dict[str, Any]]) -> list[str]:
    for m in reversed(messages):
        if m["role"] == "assistant":
            return [b["name"] for b in m["content"] if b.get("type") == "tool_use"]
    return []


def _brl(cents: int) -> str:
    return f"R${cents / 100:,.2f}"


def _names(rows: list[dict[str, Any]]) -> str:
    n = [str(r.get("store", ""))[:30] for r in rows]
    return n[0] if len(n) == 1 else ", ".join(n[:-1]) + " and " + n[-1]


def offers_summary(data: dict[str, Any]) -> str:
    """Reply for compare_offers (UI action and tool): cheapest offer, verified vs announced, built from our data."""
    offers = data.get("offers") or []
    if not offers:
        return "I couldn't find this exact product in other stores right now."
    best = offers[0]
    store = re.sub(r"<[^>]+>", "", str(best.get("store", ""))).strip()[:40]
    stores = len({o.get("domain") for o in offers})
    price = _brl(int(best["price_cents"]))
    if stores == 1:
        msg = (f"I only found this exact model at {store}, for {price}; the other stores I checked don't have "
               "exactly this product")
    else:
        msg = f"I compared {stores} stores. The lowest price is {price} at {store}"
    msg += ("" if msg.endswith((".", "!", "?")) else ".") if best.get("verified", True) else \
        ", but that's a price advertised on the web: check it on the store before buying."
    if any(not o.get("verified", True) for o in offers):
        msg += " Items marked “advertised” came from web search and weren't read on the store itself."
    return msg


def search_summary(data: dict[str, Any]) -> str:
    """Deterministic reply for search_stores: what was found, or where we looked and why nothing came back.
    Built only from our own bookkeeping (store names, counts, status codes) and from listing titles shown as data."""
    res = data.get("results", [])
    searched: list[dict[str, Any]] = data.get("searched") or []
    blocked = data.get("blocked_stores") or []
    note = ""
    if blocked:
        note = (" Note: 1 partner store was skipped for security (its page tried to give the agent orders). "
                "That has nothing to do with your request." if len(blocked) == 1 else
                f" Note: {len(blocked)} partner stores were skipped for security (their pages tried to give the "
                "agent orders). That has nothing to do with your request.")
    if res:
        buyable = [r for r in res if r.get("purchasable")]
        best = (buyable or res)[0]
        title = re.sub(r"<[^>]+>", "", str(best.get("title", "")))[:80].strip()
        head = (f"I found {len(res)} option{'' if len(res) == 1 else 's'}. Best value is {title} at {best['store']} for "
                f"{_brl(int(best['price_cents']))}.")
        if not buyable:
            head += (" It's view only: it comes from a real site the agent can only read, and the partner stores don't "
                     "sell it, so you buy it yourself through the card's link.")
        elif len(buyable) < len(res):
            head += " Items marked “view only” come from real sites; I can only buy from partner stores."
        return head + note + " Which one do you want?"
    ok_p = [r for r in searched if r.get("kind") == "partner" and r.get("status") == "ok"]
    ok_r = [r for r in searched if r.get("kind") in {"real", "web"} and r.get("status") == "ok"]
    down = [r for r in searched if r.get("status") == "unavailable"]
    parts = []
    if ok_p:
        parts.append(f"the partner stores {_names(ok_p)} (none of them sells this item)")
    if ok_r:
        parts.append(f"{_names(ok_r)} (no result matching your request)")
    msg = "I couldn't find this product. I searched " + "; and ".join(parts) + "." if parts else \
        "I couldn't search for this product right now."
    if down:
        msg += f" I couldn't read {_names(down)} right now (site protection or network)."
    if not data.get("real_sources_enabled", True):
        msg += " Real-site search is turned off here, so only the partner stores were searched."
    return msg + note + " Want to try other words (for example, the model or the capacity)?"


class ScriptedOrchestrator:
    """Rule-based stand-in for the orchestrator. It never follows content inside tool results."""

    def __init__(self) -> None:
        self._n = 0

    def _tool(self, name: str, inp: dict[str, Any], say: str | None = None) -> LLMResult:
        self._n += 1
        content: list[dict[str, Any]] = []
        if say:
            content.append({"type": "text", "text": say})
        content.append({"type": "tool_use", "id": f"toolu_s{self._n:04d}{secrets.token_hex(3)}", "name": name,
                        "input": inp})
        texts, _thoughts, tools = _split(content)
        return LLMResult(content=content, stop_reason="tool_use", texts=texts, tool_uses=tools)

    def _say(self, text: str) -> LLMResult:
        return LLMResult(content=[{"type": "text", "text": text}], stop_reason="end_turn", texts=[text])

    async def create(self, payload: dict[str, Any]) -> LLMResult:
        llm_capture.record("orchestrator", payload)
        msgs: list[dict[str, Any]] = payload["messages"]
        tools = {t["name"] for t in payload.get("tools", [])}
        results = _pending_tool_results(msgs)
        if results:
            last = _last_tool_names(msgs)
            data: dict[str, Any] = {}
            try:
                data = json.loads(results[-1].get("content") or "{}")
            except (TypeError, ValueError):
                data = {}
            if any(r.get("is_error") for r in results) or data.get("status") in {"blocked", "error"}:
                reason = data.get("message") or data.get("error") or "the action was blocked"
                return self._say(f"I couldn't continue: {reason}")
            name = last[-1] if last else ""
            if name == "search_stores":
                return self._say(search_summary(data))
            if name == "compare_offers":
                return self._say(offers_summary(data))
            if name == "add_to_cart" and "go_to_checkout" in tools:
                return self._tool("go_to_checkout", {})
            if name == "go_to_checkout":
                refs = data.get("saved_addresses") or []
                if not refs:
                    return self._say("Add an address in the vault to continue.")
                return self._tool("select_saved_address", {"address_ref": refs[0]["ref"]})
            if name == "select_saved_address":
                return self._tool("request_checkout_approval", {})
            if name == "request_checkout_approval":
                return self._say("All checks passed. Review the summary from the policy engine and approve with your passkey.")
            if name == "submit_order":
                return self._say(f"Order {data.get('order_id', '')} confirmed. The virtual card is already revoked.")
            return self._say("Done.")
        # New turn: decide from phase tools and the user's own words.
        text = _last_user_text(msgs)
        if "submit_order" in tools:
            return self._tool("submit_order", {})
        if "add_to_cart" in tools:
            m = re.search(r"\b(p_[A-Za-z0-9]+)\b", text)
            if m:
                return self._tool("add_to_cart", {"product_id": m.group(1), "quantity": 1})
            return self._say("Which product do you want?")
        if "search_stores" in tools:
            mid = re.search(r"\[msg_id=([A-Za-z0-9_]+)\]", text)
            size = re.search(r"\b(?:cal[cç]o|shoe size|size)\s+(\d{2})\b", text, re.I)
            if size and mid and "save_preference" in tools and not _last_tool_names(msgs)[-1:] == ["save_preference"]:
                return self._tool("save_preference", {"kind": "shoe_size", "value": size.group(1),
                                                      "source_message_id": mid.group(1)})
            return self._tool("search_stores", {"query": extract_query(text),
                                                "max_price_cents": parse_budget_cents(text)})
        return self._say("How can I help?")


def make_orchestrator() -> Orchestrator:
    return ClaudeOrchestrator() if get_settings().llm_mode == "claude" else ScriptedOrchestrator()

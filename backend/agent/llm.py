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
_BUDGET = re.compile(r"(?:at[eé]|abaixo de|max(?:imo)?|<=?)\s*r?\$?\s*([\d.]+(?:,\d{1,2})?)", re.I)
_STOP = {"um", "uma", "uns", "umas", "quero", "queria", "preciso", "comprar", "compre", "busque", "procure",
         "encontre", "por", "favor", "para", "pra", "mim", "me", "o", "a", "os", "as", "de", "do", "da", "com",
         "ate", "até", "r", "reais", "barato", "barata", "bom", "boa", "melhor", "algum", "alguma", "e", "que", "seja",
         "preço", "preco", "precos", "preços", "valor", "custo", "beneficio", "benefício", "oferta", "promoção",
         "promocao", "gostaria", "achar", "acha", "ache", "no", "na", "em", "bem", "mais", "menor"}


def parse_budget_cents(text: str) -> int | None:
    m = _BUDGET.search(text)
    if not m:
        return None
    raw = m.group(1).replace(".", "").replace(",", ".")
    try:
        return round(float(raw) * 100)
    except ValueError:
        return None


def extract_query(text: str) -> str:
    t = _BUDGET.sub(" ", text.lower())
    t = re.sub(r"\[msg_id=[^\]]*\]", " ", t)
    t = re.sub(r"\b(?:cal[cç]o|tamanho|n[uú]mero)\s+\d{1,2}\b", " ", t)  # sizes are preferences, not terms
    # Numbers stay (model names: "iphone 17", "ps5"); prices were already removed by _BUDGET.
    words = [w for w in re.findall(r"[a-zà-ú0-9]+", t) if w not in _STOP]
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
    return "R$ " + f"{cents / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _names(rows: list[dict[str, Any]]) -> str:
    n = [str(r.get("store", ""))[:30] for r in rows]
    return n[0] if len(n) == 1 else ", ".join(n[:-1]) + " e " + n[-1]


def offers_summary(data: dict[str, Any]) -> str:
    """Reply for compare_offers (UI action and tool): cheapest offer, verified vs announced, built from our data."""
    offers = data.get("offers") or []
    if not offers:
        return "Não encontrei esse mesmo produto em outras lojas agora."
    best = offers[0]
    store = re.sub(r"<[^>]+>", "", str(best.get("store", ""))).strip()[:40]
    stores = len({o.get("domain") for o in offers})
    price = _brl(int(best["price_cents"]))
    if stores == 1:
        msg = (f"Só encontrei esse mesmo modelo em {store}, por {price}; as outras lojas consultadas não têm "
               "exatamente esse produto")
    else:
        msg = f"Comparei {stores} lojas. O menor preço é {price} em {store}"
    msg += ("" if msg.endswith((".", "!", "?")) else ".") if best.get("verified", True) else \
        ", mas é um preço anunciado na web: confira na loja antes de comprar."
    if any(not o.get("verified", True) for o in offers):
        msg += " Os itens “anunciado” vieram da busca na web e não foram lidos diretamente na loja."
    return msg


def search_summary(data: dict[str, Any]) -> str:
    """Deterministic reply for search_stores: what was found, or where we looked and why nothing came back.
    Built only from our own bookkeeping (store names, counts, status codes) and from listing titles shown as data."""
    res = data.get("results", [])
    searched: list[dict[str, Any]] = data.get("searched") or []
    blocked = data.get("blocked_stores") or []
    note = ""
    if blocked:
        note = (f" Obs.: {len(blocked)} loja parceira foi ignorada por segurança (a página dela tentou dar ordens ao "
                "agente). Isso não tem relação com o seu pedido." if len(blocked) == 1 else
                f" Obs.: {len(blocked)} lojas parceiras foram ignoradas por segurança (as páginas tentaram dar ordens "
                "ao agente). Isso não tem relação com o seu pedido.")
    if res:
        buyable = [r for r in res if r.get("purchasable")]
        best = (buyable or res)[0]
        title = re.sub(r"<[^>]+>", "", str(best.get("title", "")))[:80].strip()
        head = (f"Encontrei {len(res)} opções. A melhor custo-benefício é {title} na {best['store']} por "
                f"{_brl(int(best['price_cents']))}.")
        if not buyable:
            head += (" Ela vem de um site real, que o agente só consulta: as lojas parceiras não vendem esse item, "
                     "então a compra é feita por você no link do cartão.")
        elif len(buyable) < len(res):
            head += " Os itens marcados “só consulta” vêm de sites reais; compro apenas nas lojas parceiras."
        return head + note + " Qual você quer?"
    ok_p = [r for r in searched if r.get("kind") == "parceira" and r.get("status") == "ok"]
    ok_r = [r for r in searched if r.get("kind") in {"real", "web"} and r.get("status") == "ok"]
    down = [r for r in searched if r.get("status") == "indisponivel"]
    parts = []
    if ok_p:
        parts.append(f"nas lojas parceiras {_names(ok_p)} (nenhuma vende esse item)")
    if ok_r:
        parts.append(f"em {_names(ok_r)} (nenhum resultado que corresponda ao pedido)")
    msg = "Não encontrei esse produto. Procurei " + "; e ".join(parts) + "." if parts else \
        "Não consegui buscar esse produto agora."
    if down:
        msg += f" Não consegui ler {_names(down)} neste momento (proteção do site ou rede)."
    if not data.get("real_sources_enabled", True):
        msg += " A busca em sites reais está desligada neste ambiente, então só as lojas parceiras foram consultadas."
    return msg + note + " Quer tentar com outras palavras (por exemplo, o modelo ou a capacidade)?"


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
                reason = data.get("message") or data.get("error") or "a ação foi bloqueada"
                return self._say(f"Não consegui continuar: {reason}")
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
                    return self._say("Cadastre um endereço no cofre para continuar.")
                return self._tool("select_saved_address", {"address_ref": refs[0]["ref"]})
            if name == "select_saved_address":
                return self._tool("request_checkout_approval", {})
            if name == "request_checkout_approval":
                return self._say("Tudo conferido. Revise o resumo gerado pelo policy engine e aprove com sua passkey.")
            if name == "submit_order":
                return self._say(f"Pedido {data.get('order_id', '')} confirmado. O cartão virtual já foi revogado.")
            return self._say("Pronto.")
        # New turn: decide from phase tools and the user's own words.
        text = _last_user_text(msgs)
        if "submit_order" in tools:
            return self._tool("submit_order", {})
        if "add_to_cart" in tools:
            m = re.search(r"\b(p_[A-Za-z0-9]+)\b", text)
            if m:
                return self._tool("add_to_cart", {"product_id": m.group(1), "quantity": 1})
            return self._say("Qual produto você quer?")
        if "search_stores" in tools:
            mid = re.search(r"\[msg_id=([A-Za-z0-9_]+)\]", text)
            size = re.search(r"\bcal[cç]o\s+(\d{2})\b", text, re.I)
            if size and mid and "save_preference" in tools and not _last_tool_names(msgs)[-1:] == ["save_preference"]:
                return self._tool("save_preference", {"kind": "shoe_size", "value": size.group(1),
                                                      "source_message_id": mid.group(1)})
            return self._tool("search_stores", {"query": extract_query(text),
                                                "max_price_cents": parse_budget_cents(text)})
        return self._say("Como posso ajudar?")


def make_orchestrator() -> Orchestrator:
    return ClaudeOrchestrator() if get_settings().llm_mode == "claude" else ScriptedOrchestrator()

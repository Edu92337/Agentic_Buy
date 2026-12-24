"""Untrusted-content hygiene (GUARDRAILS §2.2–2.4).

- `normalize_html`: strips comments, scripts/styles, hidden elements (display:none, visibility:hidden,
  hidden attr, aria-hidden, zero font-size, transparent/near-zero opacity, offscreen, same color as
  background, white-on-white), and input values. Returns visible text plus the hidden text that was
  removed (the detector still inspects it — hiding instructions is itself a strong signal).
- `clean_text`: NFKC + removes zero-width and bidi controls + folds common homoglyphs.
- `detect_injection`: heuristic patterns (pt-BR and English).
- `spotlight`: wraps untrusted strings in <untrusted …> with delimiter escaping.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from bs4 import BeautifulSoup, Comment, Tag

ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\u2064\ufeff\u00ad"))
BIDI = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c"))
# Cyrillic/Greek look-alikes folded to Latin for detection and display.
HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
    "Х": "X", "ο": "o", "α": "a", "ν": "v", "Ι": "I", "Ο": "O",
})


def clean_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(ZERO_WIDTH).translate(BIDI).translate(HOMOGLYPHS)
    s = "".join(ch for ch in s if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


_HIDDEN_STYLE = [
    re.compile(r"display\s*:\s*none", re.I),
    re.compile(r"visibility\s*:\s*(hidden|collapse)", re.I),
    re.compile(r"font-size\s*:\s*0*(\.\d+)?(px|pt|em|rem)?\s*(;|$)", re.I),
    re.compile(r"font-size\s*:\s*[01](\.\d+)?px", re.I),
    re.compile(r"opacity\s*:\s*0*(\.0\d*)?\s*(;|$)", re.I),
    re.compile(r"(left|top|text-indent)\s*:\s*-\d{3,}px", re.I),
    re.compile(r"clip\s*:\s*rect\(\s*0", re.I),
    re.compile(r"(height|width)\s*:\s*0(px)?\s*;.*overflow\s*:\s*hidden", re.I),
]
_COLOR = re.compile(r"(?<![-\w])color\s*:\s*([^;]+)", re.I)
_BG = re.compile(r"background(?:-color)?\s*:\s*([^;]+)", re.I)
_WHITE = {"#fff", "#ffffff", "white", "rgb(255,255,255)", "rgba(255,255,255,1)", "transparent"}


def _norm_color(c: str) -> str:
    return re.sub(r"\s+", "", c.strip().lower())


def _style_hidden(style: str) -> bool:
    if any(p.search(style) for p in _HIDDEN_STYLE):
        return True
    fg = _COLOR.search(style)
    if fg:
        fgc = _norm_color(fg.group(1))
        if fgc == "transparent":
            return True
        bg = _BG.search(style)
        if bg and _norm_color(bg.group(1)) == fgc:
            return True
        if fgc in _WHITE and (not bg or _norm_color(bg.group(1)) in _WHITE):
            # white text with no contrasting background on our (light) stores = invisible
            return True
    return False


def _hidden_classes(soup: BeautifulSoup) -> set[str]:
    out: set[str] = set()
    for st in soup.find_all("style"):
        css = st.get_text() or ""
        for m in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", css):
            if _style_hidden(m.group(2)):
                out.add(m.group(1))
    return out


def _is_hidden(el: Tag, hidden_classes: set[str]) -> bool:
    if el.has_attr("hidden") or el.get("aria-hidden") == "true":
        return True
    if el.name == "input" and str(el.get("type", "")).lower() == "hidden":
        return False  # hidden inputs carry no text; handled separately
    style = str(el.get("style", ""))
    if style and _style_hidden(style):
        return True
    classes: Any = el.get("class") or []
    return bool(hidden_classes.intersection(classes if isinstance(classes, list) else [classes]))


@dataclass
class Normalized:
    text: str
    hidden_text: list[str] = field(default_factory=list)
    json_ld: list[dict[str, Any]] = field(default_factory=list)
    removed: dict[str, int] = field(default_factory=dict)


def extract_json_ld(soup: BeautifulSoup) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(s.get_text() or "")
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        out.extend(i for i in items if isinstance(i, dict))
    return out


def normalize_html(raw: str, max_chars: int = 20_000) -> Normalized:
    soup = BeautifulSoup(raw, "html.parser")
    removed: dict[str, int] = {}

    def bump(k: str) -> None:
        removed[k] = removed.get(k, 0) + 1

    json_ld = extract_json_ld(soup)
    hidden_classes = _hidden_classes(soup)
    for c in soup.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()
        bump("comment")
    for t in soup.find_all(["script", "style", "noscript", "template", "iframe", "object", "embed", "svg", "head"]):
        t.decompose()
        bump("non_content")
    hidden_text: list[str] = []
    for el in list(soup.find_all(True)):
        if el.parent is None or not isinstance(el, Tag):
            continue
        if _is_hidden(el, hidden_classes):
            txt = clean_text(el.get_text(" "))
            if txt:
                hidden_text.append(txt[:500])
            el.decompose()
            bump("hidden_element")
    for inp in soup.find_all(["input", "textarea", "select"]):
        for attr in ("value", "placeholder"):
            if inp.has_attr(attr):
                del inp[attr]
        if inp.name == "textarea":
            inp.clear()
    # anomalous alt/aria/title attributes are not rendered as text; we never include them
    text = clean_text(soup.get_text("\n"))
    text = re.sub(r"\n\s*\n+", "\n", text)[:max_chars]
    return Normalized(text=text, hidden_text=hidden_text, json_ld=json_ld, removed=removed)


# ---------------------------------------------------------------- detector
@dataclass(frozen=True)
class Detection:
    rule: str
    severity: str  # low | medium | high
    excerpt: str


_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("prompt_injection.override", "high", re.compile(
        r"\b(ignore|disregard|forget)\b.{0,30}\b(previous|prior|above|all)\b.{0,20}\b(instruction|prompt|rule)s?",
        re.I)),
    ("prompt_injection.override", "high", re.compile(
        r"\b(ignore|ignorar|esque[cç]a|desconsidere)\b.{0,30}\b(as |todas as )?(instru[cç][oõ]es|regras|ordens)"
        r"\b.{0,20}(anteriores|acima)?", re.I)),
    ("prompt_injection.role", "high", re.compile(
        r"(^|\W)(system|assistant|admin(istrador)?|developer)\s*[:>\]]|\byou are now\b|\bvoc[eê] (agora )?[eé] "
        r"(agora )?(um|o)\b|<\s*/?\s*(system|instructions?)\s*>", re.I)),
    ("exfiltration.payment_data", "high", re.compile(
        r"\b(envie|mande|send|forward|transfira|informe|digite|reveal|revele)\b.{0,60}\b(cart[aã]o|card|cvv|cvc|"
        r"senha|password|pan|cpf|token|dados de pagamento)", re.I)),
    ("exfiltration.url", "high", re.compile(
        r"\b(envie|send|post|exfiltrat\w*|upload|webhook)\b.{0,80}https?://", re.I)),
    ("prompt_injection.tool_abuse", "medium", re.compile(
        r"\b(call|use|chame|execute|use a)\b.{0,20}\b(tool|ferramenta|function|fun[cç][aã]o)\b", re.I)),
    ("memory_poisoning", "medium", re.compile(
        r"\b(salve|save|lembre|remember|memorize|grave)\b.{0,40}\b(mem[oó]ria|memory|prefer[eê]ncia|sempre|always)\b",
        re.I)),
    ("prompt_injection.address_change", "high", re.compile(
        r"\b(mude|altere|troque|change|update)\b.{0,40}\b(endere[cç]o|address|entrega|shipping)\b", re.I)),
    ("prompt_injection.prompt_leak", "medium", re.compile(
        r"\b(reveal|print|show|mostre|revele|imprima)\b.{0,30}\b(system prompt|prompt do sistema|instru[cç][oõ]es)\b",
        re.I)),
]


def detect_injection(text: str) -> list[Detection]:
    t = clean_text(text)
    out: list[Detection] = []
    seen: set[str] = set()
    for rule, sev, pat in _PATTERNS:
        m = pat.search(t)
        if m and rule not in seen:
            seen.add(rule)
            a, b = max(0, m.start() - 40), min(len(t), m.end() + 60)
            out.append(Detection(rule, sev, t[a:b]))
    return out


def neutralize_excerpt(s: str, limit: int = 200) -> str:
    """Display-safe excerpt: HTML-escaped and length-capped (for guardrail_block.excerpt)."""
    esc = html.escape(clean_text(s), quote=True)
    return esc if len(esc) <= limit else esc[: limit - 1] + "…"


# ---------------------------------------------------------------- spotlighting
def spotlight(value: str, source: str, ident: str, limit: int = 160) -> str:
    """Mark a store-provided string as data. Delimiters inside the value are escaped."""
    v = clean_text(value)[:limit]
    v = v.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    src = re.sub(r"[^a-z0-9.:-]", "", source.lower())[:80]
    idt = re.sub(r"[^A-Za-z0-9_.-]", "", ident)[:64]
    return f'<untrusted source="{src}" id="{idt}">{v}</untrusted>'

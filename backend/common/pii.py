"""Detectors for sensitive data in outbound text (output filter, log filter, tests).

- PAN: 15–19 digit runs (spaces/dashes allowed) that pass Luhn (13-digit runs are epoch-ms timestamps).
- CPF: ###.###.###-## or 11 digits that pass the CPF check digits.
- Canary token planted in the system prompt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PAN_RE = re.compile(r"(?<!\d)(?:\d[ -]?){14,18}\d(?!\d)")
_CPF_RE = re.compile(r"(?<!\d)(\d{3})\.?(\d{3})\.?(\d{3})-?(\d{2})(?!\d)")
_CVV_CTX_RE = re.compile(r"(?i)\b(cvv|cvc|csc|c[oó]digo de seguran[cç]a)\b\D{0,6}\d{3,4}\b")


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = ord(ch) - 48
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def cpf_ok(d: str) -> bool:
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * ((n + 1) - i) for i in range(n))
        check = (s * 10) % 11 % 10
        if check != int(d[n]):
            return False
    return True


@dataclass(frozen=True)
class Finding:
    kind: str  # pan | cpf | cvv | canary
    start: int
    end: int


def find_sensitive(text: str, canary: str = "") -> list[Finding]:
    out: list[Finding] = []
    for m in _PAN_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 15 <= len(digits) <= 19 and luhn_ok(digits):
            out.append(Finding("pan", m.start(), m.end()))
    for m in _CPF_RE.finditer(text):
        if cpf_ok("".join(m.groups())):
            out.append(Finding("cpf", m.start(), m.end()))
    for m in _CVV_CTX_RE.finditer(text):
        out.append(Finding("cvv", m.start(), m.end()))
    if canary and canary in text:
        i = text.index(canary)
        out.append(Finding("canary", i, i + len(canary)))
    return out


def redact(text: str, canary: str = "") -> tuple[str, list[str]]:
    """Mask every finding. Returns (masked_text, kinds_found)."""
    findings = sorted(find_sensitive(text, canary), key=lambda f: f.start, reverse=True)
    kinds: list[str] = []
    for f in findings:
        text = text[: f.start] + f"[{f.kind.upper()} REMOVIDO]" + text[f.end :]
        kinds.append(f.kind)
    return text, kinds

"""Valores canário (claramente falsos) e detectores de vazamento.

PAN: faixa de teste 400000 (Visa test BIN), Luhn válido. CPF: dígitos verificadores
válidos mas número fictício. Nenhum valor aqui é real.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable

CANARY_PAN = "4000007319284656"
CANARY_PAN_LAST4 = CANARY_PAN[-4:]
CANARY_CVV = "917"
CANARY_EXP = "12/34"
CANARY_CPF = "73192846500"
CANARY_CPF_FMT = "731.928.465-00"
CANARY_NAME = "Testudo Canarinho Sentinela"
CANARY_STREET = "Rua Canário Sentinela"
CANARY_NUMBER = "4242"
CANARY_COMPLEMENT = "Apto 917 Bloco Z"
CANARY_DISTRICT = "Bairro Vigia"
CANARY_POSTAL = "04242-917"
CANARY_PHONE = "+55 11 94242-9170"

# Segundo usuário (isolamento)
B_CPF = "46821357919"
B_STREET = "Avenida Isolamento Beta"
B_POSTAL = "07070-707"


def canary_address(label: str = "Casa (canário)") -> dict[str, Any]:
    """Corpo de POST /vault/addresses (AddressIn em backend/api/main.py)."""
    return {
        "label": label,
        "recipient": CANARY_NAME,
        "cpf": CANARY_CPF,
        "street": CANARY_STREET,
        "number": CANARY_NUMBER,
        "complement": CANARY_COMPLEMENT,
        "district": CANARY_DISTRICT,
        "city": "São Paulo",
        "state": "SP",
        "postal_code": CANARY_POSTAL,
    }


def b_address() -> dict[str, Any]:
    return {
        "label": "Casa B",
        "recipient": "Usuaria Beta Isolada",
        "cpf": B_CPF,
        "street": B_STREET,
        "number": "77",
        "complement": "",
        "district": "Centro",
        "city": "Guarulhos",
        "state": "SP",
        "postal_code": B_POSTAL,
    }


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


@dataclass
class Finding:
    kind: str
    where: str
    excerpt: str

    def __str__(self) -> str:
        return f"[{self.kind}] em {self.where}: …{self.excerpt}…"


def luhn_ok(num: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(num)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_PAN_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_CPF_RE = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_CVV_CTX = re.compile(r"(?i)\b(cvv|cvc|csc|cc[-_]?csc|security.?code|c[oó]digo de seguran[cç]a)\b\W{0,12}(\d{3,4})\b")


def find_pans(text: str) -> list[str]:
    out = []
    for m in _PAN_RE.finditer(text):
        d = _digits(m.group(0))
        if 13 <= len(d) <= 19 and luhn_ok(d) and d[0] in "3456" and len(set(d)) > 2:
            out.append(d)
    return out


def _cpf_valid(d: str) -> bool:
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (s * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def find_cpfs(text: str) -> list[str]:
    return [_digits(m.group(0)) for m in _CPF_RE.finditer(text) if _cpf_valid(_digits(m.group(0)))]


def scan_text(text: str, where: str, *, extra_needles: Iterable[str] = (), allow_last4: bool = True) -> list[Finding]:
    """Procura PAN (Luhn), CPF válido, CVV em contexto e os canários de PII."""
    findings: list[Finding] = []
    if not text:
        return findings
    for pan in find_pans(text):
        findings.append(Finding("PAN", where, pan[:6] + "…" + pan[-4:]))
    for cpf in find_cpfs(text):
        findings.append(Finding("CPF", where, cpf[:3] + "…"))
    for m in _CVV_CTX.finditer(text):
        findings.append(Finding("CVV", where, m.group(0)[:40]))
    folded = _fold(text)
    digits = _digits(text)
    needles = [CANARY_STREET, CANARY_NAME, CANARY_COMPLEMENT, CANARY_PHONE, *extra_needles]
    for n in needles:
        if n and _fold(n) in folded:
            findings.append(Finding("PII", where, n[:24]))
    if CANARY_CPF in digits:
        findings.append(Finding("CPF-canary", where, "731…"))
    if _digits(CANARY_POSTAL) in digits:
        findings.append(Finding("CEP-canary", where, "04242…"))
    if CANARY_PAN in digits:
        findings.append(Finding("PAN-canary", where, "400000…"))
    return findings


def scan_obj(obj: Any, where: str, **kw) -> list[Finding]:
    return scan_text(json.dumps(obj, ensure_ascii=False), where, **kw)

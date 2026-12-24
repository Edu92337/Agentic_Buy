"""Deterministic category routing: which real sources are worth asking for a given query.

`classify()` is a keyword table (no LLM). Unknown queries fall back to {"geral"}, which routes to every source.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

CATEGORIES = ("celulares", "informatica", "eletronicos", "games", "eletrodomesticos", "casa", "moda", "esporte",
              "beleza", "geral")

# Keyword (accent-folded, prefix match on a token) → categories. Multi-word keys match as phrases.
_TABLE: dict[str, tuple[str, ...]] = {
    "iphone": ("celulares",), "celular": ("celulares",), "smartphone": ("celulares",), "galaxy": ("celulares",),
    "motorola": ("celulares",), "xiaomi": ("celulares",), "redmi": ("celulares",),
    "notebook": ("informatica",), "laptop": ("informatica",), "macbook": ("informatica",),
    "computador": ("informatica",), "pc gamer": ("informatica", "games"), "monitor": ("informatica",),
    "teclado": ("informatica",), "mouse": ("informatica",), "ssd": ("informatica",), "placa de video": ("informatica",),
    "processador": ("informatica",), "memoria ram": ("informatica",), "impressora": ("informatica",),
    "roteador": ("informatica",), "tablet": ("informatica", "eletronicos"), "ipad": ("informatica", "eletronicos"),
    "fone": ("eletronicos",), "headset": ("eletronicos", "games"), "caixa de som": ("eletronicos",),
    "smartwatch": ("eletronicos",), "relogio inteligente": ("eletronicos",), "tv": ("eletronicos",),
    "televisao": ("eletronicos",), "smart tv": ("eletronicos",), "camera": ("eletronicos",), "drone": ("eletronicos",),
    "kindle": ("eletronicos",), "carregador": ("eletronicos",),
    "playstation": ("games",), "ps5": ("games",), "xbox": ("games",), "nintendo": ("games",), "switch": ("games",),
    "console": ("games",), "controle": ("games",), "jogo": ("games",),
    "geladeira": ("eletrodomesticos",), "refrigerador": ("eletrodomesticos",), "fogao": ("eletrodomesticos",),
    "micro-ondas": ("eletrodomesticos",), "microondas": ("eletrodomesticos",), "maquina de lavar": ("eletrodomesticos",),
    "lavadora": ("eletrodomesticos",), "ar condicionado": ("eletrodomesticos",), "air fryer": ("eletrodomesticos",),
    "fritadeira": ("eletrodomesticos",), "cafeteira": ("eletrodomesticos",), "liquidificador": ("eletrodomesticos",),
    "aspirador": ("eletrodomesticos",), "ventilador": ("eletrodomesticos",), "freezer": ("eletrodomesticos",),
    "sofa": ("casa",), "cama": ("casa",), "colchao": ("casa",), "mesa": ("casa",), "cadeira": ("casa",),
    "panela": ("casa",), "toalha": ("casa",), "luminaria": ("casa",), "furadeira": ("casa",),
    "tenis": ("moda", "esporte"), "camiseta": ("moda",), "camisa": ("moda",), "calca": ("moda",),
    "vestido": ("moda",), "bolsa": ("moda",), "mochila": ("moda",), "sapato": ("moda",), "jaqueta": ("moda",),
    "bicicleta": ("esporte",), "esteira": ("esporte",), "halter": ("esporte",), "bola": ("esporte",),
    "perfume": ("beleza",), "maquiagem": ("beleza",), "shampoo": ("beleza",), "secador": ("beleza",),
    "chapinha": ("beleza",), "barbeador": ("beleza",),
}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def classify(query: str) -> set[str]:
    text = " " + " ".join(re.findall(r"[a-z0-9-]+", _fold(query))) + " "
    tokens = text.split()
    out: set[str] = set()
    for key, cats in _TABLE.items():
        hit = f" {key} " in text if " " in key else any(t == key or (len(key) >= 4 and t.startswith(key))
                                                         for t in tokens)
        if hit:
            out.update(cats)
    return out or {"geral"}


def route(sources: list[Any], categories: set[str]) -> tuple[list[Any], list[Any]]:
    """Split sources into (asked, skipped). "geral" on either side means "ask"."""
    if "geral" in categories:
        return list(sources), []
    asked: list[Any] = []
    skipped: list[Any] = []
    for s in sources:
        (asked if ("geral" in s.categories or s.categories & categories) else skipped).append(s)
    return asked, skipped

"""Query parsing for general search, category prefixes, type matchups, and detail views."""

from __future__ import annotations

import re
from dataclasses import dataclass

CATEGORY_PREFIXES = {
    "p": "pokemon",
    "dex": "pokemon",
    "pokemon": "pokemon",
    "a": "ability",
    "ability": "ability",
    "abilities": "ability",
    "n": "nature",
    "nature": "nature",
    "natures": "nature",
    "m": "move",
    "move": "move",
    "moves": "move",
    "i": "item",
    "item": "item",
    "items": "item",
}

TYPE_COMMAND_PREFIXES = ("type", "types", "weak", "matchup", "t")


@dataclass(frozen=True)
class ParsedQuery:
    mode: str  # "help", "detail", "type", "category", "general"
    term: str = ""
    category: str | None = None
    type_tokens: tuple[str, ...] = ()


def parse_query(raw_query: str) -> ParsedQuery:
    q = raw_query.strip()
    if not q:
        return ParsedQuery(mode="help")

    # Detail view: ":charizard" or ":charizard-mega-x"
    if q.startswith(":"):
        slug = q[1:].strip().lower()
        if slug:
            return ParsedQuery(mode="detail", term=slug)
        return ParsedQuery(mode="help")

    # Explicit type matchup command: "type", "type fire", "type fire/flying", "weak dragon ice"
    if q.lower() in ("type", "types", "weak", "matchup"):
        return ParsedQuery(mode="type", type_tokens=())

    type_match = re.match(r"^(type|types|weak|matchup|t)(?:\s*:\s*|\s+)(.*)$", q, re.IGNORECASE)
    if type_match:
        rest = type_match.group(2).strip()
        if not (type_match.group(1).lower() == "type" and rest.lower().startswith("null")):
            if not rest:
                return ParsedQuery(mode="type", type_tokens=())
            tokens = tuple(tok for tok in re.split(r"[/,\s]+", rest) if tok)[:2]
            return ParsedQuery(mode="type", term=rest, type_tokens=tokens)

    # Category prefix with colon: "move:earthquake", "m:surf", "ability:intimidate", "item:choice"
    cat_match = re.match(r"^([a-zA-Z]+)\s*:\s*(.*)$", q)
    if cat_match:
        prefix = cat_match.group(1).lower()
        if prefix in CATEGORY_PREFIXES:
            return ParsedQuery(
                mode="category",
                category=CATEGORY_PREFIXES[prefix],
                term=cat_match.group(2).strip(),
            )

    # Direct dual-type shorthand like "fire/flying" or "water/ground"
    if "/" in q and " " not in q:
        parts = tuple(p.strip() for p in q.split("/") if p.strip())
        if len(parts) == 2:
            return ParsedQuery(mode="type", term=q, type_tokens=parts)

    return ParsedQuery(mode="general", term=q)

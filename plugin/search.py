"""Query parsing for general search, category prefixes, type matchups, and submenus."""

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


@dataclass(frozen=True)
class ParsedQuery:
    mode: str  # "help", "detail", "links", "type", "category", "general"
    term: str = ""
    category: str | None = None
    type_tokens: tuple[str, ...] = ()
    back_query: str = ""


def parse_query(raw_query: str) -> ParsedQuery:
    q = raw_query.strip()
    if not q:
        return ParsedQuery(mode="help")

    # Sprite cache management command: "cache", "sprites", "clear cache", "download sprites"
    if q.lower() in ("cache", "sprites", "clear cache", "download sprites"):
        return ParsedQuery(mode="cache", term=q.lower())

    # Website links submenu: ">links:pokemon:charizard" or ">links:pokemon:charizard|charizard"
    if q.startswith(">links:"):
        rest = q[len(">links:") :].strip()
        back_query = ""
        if "|" in rest:
            rest, back_query = rest.split("|", 1)
        parts = rest.split(":", 1)
        if len(parts) == 2 and parts[0] and parts[1]:
            return ParsedQuery(
                mode="links",
                category=parts[0].strip().lower(),
                term=parts[1].strip().lower(),
                back_query=back_query.strip(),
            )
        return ParsedQuery(mode="help")

    # Detail view: ":charizard" or ":charizard|charizard"
    if q.startswith(":"):
        rest = q[1:].strip()
        back_query = ""
        if "|" in rest:
            rest, back_query = rest.split("|", 1)
        slug = rest.strip().lower()
        if slug:
            return ParsedQuery(mode="detail", term=slug, back_query=back_query.strip())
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

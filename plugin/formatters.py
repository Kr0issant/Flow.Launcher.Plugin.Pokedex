"""Result text formatting, title highlighting, URL builders, and localized labels."""

from __future__ import annotations

import re
from urllib.parse import quote

from plugin.config import VALID_WEBSITES
from plugin.db import (
    AbilityEntry,
    DefensiveMatchups,
    ItemEntry,
    MoveEntry,
    NatureEntry,
    OffensiveMatchups,
    PokedexDB,
    PokemonEntry,
    TypeInfo,
)

STAT_LABELS = {
    "en": {
        "hp": "HP",
        "atk": "Atk",
        "def": "Def",
        "spa": "SpA",
        "spd": "SpD",
        "spe": "Spe",
    },
    "fr": {
        "hp": "PV",
        "atk": "Atq",
        "def": "Déf",
        "spa": "Atq Spé",
        "spd": "Déf Spé",
        "spe": "Vit",
    },
}

DAMAGE_CLASS_LABELS = {
    "en": {"physical": "Physical", "special": "Special", "status": "Status"},
    "fr": {"physical": "Physique", "special": "Spéciale", "status": "Statut"},
}

WEBSITE_DISPLAY_NAMES = {
    "bulbapedia": "Bulbapedia",
    "serebii": "Serebii",
    "smogon": "Smogon",
    "pokebip": "Pokébip",
    "coup-critique": "Coup Critique",
}

WEBSITE_ICON_FILES = {
    "bulbapedia": "Images/website/bulbapedia.png",
    "serebii": "Images/website/serebii.png",
    "smogon": "Images/website/smogon.png",
    "pokebip": "Images/website/pokebip.png",
    "coup-critique": "Images/website/coup_critique.png",
}


def compute_highlight_indices(title: str, query: str) -> list[int] | None:
    """Return character indices in title matching query for Flow Launcher highlighting."""
    q = query.strip().lower().lstrip("#")
    if not q:
        return None
    idx = title.lower().find(q)
    if idx < 0:
        return None
    return list(range(idx, idx + len(q)))


def _bulbapedia_slug(name: str) -> str:
    return quote(name.strip().replace(" ", "_"), safe="_'()-")


def _serebii_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _smogon_pokemon_slug(pokemon: PokemonEntry) -> str:
    return pokemon.slug.lower()


def _smogon_slug(slug: str) -> str:
    return slug.lower()


def format_type(type_info: TypeInfo | None, lang: str) -> str:
    if not type_info:
        return ""
    return f"{type_info.emoji} {type_info.localized_name(lang)}"


def format_types_list(types: tuple[TypeInfo, ...], lang: str) -> str:
    return ", ".join(format_type(t, lang) for t in types)


def format_pokemon_types(pokemon: PokemonEntry, db: PokedexDB, lang: str) -> str:
    t1 = format_type(db.get_type(pokemon.type1), lang)
    if pokemon.type2:
        t2 = format_type(db.get_type(pokemon.type2), lang)
        return f"{t1} · {t2}"
    return t1


def format_pokemon_stats(pokemon: PokemonEntry, lang: str) -> str:
    labels = STAT_LABELS.get(lang, STAT_LABELS["en"])
    return (
        f"{labels['hp']} {pokemon.hp}  "
        f"{labels['atk']} {pokemon.atk}  "
        f"{labels['def']} {pokemon.dfn}  "
        f"{labels['spa']} {pokemon.spa}  "
        f"{labels['spd']} {pokemon.spd}  "
        f"{labels['spe']} {pokemon.spe}  "
        f"(BST {pokemon.bst})"
    )


def format_pokemon_title(pokemon: PokemonEntry, db: PokedexDB, lang: str) -> str:
    name = pokemon.localized_name(lang)
    types_str = format_pokemon_types(pokemon, db, lang)
    return f"#{pokemon.species_id:04d} {name}  —  {types_str}"


def format_compact_weaknesses(matchups: DefensiveMatchups, lang: str) -> str:
    parts: list[str] = []
    if matchups.quad_weak:
        names = ", ".join(t.localized_name(lang) for t in matchups.quad_weak)
        parts.append(f"4× {names}")
    if matchups.weak:
        names = ", ".join(t.localized_name(lang) for t in matchups.weak)
        parts.append(f"2× {names}")
    return " · ".join(parts) if parts else ("None" if lang == "en" else "Aucune")


def format_pokemon_subtitle(
    pokemon: PokemonEntry,
    abilities_map: dict[str, AbilityEntry],
    matchups: DefensiveMatchups,
    lang: str,
) -> str:
    ability_labels: list[str] = []
    for ref in pokemon.abilities:
        entry = abilities_map.get(ref.slug)
        label = entry.localized_name(lang) if entry else ref.slug.replace("-", " ").title()
        if ref.is_hidden:
            label = f"{label} (HA)"
        ability_labels.append(label)

    weak_prefix = "Faiblesses" if lang == "fr" else "Weak"
    weak_str = format_compact_weaknesses(matchups, lang)
    line1_parts: list[str] = []
    if ability_labels:
        line1_parts.append(", ".join(ability_labels))
    line1_parts.append(f"{weak_prefix}: {weak_str}")

    line1 = "  •  ".join(line1_parts)
    line2 = format_pokemon_stats(pokemon, lang)
    return f"{line1}\n{line2}"


def format_weaknesses_line(matchups: DefensiveMatchups, lang: str) -> str:
    parts: list[str] = []
    if matchups.quad_weak:
        parts.append(f"4×: {format_types_list(matchups.quad_weak, lang)}")
    if matchups.weak:
        parts.append(f"2×: {format_types_list(matchups.weak, lang)}")
    return "  •  ".join(parts) if parts else ("Aucune faiblesse" if lang == "fr" else "None")


def format_resistances_line(matchups: DefensiveMatchups, lang: str) -> str:
    parts: list[str] = []
    if matchups.immune:
        parts.append(f"0×: {format_types_list(matchups.immune, lang)}")
    if matchups.quad_resist:
        parts.append(f"¼×: {format_types_list(matchups.quad_resist, lang)}")
    if matchups.resist:
        parts.append(f"½×: {format_types_list(matchups.resist, lang)}")
    return "  •  ".join(parts) if parts else ("Aucune résistance" if lang == "fr" else "None")


def format_offensive_line(matchups: OffensiveMatchups, lang: str) -> str:
    parts: list[str] = []
    if matchups.super_effective:
        parts.append(f"2×: {format_types_list(matchups.super_effective, lang)}")
    if matchups.not_very_effective:
        parts.append(f"½×: {format_types_list(matchups.not_very_effective, lang)}")
    if matchups.no_effect:
        parts.append(f"0×: {format_types_list(matchups.no_effect, lang)}")
    return "  •  ".join(parts) if parts else "1× (Neutral)"


def format_pokemon_copy_text(
    pokemon: PokemonEntry,
    db: PokedexDB,
    abilities_map: dict[str, AbilityEntry],
    matchups: DefensiveMatchups,
    lang: str,
) -> str:
    lines = [
        format_pokemon_title(pokemon, db, lang),
        format_pokemon_stats(pokemon, lang),
        f"Weaknesses: {format_weaknesses_line(matchups, lang)}",
        f"Resistances/Immunities: {format_resistances_line(matchups, lang)}",
    ]
    if pokemon.abilities:
        ab_names = [
            (
                abilities_map[a.slug].localized_name(lang)
                if a.slug in abilities_map
                else a.slug.replace("-", " ").title()
            )
            + (" (HA)" if a.is_hidden else "")
            for a in pokemon.abilities
        ]
        lines.append(f"Abilities: {', '.join(ab_names)}")
    evo = pokemon.localized_evolution(lang)
    if evo and "→" in evo:
        lines.append(f"Evolution: {evo}")
    return "\n".join(lines)


def format_nature_subtitle(nature: NatureEntry, lang: str) -> str:
    labels = STAT_LABELS.get(lang, STAT_LABELS["en"])
    if not nature.increased_stat or not nature.decreased_stat:
        return "Neutre (aucun modificateur)" if lang == "fr" else "Neutral (no stat changes)"
    inc = labels.get(nature.increased_stat, nature.increased_stat)
    dec = labels.get(nature.decreased_stat, nature.decreased_stat)
    return f"+10% {inc}  ·  -10% {dec}"


def format_move_title(move: MoveEntry, db: PokedexDB, lang: str) -> str:
    t_str = format_type(db.get_type(move.type_slug), lang)
    cls = DAMAGE_CLASS_LABELS.get(lang, DAMAGE_CLASS_LABELS["en"]).get(
        move.damage_class, move.damage_class.title()
    )
    return f"{move.localized_name(lang)}  —  {t_str} · {cls}"


def format_move_subtitle(move: MoveEntry, lang: str) -> str:
    power = str(move.power) if move.power is not None else "—"
    acc = f"{move.accuracy}%" if move.accuracy is not None else "—"
    pp = str(move.pp) if move.pp is not None else "—"
    prio = f" · Prio {move.priority:+d}" if move.priority else ""
    meta = f"Pow {power} · Acc {acc} · PP {pp}{prio}"
    effect = move.localized_effect(lang)
    return f"{meta}\n{effect}" if effect else meta


def pokemon_urls(pokemon: PokemonEntry, db: PokedexDB) -> dict[str, str]:
    base_pokemon = db.get_pokemon_by_slug(pokemon.species_slug) or pokemon
    base_en = base_pokemon.name_en
    base_fr = base_pokemon.name_fr
    return {
        "bulbapedia": (
            f"https://bulbapedia.bulbagarden.net/wiki/{_bulbapedia_slug(base_en)}_(Pok%C3%A9mon)"
        ),
        "serebii": f"https://www.serebii.net/pokedex-sv/{_serebii_slug(base_en)}/",
        "smogon": f"https://www.smogon.com/dex/sv/pokemon/{_smogon_pokemon_slug(pokemon)}/",
        "pokebip": f"https://www.pokebip.com/pokedex/pokemon/{quote(base_fr.lower())}",
        "coup-critique": f"https://www.coupcritique.fr/search/{quote(base_fr.lower())}",
    }


def ability_urls(ability: AbilityEntry) -> dict[str, str]:
    return {
        "bulbapedia": (
            f"https://bulbapedia.bulbagarden.net/wiki/{_bulbapedia_slug(ability.name_en)}_(Ability)"
        ),
        "serebii": f"https://www.serebii.net/abilitydex/{_serebii_slug(ability.name_en)}.shtml",
        "smogon": f"https://www.smogon.com/dex/sv/abilities/{_smogon_slug(ability.slug)}/",
        "pokebip": f"https://www.pokebip.com/pokedex/talents/{quote(ability.name_fr.lower())}",
        "coup-critique": f"https://www.coupcritique.fr/search/{quote(ability.name_fr.lower())}",
    }


def nature_urls() -> dict[str, str]:
    return {
        "bulbapedia": "https://bulbapedia.bulbagarden.net/wiki/Nature",
        "serebii": "https://www.serebii.net/games/natures.shtml",
        "smogon": "https://www.smogon.com/dex/sv/natures/",
        "pokebip": "https://www.pokebip.com/page/jeuxvideo/natures",
    }


def move_urls(move: MoveEntry) -> dict[str, str]:
    return {
        "bulbapedia": (
            f"https://bulbapedia.bulbagarden.net/wiki/{_bulbapedia_slug(move.name_en)}_(move)"
        ),
        "serebii": f"https://www.serebii.net/attackdex-sv/{_serebii_slug(move.name_en)}.shtml",
        "smogon": f"https://www.smogon.com/dex/sv/moves/{_smogon_slug(move.slug)}/",
        "pokebip": f"https://www.pokebip.com/pokedex/attaques/{quote(move.name_fr.lower())}",
        "coup-critique": f"https://www.coupcritique.fr/search/{quote(move.name_fr.lower())}",
    }


def item_urls(item: ItemEntry) -> dict[str, str]:
    return {
        "bulbapedia": f"https://bulbapedia.bulbagarden.net/wiki/{_bulbapedia_slug(item.name_en)}",
        "serebii": f"https://www.serebii.net/itemdex/{_serebii_slug(item.name_en)}.shtml",
        "smogon": f"https://www.smogon.com/dex/sv/items/{_smogon_slug(item.slug)}/",
    }


def primary_url(urls: dict[str, str], default_website: str) -> str:
    if default_website in urls and urls[default_website]:
        return urls[default_website]
    for site in VALID_WEBSITES:
        if site in urls and urls[site]:
            return urls[site]
    return ""

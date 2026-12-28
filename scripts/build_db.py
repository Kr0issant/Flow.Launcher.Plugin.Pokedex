"""Build data/pokedex.db from official PokeAPI CSV tables.

Usage:
    python scripts/build_db.py [--refresh]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sqlite3
import urllib.request
from collections import defaultdict
from pathlib import Path

POKEAPI_CSV_BASE = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv"
REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "scripts" / "_cache"
DB_PATH = REPO_ROOT / "data" / "pokedex.db"

LANG_EN = 9
LANG_FR = 5

STAT_ID_MAP = {
    1: "hp",
    2: "atk",
    3: "def",
    4: "spa",
    5: "spd",
    6: "spe",
}

DAMAGE_CLASS_MAP = {
    1: "status",
    2: "physical",
    3: "special",
}

TYPE_EMOJIS = {
    "normal": "⚪",
    "fire": "🔥",
    "water": "💧",
    "electric": "⚡",
    "grass": "🌿",
    "ice": "❄️",
    "fighting": "🥊",
    "poison": "☠️",
    "ground": "🌍",
    "flying": "💨",
    "psychic": "🔮",
    "bug": "🐛",
    "rock": "⛰️",
    "ghost": "👻",
    "dragon": "🐉",
    "dark": "🌑",
    "steel": "⚙️",
    "fairy": "✨",
}

REGIONAL_SUFFIXES = ("-alola", "-galar", "-hisui", "-paldea")
REGIONAL_ADJECTIVES = {
    "alola": ("Alolan", "d'Alola"),
    "galar": ("Galarian", "de Galar"),
    "hisui": ("Hisuian", "de Hisui"),
    "paldea": ("Paldean", "de Paldea"),
}

INCLUDED_ITEM_CATEGORIES = {
    "held-items",
    "choice",
    "bad-held-items",
    "type-enhancement",
    "type-protection",
    "species-specific",
    "mega-stones",
    "plates",
    "memories",
    "jewels",
    "z-crystals",
    "tera-shard",
    "in-a-pinch",
    "picky-healing",
    "scarves",
    "training",
    "effort-training",
    "effort-drop",
    "evolution",
    "nature-mints",
    "vitamins",
    "standard-balls",
    "special-balls",
    "apricorn-balls",
    "healing",
    "status-cures",
    "revival",
    "pp-recovery",
    "medicine",
    "stat-boosts",
    "spelunking",
    "flutes",
    "catching-bonus",
}

CSV_FILES = [
    "types.csv",
    "type_names.csv",
    "type_efficacy.csv",
    "pokemon.csv",
    "pokemon_species.csv",
    "pokemon_species_names.csv",
    "pokemon_forms.csv",
    "pokemon_form_names.csv",
    "pokemon_types.csv",
    "pokemon_stats.csv",
    "pokemon_abilities.csv",
    "pokemon_evolution.csv",
    "evolution_triggers.csv",
    "abilities.csv",
    "ability_names.csv",
    "ability_prose.csv",
    "ability_flavor_text.csv",
    "natures.csv",
    "nature_names.csv",
    "moves.csv",
    "move_names.csv",
    "move_effect_prose.csv",
    "move_flavor_text.csv",
    "items.csv",
    "item_categories.csv",
    "item_names.csv",
    "item_prose.csv",
    "item_flavor_text.csv",
]


def fetch_csv(filename: str, refresh: bool = False) -> list[dict[str, str]]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / filename
    if not cached.exists() or refresh:
        url = f"{POKEAPI_CSV_BASE}/{filename}"
        print(f"Downloading {filename}...")
        req = urllib.request.Request(
            url, headers={"User-Agent": "Flow.Launcher.Plugin.Pokedex/3.0"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            cached.write_bytes(resp.read())
    text = cached.read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(text)))


def clean_prose(text: str, effect_chance: str = "") -> str:
    if not text:
        return ""
    # Replace PokeAPI markdown links like [paralysis]{mechanic:paralysis} -> paralysis
    cleaned = re.sub(r"\[([^\]]+)\]\{[^}]+\}", r"\1", text)
    # Replace []{mechanic:foo} -> foo
    cleaned = re.sub(r"\[\]\{[^:]+:([^}]+)\}", lambda m: m.group(1).replace("-", " "), cleaned)
    if effect_chance:
        cleaned = cleaned.replace("$effect_chance", effect_chance)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def classify_pokemon(row: dict[str, str]) -> str | None:
    slug = row["identifier"]
    if row["is_default"] == "1":
        return "national"
    if "-totem" in slug or "-gmax" in slug or "-cap" in slug or "-starter" in slug:
        return None
    if re.search(r"-mega(-[xy])?$", slug):
        return "mega"
    for suffix in REGIONAL_SUFFIXES:
        if suffix in slug:
            # Skip cosmetic/battle sub-forms of regionals like zen-galar or darmanitan-galar-zen
            if slug.endswith(suffix) or slug.startswith("tauros-paldea-"):
                return "regional"
    return None


def format_variant_names(
    slug: str,
    category: str,
    base_en: str,
    base_fr: str,
    form_name_en: str,
    form_name_fr: str,
) -> tuple[str, str]:
    if category == "national":
        return base_en, base_fr

    if form_name_en and form_name_fr:
        return form_name_en, form_name_fr

    if category == "mega":
        suffix = ""
        if slug.endswith("-mega-x"):
            suffix = " X"
        elif slug.endswith("-mega-y"):
            suffix = " Y"
        en = form_name_en or f"Mega {base_en}{suffix}"
        fr = form_name_fr or f"Méga-{base_fr}{suffix}"
        return en, fr

    if category == "regional":
        for region_key, (adj_en, adj_fr) in REGIONAL_ADJECTIVES.items():
            if f"-{region_key}" in slug:
                extra = ""
                if slug.startswith("tauros-paldea-"):
                    breed = slug.removeprefix("tauros-paldea-").replace("-breed", "").title()
                    extra = f" ({breed})"
                en = form_name_en or f"{adj_en} {base_en}{extra}"
                fr = form_name_fr or f"{base_fr} {adj_fr}{extra}"
                return en, fr

    return form_name_en or base_en, form_name_fr or base_fr


def format_evo_condition(
    evo: dict[str, str], trigger_slug: str, item_names_en: dict[int, str]
) -> str:
    parts: list[str] = []
    if evo.get("minimum_level"):
        parts.append(f"Lv. {evo['minimum_level']}")
    if evo.get("trigger_item_id"):
        item_name = item_names_en.get(int(evo["trigger_item_id"]))
        if item_name:
            parts.append(item_name)
    if evo.get("held_item_id"):
        item_name = item_names_en.get(int(evo["held_item_id"]))
        if item_name:
            parts.append(f"hold {item_name}")
    if evo.get("minimum_happiness"):
        parts.append("Friendship")
    if evo.get("minimum_affection"):
        parts.append("Affection")
    if evo.get("time_of_day"):
        parts.append(evo["time_of_day"].title())
    if trigger_slug == "trade":
        parts.insert(0, "Trade")
    elif not parts and trigger_slug and trigger_slug != "level-up":
        parts.append(trigger_slug.replace("-", " ").title())
    return ", ".join(parts)


def build_evolution_summaries(
    species_rows: list[dict[str, str]],
    species_names: dict[int, dict[int, str]],
    evo_rows: list[dict[str, str]],
    triggers: dict[int, str],
    item_names_en: dict[int, str],
) -> dict[int, tuple[str, str]]:
    chain_species: dict[int, list[dict[str, str]]] = defaultdict(list)
    for row in species_rows:
        if row["evolution_chain_id"]:
            chain_species[int(row["evolution_chain_id"])].append(row)

    evo_by_species: dict[int, dict[str, str]] = {}
    for row in evo_rows:
        sid = int(row["evolved_species_id"])
        if sid not in evo_by_species:
            evo_by_species[sid] = row

    result: dict[int, tuple[str, str]] = {}
    for chain_id, members in chain_species.items():
        children: dict[int | None, list[int]] = defaultdict(list)
        for m in members:
            sid = int(m["id"])
            parent = int(m["evolves_from_species_id"]) if m["evolves_from_species_id"] else None
            children[parent].append(sid)

        for parent in children:
            children[parent].sort()

        roots = children.get(None, [])
        if not roots:
            continue

        def render_branch(
            sid: int,
            lang_id: int,
            tree: dict[int | None, list[int]] = children,
        ) -> list[str]:
            name = species_names.get(sid, {}).get(lang_id) or species_names.get(sid, {}).get(
                LANG_EN, f"#{sid}"
            )
            cond = ""
            if sid in evo_by_species:
                evo = evo_by_species[sid]
                trig = triggers.get(int(evo["evolution_trigger_id"]), "")
                cond = format_evo_condition(evo, trig, item_names_en)
            label = f"({cond}) {name}" if cond else name

            kids = tree.get(sid, [])
            if not kids:
                return [label]
            if len(kids) == 1:
                return [f"{label} → {tail}" for tail in render_branch(kids[0], lang_id, tree)]
            # Branching evolution (e.g. Eevee, Tyrogue, Slowpoke)
            if len(kids) > 3:
                kid_names = [
                    species_names.get(k, {}).get(lang_id)
                    or species_names.get(k, {}).get(LANG_EN, f"#{k}")
                    for k in kids
                ]
                return [f"{label} → " + " / ".join(kid_names)]
            paths: list[str] = []
            for k in kids:
                for tail in render_branch(k, lang_id, tree):
                    paths.append(f"{label} → {tail}")
            return paths

        en_paths = render_branch(roots[0], LANG_EN)
        fr_paths = render_branch(roots[0], LANG_FR)
        summary_en = " | ".join(en_paths)
        summary_fr = " | ".join(fr_paths)
        result[chain_id] = (summary_en, summary_fr)

    return result


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE types (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            emoji TEXT NOT NULL
        );

        CREATE TABLE type_efficacy (
            attack_type_id INTEGER NOT NULL,
            defense_type_id INTEGER NOT NULL,
            damage_factor INTEGER NOT NULL,
            PRIMARY KEY (attack_type_id, defense_type_id)
        );

        CREATE TABLE pokemon (
            id INTEGER PRIMARY KEY,
            species_id INTEGER NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            species_slug TEXT NOT NULL,
            category TEXT NOT NULL,
            generation INTEGER NOT NULL,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            type1 TEXT NOT NULL,
            type2 TEXT,
            hp INTEGER NOT NULL,
            atk INTEGER NOT NULL,
            def INTEGER NOT NULL,
            spa INTEGER NOT NULL,
            spd INTEGER NOT NULL,
            spe INTEGER NOT NULL,
            bst INTEGER NOT NULL,
            abilities_json TEXT NOT NULL,
            evolution_chain_id INTEGER,
            evolution_summary_en TEXT NOT NULL,
            evolution_summary_fr TEXT NOT NULL
        );

        CREATE INDEX idx_pokemon_species_id ON pokemon(species_id);
        CREATE INDEX idx_pokemon_category ON pokemon(category);
        CREATE INDEX idx_pokemon_evo_chain ON pokemon(evolution_chain_id);
        CREATE INDEX idx_pokemon_name_en ON pokemon(name_en COLLATE NOCASE);
        CREATE INDEX idx_pokemon_name_fr ON pokemon(name_fr COLLATE NOCASE);

        CREATE TABLE abilities (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            short_effect_en TEXT NOT NULL,
            short_effect_fr TEXT NOT NULL,
            generation INTEGER NOT NULL
        );

        CREATE INDEX idx_abilities_name_en ON abilities(name_en COLLATE NOCASE);
        CREATE INDEX idx_abilities_name_fr ON abilities(name_fr COLLATE NOCASE);

        CREATE TABLE natures (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            increased_stat TEXT,
            decreased_stat TEXT
        );

        CREATE TABLE moves (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            type_slug TEXT NOT NULL,
            damage_class TEXT NOT NULL,
            power INTEGER,
            accuracy INTEGER,
            pp INTEGER,
            priority INTEGER NOT NULL,
            short_effect_en TEXT NOT NULL,
            short_effect_fr TEXT NOT NULL,
            generation INTEGER NOT NULL
        );

        CREATE INDEX idx_moves_name_en ON moves(name_en COLLATE NOCASE);
        CREATE INDEX idx_moves_name_fr ON moves(name_fr COLLATE NOCASE);
        CREATE INDEX idx_moves_type ON moves(type_slug);

        CREATE TABLE items (
            id INTEGER PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE,
            name_en TEXT NOT NULL,
            name_fr TEXT NOT NULL,
            category TEXT NOT NULL,
            short_effect_en TEXT NOT NULL,
            short_effect_fr TEXT NOT NULL
        );

        CREATE INDEX idx_items_name_en ON items(name_en COLLATE NOCASE);
        CREATE INDEX idx_items_name_fr ON items(name_fr COLLATE NOCASE);
        """
    )


def build_database(refresh: bool = False) -> None:
    tables = {name: fetch_csv(name, refresh=refresh) for name in CSV_FILES}

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    try:
        create_schema(conn)

        # 1. Types & Type Efficacy (1..18 standard types only)
        type_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["type_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                type_names[int(row["type_id"])][lang] = row["name"]

        type_id_to_slug: dict[int, str] = {}
        for row in tables["types.csv"]:
            tid = int(row["id"])
            slug = row["identifier"]
            if slug not in TYPE_EMOJIS:
                continue
            type_id_to_slug[tid] = slug
            en = type_names[tid].get(LANG_EN, slug.title())
            fr = type_names[tid].get(LANG_FR, en)
            conn.execute(
                "INSERT INTO types (id, slug, name_en, name_fr, emoji) VALUES (?, ?, ?, ?, ?)",
                (tid, slug, en, fr, TYPE_EMOJIS[slug]),
            )

        for row in tables["type_efficacy.csv"]:
            atk_id = int(row["damage_type_id"])
            def_id = int(row["target_type_id"])
            if atk_id in type_id_to_slug and def_id in type_id_to_slug:
                conn.execute(
                    "INSERT INTO type_efficacy (attack_type_id, defense_type_id, damage_factor) "
                    "VALUES (?, ?, ?)",
                    (atk_id, def_id, int(row["damage_factor"])),
                )

        # 2. Abilities
        ability_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["ability_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                ability_names[int(row["ability_id"])][lang] = row["name"]

        ability_prose: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["ability_prose.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                ability_prose[int(row["ability_id"])][lang] = clean_prose(row["short_effect"])

        ability_flavor: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["ability_flavor_text.csv"]:
            lang = int(row["language_id"])
            if lang in (LANG_EN, LANG_FR):
                ability_flavor[int(row["ability_id"])][lang] = clean_prose(row["flavor_text"])

        ability_id_to_slug: dict[int, str] = {}
        for row in tables["abilities.csv"]:
            if row["is_main_series"] != "1":
                continue
            aid = int(row["id"])
            slug = row["identifier"]
            ability_id_to_slug[aid] = slug
            en = ability_names[aid].get(LANG_EN, slug.replace("-", " ").title())
            fr = ability_names[aid].get(LANG_FR, en)
            eff_en = ability_prose[aid].get(LANG_EN) or ability_flavor[aid].get(LANG_EN, "")
            eff_fr = ability_prose[aid].get(LANG_FR) or ability_flavor[aid].get(LANG_FR) or eff_en
            conn.execute(
                "INSERT INTO abilities "
                "(id, slug, name_en, name_fr, short_effect_en, short_effect_fr, generation) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (aid, slug, en, fr, eff_en, eff_fr, int(row["generation_id"])),
            )

        # 3. Natures
        nature_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["nature_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                nature_names[int(row["nature_id"])][lang] = row["name"]

        for row in tables["natures.csv"]:
            nid = int(row["id"])
            slug = row["identifier"]
            en = nature_names[nid].get(LANG_EN, slug.title())
            fr = nature_names[nid].get(LANG_FR, en)
            inc = STAT_ID_MAP.get(int(row["increased_stat_id"]))
            dec = STAT_ID_MAP.get(int(row["decreased_stat_id"]))
            if inc == dec:
                inc = None
                dec = None
            conn.execute(
                "INSERT INTO natures (id, slug, name_en, name_fr, increased_stat, decreased_stat) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (nid, slug, en, fr, inc, dec),
            )

        # 4. Items (load before evolutions so evolution item names are available)
        item_categories = {
            int(row["id"]): row["identifier"] for row in tables["item_categories.csv"]
        }
        item_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["item_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                item_names[int(row["item_id"])][lang] = row["name"]

        item_prose: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["item_prose.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                item_prose[int(row["item_id"])][lang] = clean_prose(row["short_effect"])

        item_flavor: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["item_flavor_text.csv"]:
            lang = int(row["language_id"])
            if lang in (LANG_EN, LANG_FR):
                item_flavor[int(row["item_id"])][lang] = clean_prose(row["flavor_text"])

        item_names_en: dict[int, str] = {}
        for row in tables["items.csv"]:
            iid = int(row["id"])
            slug = row["identifier"]
            en = item_names[iid].get(LANG_EN)
            if not en:
                continue
            item_names_en[iid] = en
            fr = item_names[iid].get(LANG_FR, en)
            cat = item_categories.get(int(row["category_id"]), "misc")
            if cat not in INCLUDED_ITEM_CATEGORIES:
                continue
            eff_en = item_prose[iid].get(LANG_EN) or item_flavor[iid].get(LANG_EN, "")
            eff_fr = item_prose[iid].get(LANG_FR) or item_flavor[iid].get(LANG_FR) or eff_en
            if not eff_en:
                continue
            conn.execute(
                "INSERT INTO items "
                "(id, slug, name_en, name_fr, category, short_effect_en, short_effect_fr) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (iid, slug, en, fr, cat, eff_en, eff_fr),
            )

        # 5. Moves
        move_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["move_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                move_names[int(row["move_id"])][lang] = row["name"]

        move_effect_prose: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["move_effect_prose.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                move_effect_prose[int(row["move_effect_id"])][lang] = row["short_effect"]

        move_flavor: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["move_flavor_text.csv"]:
            lang = int(row["language_id"])
            if lang in (LANG_EN, LANG_FR):
                move_flavor[int(row["move_id"])][lang] = clean_prose(row["flavor_text"])

        for row in tables["moves.csv"]:
            mid = int(row["id"])
            # Skip Shadow moves (10001+)
            if mid >= 10000:
                continue
            type_slug = type_id_to_slug.get(int(row["type_id"]))
            if not type_slug:
                continue
            slug = row["identifier"]
            en = move_names[mid].get(LANG_EN, slug.replace("-", " ").title())
            fr = move_names[mid].get(LANG_FR, en)
            dmg_class = DAMAGE_CLASS_MAP.get(int(row["damage_class_id"]), "status")
            power = int(row["power"]) if row["power"] else None
            accuracy = int(row["accuracy"]) if row["accuracy"] else None
            pp = int(row["pp"]) if row["pp"] else None
            priority = int(row["priority"]) if row["priority"] else 0
            effect_id = int(row["effect_id"]) if row["effect_id"] else 0
            chance = row["effect_chance"]
            raw_en = move_effect_prose[effect_id].get(LANG_EN, "")
            raw_fr = move_effect_prose[effect_id].get(LANG_FR, "")
            eff_en = clean_prose(raw_en, chance) or move_flavor[mid].get(LANG_EN, "")
            eff_fr = clean_prose(raw_fr, chance) or move_flavor[mid].get(LANG_FR) or eff_en
            conn.execute(
                "INSERT INTO moves "
                "(id, slug, name_en, name_fr, type_slug, damage_class, power, accuracy, pp, "
                "priority, short_effect_en, short_effect_fr, generation) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    mid,
                    slug,
                    en,
                    fr,
                    type_slug,
                    dmg_class,
                    power,
                    accuracy,
                    pp,
                    priority,
                    eff_en,
                    eff_fr,
                    int(row["generation_id"]),
                ),
            )

        # 6. Pokemon (National + Regional + Mega)
        species_by_id = {int(row["id"]): row for row in tables["pokemon_species.csv"]}
        species_names: dict[int, dict[int, str]] = defaultdict(dict)
        for row in tables["pokemon_species_names.csv"]:
            lang = int(row["local_language_id"])
            if lang in (LANG_EN, LANG_FR):
                species_names[int(row["pokemon_species_id"])][lang] = row["name"]

        form_names_by_pokemon: dict[int, dict[int, str]] = defaultdict(dict)
        form_id_to_pokemon: dict[int, int] = {}
        for row in tables["pokemon_forms.csv"]:
            if row["is_default"] == "1":
                form_id_to_pokemon[int(row["id"])] = int(row["pokemon_id"])
        for row in tables["pokemon_form_names.csv"]:
            lang = int(row["local_language_id"])
            pid = form_id_to_pokemon.get(int(row["pokemon_form_id"]))
            if pid and lang in (LANG_EN, LANG_FR) and row["pokemon_name"]:
                form_names_by_pokemon[pid][lang] = row["pokemon_name"]

        pokemon_types: dict[int, list[tuple[int, str]]] = defaultdict(list)
        for row in tables["pokemon_types.csv"]:
            tslug = type_id_to_slug.get(int(row["type_id"]))
            if tslug:
                pokemon_types[int(row["pokemon_id"])].append((int(row["slot"]), tslug))

        pokemon_stats: dict[int, dict[str, int]] = defaultdict(dict)
        for row in tables["pokemon_stats.csv"]:
            stat_key = STAT_ID_MAP.get(int(row["stat_id"]))
            if stat_key:
                pokemon_stats[int(row["pokemon_id"])][stat_key] = int(row["base_stat"])

        pokemon_abilities: dict[int, list[tuple[int, str, bool]]] = defaultdict(list)
        for row in tables["pokemon_abilities.csv"]:
            aslug = ability_id_to_slug.get(int(row["ability_id"]))
            if aslug:
                pokemon_abilities[int(row["pokemon_id"])].append(
                    (int(row["slot"]), aslug, row["is_hidden"] == "1")
                )

        triggers = {int(row["id"]): row["identifier"] for row in tables["evolution_triggers.csv"]}
        evo_summaries = build_evolution_summaries(
            tables["pokemon_species.csv"],
            species_names,
            tables["pokemon_evolution.csv"],
            triggers,
            item_names_en,
        )

        for row in tables["pokemon.csv"]:
            category = classify_pokemon(row)
            if not category:
                continue
            pid = int(row["id"])
            sid = int(row["species_id"])
            species = species_by_id.get(sid)
            if not species:
                continue

            slug = row["identifier"]
            species_slug = species["identifier"]
            gen = int(species["generation_id"])
            base_en = species_names[sid].get(LANG_EN, species_slug.title())
            base_fr = species_names[sid].get(LANG_FR, base_en)
            form_en = form_names_by_pokemon[pid].get(LANG_EN, "")
            form_fr = form_names_by_pokemon[pid].get(LANG_FR, "")
            name_en, name_fr = format_variant_names(
                slug, category, base_en, base_fr, form_en, form_fr
            )

            types_sorted = [t for _, t in sorted(pokemon_types[pid])]
            if not types_sorted:
                continue
            type1 = types_sorted[0]
            type2 = types_sorted[1] if len(types_sorted) > 1 else None

            stats = pokemon_stats[pid]
            hp = stats.get("hp", 0)
            atk = stats.get("atk", 0)
            dfn = stats.get("def", 0)
            spa = stats.get("spa", 0)
            spd = stats.get("spd", 0)
            spe = stats.get("spe", 0)
            bst = hp + atk + dfn + spa + spd + spe

            abilities_sorted = [
                {"slug": aslug, "is_hidden": is_hidden}
                for _, aslug, is_hidden in sorted(pokemon_abilities[pid])
            ]

            chain_id = int(species["evolution_chain_id"]) if species["evolution_chain_id"] else None
            evo_en, evo_fr = evo_summaries.get(chain_id, ("", "")) if chain_id else ("", "")

            conn.execute(
                "INSERT INTO pokemon "
                "(id, species_id, slug, species_slug, category, generation, name_en, name_fr, "
                "type1, type2, hp, atk, def, spa, spd, spe, bst, abilities_json, "
                "evolution_chain_id, evolution_summary_en, evolution_summary_fr) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    sid,
                    slug,
                    species_slug,
                    category,
                    gen,
                    name_en,
                    name_fr,
                    type1,
                    type2,
                    hp,
                    atk,
                    dfn,
                    spa,
                    spd,
                    spe,
                    bst,
                    json.dumps(abilities_sorted, ensure_ascii=False),
                    chain_id,
                    evo_en,
                    evo_fr,
                ),
            )

        conn.commit()
        conn.execute("VACUUM")

        # Print summary
        for table in (
            "types",
            "type_efficacy",
            "pokemon",
            "abilities",
            "natures",
            "moves",
            "items",
        ):
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table}: {count}")
        cats = conn.execute(
            "SELECT category, COUNT(*) FROM pokemon GROUP BY category ORDER BY category"
        ).fetchall()
        print("  pokemon by category:", dict(cats))
        size_kb = DB_PATH.stat().st_size / 1024
        print(f"Built {DB_PATH.relative_to(REPO_ROOT)} ({size_kb:.1f} KB)")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build local SQLite Pokedex database.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-download PokeAPI CSV files instead of using scripts/_cache",
    )
    args = parser.parse_args()
    build_database(refresh=args.refresh)


if __name__ == "__main__":
    main()

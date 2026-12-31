"""Read-only SQLite access and type matchup calculations for pokedex.db."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TypeInfo:
    id: int
    slug: str
    name_en: str
    name_fr: str
    emoji: str

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en


@dataclass(frozen=True)
class PokemonAbilityRef:
    slug: str
    is_hidden: bool


@dataclass(frozen=True)
class PokemonEntry:
    id: int
    species_id: int
    slug: str
    species_slug: str
    category: str
    generation: int
    name_en: str
    name_fr: str
    type1: str
    type2: str | None
    hp: int
    atk: int
    dfn: int
    spa: int
    spd: int
    spe: int
    bst: int
    abilities: tuple[PokemonAbilityRef, ...]
    evolution_chain_id: int | None
    evolution_summary_en: str
    evolution_summary_fr: str

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en

    def localized_evolution(self, lang: str) -> str:
        return self.evolution_summary_fr if lang == "fr" else self.evolution_summary_en


@dataclass(frozen=True)
class AbilityEntry:
    id: int
    slug: str
    name_en: str
    name_fr: str
    short_effect_en: str
    short_effect_fr: str
    generation: int

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en

    def localized_effect(self, lang: str) -> str:
        return self.short_effect_fr if lang == "fr" else self.short_effect_en


@dataclass(frozen=True)
class NatureEntry:
    id: int
    slug: str
    name_en: str
    name_fr: str
    increased_stat: str | None
    decreased_stat: str | None

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en


@dataclass(frozen=True)
class MoveEntry:
    id: int
    slug: str
    name_en: str
    name_fr: str
    type_slug: str
    damage_class: str
    power: int | None
    accuracy: int | None
    pp: int | None
    priority: int
    short_effect_en: str
    short_effect_fr: str
    generation: int

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en

    def localized_effect(self, lang: str) -> str:
        return self.short_effect_fr if lang == "fr" else self.short_effect_en


@dataclass(frozen=True)
class ItemEntry:
    id: int
    slug: str
    name_en: str
    name_fr: str
    category: str
    short_effect_en: str
    short_effect_fr: str

    def localized_name(self, lang: str) -> str:
        return self.name_fr if lang == "fr" else self.name_en

    def localized_effect(self, lang: str) -> str:
        return self.short_effect_fr if lang == "fr" else self.short_effect_en


@dataclass(frozen=True)
class DefensiveMatchups:
    quad_weak: tuple[TypeInfo, ...]
    weak: tuple[TypeInfo, ...]
    resist: tuple[TypeInfo, ...]
    quad_resist: tuple[TypeInfo, ...]
    immune: tuple[TypeInfo, ...]


@dataclass(frozen=True)
class OffensiveMatchups:
    super_effective: tuple[TypeInfo, ...]
    not_very_effective: tuple[TypeInfo, ...]
    no_effect: tuple[TypeInfo, ...]


def _row_to_pokemon(row: sqlite3.Row) -> PokemonEntry:
    raw_abilities: list[dict[str, Any]] = json.loads(row["abilities_json"])
    abilities = tuple(
        PokemonAbilityRef(slug=a["slug"], is_hidden=bool(a.get("is_hidden", False)))
        for a in raw_abilities
    )
    return PokemonEntry(
        id=row["id"],
        species_id=row["species_id"],
        slug=row["slug"],
        species_slug=row["species_slug"],
        category=row["category"],
        generation=row["generation"],
        name_en=row["name_en"],
        name_fr=row["name_fr"],
        type1=row["type1"],
        type2=row["type2"],
        hp=row["hp"],
        atk=row["atk"],
        dfn=row["def"],
        spa=row["spa"],
        spd=row["spd"],
        spe=row["spe"],
        bst=row["bst"],
        abilities=abilities,
        evolution_chain_id=row["evolution_chain_id"],
        evolution_summary_en=row["evolution_summary_en"],
        evolution_summary_fr=row["evolution_summary_fr"],
    )


class PokedexDB:
    """Fast read-only SQLite interface for Pokedex queries."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        uri = f"{db_path.resolve().as_uri()}?mode=ro"
        self._conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._types_by_slug: dict[str, TypeInfo] | None = None
        self._types_by_id: dict[int, TypeInfo] | None = None
        self._efficacy: dict[tuple[int, int], int] | None = None

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> PokedexDB:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _load_types(self) -> None:
        if self._types_by_slug is not None:
            return
        rows = self._conn.execute(
            "SELECT id, slug, name_en, name_fr, emoji FROM types ORDER BY id"
        ).fetchall()
        self._types_by_slug = {}
        self._types_by_id = {}
        for r in rows:
            t = TypeInfo(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                emoji=r["emoji"],
            )
            self._types_by_slug[t.slug] = t
            self._types_by_id[t.id] = t

    def _load_efficacy(self) -> None:
        if self._efficacy is not None:
            return
        rows = self._conn.execute(
            "SELECT attack_type_id, defense_type_id, damage_factor FROM type_efficacy"
        ).fetchall()
        self._efficacy = {
            (r["attack_type_id"], r["defense_type_id"]): r["damage_factor"] for r in rows
        }

    def get_type(self, slug: str) -> TypeInfo | None:
        self._load_types()
        assert self._types_by_slug is not None
        return self._types_by_slug.get(slug.lower())

    def all_types(self) -> list[TypeInfo]:
        self._load_types()
        assert self._types_by_id is not None
        return list(self._types_by_id.values())

    def resolve_type(self, token: str) -> TypeInfo | None:
        """Resolve a type by slug, English name, French name, or unambiguous prefix."""
        self._load_types()
        assert self._types_by_slug is not None
        q = token.strip().lower()
        if not q:
            return None
        for t in self._types_by_slug.values():
            if q in (t.slug, t.name_en.lower(), t.name_fr.lower()):
                return t
        prefix_matches = [
            t
            for t in self._types_by_slug.values()
            if t.slug.startswith(q)
            or t.name_en.lower().startswith(q)
            or t.name_fr.lower().startswith(q)
        ]
        if len(prefix_matches) == 1:
            return prefix_matches[0]
        return None

    def get_defensive_matchups(
        self, type1_slug: str, type2_slug: str | None = None
    ) -> DefensiveMatchups:
        self._load_types()
        self._load_efficacy()
        assert self._types_by_slug is not None
        assert self._types_by_id is not None
        assert self._efficacy is not None

        t1 = self._types_by_slug.get(type1_slug)
        t2 = self._types_by_slug.get(type2_slug) if type2_slug else None
        if not t1:
            return DefensiveMatchups((), (), (), (), ())

        quad_weak: list[TypeInfo] = []
        weak: list[TypeInfo] = []
        resist: list[TypeInfo] = []
        quad_resist: list[TypeInfo] = []
        immune: list[TypeInfo] = []

        for atk in self._types_by_id.values():
            f1 = self._efficacy.get((atk.id, t1.id), 100)
            f2 = self._efficacy.get((atk.id, t2.id), 100) if (t2 and t2.id != t1.id) else 100
            # Multiply factors in percent: 200*200/100=400, 50*50/100=25, 0*200/100=0
            combined = (f1 * f2) // 100
            if combined == 0:
                immune.append(atk)
            elif combined >= 400:
                quad_weak.append(atk)
            elif combined >= 200:
                weak.append(atk)
            elif combined <= 25:
                quad_resist.append(atk)
            elif combined <= 50:
                resist.append(atk)

        return DefensiveMatchups(
            quad_weak=tuple(quad_weak),
            weak=tuple(weak),
            resist=tuple(resist),
            quad_resist=tuple(quad_resist),
            immune=tuple(immune),
        )

    def get_offensive_matchups(self, attack_type_slug: str) -> OffensiveMatchups:
        self._load_types()
        self._load_efficacy()
        assert self._types_by_slug is not None
        assert self._types_by_id is not None
        assert self._efficacy is not None

        atk = self._types_by_slug.get(attack_type_slug)
        if not atk:
            return OffensiveMatchups((), (), ())

        super_eff: list[TypeInfo] = []
        not_very: list[TypeInfo] = []
        no_eff: list[TypeInfo] = []

        for target in self._types_by_id.values():
            factor = self._efficacy.get((atk.id, target.id), 100)
            if factor == 0:
                no_eff.append(target)
            elif factor >= 200:
                super_eff.append(target)
            elif factor <= 50:
                not_very.append(target)

        return OffensiveMatchups(
            super_effective=tuple(super_eff),
            not_very_effective=tuple(not_very),
            no_effect=tuple(no_eff),
        )

    def all_pokemon_ids(self) -> list[int]:
        rows = self._conn.execute("SELECT id FROM pokemon ORDER BY id").fetchall()
        return [r["id"] for r in rows]

    def get_pokemon_by_slug(self, slug: str) -> PokemonEntry | None:
        row = self._conn.execute(
            "SELECT * FROM pokemon WHERE slug = ? LIMIT 1", (slug.lower(),)
        ).fetchone()
        return _row_to_pokemon(row) if row else None

    def get_pokemon_forms(self, species_id: int) -> list[PokemonEntry]:
        rows = self._conn.execute(
            "SELECT * FROM pokemon WHERE species_id = ? ORDER BY id", (species_id,)
        ).fetchall()
        return [_row_to_pokemon(r) for r in rows]

    def get_pokemon_by_evolution_chain(
        self,
        chain_id: int,
        categories: tuple[str, ...] = ("national", "regional", "mega"),
    ) -> list[PokemonEntry]:
        if not categories:
            return []
        placeholders = ",".join("?" for _ in categories)
        rows = self._conn.execute(
            f"SELECT * FROM pokemon "
            f"WHERE evolution_chain_id = ? AND category IN ({placeholders}) "
            "ORDER BY species_id, "
            "CASE category WHEN 'national' THEN 0 WHEN 'regional' THEN 1 ELSE 2 END, id",
            (chain_id, *categories),
        ).fetchall()
        return [_row_to_pokemon(r) for r in rows]

    def search_pokemon_with_evolution_line(
        self,
        query: str,
        categories: tuple[str, ...] = ("national", "regional", "mega"),
        limit: int = 20,
    ) -> list[PokemonEntry]:
        """Search Pokemon and include full evolution line + forms for top matched species."""
        direct = self.search_pokemon(query, categories=categories, limit=limit)
        if not direct or not query.strip():
            return direct

        # Collect distinct evolution chains from top direct hits (at most 2 chains to avoid noise)
        seen_ids: set[int] = set()
        ordered: list[PokemonEntry] = []

        # Put direct matches first
        for mon in direct:
            if mon.id not in seen_ids:
                seen_ids.add(mon.id)
                ordered.append(mon)

        top_chains: list[int] = []
        for mon in direct[:3]:
            if mon.evolution_chain_id and mon.evolution_chain_id not in top_chains:
                top_chains.append(mon.evolution_chain_id)
            if len(top_chains) >= 2:
                break

        for chain_id in top_chains:
            for rel in self.get_pokemon_by_evolution_chain(chain_id, categories=categories):
                if rel.id not in seen_ids:
                    seen_ids.add(rel.id)
                    ordered.append(rel)
                if len(ordered) >= limit:
                    return ordered[:limit]

        return ordered[:limit]

    def search_pokemon(
        self,
        query: str,
        categories: tuple[str, ...] = ("national", "regional", "mega"),
        limit: int = 20,
    ) -> list[PokemonEntry]:
        if not categories:
            return []
        q = query.strip()
        placeholders = ",".join("?" for _ in categories)

        # Numeric Pokedex ID lookup (e.g. "25", "#25", "#0025")
        stripped_num = q.lstrip("#")
        if stripped_num.isdigit():
            num = int(stripped_num)
            rows = self._conn.execute(
                f"SELECT * FROM pokemon WHERE species_id = ? AND category IN ({placeholders}) "
                "ORDER BY CASE category WHEN 'national' THEN 0 WHEN 'regional' THEN 1 ELSE 2 END, "
                "id LIMIT ?",
                (num, *categories, limit),
            ).fetchall()
            return [_row_to_pokemon(r) for r in rows]

        if not q:
            rows = self._conn.execute(
                f"SELECT * FROM pokemon WHERE category IN ({placeholders}) "
                "ORDER BY species_id, id LIMIT ?",
                (*categories, limit),
            ).fetchall()
            return [_row_to_pokemon(r) for r in rows]

        q_lower = q.lower()
        prefix = f"{q_lower}%"
        contains = f"%{q_lower}%"
        rows = self._conn.execute(
            f"""
            SELECT * FROM pokemon
            WHERE category IN ({placeholders})
              AND (
                name_en LIKE ? COLLATE NOCASE
                OR name_fr LIKE ? COLLATE NOCASE
                OR slug LIKE ? COLLATE NOCASE
              )
            ORDER BY
              CASE
                WHEN lower(name_en) = ? OR lower(name_fr) = ? OR slug = ? THEN 0
                WHEN name_en LIKE ? COLLATE NOCASE OR name_fr LIKE ? COLLATE NOCASE THEN 1
                ELSE 2
              END,
              CASE category WHEN 'national' THEN 0 WHEN 'regional' THEN 1 ELSE 2 END,
              species_id,
              id
            LIMIT ?
            """,
            (
                *categories,
                contains,
                contains,
                contains,
                q_lower,
                q_lower,
                q_lower,
                prefix,
                prefix,
                limit,
            ),
        ).fetchall()
        return [_row_to_pokemon(r) for r in rows]

    def get_abilities_by_slugs(self, slugs: list[str]) -> dict[str, AbilityEntry]:
        if not slugs:
            return {}
        placeholders = ",".join("?" for _ in slugs)
        rows = self._conn.execute(
            f"SELECT * FROM abilities WHERE slug IN ({placeholders})", tuple(slugs)
        ).fetchall()
        return {
            r["slug"]: AbilityEntry(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                short_effect_en=r["short_effect_en"],
                short_effect_fr=r["short_effect_fr"],
                generation=r["generation"],
            )
            for r in rows
        }

    def search_abilities(
        self, query: str, limit: int = 10, prefix_only: bool = False
    ) -> list[AbilityEntry]:
        q = query.strip().lower()
        if not q:
            rows = self._conn.execute(
                "SELECT * FROM abilities ORDER BY name_en LIMIT ?", (limit,)
            ).fetchall()
        else:
            prefix = f"{q}%"
            pattern = prefix if prefix_only else f"%{q}%"
            rows = self._conn.execute(
                """
                SELECT * FROM abilities
                WHERE name_en LIKE ? COLLATE NOCASE
                   OR name_fr LIKE ? COLLATE NOCASE
                   OR slug LIKE ? COLLATE NOCASE
                ORDER BY
                  CASE
                    WHEN lower(name_en) = ? OR lower(name_fr) = ? OR slug = ? THEN 0
                    WHEN name_en LIKE ? COLLATE NOCASE OR name_fr LIKE ? COLLATE NOCASE THEN 1
                    ELSE 2
                  END,
                  name_en
                LIMIT ?
                """,
                (pattern, pattern, pattern, q, q, q, prefix, prefix, limit),
            ).fetchall()
        return [
            AbilityEntry(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                short_effect_en=r["short_effect_en"],
                short_effect_fr=r["short_effect_fr"],
                generation=r["generation"],
            )
            for r in rows
        ]

    def search_natures(
        self, query: str, limit: int = 10, prefix_only: bool = False
    ) -> list[NatureEntry]:
        q = query.strip().lower()
        if not q:
            rows = self._conn.execute(
                "SELECT * FROM natures ORDER BY name_en LIMIT ?", (limit,)
            ).fetchall()
        else:
            prefix = f"{q}%"
            pattern = prefix if prefix_only else f"%{q}%"
            rows = self._conn.execute(
                """
                SELECT * FROM natures
                WHERE name_en LIKE ? COLLATE NOCASE
                   OR name_fr LIKE ? COLLATE NOCASE
                   OR slug LIKE ? COLLATE NOCASE
                ORDER BY
                  CASE
                    WHEN lower(name_en) = ? OR lower(name_fr) = ? OR slug = ? THEN 0
                    WHEN name_en LIKE ? COLLATE NOCASE OR name_fr LIKE ? COLLATE NOCASE THEN 1
                    ELSE 2
                  END,
                  name_en
                LIMIT ?
                """,
                (pattern, pattern, pattern, q, q, q, prefix, prefix, limit),
            ).fetchall()
        return [
            NatureEntry(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                increased_stat=r["increased_stat"],
                decreased_stat=r["decreased_stat"],
            )
            for r in rows
        ]

    def search_moves(
        self, query: str, limit: int = 10, prefix_only: bool = False
    ) -> list[MoveEntry]:
        q = query.strip().lower()
        if not q:
            rows = self._conn.execute(
                "SELECT * FROM moves ORDER BY name_en LIMIT ?", (limit,)
            ).fetchall()
        else:
            prefix = f"{q}%"
            pattern = prefix if prefix_only else f"%{q}%"
            rows = self._conn.execute(
                """
                SELECT * FROM moves
                WHERE name_en LIKE ? COLLATE NOCASE
                   OR name_fr LIKE ? COLLATE NOCASE
                   OR slug LIKE ? COLLATE NOCASE
                ORDER BY
                  CASE
                    WHEN lower(name_en) = ? OR lower(name_fr) = ? OR slug = ? THEN 0
                    WHEN name_en LIKE ? COLLATE NOCASE OR name_fr LIKE ? COLLATE NOCASE THEN 1
                    ELSE 2
                  END,
                  name_en
                LIMIT ?
                """,
                (pattern, pattern, pattern, q, q, q, prefix, prefix, limit),
            ).fetchall()
        return [
            MoveEntry(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                type_slug=r["type_slug"],
                damage_class=r["damage_class"],
                power=r["power"],
                accuracy=r["accuracy"],
                pp=r["pp"],
                priority=r["priority"],
                short_effect_en=r["short_effect_en"],
                short_effect_fr=r["short_effect_fr"],
                generation=r["generation"],
            )
            for r in rows
        ]

    def search_items(
        self, query: str, limit: int = 10, prefix_only: bool = False
    ) -> list[ItemEntry]:
        q = query.strip().lower()
        if not q:
            rows = self._conn.execute(
                "SELECT * FROM items ORDER BY name_en LIMIT ?", (limit,)
            ).fetchall()
        else:
            prefix = f"{q}%"
            pattern = prefix if prefix_only else f"%{q}%"
            rows = self._conn.execute(
                """
                SELECT * FROM items
                WHERE name_en LIKE ? COLLATE NOCASE
                   OR name_fr LIKE ? COLLATE NOCASE
                   OR slug LIKE ? COLLATE NOCASE
                ORDER BY
                  CASE
                    WHEN lower(name_en) = ? OR lower(name_fr) = ? OR slug = ? THEN 0
                    WHEN name_en LIKE ? COLLATE NOCASE OR name_fr LIKE ? COLLATE NOCASE THEN 1
                    ELSE 2
                  END,
                  name_en
                LIMIT ?
                """,
                (pattern, pattern, pattern, q, q, q, prefix, prefix, limit),
            ).fetchall()
        return [
            ItemEntry(
                id=r["id"],
                slug=r["slug"],
                name_en=r["name_en"],
                name_fr=r["name_fr"],
                category=r["category"],
                short_effect_en=r["short_effect_en"],
                short_effect_fr=r["short_effect_fr"],
            )
            for r in rows
        ]

"""Tests for SQLite PokedexDB queries and type matchup calculations."""

import pytest

from plugin.config import DATA_DB_PATH
from plugin.db import PokedexDB


@pytest.fixture(scope="module")
def db():
    with PokedexDB(DATA_DB_PATH) as conn:
        yield conn


def test_numeric_and_name_search(db: PokedexDB):
    by_num = db.search_pokemon("#25")
    assert by_num
    assert by_num[0].slug == "pikachu"

    by_en = db.search_pokemon("charizard")
    slugs = [p.slug for p in by_en]
    assert slugs[0] == "charizard"
    assert "charizard-mega-x" in slugs
    assert "charizard-mega-y" in slugs

    by_fr = db.search_pokemon("Dracaufeu")
    assert by_fr
    assert by_fr[0].slug == "charizard"


def test_evolution_line_search(db: PokedexDB):
    results = db.search_pokemon_with_evolution_line("charizard")
    slugs = [p.slug for p in results]
    assert slugs[0] == "charizard"
    assert {"charmander", "charmeleon", "charizard", "charizard-mega-x", "charizard-mega-y"} <= set(
        slugs
    )


def test_regional_forms_and_category_filtering(db: PokedexDB):
    all_raichu = db.search_pokemon("raichu", categories=("national", "regional"))
    assert {p.slug for p in all_raichu} >= {"raichu", "raichu-alola"}

    national_only = db.search_pokemon("raichu", categories=("national",))
    assert all(p.category == "national" for p in national_only)


def test_defensive_matchups_dual_type(db: PokedexDB):
    # Fire/Flying (Charizard): 4x Rock; 2x Water, Electric; 0x Ground; 0.25x Grass, Bug
    m = db.get_defensive_matchups("fire", "flying")
    assert {t.slug for t in m.quad_weak} == {"rock"}
    assert {t.slug for t in m.weak} == {"water", "electric"}
    assert {t.slug for t in m.immune} == {"ground"}
    assert {t.slug for t in m.quad_resist} == {"grass", "bug"}
    assert {t.slug for t in m.resist} == {"fire", "fighting", "steel", "fairy"}


def test_offensive_matchups_single_type(db: PokedexDB):
    # Ground: 2x Fire, Electric, Poison, Rock, Steel; 0.5x Grass, Bug; 0x Flying
    m = db.get_offensive_matchups("ground")
    assert {t.slug for t in m.super_effective} == {"fire", "electric", "poison", "rock", "steel"}
    assert {t.slug for t in m.not_very_effective} == {"grass", "bug"}
    assert {t.slug for t in m.no_effect} == {"flying"}


def test_resolve_type_en_fr_and_prefix(db: PokedexDB):
    assert db.resolve_type("fire").slug == "fire"
    assert db.resolve_type("feu").slug == "fire"
    assert db.resolve_type("elec").slug == "electric"
    assert db.resolve_type("notatype") is None


def test_moves_items_abilities_natures(db: PokedexDB):
    moves = db.search_moves("earthquake")
    assert moves and moves[0].slug == "earthquake" and moves[0].power == 100

    items = db.search_items("leftovers")
    assert items and items[0].slug == "leftovers"

    abilities = db.search_abilities("intimidate")
    assert abilities and abilities[0].slug == "intimidate"

    natures = db.search_natures("adamant")
    assert natures and natures[0].increased_stat == "atk" and natures[0].decreased_stat == "spa"

"""Tests for formatting helpers and external reference URL builders."""

import pytest

from plugin.config import DATA_DB_PATH
from plugin.db import PokedexDB
from plugin.formatters import (
    ability_urls,
    format_nature_subtitle,
    format_pokemon_stats,
    format_pokemon_title,
    item_urls,
    move_urls,
    pokemon_urls,
)


@pytest.fixture(scope="module")
def db():
    with PokedexDB(DATA_DB_PATH) as conn:
        yield conn


def test_pokemon_urls_handle_special_characters_and_forms(db: PokedexDB):
    mr_mime = db.get_pokemon_by_slug("mr-mime")
    assert mr_mime is not None
    urls = pokemon_urls(mr_mime, db)
    assert urls["bulbapedia"] == "https://bulbapedia.bulbagarden.net/wiki/Mr._Mime_(Pok%C3%A9mon)"
    assert urls["serebii"] == "https://www.serebii.net/pokedex-sv/mrmime/"
    assert urls["smogon"] == "https://www.smogon.com/dex/sv/pokemon/mr-mime/"

    mega_x = db.get_pokemon_by_slug("charizard-mega-x")
    assert mega_x is not None
    mega_urls = pokemon_urls(mega_x, db)
    assert mega_urls["bulbapedia"].endswith("/Charizard_(Pok%C3%A9mon)")
    assert mega_urls["smogon"] == "https://www.smogon.com/dex/sv/pokemon/charizard-mega-x/"


def test_localized_formatting(db: PokedexDB):
    charizard = db.get_pokemon_by_slug("charizard")
    assert charizard is not None
    assert "Charizard" in format_pokemon_title(charizard, db, "en")
    assert "Dracaufeu" in format_pokemon_title(charizard, db, "fr")
    assert "HP 78" in format_pokemon_stats(charizard, "en")
    assert "PV 78" in format_pokemon_stats(charizard, "fr")


def test_nature_move_ability_item_urls(db: PokedexDB):
    adamant = db.search_natures("adamant")[0]
    assert "+10% Atk" in format_nature_subtitle(adamant, "en")
    assert "-10% Atq Spé" in format_nature_subtitle(adamant, "fr")

    hardy = db.search_natures("hardy")[0]
    assert "Neutral" in format_nature_subtitle(hardy, "en")

    eq = db.search_moves("earthquake")[0]
    assert move_urls(eq)["smogon"].endswith("/earthquake/")

    intimidate = db.search_abilities("intimidate")[0]
    assert ability_urls(intimidate)["serebii"].endswith("/intimidate.shtml")

    leftovers = db.search_items("leftovers")[0]
    assert item_urls(leftovers)["smogon"].endswith("/leftovers/")

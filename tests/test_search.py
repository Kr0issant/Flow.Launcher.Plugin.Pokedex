"""Tests for query parsing."""

from plugin.search import parse_query


def test_empty_and_colon_only_return_help():
    assert parse_query("").mode == "help"
    assert parse_query("   ").mode == "help"
    assert parse_query(":").mode == "help"


def test_detail_query():
    parsed = parse_query(":charizard-mega-x|charizard")
    assert parsed.mode == "detail"
    assert parsed.term == "charizard-mega-x"
    assert parsed.back_query == "charizard"


def test_links_submenu_query():
    parsed = parse_query(">links:pokemon:charizard|charizard")
    assert parsed.mode == "links"
    assert parsed.category == "pokemon"
    assert parsed.term == "charizard"
    assert parsed.back_query == "charizard"


def test_type_queries():
    p1 = parse_query("type fire")
    assert p1.mode == "type"
    assert p1.type_tokens == ("fire",)

    p2 = parse_query("type fire/flying")
    assert p2.mode == "type"
    assert p2.type_tokens == ("fire", "flying")

    p3 = parse_query("weak dragon ice")
    assert p3.mode == "type"
    assert p3.type_tokens == ("dragon", "ice")

    p4 = parse_query("water/ground")
    assert p4.mode == "type"
    assert p4.type_tokens == ("water", "ground")

    p5 = parse_query("type ")
    assert p5.mode == "type"
    assert p5.type_tokens == ()


def test_category_prefix_queries():
    assert parse_query("move:earthquake").category == "move"
    assert parse_query("m:surf").category == "move"
    assert parse_query("ability:intimidate").category == "ability"
    assert parse_query("a:blaze").category == "ability"
    assert parse_query("item:leftovers").category == "item"
    assert parse_query("nature:adamant").category == "nature"
    assert parse_query("dex:pikachu").category == "pokemon"


def test_cache_command_queries():
    assert parse_query("cache").mode == "cache"
    assert parse_query("sprites").mode == "cache"
    assert parse_query("clear cache").mode == "cache"
    assert parse_query("download sprites").mode == "cache"


def test_general_query():
    parsed = parse_query("charizard")
    assert parsed.mode == "general"
    assert parsed.term == "charizard"

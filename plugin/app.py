"""pyFlowLauncher plugin entry points, result builders, and context menu handlers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pyflowlauncher import Plugin, Result, send_results

from plugin.config import DATA_DB_PATH, PLUGIN_ROOT, PluginConfig
from plugin.db import (
    AbilityEntry,
    ItemEntry,
    MoveEntry,
    NatureEntry,
    PokedexDB,
    PokemonEntry,
)
from plugin.formatters import (
    WEBSITE_DISPLAY_NAMES,
    WEBSITE_ICON_FILES,
    ability_urls,
    format_move_title,
    format_nature_subtitle,
    format_offensive_line,
    format_pokemon_copy_text,
    format_pokemon_stats,
    format_pokemon_subtitle,
    format_pokemon_title,
    format_pokemon_types,
    format_resistances_line,
    format_type,
    format_weaknesses_line,
    item_urls,
    move_urls,
    nature_urls,
    pokemon_urls,
    primary_url,
)
from plugin.search import parse_query
from plugin.sprites import SpriteCache

APP_ICON = "Images/app.png"
ABILITY_ICON = "Images/ability.png"
MOVE_ICON = "Images/move.png"
ITEM_ICON = "Images/item.png"
NATURE_ICON = "Images/nature.png"
TYPE_ICON = "Images/type.png"

plugin = Plugin()


def _get_action_keyword(p: Plugin) -> str:
    try:
        kw = p.manifest.action_keyword
        if kw and kw != "*":
            return kw
    except Exception:
        pass
    return "pk"


def _default_icon_resolver(_pokemon_id: int, _style: str) -> str:
    return APP_ICON


def _build_help_results(keyword: str, p: Plugin) -> list[Result]:
    api = p.launcher.api
    tips = [
        (
            "Search Pokemon, Moves, Abilities, Items, or Natures",
            f"Try '{keyword} charizard', '{keyword} #25', "
            "or press Enter on any Pokemon for full details",
            f"{keyword} charizard",
            APP_ICON,
        ),
        (
            "Type Matchups & Weaknesses",
            f"Try '{keyword} type fire', '{keyword} type dragon/flying', "
            f"or '{keyword} water/ground'",
            f"{keyword} type fire/flying",
            TYPE_ICON,
        ),
        (
            "Filter by Category",
            "Prefixes: 'move:', 'ability:', 'item:', 'nature:', 'dex:' "
            f"(e.g. '{keyword} move:earthquake')",
            f"{keyword} move:",
            MOVE_ICON,
        ),
    ]
    results: list[Result] = []
    for idx, (title, subtitle, next_query, icon) in enumerate(tips):
        r = Result(title=title, subtitle=subtitle, icon=icon, score=100 - idx)
        r.add_action(api.change_query(next_query, requery=True), dont_hide_after_action=True)
        results.append(r)
    return results


def _build_pokemon_detail_results(
    slug: str,
    db: PokedexDB,
    config: PluginConfig,
    keyword: str,
    p: Plugin,
    icon_resolver: Callable[[int, str], str],
    prefetcher: Callable[[list[int], str], dict[int, str]] | None = None,
) -> list[Result]:
    api = p.launcher.api
    pokemon = db.get_pokemon_by_slug(slug)
    if not pokemon:
        r = Result(
            title=f"Pokemon '{slug}' not found",
            subtitle=f"Press Enter to return to '{keyword}' search",
            icon=APP_ICON,
            score=100,
        )
        r.add_action(api.change_query(f"{keyword} ", requery=True), dont_hide_after_action=True)
        return [r]

    lang = config.language
    forms = [f for f in db.get_pokemon_forms(pokemon.species_id) if f.slug != pokemon.slug]
    prefetched = (
        prefetcher([pokemon.id, *[f.id for f in forms]], config.sprite_style) if prefetcher else {}
    )
    poke_icon = prefetched.get(pokemon.id) or icon_resolver(pokemon.id, config.sprite_style)
    abilities_map = db.get_abilities_by_slugs([a.slug for a in pokemon.abilities])
    matchups = db.get_defensive_matchups(pokemon.type1, pokemon.type2)
    urls = pokemon_urls(pokemon, db)
    copy_summary = format_pokemon_copy_text(pokemon, db, abilities_map, matchups, lang)

    results: list[Result] = []
    score = 100

    # 1. Overview & Base Stats (Enter copies full summary)
    overview = Result(
        title=format_pokemon_title(pokemon, db, lang),
        subtitle=f"{format_pokemon_stats(pokemon, lang)}  •  Enter to copy summary",
        icon=poke_icon,
        score=score,
        copy_text=copy_summary,
        context_data=[{"urls": urls, "copy_text": copy_summary}],
    )
    overview.add_action(api.copy_to_clipboard(copy_summary))
    results.append(overview)
    score -= 5

    # 2. Defensive Weaknesses
    weak_line = format_weaknesses_line(matchups, lang)
    weak_res = Result(
        title="Weaknesses (Takes Extra Damage From)",
        subtitle=weak_line,
        icon=TYPE_ICON,
        score=score,
        copy_text=f"{pokemon.localized_name(lang)} Weaknesses: {weak_line}",
    )
    weak_res.add_action(
        api.copy_to_clipboard(f"{pokemon.localized_name(lang)} Weaknesses: {weak_line}")
    )
    results.append(weak_res)
    score -= 5

    # 3. Resistances & Immunities
    resist_line = format_resistances_line(matchups, lang)
    resist_res = Result(
        title="Resistances & Immunities",
        subtitle=resist_line,
        icon=TYPE_ICON,
        score=score,
        copy_text=f"{pokemon.localized_name(lang)} Resistances: {resist_line}",
    )
    resist_res.add_action(
        api.copy_to_clipboard(f"{pokemon.localized_name(lang)} Resistances: {resist_line}")
    )
    results.append(resist_res)
    score -= 5

    # 4. Abilities
    for ref in pokemon.abilities:
        ab = abilities_map.get(ref.slug)
        if not ab:
            continue
        tag = "Hidden Ability" if ref.is_hidden else "Ability"
        ab_urls = ability_urls(ab)
        ab_url = primary_url(ab_urls, config.default_website)
        ab_res = Result(
            title=f"{tag}: {ab.localized_name(lang)}",
            subtitle=ab.localized_effect(lang) or "No description available",
            icon=ABILITY_ICON,
            score=score,
            copy_text=f"{ab.localized_name(lang)}: {ab.localized_effect(lang)}",
            context_data=[{"urls": ab_urls}],
        )
        if ab_url:
            ab_res.add_action(api.open_url(ab_url))
        results.append(ab_res)
        score -= 2

    # 5. Evolution Chain
    evo_str = pokemon.localized_evolution(lang)
    if evo_str:
        evo_res = Result(
            title="Evolution Chain",
            subtitle=evo_str,
            icon=APP_ICON,
            score=score,
            copy_text=evo_str,
        )
        evo_res.add_action(api.copy_to_clipboard(evo_str))
        results.append(evo_res)
        score -= 3

    # 6. Related Forms (Regional / Mega) for quick switching
    for form in forms:
        form_icon = prefetched.get(form.id) or icon_resolver(form.id, config.sprite_style)
        form_res = Result(
            title=f"Form: {form.localized_name(lang)} — {format_pokemon_types(form, db, lang)}",
            subtitle=f"{format_pokemon_stats(form, lang)}  •  Enter to view details",
            icon=form_icon,
            score=score,
        )
        form_res.add_action(
            api.change_query(f"{keyword} :{form.slug}", requery=True),
            dont_hide_after_action=True,
        )
        results.append(form_res)
        score -= 2

    # 7. Quick Reference Links (default website first)
    ordered_sites = [config.default_website] + [
        s for s in WEBSITE_DISPLAY_NAMES if s != config.default_website
    ]
    for site in ordered_sites:
        url = urls.get(site)
        if not url:
            continue
        site_name = WEBSITE_DISPLAY_NAMES[site]
        link_res = Result(
            title=f"Open on {site_name}",
            subtitle=url,
            icon=WEBSITE_ICON_FILES.get(site, APP_ICON),
            score=score,
        )
        link_res.add_action(api.open_url(url))
        results.append(link_res)
        score -= 1

    return results


def _build_type_matchup_results(
    tokens: tuple[str, ...],
    db: PokedexDB,
    config: PluginConfig,
    keyword: str,
    p: Plugin,
) -> list[Result]:
    api = p.launcher.api
    lang = config.language

    if not tokens:
        all_names = ", ".join(format_type(t, lang) for t in db.all_types())
        r = Result(
            title="Type Matchup Lookup",
            subtitle=(
                f"Type one or two types (e.g. '{keyword} type fire/flying'). Types: {all_names}"
            ),
            icon=TYPE_ICON,
            score=100,
        )
        r.add_action(
            api.change_query(f"{keyword} type fire/flying", requery=True),
            dont_hide_after_action=True,
        )
        return [r]

    resolved = [db.resolve_type(tok) for tok in tokens]
    if any(t is None for t in resolved):
        unknown = [tok for tok, t in zip(tokens, resolved, strict=True) if t is None]
        return [
            Result(
                title=f"Unknown type: {', '.join(unknown)}",
                subtitle=(
                    "Valid types: Normal, Fire, Water, Electric, Grass, Ice, Fighting, "
                    "Poison, Ground, Flying, Psychic, Bug, Rock, Ghost, Dragon, Dark, Steel, Fairy"
                ),
                icon=TYPE_ICON,
                score=100,
            )
        ]

    t1 = resolved[0]
    assert t1 is not None
    t2 = resolved[1] if len(resolved) > 1 else None
    type_header = (
        f"{format_type(t1, lang)} | {format_type(t2, lang)}"
        if (t2 and t2.slug != t1.slug)
        else format_type(t1, lang)
    )

    defensive = db.get_defensive_matchups(t1.slug, t2.slug if t2 else None)
    weak_line = format_weaknesses_line(defensive, lang)
    resist_line = format_resistances_line(defensive, lang)

    results: list[Result] = []

    weak_r = Result(
        title=f"{type_header} — Weaknesses (Defense)",
        subtitle=weak_line,
        icon=TYPE_ICON,
        score=100,
        copy_text=f"{type_header} Weaknesses: {weak_line}",
    )
    weak_r.add_action(api.copy_to_clipboard(f"{type_header} Weaknesses: {weak_line}"))
    results.append(weak_r)

    resist_r = Result(
        title=f"{type_header} — Resistances & Immunities (Defense)",
        subtitle=resist_line,
        icon=TYPE_ICON,
        score=95,
        copy_text=f"{type_header} Resistances: {resist_line}",
    )
    resist_r.add_action(api.copy_to_clipboard(f"{type_header} Resistances: {resist_line}"))
    results.append(resist_r)

    # For single-type queries, also display offensive coverage
    if not t2 or t2.slug == t1.slug:
        offensive = db.get_offensive_matchups(t1.slug)
        off_line = format_offensive_line(offensive, lang)
        off_r = Result(
            title=f"{type_header} — Offensive Coverage (Attack)",
            subtitle=off_line,
            icon=TYPE_ICON,
            score=90,
            copy_text=f"{type_header} Offense: {off_line}",
        )
        off_r.add_action(api.copy_to_clipboard(f"{type_header} Offense: {off_line}"))
        results.append(off_r)

    return results


def _pokemon_to_result(
    pokemon: PokemonEntry,
    db: PokedexDB,
    abilities_map: dict[str, AbilityEntry],
    config: PluginConfig,
    keyword: str,
    p: Plugin,
    icon_resolver: Callable[[int, str], str],
    score: int,
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = pokemon_urls(pokemon, db)
    default_url = primary_url(urls, config.default_website)
    poke_icon = icon_resolver(pokemon.id, config.sprite_style)

    r = Result(
        title=format_pokemon_title(pokemon, db, lang),
        subtitle=format_pokemon_subtitle(pokemon, abilities_map, lang),
        icon=poke_icon,
        score=score,
        auto_complete_text=f"{keyword} :{pokemon.slug}",
        context_data=[
            {
                "kind": "pokemon",
                "slug": pokemon.slug,
                "urls": urls,
            }
        ],
    )
    if config.default_action == "open_website" and default_url:
        r.add_action(api.open_url(default_url))
    else:
        r.add_action(
            api.change_query(f"{keyword} :{pokemon.slug}", requery=True),
            dont_hide_after_action=True,
        )
    return r


def _ability_to_result(
    ability: AbilityEntry, config: PluginConfig, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = ability_urls(ability)
    url = primary_url(urls, config.default_website)
    r = Result(
        title=f"Ability: {ability.localized_name(lang)}",
        subtitle=ability.localized_effect(lang) or "No description available",
        icon=ABILITY_ICON,
        score=score,
        copy_text=f"{ability.localized_name(lang)}: {ability.localized_effect(lang)}",
        context_data=[{"urls": urls}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _nature_to_result(nature: NatureEntry, config: PluginConfig, p: Plugin, score: int) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = nature_urls()
    url = primary_url(urls, config.default_website)
    sub = format_nature_subtitle(nature, lang)
    r = Result(
        title=f"Nature: {nature.localized_name(lang)}",
        subtitle=sub,
        icon=NATURE_ICON,
        score=score,
        copy_text=f"{nature.localized_name(lang)}: {sub}",
        context_data=[{"urls": urls}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _move_to_result(
    move: MoveEntry, db: PokedexDB, config: PluginConfig, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = move_urls(move)
    url = primary_url(urls, config.default_website)
    title = format_move_title(move, db, lang)
    r = Result(
        title=title,
        subtitle=move.localized_effect(lang) or "No description available",
        icon=MOVE_ICON,
        score=score,
        copy_text=f"{title}\n{move.localized_effect(lang)}",
        context_data=[{"urls": urls}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _item_to_result(item: ItemEntry, config: PluginConfig, p: Plugin, score: int) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = item_urls(item)
    url = primary_url(urls, config.default_website)
    r = Result(
        title=f"Item: {item.localized_name(lang)}",
        subtitle=item.localized_effect(lang) or item.category.replace("-", " ").title(),
        icon=ITEM_ICON,
        score=score,
        copy_text=f"{item.localized_name(lang)}: {item.localized_effect(lang)}",
        context_data=[{"urls": urls}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def handle_query(
    raw_query: str,
    db: PokedexDB,
    config: PluginConfig,
    keyword: str = "pk",
    p: Plugin = plugin,
    icon_resolver: Callable[[int, str], str] = _default_icon_resolver,
    prefetcher: Callable[[list[int], str], dict[int, str]] | None = None,
) -> list[Result]:
    parsed = parse_query(raw_query)

    if parsed.mode == "help":
        return _build_help_results(keyword, p)

    if parsed.mode == "detail":
        return _build_pokemon_detail_results(
            parsed.term, db, config, keyword, p, icon_resolver, prefetcher
        )

    if parsed.mode == "type":
        return _build_type_matchup_results(parsed.type_tokens, db, config, keyword, p)

    results: list[Result] = []

    if parsed.mode == "category":
        cat = parsed.category
        term = parsed.term
        if cat == "pokemon":
            cats = config.enabled_pokemon_categories() or ("national", "regional", "mega")
            mons = db.search_pokemon(term, categories=cats, limit=25)
            ab_slugs = list({a.slug for m in mons for a in m.abilities})
            ab_map = db.get_abilities_by_slugs(ab_slugs)
            prefetched = prefetcher([m.id for m in mons], config.sprite_style) if prefetcher else {}
            for idx, mon in enumerate(mons):
                results.append(
                    _pokemon_to_result(
                        mon,
                        db,
                        ab_map,
                        config,
                        keyword,
                        p,
                        lambda pid, st, pf=prefetched: pf.get(pid) or icon_resolver(pid, st),
                        score=100 - idx,
                    )
                )
        elif cat == "ability":
            for idx, ab in enumerate(db.search_abilities(term, limit=25)):
                results.append(_ability_to_result(ab, config, p, score=100 - idx))
        elif cat == "nature":
            for idx, nat in enumerate(db.search_natures(term, limit=25)):
                results.append(_nature_to_result(nat, config, p, score=100 - idx))
        elif cat == "move":
            for idx, mv in enumerate(db.search_moves(term, limit=25)):
                results.append(_move_to_result(mv, db, config, p, score=100 - idx))
        elif cat == "item":
            for idx, it in enumerate(db.search_items(term, limit=25)):
                results.append(_item_to_result(it, config, p, score=100 - idx))
        return results or [
            Result(
                title=f"No {cat} results for '{term}'",
                subtitle="Try a different search term",
                icon=APP_ICON,
                score=100,
            )
        ]

    # General search across enabled categories (bounded for fast response)
    term = parsed.term
    cats = config.enabled_pokemon_categories()
    if cats:
        mons = db.search_pokemon(term, categories=cats, limit=12)
        ab_slugs = list({a.slug for m in mons for a in m.abilities})
        ab_map = db.get_abilities_by_slugs(ab_slugs)
        prefetched = prefetcher([m.id for m in mons], config.sprite_style) if prefetcher else {}
        for idx, mon in enumerate(mons):
            results.append(
                _pokemon_to_result(
                    mon,
                    db,
                    ab_map,
                    config,
                    keyword,
                    p,
                    lambda pid, st, pf=prefetched: pf.get(pid) or icon_resolver(pid, st),
                    score=100 - idx,
                )
            )

    # Numeric queries only match Pokemon
    if not term.lstrip("#").isdigit():
        if config.show_abilities:
            for idx, ab in enumerate(db.search_abilities(term, limit=5)):
                results.append(_ability_to_result(ab, config, p, score=75 - idx))
        if config.show_moves:
            for idx, mv in enumerate(db.search_moves(term, limit=5)):
                results.append(_move_to_result(mv, db, config, p, score=70 - idx))
        if config.show_natures:
            for idx, nat in enumerate(db.search_natures(term, limit=5)):
                results.append(_nature_to_result(nat, config, p, score=65 - idx))
        if config.show_items:
            for idx, it in enumerate(db.search_items(term, limit=5)):
                results.append(_item_to_result(it, config, p, score=60 - idx))

    if not results:
        return [
            Result(
                title=f"No Pokedex results for '{term}'",
                subtitle=(
                    "Try a Pokemon name, #number, 'type fire/flying', "
                    "'move:', 'ability:', 'item:', or 'nature:'"
                ),
                icon=APP_ICON,
                score=100,
            )
        ]
    return results


def handle_context_menu(
    data: Any,
    config: PluginConfig,
    keyword: str = "pk",
    p: Plugin = plugin,
) -> list[Result]:
    api = p.launcher.api
    payload = (
        data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
    )
    urls: dict[str, str] = payload.get("urls", {}) if isinstance(payload, dict) else {}
    results: list[Result] = []
    score = 100

    if isinstance(payload, dict) and payload.get("kind") == "pokemon" and payload.get("slug"):
        detail_r = Result(
            title="View Full Details & Type Matchups",
            subtitle=(
                "Open stats, weaknesses, resistances, abilities, and evolutions in Flow Launcher"
            ),
            icon=TYPE_ICON,
            score=score,
        )
        detail_r.add_action(
            api.change_query(f"{keyword} :{payload['slug']}", requery=True),
            dont_hide_after_action=True,
        )
        results.append(detail_r)
        score -= 5

    ordered_sites = [config.default_website] + [
        s for s in WEBSITE_DISPLAY_NAMES if s != config.default_website
    ]
    for site in ordered_sites:
        url = urls.get(site)
        if not url:
            continue
        name = WEBSITE_DISPLAY_NAMES[site]
        r = Result(
            title=f"Open on {name}",
            subtitle=url,
            icon=WEBSITE_ICON_FILES.get(site, APP_ICON),
            score=score,
        )
        r.add_action(api.open_url(url))
        results.append(r)
        score -= 1

    if isinstance(payload, dict) and payload.get("copy_text"):
        copy_r = Result(
            title="Copy Summary to Clipboard",
            subtitle="Copy formatted stats and matchup details",
            icon=APP_ICON,
            score=score,
        )
        copy_r.add_action(api.copy_to_clipboard(payload["copy_text"]))
        results.append(copy_r)

    return results


@plugin.on_method
def query(query_str: str) -> dict[str, Any]:
    config = PluginConfig.from_settings(plugin.settings, PLUGIN_ROOT)
    keyword = _get_action_keyword(plugin)
    sprites = SpriteCache()
    with PokedexDB(DATA_DB_PATH) as db:
        results = handle_query(
            query_str,
            db,
            config,
            keyword=keyword,
            p=plugin,
            icon_resolver=sprites.fetch_one,
            prefetcher=sprites.prefetch,
        )
    return send_results(results)


@plugin.on_method
def context_menu(data: Any) -> dict[str, Any]:
    config = PluginConfig.from_settings(plugin.settings, PLUGIN_ROOT)
    keyword = _get_action_keyword(plugin)
    results = handle_context_menu(data, config, keyword=keyword, p=plugin)
    return send_results(results)

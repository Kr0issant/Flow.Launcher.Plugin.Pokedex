"""pyFlowLauncher plugin entry points, result builders, and traversable submenus."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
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
    compute_highlight_indices,
    format_move_subtitle,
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
STATS_ICON = "Images/stats.png"
WEAKNESS_ICON = "Images/weakness.png"
RESIST_ICON = "Images/resist.png"
EVOLUTION_ICON = "Images/evolution.png"
WEB_ICON = "Images/web.png"
BACK_ICON = "Images/back.png"

plugin = Plugin()
_shared_db: PokedexDB | None = None
_shared_sprites: SpriteCache | None = None


def _get_db() -> PokedexDB:
    global _shared_db
    if _shared_db is None:
        _shared_db = PokedexDB(DATA_DB_PATH)
    return _shared_db


def _get_sprites() -> SpriteCache:
    global _shared_sprites
    if _shared_sprites is None:
        _shared_sprites = SpriteCache(timeout=0.6, total_budget=0.35)
    return _shared_sprites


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


def _resolve_preview_path(icon: str) -> str:
    p = Path(icon)
    if p.is_absolute():
        return str(p)
    candidate = PLUGIN_ROOT / p
    return str(candidate) if candidate.is_file() else icon


def _make_preview(icon: str, description: str | None = None) -> dict[str, Any]:
    return {
        "PreviewImagePath": _resolve_preview_path(icon),
        "Description": description,
        "IsMedia": False,
    }


def _format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def _build_cache_results(
    db: PokedexDB,
    config: PluginConfig,
    p: Plugin,
    sprite_cache: SpriteCache | None = None,
) -> list[Result]:
    api = p.launcher.api
    cache = sprite_cache or SpriteCache()
    all_ids = db.all_pokemon_ids()
    style = config.sprite_style
    cached_count, total_files, total_bytes = cache.cache_stats(style, all_ids)
    total_count = len(all_ids)
    missing_count = max(0, total_count - cached_count)
    status = cache.get_download_status()

    results: list[Result] = []

    # 1. Download All Sprites for current style
    if style == "default":
        dl_sub = f"Default sprites are already bundled offline ({cached_count}/{total_count})"
        dl_r = Result(
            title="Download All Sprites (default)",
            subtitle=dl_sub,
            icon=APP_ICON,
            score=100,
        )
    elif status and status.get("running"):
        dl_style = status.get("style", style)
        done = status.get("done", 0)
        tot = status.get("total", missing_count)
        dl_r = Result(
            title=f"Downloading '{dl_style}' Sprites… ({done} / {tot})",
            subtitle="Running in the background — type 'pk cache' again to refresh progress",
            icon=APP_ICON,
            score=100,
        )
    elif missing_count == 0:
        dl_r = Result(
            title=f"All '{style}' Sprites Cached ({total_count} / {total_count})",
            subtitle="Every Pokemon sprite for this style is already saved locally",
            icon=APP_ICON,
            score=100,
        )
    else:
        dl_r = Result(
            title=f"Download All '{style}' Sprites",
            subtitle=(
                f"{cached_count} / {total_count} cached  •  "
                f"Press Enter to download {missing_count} remaining in the background"
            ),
            icon=APP_ICON,
            score=100,
        )
        dl_r.add_action(download_all_sprites, parameters=[style])
    results.append(dl_r)

    # 2. Clear Sprite Cache (keeps bundled default sprites untouched)
    if total_files == 0:
        clear_sub = "Sprite cache is already empty (bundled default sprites are kept)"
    else:
        clear_sub = (
            f"{total_files} cached files ({_format_bytes(total_bytes)})  •  "
            "Removes downloaded styles only (keeps bundled default sprites)"
        )
    clear_r = Result(
        title="Clear Sprite Cache",
        subtitle=clear_sub,
        icon=WEAKNESS_ICON,
        score=95,
    )
    clear_r.add_action(clear_sprite_cache)
    results.append(clear_r)

    # 3. Open Sprite Cache Folder
    cache.cache_dir.mkdir(parents=True, exist_ok=True)
    open_r = Result(
        title="Open Sprite Cache Folder",
        subtitle=str(cache.cache_dir),
        icon=ITEM_ICON,
        score=90,
    )
    open_r.add_action(api.open_directory(str(cache.cache_dir)))
    results.append(open_r)

    return results


def _build_help_results(keyword: str, p: Plugin) -> list[Result]:
    api = p.launcher.api
    tips = [
        (
            "Search Pokemon & Evolution Lines",
            f"Type a name or Dex # (e.g. '{keyword} charizard', '{keyword} #25')  •  "
            "Enter: open site  •  → / Shift+Enter: details & matchups",
            f"{keyword} charizard",
            APP_ICON,
        ),
        (
            "Type Matchups & Weaknesses",
            f"Try '{keyword} type fire', '{keyword} type fire/flying', or '{keyword} water/ground'",
            f"{keyword} type fire/flying",
            TYPE_ICON,
        ),
        (
            "Filter Moves, Abilities, Items, or Natures",
            f"Prefixes: 'move:', 'ability:', 'item:', 'nature:' (e.g. '{keyword} move:earthquake')",
            f"{keyword} move:earthquake",
            MOVE_ICON,
        ),
    ]
    results: list[Result] = []
    for idx, (title, subtitle, next_query, icon) in enumerate(tips):
        r = Result(title=title, subtitle=subtitle, icon=icon, score=100 - idx)
        r.add_action(api.change_query(next_query, requery=True), dont_hide_after_action=True)
        results.append(r)
    return results


def _build_pokemon_detail_rows(
    pokemon: PokemonEntry,
    db: PokedexDB,
    config: PluginConfig,
    keyword: str,
    p: Plugin,
    icon_resolver: Callable[[int, str], str],
    prefetcher: Callable[[list[int], str], dict[int, str]] | None = None,
    back_query: str = "",
    is_context_menu: bool = False,
) -> list[Result]:
    """Build concise, high-signal detail rows for both context-menu and :slug views."""
    api = p.launcher.api
    lang = config.language
    forms: list[PokemonEntry] = []
    prefetched: dict[int, str] = {}
    if not is_context_menu:
        forms = [f for f in db.get_pokemon_forms(pokemon.species_id) if f.slug != pokemon.slug]
        prefetched = (
            prefetcher([pokemon.id, *[f.id for f in forms]], config.sprite_style)
            if prefetcher
            else {}
        )
    abilities_map = db.get_abilities_by_slugs([a.slug for a in pokemon.abilities])
    matchups = db.get_defensive_matchups(pokemon.type1, pokemon.type2)
    urls = pokemon_urls(pokemon, db)
    copy_summary = format_pokemon_copy_text(pokemon, db, abilities_map, matchups, lang)
    poke_name = pokemon.localized_name(lang)

    results: list[Result] = []
    score = 100

    if not is_context_menu:
        back_target = f"{keyword} {back_query}".rstrip() if back_query else f"{keyword} "
        back_r = Result(
            title=f"Back to '{back_query}'" if back_query else "Back to Pokedex",
            subtitle=format_pokemon_title(pokemon, db, lang),
            icon=BACK_ICON,
            score=score,
        )
        back_r.add_action(api.change_query(back_target, requery=True), dont_hide_after_action=True)
        results.append(back_r)
        score -= 5

    # 1. Base Stats (Enter copies full Pokemon summary)
    stats_r = Result(
        title=f"Base Stats  (BST {pokemon.bst})",
        subtitle=f"{format_pokemon_stats(pokemon, lang)}  •  Enter to copy summary",
        icon=STATS_ICON,
        score=score,
        copy_text=copy_summary,
    )
    stats_r.add_action(api.copy_to_clipboard(copy_summary))
    results.append(stats_r)
    score -= 5

    # 2. Defensive Weaknesses
    weak_line = format_weaknesses_line(matchups, lang)
    weak_r = Result(
        title="Weaknesses",
        subtitle=weak_line,
        icon=WEAKNESS_ICON,
        score=score,
        copy_text=f"{pokemon.localized_name(lang)} Weaknesses: {weak_line}",
    )
    weak_r.add_action(
        api.copy_to_clipboard(f"{pokemon.localized_name(lang)} Weaknesses: {weak_line}")
    )
    results.append(weak_r)
    score -= 5

    # 3. Resistances & Immunities
    resist_line = format_resistances_line(matchups, lang)
    resist_r = Result(
        title="Resistances & Immunities",
        subtitle=resist_line,
        icon=RESIST_ICON,
        score=score,
        copy_text=f"{pokemon.localized_name(lang)} Resistances: {resist_line}",
    )
    resist_r.add_action(
        api.copy_to_clipboard(f"{pokemon.localized_name(lang)} Resistances: {resist_line}")
    )
    results.append(resist_r)
    score -= 5

    # 4. Abilities
    for ref in pokemon.abilities:
        ab = abilities_map.get(ref.slug)
        if not ab:
            continue
        tag = "Hidden Ability" if ref.is_hidden else "Ability"
        ab_urls = ability_urls(ab)
        ab_url = primary_url(ab_urls, config.default_website)
        ab_r = Result(
            title=f"{tag}: {ab.localized_name(lang)}",
            subtitle=ab.localized_effect(lang) or "No description available",
            icon=ABILITY_ICON,
            score=score,
            copy_text=f"{ab.localized_name(lang)}: {ab.localized_effect(lang)}",
        )
        if ab_url:
            ab_r.add_action(api.open_url(ab_url))
        results.append(ab_r)
        score -= 2

    # 5. Evolution Chain (only if the Pokemon actually evolves)
    evo_str = pokemon.localized_evolution(lang)
    if evo_str and "→" in evo_str:
        evo_r = Result(
            title="Evolution Chain",
            subtitle=evo_str,
            icon=EVOLUTION_ICON,
            score=score,
            copy_text=evo_str,
        )
        evo_r.add_action(api.copy_to_clipboard(evo_str))
        results.append(evo_r)
        score -= 3

    # 6. Related Forms & Website Links
    # Flow Launcher's ContextMenu filters in-place on ChangeQuery instead of exiting ContextMenu,
    # so context-menu rows use direct actions (OpenUrl / Copy) while :slug query mode uses submenus.
    if is_context_menu:
        ordered_sites = [config.default_website] + [
            s for s in WEBSITE_DISPLAY_NAMES if s != config.default_website
        ]
        for site in ordered_sites:
            url = urls.get(site)
            if not url:
                continue
            site_name = WEBSITE_DISPLAY_NAMES[site]
            link_r = Result(
                title=f"Open on {site_name}",
                subtitle=f"View {poke_name} on {site_name}",
                icon=WEBSITE_ICON_FILES.get(site, WEB_ICON),
                score=score,
            )
            link_r.add_action(api.open_url(url))
            results.append(link_r)
            score -= 1
    else:
        for form in forms:
            form_icon = prefetched.get(form.id) or icon_resolver(form.id, config.sprite_style)
            form_types = format_pokemon_types(form, db, lang)
            form_r = Result(
                title=f"Form: {form.localized_name(lang)}  —  {form_types}",
                subtitle=format_pokemon_stats(form, lang),
                icon=form_icon,
                score=score,
            )
            next_q = f"{keyword} :{form.slug}" + (f"|{back_query}" if back_query else "")
            form_r.add_action(
                api.change_query(next_q, requery=True),
                dont_hide_after_action=True,
            )
            results.append(form_r)
            score -= 2

        site_names = ", ".join(
            WEBSITE_DISPLAY_NAMES[s] for s in WEBSITE_DISPLAY_NAMES if urls.get(s)
        )
        links_query = f"{keyword} >links:pokemon:{pokemon.slug}" + (
            f"|{back_query}" if back_query else ""
        )
        web_r = Result(
            title="Open in Website…",
            subtitle=site_names,
            icon=WEB_ICON,
            score=score,
        )
        web_r.add_action(
            api.change_query(links_query, requery=True),
            dont_hide_after_action=True,
        )
        results.append(web_r)

    return results


def _build_links_submenu(
    kind: str,
    slug: str,
    back_query: str,
    db: PokedexDB,
    config: PluginConfig,
    keyword: str,
    p: Plugin,
) -> list[Result]:
    api = p.launcher.api
    urls: dict[str, str] = {}
    label = slug

    if kind == "pokemon":
        mon = db.get_pokemon_by_slug(slug)
        if mon:
            urls = pokemon_urls(mon, db)
            label = mon.localized_name(config.language)
    elif kind == "ability":
        ab = db.get_abilities_by_slugs([slug]).get(slug)
        if ab:
            urls = ability_urls(ab)
            label = ab.localized_name(config.language)
    elif kind == "move":
        moves = db.search_moves(slug, limit=1)
        if moves:
            urls = move_urls(moves[0])
            label = moves[0].localized_name(config.language)
    elif kind == "item":
        items = db.search_items(slug, limit=1)
        if items:
            urls = item_urls(items[0])
            label = items[0].localized_name(config.language)
    elif kind == "nature":
        urls = nature_urls()
        label = slug.title()

    results: list[Result] = []
    score = 100

    back_target = f"{keyword} {back_query}".rstrip() if back_query else f"{keyword} {label}"
    back_r = Result(
        title=f"Back to {back_query or label}",
        subtitle="Return to search results",
        icon=BACK_ICON,
        score=score,
    )
    back_r.add_action(api.change_query(back_target, requery=True), dont_hide_after_action=True)
    results.append(back_r)
    score -= 5

    ordered_sites = [config.default_website] + [
        s for s in WEBSITE_DISPLAY_NAMES if s != config.default_website
    ]
    for site in ordered_sites:
        url = urls.get(site)
        if not url:
            continue
        site_name = WEBSITE_DISPLAY_NAMES[site]
        r = Result(
            title=f"Open on {site_name}",
            subtitle=f"View {label} on {site_name}",
            icon=WEBSITE_ICON_FILES.get(site, WEB_ICON),
            score=score,
        )
        r.add_action(api.open_url(url))
        results.append(r)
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
            subtitle=f"Enter 1 or 2 types (e.g. '{keyword} type fire/flying')\n{all_names}",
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
        f"{format_type(t1, lang)} · {format_type(t2, lang)}"
        if (t2 and t2.slug != t1.slug)
        else format_type(t1, lang)
    )

    defensive = db.get_defensive_matchups(t1.slug, t2.slug if t2 else None)
    weak_line = format_weaknesses_line(defensive, lang)
    resist_line = format_resistances_line(defensive, lang)

    results: list[Result] = []

    weak_r = Result(
        title=f"{type_header}  —  Weaknesses",
        subtitle=weak_line,
        icon=WEAKNESS_ICON,
        score=100,
        copy_text=f"{type_header} Weaknesses: {weak_line}",
    )
    weak_r.add_action(api.copy_to_clipboard(f"{type_header} Weaknesses: {weak_line}"))
    results.append(weak_r)

    resist_r = Result(
        title=f"{type_header}  —  Resistances & Immunities",
        subtitle=resist_line,
        icon=RESIST_ICON,
        score=95,
        copy_text=f"{type_header} Resistances: {resist_line}",
    )
    resist_r.add_action(api.copy_to_clipboard(f"{type_header} Resistances: {resist_line}"))
    results.append(resist_r)

    if not t2 or t2.slug == t1.slug:
        offensive = db.get_offensive_matchups(t1.slug)
        off_line = format_offensive_line(offensive, lang)
        off_r = Result(
            title=f"{type_header}  —  Offensive Coverage",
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
    raw_term: str,
    p: Plugin,
    icon_resolver: Callable[[int, str], str],
    score: int,
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = pokemon_urls(pokemon, db)
    default_url = primary_url(urls, config.default_website)
    poke_icon = icon_resolver(pokemon.id, config.sprite_style)
    matchups = db.get_defensive_matchups(pokemon.type1, pokemon.type2)
    title = format_pokemon_title(pokemon, db, lang)
    preview_desc = format_pokemon_copy_text(pokemon, db, abilities_map, matchups, lang)

    r = Result(
        title=title,
        subtitle=format_pokemon_subtitle(pokemon, abilities_map, matchups, lang),
        icon=poke_icon,
        score=score,
        preview=_make_preview(poke_icon, preview_desc),
        auto_complete_text=f"{keyword} {pokemon.localized_name(lang)}",
        context_data=[
            {
                "kind": "pokemon",
                "slug": pokemon.slug,
                "query": raw_term,
            }
        ],
    )
    if config.default_action == "detail_view":
        next_q = f"{keyword} :{pokemon.slug}" + (f"|{raw_term}" if raw_term else "")
        r.add_action(
            api.change_query(next_q, requery=True),
            dont_hide_after_action=True,
        )
    elif default_url:
        r.add_action(api.open_url(default_url))
    return r


def _ability_to_result(
    ability: AbilityEntry, config: PluginConfig, raw_term: str, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = ability_urls(ability)
    url = primary_url(urls, config.default_website)
    title = f"{ability.localized_name(lang)}  —  Ability"
    r = Result(
        title=title,
        subtitle=ability.localized_effect(lang) or "No description available",
        icon=ABILITY_ICON,
        score=score,
        preview=_make_preview(ABILITY_ICON, ability.localized_effect(lang)),
        title_highlight_data=compute_highlight_indices(title, raw_term),
        copy_text=f"{ability.localized_name(lang)}: {ability.localized_effect(lang)}",
        context_data=[{"kind": "ability", "slug": ability.slug, "urls": urls, "query": raw_term}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _nature_to_result(
    nature: NatureEntry, config: PluginConfig, raw_term: str, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = nature_urls()
    url = primary_url(urls, config.default_website)
    sub = format_nature_subtitle(nature, lang)
    title = f"{nature.localized_name(lang)}  —  Nature"
    r = Result(
        title=title,
        subtitle=sub,
        icon=NATURE_ICON,
        score=score,
        preview=_make_preview(NATURE_ICON, sub),
        title_highlight_data=compute_highlight_indices(title, raw_term),
        copy_text=f"{nature.localized_name(lang)}: {sub}",
        context_data=[{"kind": "nature", "slug": nature.slug, "urls": urls, "query": raw_term}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _move_to_result(
    move: MoveEntry, db: PokedexDB, config: PluginConfig, raw_term: str, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = move_urls(move)
    url = primary_url(urls, config.default_website)
    title = format_move_title(move, db, lang)
    sub = format_move_subtitle(move, lang)
    r = Result(
        title=title,
        subtitle=sub,
        icon=MOVE_ICON,
        score=score,
        preview=_make_preview(MOVE_ICON, sub),
        copy_text=f"{title}\n{sub}",
        context_data=[{"kind": "move", "slug": move.slug, "urls": urls, "query": raw_term}],
    )
    if url:
        r.add_action(api.open_url(url))
    return r


def _item_to_result(
    item: ItemEntry, config: PluginConfig, raw_term: str, p: Plugin, score: int
) -> Result:
    api = p.launcher.api
    lang = config.language
    urls = item_urls(item)
    url = primary_url(urls, config.default_website)
    title = f"{item.localized_name(lang)}  —  Item"
    r = Result(
        title=title,
        subtitle=item.localized_effect(lang) or item.category.replace("-", " ").title(),
        icon=ITEM_ICON,
        score=score,
        preview=_make_preview(ITEM_ICON, item.localized_effect(lang)),
        title_highlight_data=compute_highlight_indices(title, raw_term),
        copy_text=f"{item.localized_name(lang)}: {item.localized_effect(lang)}",
        context_data=[{"kind": "item", "slug": item.slug, "urls": urls, "query": raw_term}],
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

    if parsed.mode == "cache":
        return _build_cache_results(db, config, p)

    if parsed.mode == "links":
        return _build_links_submenu(
            parsed.category or "pokemon",
            parsed.term,
            parsed.back_query,
            db,
            config,
            keyword,
            p,
        )

    if parsed.mode == "detail":
        mon = db.get_pokemon_by_slug(parsed.term)
        if not mon:
            back = f"{keyword} {parsed.back_query}".rstrip() if parsed.back_query else f"{keyword} "
            r = Result(
                title=f"Pokemon '{parsed.term}' not found",
                subtitle="Press Enter to return to Pokedex search",
                icon=BACK_ICON,
                score=100,
            )
            r.add_action(
                p.launcher.api.change_query(back, requery=True), dont_hide_after_action=True
            )
            return [r]
        return _build_pokemon_detail_rows(
            mon,
            db,
            config,
            keyword,
            p,
            icon_resolver,
            prefetcher,
            back_query=parsed.back_query,
            is_context_menu=False,
        )

    if parsed.mode == "type":
        return _build_type_matchup_results(parsed.type_tokens, db, config, keyword, p)

    results: list[Result] = []

    if parsed.mode == "category":
        cat = parsed.category
        term = parsed.term
        if cat == "pokemon":
            cats = config.enabled_pokemon_categories() or ("national", "regional", "mega")
            mons = db.search_pokemon_with_evolution_line(term, categories=cats, limit=25)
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
                        term,
                        p,
                        lambda pid, st, pf=prefetched: pf.get(pid) or icon_resolver(pid, st),
                        score=100 - idx,
                    )
                )
        elif cat == "ability":
            for idx, ab in enumerate(db.search_abilities(term, limit=25)):
                results.append(_ability_to_result(ab, config, term, p, score=100 - idx))
        elif cat == "nature":
            for idx, nat in enumerate(db.search_natures(term, limit=25)):
                results.append(_nature_to_result(nat, config, term, p, score=100 - idx))
        elif cat == "move":
            for idx, mv in enumerate(db.search_moves(term, limit=25)):
                results.append(_move_to_result(mv, db, config, term, p, score=100 - idx))
        elif cat == "item":
            for idx, it in enumerate(db.search_items(term, limit=25)):
                results.append(_item_to_result(it, config, term, p, score=100 - idx))
        return results or [
            Result(
                title=f"No {cat} results for '{term}'",
                subtitle="Try a different search term",
                icon=APP_ICON,
                score=100,
            )
        ]

    # General search: Pokemon (+ evolution line) ranked cleanly on top;
    # other categories use prefix matching to avoid substring clutter.
    term = parsed.term
    cats = config.enabled_pokemon_categories()
    if cats:
        mons = db.search_pokemon_with_evolution_line(term, categories=cats, limit=12)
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
                    term,
                    p,
                    lambda pid, st, pf=prefetched: pf.get(pid) or icon_resolver(pid, st),
                    score=100 - idx,
                )
            )

    if not term.lstrip("#").isdigit():
        if config.show_abilities:
            for idx, ab in enumerate(db.search_abilities(term, limit=4, prefix_only=True)):
                results.append(_ability_to_result(ab, config, term, p, score=75 - idx))
        if config.show_moves:
            for idx, mv in enumerate(db.search_moves(term, limit=4, prefix_only=True)):
                results.append(_move_to_result(mv, db, config, term, p, score=70 - idx))
        if config.show_natures:
            for idx, nat in enumerate(db.search_natures(term, limit=4, prefix_only=True)):
                results.append(_nature_to_result(nat, config, term, p, score=65 - idx))
        if config.show_items:
            for idx, it in enumerate(db.search_items(term, limit=4, prefix_only=True)):
                results.append(_item_to_result(it, config, term, p, score=60 - idx))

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
    db: PokedexDB,
    config: PluginConfig,
    keyword: str = "pk",
    p: Plugin = plugin,
    icon_resolver: Callable[[int, str], str] = _default_icon_resolver,
    prefetcher: Callable[[list[int], str], dict[int, str]] | None = None,
) -> list[Result]:
    """Traversable submenu opened via Right Arrow / Shift+Enter (Left Arrow / Esc returns)."""
    api = p.launcher.api
    payload = (
        data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
    )
    if not isinstance(payload, dict):
        return []

    kind = payload.get("kind", "")
    slug = payload.get("slug", "")
    orig_query = payload.get("query", "")

    # For Pokemon: Right Arrow opens the full detail submenu directly (no query rewrite!)
    if kind == "pokemon" and slug:
        mon = db.get_pokemon_by_slug(slug)
        if mon:
            return _build_pokemon_detail_rows(
                mon,
                db,
                config,
                keyword,
                p,
                icon_resolver,
                prefetcher,
                back_query=orig_query,
                is_context_menu=True,
            )

    # For Moves, Abilities, Items, Natures: clean website links submenu
    urls: dict[str, str] = payload.get("urls", {})
    results: list[Result] = []
    score = 100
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
            subtitle=f"View on {name}",
            icon=WEBSITE_ICON_FILES.get(site, WEB_ICON),
            score=score,
        )
        r.add_action(api.open_url(url))
        results.append(r)
        score -= 1

    return results


@plugin.on_method
def download_all_sprites(style: str) -> dict[str, Any]:
    if style == "default":
        return plugin.launcher.api.show_msg(
            "Pokedex",
            "Default sprites are already bundled offline.",
        )
    cache = SpriteCache(timeout=5.0)
    started, missing = cache.start_download_all_async(_get_db().all_pokemon_ids(), style)
    if started:
        return plugin.launcher.api.show_msg(
            "Pokedex",
            f"Downloading {missing} '{style}' sprites in the background. "
            "Type 'pk cache' to check progress.",
        )
    if missing == 0:
        return plugin.launcher.api.show_msg(
            "Pokedex",
            f"All '{style}' sprites are already cached locally.",
        )
    return plugin.launcher.api.show_msg(
        "Pokedex",
        "A sprite download is already running in the background. "
        "Type 'pk cache' to check progress.",
    )


@plugin.on_method
def clear_sprite_cache() -> dict[str, Any]:
    cache = _get_sprites()
    removed, freed = cache.clear_cache()
    if removed == 0:
        return plugin.launcher.api.show_msg(
            "Pokedex",
            "Sprite cache is already empty (bundled default sprites are kept).",
        )
    return plugin.launcher.api.show_msg(
        "Pokedex",
        f"Cleared {removed} cached sprites ({_format_bytes(freed)}). Bundled default sprites kept.",
    )


@plugin.on_method
def query(query_str: str) -> dict[str, Any]:
    config = PluginConfig.from_settings(plugin.settings, PLUGIN_ROOT)
    keyword = _get_action_keyword(plugin)
    sprites = _get_sprites()
    stripped = query_str.strip()
    # Skip synchronous network fetches on 1-2 char partial keystrokes so typing never stutters.
    allow_sync = len(stripped) >= 3 or stripped.lstrip("#").isdigit() or stripped.startswith(":")
    results = handle_query(
        query_str,
        _get_db(),
        config,
        keyword=keyword,
        p=plugin,
        icon_resolver=lambda pid, st: sprites.get_cached(pid, st) or APP_ICON,
        prefetcher=lambda ids, st: sprites.resolve_smart(ids, st, allow_sync=allow_sync),
    )
    return send_results(results)


@plugin.on_method
def context_menu(data: Any) -> dict[str, Any]:
    config = PluginConfig.from_settings(plugin.settings, PLUGIN_ROOT)
    keyword = _get_action_keyword(plugin)
    results = handle_context_menu(
        data,
        _get_db(),
        config,
        keyword=keyword,
        p=plugin,
    )
    return send_results(results)

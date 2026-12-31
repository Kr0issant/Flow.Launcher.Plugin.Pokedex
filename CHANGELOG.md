# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.1.1] - 2027-01-01

### Fixed
- Replaced square-cropped Legends: Z-A portraits with full-body Pokémon Champions painted icons for Mega Evolutions in `modern-icons` style.
- Added a per-style 404 negative cache (`.missing_<style>.json`) and shared `SpriteCache` instance so Pokémon without icons in an optional style no longer re-query the CDN on every keystroke.

## [3.1.0] - 2027-01-01

### Added
- Added `modern-icons` sprite style option in settings (resolves Scarlet/Violet, BDSP, and Champions painted box icons with automatic fallback to bundled default sprites).
- Added `pk cache` (alias `pk sprites`) command to pre-download all sprites for the currently selected style, clear downloaded sprite cache (keeping bundled default sprites), or open the sprite cache folder.

### Changed
- Moved downloaded sprite cache to Flow Launcher's persistent `Settings\Plugins\Pokedex\sprite_cache` directory so cached sprites persist across plugin updates until manually cleared.

## [3.0.0] - 2026-12-29

### Added
- Complete rewrite powered by `pyFlowLauncher` (`python_v2` persistent process, `MinimumAppVersion: 2.0.0`) and a compact local SQLite database (`data/pokedex.db`, ~1.1 MB).
- Evolution-line search: searching any Pokémon surfaces its full evolutionary line and Mega/Regional variants with 2-line stats, abilities, and weakness summaries.
- Traversable detail submenu (`→` / `Shift+Enter`, exit with `←` / `Esc`) displaying base stats & BST, defensive weaknesses (`4×`/`2×`), resistances & immunities (`½×`/`¼×`/`0×`), abilities with descriptions, evolution chain with conditions, reference links, and clipboard copy actions.
- Rich **F1** preview panel showing the Pokémon sprite and full Pokédex summary card.
- Standalone type matchup calculator (`pk type fire`, `pk type fire/flying`, `pk weak dragon ice`, `pk water/ground`).
- Moves and Items search alongside National Pokémon, Regional Forms, Mega Evolutions, Abilities, and Natures, with category filter prefixes (`move:`, `ability:`, `item:`, `nature:`, `dex:`).
- Lightweight bundled 96×96 default sprites (~1.2 MB total, instant & 100% offline) plus optional lazy-cached sprite styles (`official-artwork`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) from `PokeAPI/sprites`.
- Reproducible PokéAPI build scripts (`scripts/build_db.py` and `scripts/fetch_sprites.py`).
- `pytest` unit/integration test suite, `ruff` linting/formatting, and GitHub Actions CI + tag-based Release workflows.
- Explicit MIT `LICENSE`.

### Changed
- Replaced deprecated `flox-lib` and `cattrs` with `pyFlowLauncher` and Python standard library `sqlite3`.
- Removed ~130 MB of bundled PNG sprites from the repository and release package in favor of on-demand local caching.
- Fixed URL generation for Pokémon, moves, abilities, and items with punctuation, spaces, or variant forms.

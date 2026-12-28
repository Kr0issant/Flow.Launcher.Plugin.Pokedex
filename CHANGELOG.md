# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.0.0] - Unreleased

### Added
- Complete rewrite powered by `pyFlowLauncher` and a compact local SQLite database (`data/pokedex.db`, ~1.5 MB).
- In-launcher Pokémon detail view (`pk :<slug>` or pressing **Enter** on a Pokémon) displaying base stats & BST, defensive weaknesses (`4×`/`2×`), resistances & immunities (`½×`/`¼×`/`0×`), abilities with descriptions, evolution chain with conditions, related forms, reference links, and clipboard copy actions.
- Standalone type matchup calculator (`pk type fire`, `pk type fire/flying`, `pk weak dragon ice`, `pk water/ground`).
- Moves and Items search alongside National Pokémon, Regional Forms, Mega Evolutions, Abilities, and Natures.
- Category filter prefixes (`move:`, `ability:`, `item:`, `nature:`, `dex:`).
- Lazy-cached Pokémon sprites from `PokeAPI/sprites` (jsDelivr CDN) with configurable sprite styles (`official-artwork`, `default`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) and offline Pokéball fallback.
- Reproducible PokéAPI CSV-to-SQLite build script (`scripts/build_db.py`).
- `pytest` unit/integration test suite, `ruff` linting/formatting, and GitHub Actions CI + tag-based Release workflows.
- Explicit MIT `LICENSE`.

### Changed
- Replaced deprecated `flox-lib` and `cattrs` with `pyFlowLauncher` and Python standard library `sqlite3`.
- Removed ~130 MB of bundled PNG sprites from the repository and release package in favor of on-demand local caching.
- Fixed URL generation for Pokémon, moves, abilities, and items with punctuation, spaces, or variant forms.

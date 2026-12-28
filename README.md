# Flow.Launcher.Plugin.Pokedex

[![CI](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/actions/workflows/ci.yml/badge.svg)](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/actions/workflows/ci.yml)
[![GitHub release](https://img.shields.io/github/v/release/Kr0issant/Flow.Launcher.Plugin.Pokedex)](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A fast, offline-first **Pokédex** plugin for [Flow Launcher](https://www.flowlauncher.com/) built on [`pyFlowLauncher`](https://github.com/Garulf/pyFlowLauncher) and a lightweight local SQLite database.

## Features

- **Pokémon Search:** National Pokédex (#0001–#1025), Regional Forms (Alolan, Galarian, Hisuian, Paldean), and Mega Evolutions. Search by English or French name, or by Pokédex number (`pk #25`).
- **In-Launcher Detail View:** Press **Enter** on any Pokémon to inspect its base stats & BST, defensive weaknesses (`4×`, `2×`), resistances & immunities (`½×`, `¼×`, `0×`), abilities (with Hidden Ability tags and descriptions), evolution chain with conditions, related forms, quick reference links, and one-click clipboard copy.
- **Type Matchup Calculator:** Look up defensive and offensive type matchups directly with `pk type fire`, `pk type fire/flying`, `pk weak dragon ice`, or `pk water/ground`.
- **Moves, Abilities, Items & Natures:** Search across all categories at once, or filter with prefixes (`move:`, `ability:`, `item:`, `nature:`, `dex:`).
- **Quick Reference Links:** Open entries on Bulbapedia, Serebii, Smogon, Pokébip, or Coup Critique via the detail view or the `Shift+Enter` context menu.
- **Lazy-Cached Configurable Sprites:** Fetches Pokémon sprites on demand from [`PokeAPI/sprites`](https://github.com/PokeAPI/sprites) (via jsDelivr CDN) and caches them locally in `cache/sprites/`, with configurable sprite styles (`official-artwork`, `default`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) and automatic fallback to a local Pokéball icon when offline.
- **English & French Support:** Automatically follows Flow Launcher's language setting (`auto`) or can be overridden in plugin settings.

## Installation

### From Flow Launcher Plugin Store
Type the following in Flow Launcher:
```text
pm install Pokedex
```

### Manual Installation
1. Download the latest `Flow.Launcher.Plugin.Pokedex.zip` from [Releases](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/releases).
2. Extract it into `%APPDATA%\FlowLauncher\Plugins\Pokedex\`.
3. Run `restart Flow Launcher` (or restart Flow Launcher manually).

## Usage

Default action keyword: `pk`

| Query | Action |
| --- | --- |
| `pk charizard` | Search Pokémon, forms, abilities, moves, items, and natures |
| `pk #25` | Look up Pokémon by National Dex number |
| `pk :charizard` | Open the in-launcher detail view for Charizard (also triggered by pressing **Enter** on a Pokémon) |
| `pk type fire` | Show defensive weaknesses/resistances and offensive coverage for Fire |
| `pk type fire/flying` | Show combined defensive weaknesses (`4×`, `2×`), resistances (`½×`, `¼×`), and immunities (`0×`) |
| `pk water/ground` | Shorthand dual-type defensive matchup lookup |
| `pk move:earthquake` | Search moves only (short alias: `m:`) |
| `pk ability:intimidate` | Search abilities only (short alias: `a:`) |
| `pk item:leftovers` | Search items only (short alias: `i:`) |
| `pk nature:adamant` | Search natures only (short alias: `n:`) |
| `pk dex:raichu` | Search Pokémon only (short alias: `p:`) |

Press `Shift+Enter` (or right-click) on any result to open the context menu with direct links to Bulbapedia, Serebii, Smogon, Pokébip, and Coup Critique.

## Settings

All options are configurable from **Flow Launcher Settings → Plugins → Pokedex**:

| Setting | Default | Description |
| --- | --- | --- |
| **Default Enter Action** | `detail_view` | Open the in-launcher detail view (`detail_view`) or open the default website directly (`open_website`) |
| **Default Website** | `bulbapedia` | Primary reference site (`bulbapedia`, `serebii`, `smogon`, `pokebip`, `coup-critique`) |
| **Sprite Style** | `official-artwork` | Sprite style cached from PokéAPI (`official-artwork`, `default`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) |
| **Language** | `auto` | Display language (`auto`, `en`, `fr`) |
| **Category Toggles** | All enabled | Show or hide National Pokémon, Regional Forms, Mega Evolutions, Abilities, Natures, Moves, and Items in general search |

## Credits & Attribution

- Originally created by [@Galedrim](https://github.com/Galedrim) — rewritten and maintained by [@Kr0issant](https://github.com/Kr0issant).
- Pokémon data and sprites are sourced from [PokéAPI](https://pokeapi.co/) (`PokeAPI/pokeapi` and `PokeAPI/sprites`).
- Pokémon and Pokémon character names are trademarks of Nintendo, Creatures Inc., and GAME FREAK Inc. This project is an unofficial fan-made plugin and is not affiliated with or endorsed by Nintendo or The Pokémon Company.

## License

Released under the [MIT License](LICENSE).

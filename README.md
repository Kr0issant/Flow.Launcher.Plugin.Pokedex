# Flow.Launcher.Plugin.Pokedex

[![CI](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/actions/workflows/ci.yml/badge.svg)](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/actions/workflows/ci.yml)
[![GitHub release](https://img.shields.io/github/v/release/Kr0issant/Flow.Launcher.Plugin.Pokedex)](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/releases)
[![GitHub downloads](https://img.shields.io/github/downloads/Kr0issant/Flow.Launcher.Plugin.Pokedex/total)](https://github.com/Kr0issant/Flow.Launcher.Plugin.Pokedex/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A fast, offline-first **Pokédex** plugin for [Flow Launcher](https://www.flowlauncher.com/) built on [`pyFlowLauncher`](https://github.com/Garulf/pyFlowLauncher) and a lightweight local SQLite database.

![Screenshot](Images/screenshot.png)

## Features

- **Pokémon Search:** National Pokédex (#0001–#1025), Regional Forms (Alolan, Galarian, Hisuian, Paldean), and Mega Evolutions. Searching any Pokémon also surfaces its full evolutionary line and Mega/Regional variants, with abilities, key weaknesses, and base stats visible right in the 2-line preview.
- **Traversable Detail Submenu:** Press **Right Arrow (`→`)** or **`Shift+Enter`** on any Pokémon to inspect its base stats & BST, defensive weaknesses (`4×`, `2×`), resistances & immunities (`½×`, `¼×`, `0×`), abilities with descriptions, evolution chain with conditions, related forms, and a grouped **Open in Website…** menu — press **Left Arrow (`←`)** or **`Esc`** to return directly to your search results.
- **Type Matchup Calculator:** Look up defensive and offensive type matchups directly with `pk type fire`, `pk type fire/flying`, `pk weak dragon ice`, or `pk water/ground`.
- **Moves, Abilities, Items & Natures:** Search across all categories at once, or filter with prefixes (`move:`, `ability:`, `item:`, `nature:`, `dex:`).
- **Quick Reference Links:** Press **Enter** to open the default website directly (Bulbapedia, Serebii, Smogon, Pokébip, or Coup Critique), or open any site from the **Open in Website…** submenu.
- **Instant Bundled Sprites + Optional Styles:** Ships with lightweight 96×96 default sprites for all 1,175 Pokémon, Regional forms, and Megas (~2 MB total, works 100% offline with zero latency). Optional styles (`modern-icons`, `official-artwork`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) can be selected in settings and are lazy-cached on demand from [`PokeAPI/sprites`](https://github.com/PokeAPI/sprites).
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
| `pk cache` | Pre-download all sprites for the selected style, clear cached optional sprites (keeps bundled defaults), or open the cache folder |

Press `Shift+Enter` (or right-click) on any result to open the context menu with direct links to Bulbapedia, Serebii, Smogon, Pokébip, and Coup Critique.

## Settings

All options are configurable from **Flow Launcher Settings → Plugins → Pokedex**:

| Setting | Default | Description |
| --- | --- | --- |
| **Default Enter Action** | `open_website` | Open the default website directly (`open_website`) or open the detail view (`detail_view`); `→` / `Shift+Enter` always opens the traversable detail submenu |
| **Default Website** | `bulbapedia` | Primary reference site (`bulbapedia`, `serebii`, `smogon`, `pokebip`, `coup-critique`) |
| **Sprite Style** | `default` | Sprite style cached in the background from PokéAPI (`default`, `modern-icons`, `official-artwork`, `home`, `shiny`, `official-artwork-shiny`, `showdown`) |
| **Language** | `auto` | Display language (`auto`, `en`, `fr`) |
| **Category Toggles** | All enabled | Show or hide National Pokémon, Regional Forms, Mega Evolutions, Abilities, Natures, Moves, and Items in general search |

## Credits & Attribution

- Originally created by [@Galedrim](https://github.com/Galedrim) — rewritten and maintained by [@Kr0issant](https://github.com/Kr0issant).
- Pokémon data and sprites are sourced from [PokéAPI](https://pokeapi.co/) (`PokeAPI/pokeapi` and `PokeAPI/sprites`).
- Pokémon and Pokémon character names are trademarks of Nintendo, Creatures Inc., and GAME FREAK Inc. This project is an unofficial fan-made plugin and is not affiliated with or endorsed by Nintendo or The Pokémon Company.

## License

Released under the [MIT License](LICENSE).

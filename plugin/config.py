"""Plugin configuration, defaults, and Flow Launcher language detection."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DATA_DB_PATH = PLUGIN_ROOT / "data" / "pokedex.db"
IMAGES_DIR = PLUGIN_ROOT / "Images"

VALID_ACTIONS = ("detail_view", "open_website")
VALID_WEBSITES = ("bulbapedia", "serebii", "smogon", "pokebip", "coup-critique")
VALID_SPRITE_STYLES = (
    "official-artwork",
    "default",
    "home",
    "shiny",
    "official-artwork-shiny",
    "showdown",
)
VALID_LANGUAGES = ("en", "fr")


def detect_flow_language(plugin_root: Path = PLUGIN_ROOT) -> str:
    """Detect Flow Launcher UI language from sibling Settings/Settings.json if present."""
    settings_path = plugin_root.parent.parent / "Settings" / "Settings.json"
    if not settings_path.is_file():
        return "en"
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        lang = str(data.get("Language", "en")).lower().split("-")[0]
        return lang if lang in VALID_LANGUAGES else "en"
    except (OSError, json.JSONDecodeError, ValueError):
        return "en"


@dataclass(frozen=True)
class PluginConfig:
    default_action: str = "detail_view"
    default_website: str = "bulbapedia"
    sprite_style: str = "official-artwork"
    language: str = "en"
    show_pokemons_nationals: bool = True
    show_pokemons_regionals: bool = True
    show_mega_evolutions: bool = True
    show_abilities: bool = True
    show_natures: bool = True
    show_moves: bool = True
    show_items: bool = True

    @classmethod
    def from_settings(
        cls,
        settings: dict[str, Any] | None,
        plugin_root: Path = PLUGIN_ROOT,
    ) -> PluginConfig:
        raw = settings or {}

        default_action = raw.get("default_action", "detail_view")
        if default_action not in VALID_ACTIONS:
            default_action = "detail_view"

        default_website = raw.get("default_website", "bulbapedia")
        if default_website not in VALID_WEBSITES:
            default_website = "bulbapedia"

        sprite_style = raw.get("sprite_style", "official-artwork")
        if sprite_style not in VALID_SPRITE_STYLES:
            sprite_style = "official-artwork"

        raw_lang = str(raw.get("language", "auto")).lower()
        if raw_lang in VALID_LANGUAGES:
            language = raw_lang
        else:
            language = detect_flow_language(plugin_root)

        return cls(
            default_action=default_action,
            default_website=default_website,
            sprite_style=sprite_style,
            language=language,
            show_pokemons_nationals=bool(raw.get("show_pokemons_nationals", True)),
            show_pokemons_regionals=bool(raw.get("show_pokemons_regionals", True)),
            show_mega_evolutions=bool(raw.get("show_mega_evolutions", True)),
            show_abilities=bool(raw.get("show_abilities", True)),
            show_natures=bool(raw.get("show_natures", True)),
            show_moves=bool(raw.get("show_moves", True)),
            show_items=bool(raw.get("show_items", True)),
        )

    def enabled_pokemon_categories(self) -> tuple[str, ...]:
        categories: list[str] = []
        if self.show_pokemons_nationals:
            categories.append("national")
        if self.show_pokemons_regionals:
            categories.append("regional")
        if self.show_mega_evolutions:
            categories.append("mega")
        return tuple(categories)

"""Lazy-cached Pokemon sprite resolver backed by PokeAPI/sprites on jsDelivr."""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from plugin.config import PLUGIN_ROOT

SPRITE_CDN_BASE = "https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon"
FALLBACK_ICON = "Images/app.png"
DEFAULT_CACHE_DIR = PLUGIN_ROOT / "cache" / "sprites"

# (url_template, file_extension)
SPRITE_STYLE_TEMPLATES: dict[str, tuple[str, str]] = {
    "official-artwork": (f"{SPRITE_CDN_BASE}/other/official-artwork/{{id}}.png", "png"),
    "default": (f"{SPRITE_CDN_BASE}/{{id}}.png", "png"),
    "home": (f"{SPRITE_CDN_BASE}/other/home/{{id}}.png", "png"),
    "shiny": (f"{SPRITE_CDN_BASE}/shiny/{{id}}.png", "png"),
    "official-artwork-shiny": (
        f"{SPRITE_CDN_BASE}/other/official-artwork/shiny/{{id}}.png",
        "png",
    ),
    "showdown": (f"{SPRITE_CDN_BASE}/other/showdown/{{id}}.gif", "gif"),
}


def build_style_fallback_chain(style: str) -> list[str]:
    """Return ordered list of sprite styles to attempt before falling back to local icon."""
    chain: list[str] = []
    for candidate in (style, "default", "official-artwork"):
        if candidate in SPRITE_STYLE_TEMPLATES and candidate not in chain:
            chain.append(candidate)
    return chain


def sprite_url(pokemon_id: int, style: str) -> str:
    template, _ = SPRITE_STYLE_TEMPLATES[style]
    return template.format(id=pokemon_id)


def _default_downloader(url: str, timeout: float) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": "Flow.Launcher.Plugin.Pokedex/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = resp.read()
                return data if data else None
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    return None


class SpriteCache:
    """Disk-backed lazy sprite cache with fallback chain and bounded parallel prefetch."""

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        fallback_icon: str = FALLBACK_ICON,
        timeout: float = 1.5,
        downloader: Callable[[str, float], bytes | None] = _default_downloader,
    ) -> None:
        self.cache_dir = cache_dir
        self.fallback_icon = fallback_icon
        self.timeout = timeout
        self._downloader = downloader

    def cache_path(self, pokemon_id: int, style: str) -> Path:
        _, ext = SPRITE_STYLE_TEMPLATES[style]
        return self.cache_dir / style / f"{pokemon_id}.{ext}"

    def get_cached(self, pokemon_id: int, style: str) -> str | None:
        """Return existing cached sprite path across the fallback chain without network I/O."""
        for candidate in build_style_fallback_chain(style):
            path = self.cache_path(pokemon_id, candidate)
            if path.is_file() and path.stat().st_size > 0:
                return str(path)
        return None

    def fetch_one(self, pokemon_id: int, style: str) -> str:
        """Return cached sprite path, downloading through the fallback chain if missing."""
        cached = self.get_cached(pokemon_id, style)
        if cached:
            return cached

        for candidate in build_style_fallback_chain(style):
            url = sprite_url(pokemon_id, candidate)
            data = self._downloader(url, self.timeout)
            if not data:
                continue
            target = self.cache_path(pokemon_id, candidate)
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_suffix(f"{target.suffix}.{os.getpid()}.tmp")
                tmp.write_bytes(data)
                os.replace(tmp, target)
                return str(target)
            except OSError:
                return self.fallback_icon

        return self.fallback_icon

    def prefetch(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        max_downloads: int = 6,
    ) -> dict[int, str]:
        """Resolve icons for a batch of Pokemon IDs with bounded parallel downloads."""
        unique_ids = list(dict.fromkeys(pokemon_ids))
        resolved: dict[int, str] = {}
        to_download: list[int] = []

        for pid in unique_ids:
            cached = self.get_cached(pid, style)
            if cached:
                resolved[pid] = cached
            elif len(to_download) < max_downloads:
                to_download.append(pid)
            else:
                resolved[pid] = self.fallback_icon

        if to_download:
            workers = min(len(to_download), 6)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(self.fetch_one, pid, style): pid for pid in to_download}
                for fut, pid in futures.items():
                    try:
                        resolved[pid] = fut.result()
                    except Exception:
                        resolved[pid] = self.fallback_icon

        return resolved

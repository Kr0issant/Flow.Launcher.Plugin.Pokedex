"""Non-blocking lazy-cached Pokemon sprite resolver backed by PokeAPI/sprites on jsDelivr."""

from __future__ import annotations

import os
import subprocess
import sys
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
    "default": (f"{SPRITE_CDN_BASE}/{{id}}.png", "png"),
    "official-artwork": (f"{SPRITE_CDN_BASE}/other/official-artwork/{{id}}.png", "png"),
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


def _spawn_background_prefetch(pokemon_ids: list[int], style: str) -> None:
    """Spawn a detached headless process to download missing sprites without blocking UI."""
    if not pokemon_ids:
        return
    cmd = [
        sys.executable,
        "-m",
        "plugin.sprites",
        style,
        *(str(pid) for pid in pokemon_ids),
    ]
    kwargs: dict[str, object] = {
        "cwd": str(PLUGIN_ROOT),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kwargs)  # noqa: S603
    except OSError:
        pass


class SpriteCache:
    """Disk-backed lazy sprite cache with fallback chain and non-blocking background prefetch."""

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        fallback_icon: str = FALLBACK_ICON,
        timeout: float = 2.0,
        downloader: Callable[[str, float], bytes | None] = _default_downloader,
        background_launcher: Callable[[list[int], str], None] = _spawn_background_prefetch,
    ) -> None:
        self.cache_dir = cache_dir
        self.fallback_icon = fallback_icon
        self.timeout = timeout
        self._downloader = downloader
        self._background_launcher = background_launcher

    def cache_path(self, pokemon_id: int, style: str) -> Path:
        _, ext = SPRITE_STYLE_TEMPLATES[style]
        return self.cache_dir / style / f"{pokemon_id}.{ext}"

    def get_cached(self, pokemon_id: int, style: str) -> str | None:
        """Return existing cached sprite path for the requested style without network I/O."""
        if style in SPRITE_STYLE_TEMPLATES:
            path = self.cache_path(pokemon_id, style)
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
        max_downloads: int = 8,
    ) -> dict[int, str]:
        """Download missing sprites synchronously (used by background worker and tests)."""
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

    def resolve_smart(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        sync_limit: int = 6,
        bg_limit: int = 12,
    ) -> dict[int, str]:
        """Fetch top missing sprites in parallel so visible results render immediately,
        and warm any remaining missing sprites in a detached background process."""
        unique_ids = list(dict.fromkeys(pokemon_ids))
        resolved: dict[int, str] = {}
        sync_missing: list[int] = []
        bg_missing: list[int] = []

        for pid in unique_ids:
            cached = self.get_cached(pid, style)
            if cached:
                resolved[pid] = cached
            elif len(sync_missing) < sync_limit:
                sync_missing.append(pid)
            else:
                resolved[pid] = self.fallback_icon
                if len(bg_missing) < bg_limit:
                    bg_missing.append(pid)

        if sync_missing:
            workers = min(len(sync_missing), 6)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(self.fetch_one, pid, style): pid for pid in sync_missing}
                for fut, pid in futures.items():
                    try:
                        resolved[pid] = fut.result()
                    except Exception:
                        resolved[pid] = self.fallback_icon

        if bg_missing:
            self._background_launcher(bg_missing, style)

        return resolved

    def resolve_nonblocking(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        max_background: int = 10,
    ) -> dict[int, str]:
        """Return cached sprites immediately (0ms) and warm missing ones in the background."""
        unique_ids = list(dict.fromkeys(pokemon_ids))
        resolved: dict[int, str] = {}
        missing: list[int] = []

        for pid in unique_ids:
            cached = self.get_cached(pid, style)
            if cached:
                resolved[pid] = cached
            else:
                resolved[pid] = self.fallback_icon
                if len(missing) < max_background:
                    missing.append(pid)

        if missing:
            self._background_launcher(missing, style)

        return resolved


def _cli_prefetch() -> None:
    """Detached background worker entrypoint: python plugin/sprites.py <style> <id1> <id2> ..."""
    if len(sys.argv) < 3:
        return
    style = sys.argv[1]
    ids = [int(arg) for arg in sys.argv[2:] if arg.isdigit()]
    if ids:
        SpriteCache().prefetch(ids, style, max_downloads=len(ids))


if __name__ == "__main__":
    # Ensure plugin root is on sys.path when invoked directly as a script
    root_str = str(Path(__file__).resolve().parent.parent)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    _cli_prefetch()

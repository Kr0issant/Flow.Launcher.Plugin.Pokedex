"""Fast, offline-safe lazy-cached Pokemon sprite resolver backed by PokeAPI/sprites."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from plugin.config import PLUGIN_ROOT

SPRITE_CDN_BASE = "https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon"
FALLBACK_ICON = "Images/app.png"
BUNDLED_SPRITES_DIR = PLUGIN_ROOT / "data" / "sprites"
OFFLINE_BACKOFF_SECONDS = 30.0


def resolve_default_cache_dir(plugin_root: Path = PLUGIN_ROOT) -> Path:
    """Store cached sprites in Flow Launcher's persistent Settings directory when available
    so the cache survives plugin updates; fall back to local cache/sprites in dev/tests."""
    flow_settings_plugins = plugin_root.parent.parent / "Settings" / "Plugins"
    if flow_settings_plugins.is_dir():
        return flow_settings_plugins / "Pokedex" / "sprite_cache"
    return plugin_root / "cache" / "sprites"


DEFAULT_CACHE_DIR = resolve_default_cache_dir()

# (url_template, file_extension)
SPRITE_STYLE_TEMPLATES: dict[str, tuple[str, str]] = {
    "default": (f"{SPRITE_CDN_BASE}/{{id}}.png", "png"),
    "bdsp-icons": (
        f"{SPRITE_CDN_BASE}/versions/generation-viii/"
        "brilliant-diamond-shining-pearl/icons/{id}.png",
        "png",
    ),
    "scarlet-violet-icons": (
        f"{SPRITE_CDN_BASE}/versions/generation-ix/scarlet-violet/icons/{{id}}.png",
        "png",
    ),
    "champions-icons": (
        f"{SPRITE_CDN_BASE}/versions/generation-ix/champions/icons/{{id}}.png",
        "png",
    ),
    "official-artwork": (f"{SPRITE_CDN_BASE}/other/official-artwork/{{id}}.png", "png"),
    "home": (f"{SPRITE_CDN_BASE}/other/home/{{id}}.png", "png"),
    "shiny": (f"{SPRITE_CDN_BASE}/shiny/{{id}}.png", "png"),
    "official-artwork-shiny": (
        f"{SPRITE_CDN_BASE}/other/official-artwork/shiny/{{id}}.png",
        "png",
    ),
    "showdown": (f"{SPRITE_CDN_BASE}/other/showdown/{{id}}.gif", "gif"),
}

STYLE_FALLBACK_OVERRIDES: dict[str, tuple[str, ...]] = {
    "modern-icons": ("scarlet-violet-icons", "bdsp-icons", "champions-icons", "default"),
}


@dataclass(frozen=True)
class DownloadResult:
    data: bytes | None = None
    not_found: bool = False
    network_error: bool = False


def build_style_fallback_chain(style: str) -> list[str]:
    """Return ordered list of sprite styles to attempt on HTTP 404."""
    if style in STYLE_FALLBACK_OVERRIDES:
        return list(STYLE_FALLBACK_OVERRIDES[style])
    chain: list[str] = []
    for candidate in (style, "default", "official-artwork"):
        if candidate in SPRITE_STYLE_TEMPLATES and candidate not in chain:
            chain.append(candidate)
    return chain


def sprite_url(pokemon_id: int, style: str) -> str:
    template, _ = SPRITE_STYLE_TEMPLATES[style]
    return template.format(id=pokemon_id)


def _default_downloader(url: str, timeout: float) -> DownloadResult:
    req = urllib.request.Request(url, headers={"User-Agent": "Flow.Launcher.Plugin.Pokedex/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = resp.read()
                return DownloadResult(data=data) if data else DownloadResult(not_found=True)
            return DownloadResult(not_found=(resp.status == 404))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return DownloadResult(not_found=True)
        return DownloadResult(network_error=True)
    except (urllib.error.URLError, TimeoutError, OSError):
        return DownloadResult(network_error=True)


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
    """Disk-backed lazy sprite cache with wall-clock deadline and offline circuit breaker."""

    _active_download_lock = threading.Lock()
    _active_download_style: str | None = None

    def __init__(
        self,
        cache_dir: Path | None = None,
        bundled_dir: Path = BUNDLED_SPRITES_DIR,
        fallback_icon: str = FALLBACK_ICON,
        timeout: float = 0.8,
        total_budget: float = 0.65,
        offline_backoff: float = OFFLINE_BACKOFF_SECONDS,
        downloader: Callable[[str, float], DownloadResult | bytes | None] = _default_downloader,
        background_launcher: Callable[[list[int], str], None] = _spawn_background_prefetch,
    ) -> None:
        self.cache_dir = cache_dir if cache_dir is not None else resolve_default_cache_dir()
        self.bundled_dir = bundled_dir
        self.fallback_icon = fallback_icon
        self.timeout = timeout
        self.total_budget = total_budget
        self.offline_backoff = offline_backoff
        self._downloader = downloader
        self._background_launcher = background_launcher
        self._missing_mem: dict[str, set[int]] = {}
        self._missing_lock = threading.Lock()

    def _missing_file(self, style: str) -> Path:
        return self.cache_dir / f".missing_{style}.json"

    def _load_missing(self, style: str) -> set[int]:
        with self._missing_lock:
            if style in self._missing_mem:
                return self._missing_mem[style]
            path = self._missing_file(style)
            loaded: set[int] = set()
            if path.is_file():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(raw, list):
                        loaded = {int(x) for x in raw}
                except (OSError, ValueError, json.JSONDecodeError):
                    loaded = set()
            self._missing_mem[style] = loaded
            return loaded

    def is_known_missing(self, pokemon_id: int, style: str) -> bool:
        """Return True if all CDN URLs for this style previously returned HTTP 404."""
        if style == "default":
            return False
        return pokemon_id in self._load_missing(style)

    def mark_missing(self, pokemon_id: int, style: str) -> None:
        """Persist a confirmed HTTP 404 miss so future queries skip network I/O (0ms)."""
        if style == "default":
            return
        missing = self._load_missing(style)
        with self._missing_lock:
            if pokemon_id in missing:
                return
            missing.add(pokemon_id)
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                self._missing_file(style).write_text(json.dumps(sorted(missing)), encoding="utf-8")
            except OSError:
                pass

    def _status_file(self) -> Path:
        return self.cache_dir / ".download_status.json"

    def get_download_status(self) -> dict[str, object] | None:
        """Return active bulk-download progress dict if a download is currently running."""
        path = self._status_file()
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("running"):
                updated = float(data.get("updated_at", 0))
                if time.time() - updated < 900:
                    return data
        except (OSError, ValueError, json.JSONDecodeError):
            pass
        return None

    def _write_download_status(self, payload: dict[str, object]) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            payload["updated_at"] = time.time()
            self._status_file().write_text(json.dumps(payload), encoding="utf-8")
        except OSError:
            pass

    def cache_stats(self, style: str, pokemon_ids: Iterable[int]) -> tuple[int, int, int]:
        """Return (cached_for_style, total_cached_files, total_cached_bytes).
        Excludes bundled default sprites in data/sprites/."""
        ids = list(pokemon_ids)
        cached_for_style = sum(1 for pid in ids if self.get_cached(pid, style) is not None)
        total_files = 0
        total_bytes = 0
        if self.cache_dir.is_dir():
            for p in self.cache_dir.rglob("*"):
                if p.is_file() and not p.name.startswith("."):
                    total_files += 1
                    try:
                        total_bytes += p.stat().st_size
                    except OSError:
                        pass
        return cached_for_style, total_files, total_bytes

    def clear_cache(self) -> tuple[int, int]:
        """Delete all cached optional sprites while keeping bundled default sprites untouched."""
        removed_files = 0
        freed_bytes = 0
        if not self.cache_dir.is_dir():
            return 0, 0
        for p in list(self.cache_dir.rglob("*")):
            if p.is_file():
                try:
                    size = p.stat().st_size
                    p.unlink()
                    if not p.name.startswith("."):
                        removed_files += 1
                        freed_bytes += size
                except OSError:
                    pass
        for child in list(self.cache_dir.iterdir()):
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
        with self._missing_lock:
            self._missing_mem.clear()
        return removed_files, freed_bytes

    def download_all(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        workers: int = 6,
    ) -> tuple[int, int]:
        """Politely download all missing sprites for a style (returns (downloaded, failed))."""
        if style == "default":
            return 0, 0
        ids = [pid for pid in dict.fromkeys(pokemon_ids) if self.get_cached(pid, style) is None]
        if not ids:
            return 0, 0

        total = len(ids)
        downloaded = 0
        failed = 0
        consecutive_net_errors = 0
        lock = threading.Lock()

        self._write_download_status({"running": True, "style": style, "done": 0, "total": total})
        self._offline_marker().unlink(missing_ok=True)
        stop_event = threading.Event()

        def _fetch(pid: int) -> None:
            nonlocal downloaded, failed, consecutive_net_errors
            if stop_event.is_set():
                return
            for candidate in build_style_fallback_chain(style):
                if candidate == "default":
                    break
                outcome = self._call_downloader(sprite_url(pid, candidate))
                if outcome.network_error:
                    with lock:
                        failed += 1
                        consecutive_net_errors += 1
                        if consecutive_net_errors >= 5:
                            stop_event.set()
                            self.mark_offline()
                    return
                if outcome.data:
                    target = self.cache_path(pid, candidate)
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        tmp = target.with_suffix(f"{target.suffix}.{os.getpid()}.tmp")
                        tmp.write_bytes(outcome.data)
                        os.replace(tmp, target)
                        with lock:
                            downloaded += 1
                            consecutive_net_errors = 0
                            if (downloaded + failed) % 25 == 0:
                                self._write_download_status(
                                    {
                                        "running": True,
                                        "style": style,
                                        "done": downloaded + failed,
                                        "total": total,
                                    }
                                )
                        return
                    except OSError:
                        break
            with lock:
                failed += 1
            self.mark_missing(pid, style)

        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(_fetch, ids))
        finally:
            self._write_download_status(
                {
                    "running": False,
                    "style": style,
                    "done": downloaded + failed,
                    "total": total,
                }
            )
            with SpriteCache._active_download_lock:
                if SpriteCache._active_download_style == style:
                    SpriteCache._active_download_style = None

        return downloaded, failed

    def start_download_all_async(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        workers: int = 6,
    ) -> tuple[bool, int]:
        """Start background bulk download if not already running. Returns (started, missing)."""
        if style == "default":
            return False, 0
        missing = [pid for pid in dict.fromkeys(pokemon_ids) if self.get_cached(pid, style) is None]
        if not missing:
            return False, 0
        with SpriteCache._active_download_lock:
            if SpriteCache._active_download_style is not None:
                return False, len(missing)
            SpriteCache._active_download_style = style

        t = threading.Thread(
            target=self.download_all,
            args=(missing, style, workers),
            daemon=True,
        )
        t.start()
        return True, len(missing)

    def get_bundled(self, pokemon_id: int) -> str | None:
        """Return pre-bundled default sprite path if present locally (0ms, offline-safe)."""
        path = self.bundled_dir / f"{pokemon_id}.png"
        if path.is_file() and path.stat().st_size > 0:
            return str(path)
        return None

    def best_local_fallback(self, pokemon_id: int) -> str:
        """Prefer the Pokemon's own bundled sprite before falling back to the Pokeball icon."""
        return self.get_bundled(pokemon_id) or self.fallback_icon

    def _offline_marker(self) -> Path:
        return self.cache_dir / ".offline_until"

    def is_offline_backoff_active(self) -> bool:
        marker = self._offline_marker()
        if not marker.is_file():
            return False
        try:
            until = float(marker.read_text(encoding="utf-8").strip())
            if time.time() < until:
                return True
            marker.unlink(missing_ok=True)
        except (OSError, ValueError):
            pass
        return False

    def mark_offline(self) -> None:
        if self.offline_backoff <= 0:
            return
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            self._offline_marker().write_text(
                str(time.time() + self.offline_backoff), encoding="utf-8"
            )
        except OSError:
            pass

    def _call_downloader(self, url: str) -> DownloadResult:
        raw = self._downloader(url, self.timeout)
        if isinstance(raw, DownloadResult):
            return raw
        if isinstance(raw, bytes) and raw:
            return DownloadResult(data=raw)
        return DownloadResult(not_found=True)

    def cache_path(self, pokemon_id: int, style: str) -> Path:
        _, ext = SPRITE_STYLE_TEMPLATES[style]
        return self.cache_dir / style / f"{pokemon_id}.{ext}"

    def get_cached(self, pokemon_id: int, style: str) -> str | None:
        """Return existing local sprite path for the requested style without network I/O."""
        if style == "default":
            bundled = self.get_bundled(pokemon_id)
            if bundled:
                return bundled
        candidates = (
            [c for c in STYLE_FALLBACK_OVERRIDES[style] if c != "default"]
            if style in STYLE_FALLBACK_OVERRIDES
            else [style]
        )
        for candidate in candidates:
            if candidate in SPRITE_STYLE_TEMPLATES:
                path = self.cache_path(pokemon_id, candidate)
                if path.is_file() and path.stat().st_size > 0:
                    return str(path)
        return None

    def fetch_one(self, pokemon_id: int, style: str) -> str:
        """Return cached sprite path, downloading through fallback styles only on HTTP 404."""
        cached = self.get_cached(pokemon_id, style)
        if cached:
            return cached
        if self.is_known_missing(pokemon_id, style):
            return self.best_local_fallback(pokemon_id)

        saw_network_error = False
        for candidate in build_style_fallback_chain(style):
            if candidate == "default":
                bundled = self.get_bundled(pokemon_id)
                if bundled:
                    if not saw_network_error:
                        self.mark_missing(pokemon_id, style)
                    return bundled
            url = sprite_url(pokemon_id, candidate)
            outcome = self._call_downloader(url)
            if outcome.network_error:
                saw_network_error = True
                self.mark_offline()
                return self.best_local_fallback(pokemon_id)
            if not outcome.data:
                continue
            target = self.cache_path(pokemon_id, candidate)
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_suffix(f"{target.suffix}.{os.getpid()}.tmp")
                tmp.write_bytes(outcome.data)
                os.replace(tmp, target)
                return str(target)
            except OSError:
                return self.best_local_fallback(pokemon_id)

        if not saw_network_error:
            self.mark_missing(pokemon_id, style)
        return self.best_local_fallback(pokemon_id)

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
        allow_sync: bool = True,
    ) -> dict[int, str]:
        """Return cached sprites in 0ms; fetch top missing sprites within a strict wall-clock
        budget using daemon threads so Flow Launcher never stalls (even when offline)."""
        unique_ids = list(dict.fromkeys(pokemon_ids))
        resolved: dict[int, str] = {}
        sync_missing: list[int] = []
        bg_missing: list[int] = []

        offline = self.is_offline_backoff_active()

        for pid in unique_ids:
            cached = self.get_cached(pid, style)
            if cached:
                resolved[pid] = cached
            elif self.is_known_missing(pid, style):
                resolved[pid] = self.best_local_fallback(pid)
            elif not offline and allow_sync and len(sync_missing) < sync_limit:
                sync_missing.append(pid)
            else:
                resolved[pid] = self.best_local_fallback(pid)
                if not offline and len(bg_missing) < bg_limit:
                    bg_missing.append(pid)

        if sync_missing:
            # Daemon threads ensure main.py exits immediately at the deadline even if OS DNS hangs.
            results_map: dict[int, str] = {}
            threads: list[tuple[int, threading.Thread]] = []

            def worker(pid: int) -> None:
                results_map[pid] = self.fetch_one(pid, style)

            for pid in sync_missing:
                t = threading.Thread(target=worker, args=(pid,), daemon=True)
                t.start()
                threads.append((pid, t))

            deadline = time.monotonic() + self.total_budget
            for pid, t in threads:
                remaining = max(0.0, deadline - time.monotonic())
                t.join(timeout=remaining)
                if pid in results_map:
                    resolved[pid] = results_map[pid]
                else:
                    resolved[pid] = self.best_local_fallback(pid)
                    if len(bg_missing) < bg_limit:
                        bg_missing.append(pid)

        if bg_missing and not self.is_offline_backoff_active():
            self._background_launcher(bg_missing, style)

        return resolved

    def resolve_nonblocking(
        self,
        pokemon_ids: Iterable[int],
        style: str,
        max_background: int = 10,
    ) -> dict[int, str]:
        """Return cached sprites immediately (0ms) and warm missing ones in the background."""
        return self.resolve_smart(
            pokemon_ids,
            style,
            sync_limit=0,
            bg_limit=max_background,
            allow_sync=False,
        )


def _cli_prefetch() -> None:
    """Detached background worker entrypoint: python -m plugin.sprites <style> <id1> <id2> ..."""
    if len(sys.argv) < 3:
        return
    style = sys.argv[1]
    ids = [int(arg) for arg in sys.argv[2:] if arg.isdigit()]
    if ids:
        SpriteCache(timeout=2.0).prefetch(ids, style, max_downloads=len(ids))


if __name__ == "__main__":
    root_str = str(Path(__file__).resolve().parent.parent)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    _cli_prefetch()

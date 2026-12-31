"""Tests for lazy sprite caching and fallback chain behavior."""

import time
from pathlib import Path

from plugin.sprites import (
    FALLBACK_ICON,
    DownloadResult,
    SpriteCache,
    build_style_fallback_chain,
    resolve_default_cache_dir,
)


def test_fallback_chain_order_and_deduplication():
    assert build_style_fallback_chain("home") == ["home", "default", "official-artwork"]
    assert build_style_fallback_chain("default") == ["default", "official-artwork"]
    assert build_style_fallback_chain("official-artwork") == ["official-artwork", "default"]
    assert build_style_fallback_chain("modern-icons") == [
        "scarlet-violet-icons",
        "bdsp-icons",
        "champions-icons",
        "default",
    ]
    assert build_style_fallback_chain("unknown-style") == ["default", "official-artwork"]


def test_bundled_default_sprite_used_offline_with_zero_network(tmp_path: Path):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    (bundled / "25.png").write_bytes(b"\x89PNG\r\n\x1a\nbundled")

    called = False

    def fail_if_called(_url: str, _timeout: float) -> DownloadResult:
        nonlocal called
        called = True
        return DownloadResult(network_error=True)

    cache = SpriteCache(
        cache_dir=tmp_path / "cache",
        bundled_dir=bundled,
        downloader=fail_if_called,
        background_launcher=lambda _ids, _st: None,
    )
    assert cache.resolve_smart([25], "default") == {25: str(bundled / "25.png")}
    assert not called

    # Optional style offline falls back to the Pokemon's own bundled sprite instead of Pokeball
    assert cache.fetch_one(25, "home") == str(bundled / "25.png")


def test_cache_hit_avoids_network(tmp_path: Path):
    calls: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        calls.append(url)
        return b"\x89PNG\r\n\x1a\nfake"

    cache = SpriteCache(
        cache_dir=tmp_path, bundled_dir=tmp_path / "empty", downloader=fake_downloader
    )
    first = cache.fetch_one(25, "official-artwork")
    second = cache.fetch_one(25, "official-artwork")

    assert first == second
    assert Path(first).is_file()
    assert len(calls) == 1


def test_fallback_to_next_style_and_local_icon(tmp_path: Path):
    def fail_home_allow_default(url: str, _timeout: float) -> bytes | None:
        if "/home/" in url:
            return None
        return b"\x89PNG\r\n\x1a\ndefault"

    cache = SpriteCache(
        cache_dir=tmp_path, bundled_dir=tmp_path / "empty", downloader=fail_home_allow_default
    )
    path = cache.fetch_one(6, "home")
    assert "default" in Path(path).parts

    offline_cache = SpriteCache(
        cache_dir=tmp_path / "offline",
        bundled_dir=tmp_path / "empty",
        downloader=lambda _u, _t: None,
    )
    assert offline_cache.fetch_one(99999, "official-artwork") == FALLBACK_ICON


def test_resolve_smart_downloads_top_sync_and_rest_in_background(tmp_path: Path):
    launched: list[tuple[list[int], str]] = []
    downloaded: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        downloaded.append(url)
        return b"png"

    cache = SpriteCache(
        cache_dir=tmp_path,
        bundled_dir=tmp_path / "empty",
        downloader=fake_downloader,
        background_launcher=lambda ids, style: launched.append((ids, style)),
    )
    result = cache.resolve_smart([1, 2, 3, 4], "default", sync_limit=2, bg_limit=5)
    assert len(downloaded) == 2
    assert Path(result[1]).is_file()
    assert Path(result[2]).is_file()
    assert result[3] == FALLBACK_ICON
    assert result[4] == FALLBACK_ICON
    assert launched == [([3, 4], "default")]


def test_nonblocking_resolve_returns_immediately_and_launches_bg(tmp_path: Path):
    launched: list[tuple[list[int], str]] = []
    cache = SpriteCache(
        cache_dir=tmp_path,
        bundled_dir=tmp_path / "empty",
        background_launcher=lambda ids, style: launched.append((ids, style)),
    )
    result = cache.resolve_nonblocking([4, 5, 6], "default")
    assert result == {4: FALLBACK_ICON, 5: FALLBACK_ICON, 6: FALLBACK_ICON}
    assert launched == [([4, 5, 6], "default")]


def test_offline_circuit_breaker_and_wall_clock_deadline(tmp_path: Path):
    calls: list[str] = []

    def offline_downloader(url: str, _timeout: float) -> DownloadResult:
        calls.append(url)
        return DownloadResult(network_error=True)

    cache = SpriteCache(
        cache_dir=tmp_path / "neterr",
        bundled_dir=tmp_path / "empty",
        downloader=offline_downloader,
        background_launcher=lambda _ids, _st: None,
        offline_backoff=60.0,
    )
    # First call hits network error and trips circuit breaker (no fallback retry on network error!)
    assert cache.fetch_one(25, "default") == FALLBACK_ICON
    assert len(calls) == 1
    assert cache.is_offline_backoff_active()

    # Subsequent resolve_smart skips network completely (0ms)
    res = cache.resolve_smart([1, 2, 3], "default")
    assert res == {1: FALLBACK_ICON, 2: FALLBACK_ICON, 3: FALLBACK_ICON}
    assert len(calls) == 1

    # Strict wall-clock deadline returns quickly even if a download thread hangs
    def slow_downloader(_url: str, _timeout: float) -> DownloadResult:
        time.sleep(2.0)
        return DownloadResult(data=b"late")

    slow_cache = SpriteCache(
        cache_dir=tmp_path / "slow",
        bundled_dir=tmp_path / "empty",
        total_budget=0.1,
        downloader=slow_downloader,
        background_launcher=lambda _ids, _st: None,
    )
    start = time.monotonic()
    slow_res = slow_cache.resolve_smart([7], "default")
    elapsed = time.monotonic() - start
    assert slow_res == {7: FALLBACK_ICON}
    assert elapsed < 0.4


def test_persistent_cache_dir_and_clear_keeps_bundled(tmp_path: Path):
    # Inside Flow Launcher Plugins/ directory -> resolves to persistent Settings/Plugins/Pokedex/
    fake_plugin = tmp_path / "Plugins" / "Pokedex-3.1.0"
    fake_settings_plugins = tmp_path / "Settings" / "Plugins"
    fake_plugin.mkdir(parents=True)
    fake_settings_plugins.mkdir(parents=True)
    assert resolve_default_cache_dir(fake_plugin) == (
        fake_settings_plugins / "Pokedex" / "sprite_cache"
    )

    # Clear cache removes optional downloaded styles but leaves bundled default sprites intact
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    (bundled / "25.png").write_bytes(b"default_pikachu")

    cache = SpriteCache(
        cache_dir=tmp_path / "sprite_cache",
        bundled_dir=bundled,
        downloader=lambda _u, _t: DownloadResult(data=b"modern_icon_bytes"),
    )
    downloaded, failed = cache.download_all([25, 6], "modern-icons", workers=2)
    assert downloaded == 2
    assert failed == 0

    cached_count, total_files, total_bytes = cache.cache_stats("modern-icons", [25, 6, 1])
    assert cached_count == 2
    assert total_files == 2
    assert total_bytes > 0

    removed, freed = cache.clear_cache()
    assert removed == 2
    assert freed == total_bytes
    assert (bundled / "25.png").is_file()
    assert cache.get_cached(25, "default") == str(bundled / "25.png")
    assert cache.get_cached(25, "modern-icons") is None


def test_negative_404_cache_skips_repeat_lookups(tmp_path: Path):
    calls: list[str] = []

    def always_404(url: str, _timeout: float) -> DownloadResult:
        calls.append(url)
        return DownloadResult(not_found=True)

    bundled = tmp_path / "bundled"
    bundled.mkdir()
    (bundled / "494.png").write_bytes(b"default_victini")

    cache = SpriteCache(
        cache_dir=tmp_path / "cache",
        bundled_dir=bundled,
        downloader=always_404,
        background_launcher=lambda _ids, _st: None,
    )
    first = cache.resolve_smart([494], "modern-icons")
    assert first == {494: str(bundled / "494.png")}
    first_call_count = len(calls)
    assert first_call_count > 0

    # Second query hits negative 404 cache -> 0 network calls!
    second = cache.resolve_smart([494], "modern-icons")
    assert second == {494: str(bundled / "494.png")}
    assert len(calls) == first_call_count

    # Clear cache also clears negative 404 markers
    cache.clear_cache()
    assert not cache.is_known_missing(494, "modern-icons")


def test_prefetch_respects_max_downloads(tmp_path: Path):
    downloaded: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        downloaded.append(url)
        return b"png"

    cache = SpriteCache(
        cache_dir=tmp_path, bundled_dir=tmp_path / "empty", downloader=fake_downloader
    )
    result = cache.prefetch([1, 2, 3, 4], "default", max_downloads=2)

    assert len(downloaded) == 2
    assert Path(result[1]).is_file()
    assert Path(result[2]).is_file()
    assert result[3] == FALLBACK_ICON
    assert result[4] == FALLBACK_ICON

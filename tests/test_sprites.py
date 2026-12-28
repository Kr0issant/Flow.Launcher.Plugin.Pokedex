"""Tests for lazy sprite caching and fallback chain behavior."""

from pathlib import Path

from plugin.sprites import FALLBACK_ICON, SpriteCache, build_style_fallback_chain


def test_fallback_chain_order_and_deduplication():
    assert build_style_fallback_chain("home") == ["home", "default", "official-artwork"]
    assert build_style_fallback_chain("default") == ["default", "official-artwork"]
    assert build_style_fallback_chain("official-artwork") == ["official-artwork", "default"]
    assert build_style_fallback_chain("unknown-style") == ["default", "official-artwork"]


def test_cache_hit_avoids_network(tmp_path: Path):
    calls: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        calls.append(url)
        return b"\x89PNG\r\n\x1a\nfake"

    cache = SpriteCache(cache_dir=tmp_path, downloader=fake_downloader)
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

    cache = SpriteCache(cache_dir=tmp_path, downloader=fail_home_allow_default)
    path = cache.fetch_one(6, "home")
    assert "default" in Path(path).parts

    offline_cache = SpriteCache(cache_dir=tmp_path / "offline", downloader=lambda _u, _t: None)
    assert offline_cache.fetch_one(99999, "official-artwork") == FALLBACK_ICON


def test_resolve_smart_downloads_top_sync_and_rest_in_background(tmp_path: Path):
    launched: list[tuple[list[int], str]] = []
    downloaded: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        downloaded.append(url)
        return b"png"

    cache = SpriteCache(
        cache_dir=tmp_path,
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
        background_launcher=lambda ids, style: launched.append((ids, style)),
    )
    result = cache.resolve_nonblocking([4, 5, 6], "default")
    assert result == {4: FALLBACK_ICON, 5: FALLBACK_ICON, 6: FALLBACK_ICON}
    assert launched == [([4, 5, 6], "default")]


def test_prefetch_respects_max_downloads(tmp_path: Path):
    downloaded: list[str] = []

    def fake_downloader(url: str, _timeout: float) -> bytes | None:
        downloaded.append(url)
        return b"png"

    cache = SpriteCache(cache_dir=tmp_path, downloader=fake_downloader)
    result = cache.prefetch([1, 2, 3, 4], "default", max_downloads=2)

    assert len(downloaded) == 2
    assert Path(result[1]).is_file()
    assert Path(result[2]).is_file()
    assert result[3] == FALLBACK_ICON
    assert result[4] == FALLBACK_ICON

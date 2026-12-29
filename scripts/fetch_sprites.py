"""Download lightweight default 96x96 Pokemon sprites into data/sprites/ for offline use.

Usage:
    python scripts/fetch_sprites.py [--workers 20]
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "pokedex.db"
SPRITES_DIR = REPO_ROOT / "data" / "sprites"
SPRITE_CDN_BASE = "https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon"


def _download_one(pokemon_id: int) -> tuple[int, str]:
    target = SPRITES_DIR / f"{pokemon_id}.png"
    if target.is_file() and target.stat().st_size > 0:
        return pokemon_id, "cached"

    urls = (
        f"{SPRITE_CDN_BASE}/{pokemon_id}.png",
        f"{SPRITE_CDN_BASE}/other/official-artwork/{pokemon_id}.png",
    )
    for url in urls:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Flow.Launcher.Plugin.Pokedex/3.0"}
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    data = resp.read()
                    if data:
                        tmp = target.with_suffix(f".{os.getpid()}.tmp")
                        tmp.write_bytes(data)
                        os.replace(tmp, target)
                        return pokemon_id, "downloaded"
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return pokemon_id, "missing"


def fetch_all_sprites(workers: int = 20) -> None:
    if not DB_PATH.is_file():
        raise SystemExit(f"Database not found at {DB_PATH}. Run scripts/build_db.py first.")

    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        ids = [row[0] for row in conn.execute("SELECT id FROM pokemon ORDER BY id")]
    finally:
        conn.close()

    counts = {"cached": 0, "downloaded": 0, "missing": 0}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_download_one, pid) for pid in ids]
        for fut in as_completed(futures):
            _, status = fut.result()
            counts[status] += 1

    total_bytes = sum(p.stat().st_size for p in SPRITES_DIR.glob("*.png"))
    print(
        f"Sprites ready in data/sprites/: {counts['downloaded']} downloaded, "
        f"{counts['cached']} already cached, {counts['missing']} missing "
        f"({total_bytes / (1024 * 1024):.2f} MB total)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch lightweight default sprites for bundling.")
    parser.add_argument("--workers", type=int, default=20, help="Parallel download workers")
    args = parser.parse_args()
    fetch_all_sprites(workers=args.workers)


if __name__ == "__main__":
    main()

# Contributing to Flow.Launcher.Plugin.Pokedex

Thank you for your interest in contributing!

## Local Development Setup

Requires **Python 3.11+**.

```bash
python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# Install runtime and dev dependencies
pip install -r requirements.txt
pip install pytest ruff pyyaml
```

### Testing Inside Flow Launcher Locally

Flow Launcher expects bundled dependencies inside a local `lib/` directory and lightweight default sprites in `data/sprites/`:

```bash
pip install -r requirements.txt -t ./lib
python scripts/fetch_sprites.py
```

You can then symlink or copy the repository into `%APPDATA%\FlowLauncher\Plugins\Pokedex\` and restart Flow Launcher.

## Running Tests & Linters

```bash
ruff check .
ruff format --check .
pytest -v
```

## Updating the Pokémon Database

The bundled `data/pokedex.db` SQLite database is generated directly from the official PokéAPI CSV tables:

```bash
# Build using cached CSVs in scripts/_cache (downloads automatically if missing)
python scripts/build_db.py

# Force re-download of all PokéAPI CSV tables (e.g. after a new game/DLC release)
python scripts/build_db.py --refresh
```

## Project Layout

- `main.py` — Flow Launcher entry point (configures `sys.path` for embedded Python and runs `pyFlowLauncher`)
- `plugin/app.py` — `pyFlowLauncher` query and context menu handlers
- `plugin/config.py` — Settings loading, defaults, and Flow Launcher language detection
- `plugin/db.py` — Read-only SQLite queries and defensive/offensive type matchup calculations
- `plugin/search.py` — Query parser for general search, category prefixes, type lookups, and detail views
- `plugin/formatters.py` — Result formatting and external reference URL builders
- `plugin/sprites.py` — Lazy disk-cached sprite loader with configurable style fallback chain
- `scripts/build_db.py` — Reproducible PokéAPI CSV-to-SQLite generator
- `tests/` — `pytest` unit and JSON-RPC integration tests

## Pull Request Guidelines

- Keep commits focused and logical.
- Ensure `ruff check .`, `ruff format --check .`, and `pytest -v` pass before opening a PR.
- Add or update unit tests for new features or bug fixes.

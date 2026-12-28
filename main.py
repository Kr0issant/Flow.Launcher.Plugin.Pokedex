import sys
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent
for rel_path in (".", "lib", "plugin"):
    path_str = str(PLUGIN_DIR / rel_path)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)

from plugin.app import plugin  # noqa: E402

if __name__ == "__main__":
    plugin.run()

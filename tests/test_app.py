"""End-to-end tests for plugin query routing, detail submenus, settings, and context menu."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from plugin.app import handle_context_menu, handle_query
from plugin.config import DATA_DB_PATH, PluginConfig, detect_flow_language
from plugin.db import PokedexDB


@pytest.fixture(scope="module")
def db():
    with PokedexDB(DATA_DB_PATH) as conn:
        yield conn


def test_config_defaults_and_flow_language_detection(tmp_path: Path):
    fake_plugin_root = tmp_path / "Plugins" / "Pokedex"
    settings_dir = tmp_path / "Settings"
    fake_plugin_root.mkdir(parents=True)
    settings_dir.mkdir(parents=True)
    (settings_dir / "Settings.json").write_text(json.dumps({"Language": "fr-FR"}), encoding="utf-8")

    assert detect_flow_language(fake_plugin_root) == "fr"
    cfg = PluginConfig.from_settings({"language": "auto"}, plugin_root=fake_plugin_root)
    assert cfg.language == "fr"
    assert cfg.default_action == "open_website"
    assert cfg.sprite_style == "default"

    cfg_override = PluginConfig.from_settings(
        {"language": "en", "default_website": "invalid", "default_action": "detail_view"},
        plugin_root=fake_plugin_root,
    )
    assert cfg_override.language == "en"
    assert cfg_override.default_website == "bulbapedia"
    assert cfg_override.default_action == "detail_view"


def test_pokemon_search_includes_evolution_line(db: PokedexDB):
    cfg = PluginConfig()
    results = handle_query("charizard", db, cfg)
    titles = [r.title for r in results]

    assert any("Charizard" in t for t in titles)
    assert any("Charmander" in t for t in titles)
    assert any("Charmeleon" in t for t in titles)
    assert any("Mega Charizard X" in t for t in titles)
    assert "\n" in (results[0].subtitle or "")
    assert results[0].preview is not None
    assert results[0].preview["PreviewImagePath"]
    assert "Weaknesses:" in (results[0].preview["Description"] or "")


def test_context_menu_opens_traversable_detail_submenu(db: PokedexDB):
    cfg = PluginConfig()
    search_res = handle_query("charizard", db, cfg)
    submenu = handle_context_menu(search_res[0].context_data, db, cfg)
    titles = [r.title for r in submenu]

    assert any("Base Stats" in t for t in titles)
    assert "Weaknesses" in titles
    assert "Resistances & Immunities" in titles
    assert any("Ability: Blaze" in t for t in titles)
    assert "Evolution Chain" in titles
    assert "Open on Bulbapedia" in titles


def test_detail_query_mode_groups_forms_and_websites(db: PokedexDB):
    cfg = PluginConfig()
    detail = handle_query(":charizard|charizard", db, cfg)
    titles = [r.title for r in detail]
    assert titles[0] == "Back to 'charizard'"
    assert any("Mega Charizard X" in t for t in titles)
    assert "Open in Website…" in titles


def test_website_links_submenu(db: PokedexDB):
    cfg = PluginConfig(default_website="smogon")
    links = handle_query(">links:pokemon:charizard|charizard", db, cfg)
    assert links[0].title == "Back to charizard"
    assert links[1].title == "Open on Smogon"
    assert any(r.title == "Open on Bulbapedia" for r in links)


def test_enter_action_respects_setting(db: PokedexDB):
    web_cfg = PluginConfig(default_action="open_website", default_website="serebii")
    res_web = handle_query("pikachu", db, web_cfg)
    assert res_web[0].json_rpc_action["Method"] == "Flow.Launcher.OpenUrl"
    assert "serebii.net" in res_web[0].json_rpc_action["Parameters"][0]

    detail_cfg = PluginConfig(default_action="detail_view")
    res_detail = handle_query("pikachu", db, detail_cfg)
    assert res_detail[0].json_rpc_action["Method"] == "Flow.Launcher.ChangeQuery"
    assert res_detail[0].json_rpc_action["DontHideAfterAction"] is True


def test_type_matchup_query_results(db: PokedexDB):
    cfg = PluginConfig()
    dual = handle_query("type fire/flying", db, cfg)
    assert len(dual) == 2
    assert "4×:" in dual[0].subtitle

    single = handle_query("type fire", db, cfg)
    assert len(single) == 3
    assert any("Offensive Coverage" in r.title for r in single)


def test_main_py_json_rpc_v2_handshake():
    repo_root = Path(__file__).resolve().parent.parent
    req_query = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "query",
            "params": [{"search": "type fire/flying"}, {}],
        }
    )
    req_close = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "close", "params": []})
    wire = f"{req_query}\n{req_close}\n"
    proc = subprocess.run(
        [sys.executable, str(repo_root / "main.py")],
        input=wire,
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_root,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    query_resp = next(item for item in lines if item.get("id") == 1)
    assert len(query_resp["result"]["result"]) == 2
    assert "4×:" in query_resp["result"]["result"][0]["SubTitle"]

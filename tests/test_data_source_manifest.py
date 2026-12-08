import json
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_source_manifest_matches_league_registry_and_maps_new_feeds():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    competitions = manifest["competitions"]
    assert len(competitions) == 18
    assert len({item["id"] for item in competitions}) == 18
    registry = json.loads((ROOT / "config" / "leagues.json").read_text(encoding="utf-8"))
    assert {item["id"] for item in competitions} == {item["id"] for item in registry["competitions"]}
    folders = {item["id"]: item["folder"] for item in competitions}
    assert all(folder.startswith("data/") for folder in folders.values())
    assert folders["NED-EERSTE-DIVISIE"] == "data/NED_2_eerste-divisie"
    assert folders["SAU-PRO-LEAGUE"] == "data/SAU_1_pro-league"
    assert folders["ESP-SEGUNDA-DIVISION"] == "data/ESP_2_segunda-division"


def test_sync_downloads_only_documented_core_files():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    assert "fixtures_2627.csv" in manifest["file_patterns"]
    assert "results_2627.csv" in manifest["file_patterns"]
    assert "goals_2627.csv" in manifest["file_patterns"]
    assert "odds_markets_2627.csv" not in manifest["file_patterns"]


def test_upstream_noncommercial_restriction_is_recorded():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    assert "non-commercial" in manifest["license_note"]


def test_uefa_competitions_only_enable_documented_league_matchdays():
    import json
    from pathlib import Path

    data = json.loads((Path(__file__).parents[1] / "config/data_sources.json").read_text())
    cups = {row["id"]: (row["folder"], row["league_phase_rounds"])
            for row in data["competitions"] if row["id"].startswith("UEFA-")}
    assert cups == {
        "UEFA-CHAMPIONS-LEAGUE": ("data/UEFA_1_champions-league", 8),
        "UEFA-EUROPA-LEAGUE": ("data/UEFA_1_europa-league", 8),
        "UEFA-CONFERENCE-LEAGUE": ("data/UEFA_1_conference-league", 6),
    }

import json
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_source_manifest_maps_all_twelve_target_competitions():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    competitions = manifest["competitions"]
    assert len(competitions) == 12
    assert len({item["id"] for item in competitions}) == 12
    assert all(item["folder"].startswith("data/") for item in competitions)


def test_sync_downloads_only_documented_core_files():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    assert "fixtures_2627.csv" in manifest["file_patterns"]
    assert "results_2627.csv" in manifest["file_patterns"]
    assert "goals_2627.csv" in manifest["file_patterns"]
    assert "odds_markets_2627.csv" not in manifest["file_patterns"]


def test_upstream_noncommercial_restriction_is_recorded():
    manifest = json.loads((ROOT / "config" / "data_sources.json").read_text(encoding="utf-8"))
    assert "non-commercial" in manifest["license_note"]

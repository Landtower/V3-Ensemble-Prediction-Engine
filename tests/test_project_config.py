import json
from pathlib import Path


def test_league_registry_has_twelve_competitions():
    config_path = Path(__file__).parents[1] / "config" / "leagues.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    competitions = config["competitions"]
    assert len(competitions) == 12
    assert len({item["id"] for item in competitions}) == 12

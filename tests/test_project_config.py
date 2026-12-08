import json
from pathlib import Path


def test_league_registry_contains_the_registered_expansion():
    config_path = Path(__file__).parents[1] / "config" / "leagues.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    competitions = config["competitions"]
    assert len(competitions) == 18
    assert len({item["id"] for item in competitions}) == 18

    by_id = {item["id"]: item["country"] for item in competitions}
    assert by_id["NED-EERSTE-DIVISIE"] == "Netherlands"
    assert by_id["SAU-PRO-LEAGUE"] == "Saudi Arabia"
    assert by_id["ESP-SEGUNDA-DIVISION"] == "Spain"

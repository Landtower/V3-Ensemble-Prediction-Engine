from datetime import date

from v3_engine.player_effect import lineup_attack, player_rates


def test_player_history_excludes_target_day_and_requires_minimum_minutes():
    rows = [
        {"competition_id": "L", "match_date_utc": "2026-09-01", "minutes": "900",
         "xg": "2.0", "xa": "0", "player_id": "past"},
        {"competition_id": "L", "match_date_utc": "2026-09-10", "minutes": "900",
         "xg": "9.0", "xa": "0", "player_id": "same_day"},
        {"competition_id": "L", "match_date_utc": "2026-09-01", "minutes": "90",
         "xg": "4.0", "xa": "0", "player_id": "too_little"},
    ]
    result = player_rates(rows, "L", date(2026, 9, 10))
    assert "past" in result
    assert "same_day" not in result
    assert "too_little" not in result


def test_lineup_attack_requires_confirmed_starters():
    rows = [
        {"match_id": "m1", "side": "home", "confirmed": "true", "is_starting": "true", "player_id": "p1"},
        {"match_id": "m1", "side": "home", "confirmed": "false", "is_starting": "true", "player_id": "p2"},
        {"match_id": "m1", "side": "home", "confirmed": "true", "is_starting": "false", "player_id": "p3"},
    ]
    attack, count = lineup_attack(rows, "m1", "home", {"p1": 0.2, "p2": 0.5, "p3": 0.7})
    assert attack == 0.2
    assert count == 1

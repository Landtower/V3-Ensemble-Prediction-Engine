from datetime import date

from v3_engine.xg_skellam import xg_rates


def test_xg_rates_excludes_same_day_and_future_information():
    history = [
        {
            "competition_id": "ENG-PREMIER-LEAGUE",
            "features_available_after_local_date": "2025-08-02",
            "home_team": "Alpha",
            "away_team": "Beta",
            "home_xg": "2.0",
            "away_xg": "0.5",
        },
        {
            "competition_id": "ENG-PREMIER-LEAGUE",
            "features_available_after_local_date": "2026-09-10",
            "home_team": "Alpha",
            "away_team": "Beta",
            "home_xg": "9.0",
            "away_xg": "0.0",
        },
    ]
    n, home, away = xg_rates(
        history, "ENG-PREMIER-LEAGUE", date(2026, 9, 10), "Alpha", "Beta"
    )
    assert n == 1
    assert 0.15 <= home <= 5.0
    assert 0.15 <= away <= 5.0


def test_xg_rates_has_competition_prior_for_cold_start():
    n, home, away = xg_rates([], "ENG-PREMIER-LEAGUE", date(2026, 8, 1), "New", "Team")
    assert n == 0
    assert home == 1.45
    assert away == 1.15

from datetime import datetime, timezone

import numpy as np

from v3_engine.ingest_strikerapi_odds import fair_probabilities, parse_response
from v3_engine.market_odds import odds_by_fixture, weighted_summary


def test_american_prices_are_de_vigged_to_simplex():
    probs = fair_probabilities(-110, 250, 300)
    assert probs is not None
    assert abs(sum(probs) - 1.0) < 1e-12
    assert probs[0] > probs[1] > probs[2]


def test_only_strictly_pre_kickoff_snapshots_are_eligible():
    payload = {"games": [{
        "game_id": "g1", "date": "2026-12-03", "starts_at": "2026-12-03T20:00:00Z",
        "home": {"name": "Home"}, "away": {"name": "Away"},
        "books": [
            {"provider": "A", "source": "archive", "captured_at": "2026-12-03T19:00:00Z",
             "home_ml_close": -110, "draw_ml_close": 250, "away_ml_close": 300},
            {"provider": "B", "source": "final", "captured_at": "2026-12-03T20:00:00Z",
             "home_ml_close": -110, "draw_ml_close": 250, "away_ml_close": 300},
        ],
    }]}
    rows = parse_response(payload, datetime(2026, 12, 3, 21, tzinfo=timezone.utc))
    assert len(rows) == 1
    assert rows[0]["bookmaker"] == "A"


def test_fixture_odds_match_uses_names_and_adjacent_utc_local_date():
    fixtures = [{
        "match_id": "m1", "kickoff_date_local": "2026-12-04",
        "home_team": "Fenerbahçe", "away_team": "Galatasaray",
    }]
    odds = [{
        "date_utc": "2026-12-03", "home_team": "Fenerbahce", "away_team": "Galatasaray",
        "home_ml": "-110", "draw_ml": "250", "away_ml": "300",
    }]
    assert "m1" in odds_by_fixture(fixtures, odds)


def test_market_weighted_monte_carlo_matches_market_1x2():
    home = np.array([1, 2, 0, 0, 3, 2, 1, 0] * 1000)
    away = np.array([0, 1, 1, 0, 2, 0, 2, 1] * 1000)
    target = (0.50, 0.30, 0.20)
    result = weighted_summary(home, away, target)
    assert abs(result["prob_home_win"] - target[0]) < 1e-12
    assert abs(result["prob_draw"] - target[1]) < 1e-12
    assert abs(result["prob_away_win"] - target[2]) < 1e-12
    assert result["iterations"] == 8000

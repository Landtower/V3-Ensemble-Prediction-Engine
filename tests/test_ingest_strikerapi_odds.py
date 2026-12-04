from datetime import datetime, timezone

from v3_engine.ingest_strikerapi_odds import (
    american_decimal, fair_probabilities, parse_response, parse_schedule,
)


def test_american_decimal_and_fair_probabilities():
    assert american_decimal(150) == 2.5
    probabilities = fair_probabilities(150, 250, 200)
    assert probabilities is not None
    assert abs(sum(probabilities) - 1.0) < 1e-12


def test_parse_response_only_keeps_captured_pre_kickoff_books():
    now = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
    payload = {"games": [{
        "game_id": "g1", "date": "2026-12-04", "starts_at": "2026-12-04T12:00:00Z",
        "home": {"name": "Home"}, "away": {"name": "Away"},
        "books": [{"provider": "Book", "captured_at": "2026-12-04T09:00:00Z",
                    "home_ml_close": -110, "draw_ml_close": 220, "away_ml_close": 300}],
    }]}
    rows = parse_response(payload, now)
    assert len(rows) == 1
    assert rows[0]["game_id"] == "g1"


def test_parse_schedule_uses_only_upcoming_median_lines_as_request_time_snapshots():
    now = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
    payload = {"games": [
        {"game_id": "upcoming", "date": "2026-12-04", "starts_at": "2026-12-04T12:00:00Z",
         "home": {"name": "Home"}, "away": {"name": "Away"},
         "line": {"books": 4, "home_ml": -110, "draw_ml": 220, "away_ml": 300, "total": 2.5}},
        {"game_id": "past", "date": "2026-12-04", "starts_at": "2026-12-04T09:00:00Z",
         "home": {"name": "Past Home"}, "away": {"name": "Past Away"},
         "line": {"books": 2, "home_ml": -100, "draw_ml": 200, "away_ml": 250}},
        {"game_id": "no-line", "date": "2026-12-04", "starts_at": "2026-12-04T13:00:00Z",
         "home": {"name": "No Line Home"}, "away": {"name": "No Line Away"}, "line": {"books": 0}},
    ]}
    rows = parse_schedule(payload, now)
    assert len(rows) == 1
    assert rows[0]["game_id"] == "upcoming"
    assert rows[0]["source"] == "get_schedule_median"
    assert rows[0]["captured_at_utc"] == now.isoformat()
    assert (rows[0]["home_ml"], rows[0]["draw_ml"], rows[0]["away_ml"]) == (-110, 220, 300)

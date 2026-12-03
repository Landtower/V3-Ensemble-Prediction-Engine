import csv
import json

import pytest

from v3_engine import model_a_baseline as model
from v3_engine.monte_carlo import simulate_match


def _write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_backtest_excludes_same_day_results_and_keeps_outcomes_for_scoring(tmp_path):
    fixtures_path = tmp_path / "fixtures.csv"
    results_path = tmp_path / "results.csv"
    predictions_path = tmp_path / "predictions.csv"
    report_path = tmp_path / "report.json"

    fixtures = [
        {
            "match_id": "m1", "competition_id": "ENG", "season": "2026/27",
            "kickoff_date_local": "2026-08-01", "kickoff_time_local": "12:00",
            "home_team": "A", "away_team": "B", "source_url": "fixture-source",
            "retrieved_at_utc": "snapshot-time",
        },
        {
            "match_id": "m2", "competition_id": "ENG", "season": "2026/27",
            "kickoff_date_local": "2026-08-01", "kickoff_time_local": "17:00",
            "home_team": "C", "away_team": "D", "source_url": "fixture-source",
            "retrieved_at_utc": "snapshot-time",
        },
        {
            "match_id": "m3", "competition_id": "ENG", "season": "2026/27",
            "kickoff_date_local": "2026-08-02", "kickoff_time_local": "12:00",
            "home_team": "A", "away_team": "D", "source_url": "fixture-source",
            "retrieved_at_utc": "snapshot-time",
        },
    ]
    results = [
        {"match_id": "m1", "home_goals": "3", "away_goals": "0"},
        {"match_id": "m2", "home_goals": "0", "away_goals": "2"},
        {"match_id": "m3", "home_goals": "1", "away_goals": "1"},
    ]
    _write_csv(fixtures_path, list(fixtures[0]), fixtures)
    _write_csv(results_path, ["match_id", "home_goals", "away_goals"], results)

    report = model.run_backtest(fixtures_path, results_path, predictions_path, report_path)

    with predictions_path.open(encoding="utf-8", newline="") as handle:
        predictions = {row["match_id"]: row for row in csv.DictReader(handle)}
    assert predictions["m1"]["prior_matches"] == "0"
    assert predictions["m2"]["prior_matches"] == "0"
    assert predictions["m3"]["prior_matches"] == "2"
    assert predictions["m3"]["actual_outcome"] == "D"
    assert sum(float(predictions["m3"][key]) for key in (
        "prob_home_win", "prob_draw", "prob_away_win"
    )) == pytest.approx(1.0)
    assert report["completed_matches_evaluated"] == 3
    assert report["market_odds_used"] is False
    assert json.loads(report_path.read_text(encoding="utf-8"))["overall"]["matches"] == 3


def test_outcome_probabilities_are_finite_and_normalized():
    probabilities = model.outcome_probabilities(1.4, 1.1)
    assert all(0 <= value <= 1 for value in probabilities)
    assert sum(probabilities) == pytest.approx(1.0)


def test_monte_carlo_is_reproducible_and_returns_requested_markets():
    first = simulate_match(1.4, 1.1, match_id="sample-1", model_id="poisson_model_a", iterations=5000)
    second = simulate_match(1.4, 1.1, match_id="sample-1", model_id="poisson_model_a", iterations=5000)
    assert first == second
    assert first["iterations"] == 5000
    assert sum(first[f"prob_{outcome}"] for outcome in ("home_win", "draw", "away_win")) == pytest.approx(1.0)
    assert 0 <= first["prob_btts_yes"] <= 1
    assert 0 <= first["prob_over_2_5"] <= 1
    assert "-" in first["most_likely_score"]

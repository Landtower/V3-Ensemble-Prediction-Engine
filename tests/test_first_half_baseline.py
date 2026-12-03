import csv

from v3_engine import first_half_baseline as model


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_first_half_backtest_uses_only_prior_days_and_simulates_100k(tmp_path):
    fixtures = tmp_path / "fixtures.csv"
    results = tmp_path / "results.csv"
    predictions = tmp_path / "predictions.csv"
    report = tmp_path / "report.json"
    fixture_rows = [
        {"match_id": "m1", "competition_id": "ENG", "season": "2026/27",
         "kickoff_date_local": "2026-08-01", "kickoff_time_local": "15:00",
         "home_team": "A", "away_team": "B"},
        {"match_id": "m2", "competition_id": "ENG", "season": "2026/27",
         "kickoff_date_local": "2026-08-01", "kickoff_time_local": "18:00",
         "home_team": "C", "away_team": "D"},
        {"match_id": "m3", "competition_id": "ENG", "season": "2026/27",
         "kickoff_date_local": "2026-08-08", "kickoff_time_local": "15:00",
         "home_team": "A", "away_team": "D"},
    ]
    result_rows = [
        {"match_id": "m1", "half_time_home_goals": "1", "half_time_away_goals": "0"},
        {"match_id": "m2", "half_time_home_goals": "0", "half_time_away_goals": "2"},
        {"match_id": "m3", "half_time_home_goals": "1", "half_time_away_goals": "1"},
    ]
    write_csv(fixtures, list(fixture_rows[0]), fixture_rows)
    write_csv(results, list(result_rows[0]), result_rows)

    summary = model.main_run(fixtures, results, predictions, report)

    with predictions.open(encoding="utf-8", newline="") as handle:
        rows = {row["match_id"]: row for row in csv.DictReader(handle)}
    assert summary["fixtures_predicted"] == 3
    assert rows["m1"]["prior_completed_matches_with_ht"] == "0"
    assert rows["m2"]["prior_completed_matches_with_ht"] == "0"
    assert rows["m3"]["prior_completed_matches_with_ht"] == "2"
    assert rows["m3"]["actual_ht_outcome"] == "D"
    assert rows["m3"]["simulation_iterations"] == "100000"
    assert float(rows["m3"]["ht_mc_prob_over_0_5"]) >= 0
    assert 0 <= float(rows["m3"]["ht_mc_prob_home_win"]) <= 1

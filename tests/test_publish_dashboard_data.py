import csv
import json

from v3_engine.publish_dashboard_data import build


def test_dashboard_snapshot_includes_real_prediction_and_coverage(tmp_path, monkeypatch):
    import v3_engine.publish_dashboard_data as dashboard

    monkeypatch.setattr(dashboard, "ROOT", tmp_path)
    for name in ("data/predictions", "data/processed", "data/reports", "config"):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)

    def write_csv(relative, header, values):
        with (tmp_path / relative).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            writer.writerows(values)

    write_csv("data/predictions/ensemble_v3_1_2627.csv",
              ["match_id", "model", "actual_outcome", "prob_home_win", "most_likely_score"],
              [{"match_id": "m1", "model": "ensemble_v3_1", "actual_outcome": "",
                "prob_home_win": "0.55", "most_likely_score": "2-1"}])
    write_csv("data/processed/fixtures_2627.csv",
              ["match_id", "home_team", "away_team", "match_status", "kickoff_date_local"],
              [{"match_id": "m1", "home_team": "Home", "away_team": "Away",
                "match_status": "scheduled", "kickoff_date_local": "2026-12-06"},
               {"match_id": "m2", "home_team": "Other", "away_team": "Guest",
                "match_status": "scheduled", "kickoff_date_local": "2026-12-06"}])
    for relative, payload in {
        "config/leagues.json": {"season": "2026/27", "competitions": []},
        "data/reports/quality_summary.json": {"quality_status": "pass"},
        "data/reports/ensemble_validation_2627.json": {"models": ["a"], "simulations_per_match": 100000},
        "data/reports/player_effect_2627.json": {"confirmed_lineup_coverage": 0, "source_rows": {"player_stats": 4}},
        "data/reports/market_odds_2627.json": {"status": "no_eligible_pre_kickoff_odds"},
        "data/reports/openplay_xg_import.json": {"status": "success_cached_snapshot", "matches": 8},
        "data/reports/pitchapi_import.json": {"lineups_confirmed": 1, "lineups_unconfirmed": 3},
    }.items():
        (tmp_path / relative).write_text(json.dumps(payload), encoding="utf-8")

    result = build(tmp_path / "ui/data/dashboard.json")
    by_id = {f["match_id"]: f for f in result["fixtures"]}
    assert by_id["m1"]["has_prediction"] is True
    assert by_id["m1"]["prob_home_win"] == "0.55"
    assert by_id["m2"]["has_prediction"] is False
    assert result["summary"]["quality_status"] == "pass"
    assert result["summary"]["player_effect_coverage"] == 0
    assert json.loads((tmp_path / "ui/data/dashboard.json").read_text())["summary"]["xg_status"] == "success_cached_snapshot"


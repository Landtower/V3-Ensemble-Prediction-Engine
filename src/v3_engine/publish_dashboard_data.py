"""Build a compact, public-safe JSON snapshot for the match-analysis dashboard."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def build(output: Path) -> dict:
    predictions = rows(ROOT / "data/predictions/ensemble_v3_1_2627.csv")
    fixtures = rows(ROOT / "data/processed/fixtures_2627.csv")
    leagues = read_json(ROOT / "config/leagues.json")
    quality = read_json(ROOT / "data/reports/quality_summary.json")
    ensemble = read_json(ROOT / "data/reports/ensemble_validation_2627.json")
    players = read_json(ROOT / "data/reports/player_effect_2627.json")
    odds = read_json(ROOT / "data/reports/market_odds_2627.json")
    xg = read_json(ROOT / "data/reports/openplay_xg_import.json")
    pitch = read_json(ROOT / "data/reports/pitchapi_import.json")

    forecast_by_id = {row["match_id"]: row for row in predictions if row.get("model") == "ensemble_v3_1"}
    fixture_by_id = {row["match_id"]: row for row in fixtures}
    fixtures_out = []
    dashboard_fields = {
        "match_id", "competition_id", "season", "kickoff_date_local", "kickoff_time_local",
        "home_team", "away_team", "match_status", "has_prediction", "is_upcoming",
        "expected_home_goals", "expected_away_goals", "prob_home_win", "prob_draw",
        "prob_away_win", "predicted_outcome", "stacking_models", "weight_training_matches",
        "simulation_iterations", "retrieved_at_utc", "actual_outcome", "most_likely_score",
        "actual_home_goals", "actual_away_goals",
        "most_likely_score_probability", "prob_over_2_5", "prob_under_2_5",
        "prob_btts_yes", "prob_btts_no", "prob_home_over_1_5", "prob_away_over_0_5",
    }
    for match_id, fixture in fixture_by_id.items():
        if not fixture.get("home_team") or not fixture.get("away_team"):
            continue
        pred = forecast_by_id.get(match_id)
        merged = dict(fixture)
        if pred:
            for key, value in pred.items():
                if key not in merged:
                    merged[key] = value
        merged["has_prediction"] = bool(pred)
        merged["is_upcoming"] = fixture.get("match_status", "").casefold() in {
            "scheduled", "upcoming", "not_started", "postponed"
        } and not (pred and pred.get("actual_outcome"))
        fixtures_out.append({key: value for key, value in merged.items() if key in dashboard_fields})

    source_timestamp = max(
        [row.get("retrieved_at_utc", "") for row in predictions + fixtures] +
        [quality.get("generated_at_utc", ""), ensemble.get("generated_at_utc", "")]
    )
    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "source_generated_at_utc": source_timestamp,
        "season": leagues.get("season", "2026/27"),
        "competitions": leagues.get("competitions", []),
        "fixtures": fixtures_out,
        "summary": {
            "fixture_rows": len(fixtures_out),
            "prediction_rows": len(forecast_by_id),
            "settled_rows": ensemble.get("settled_rows", 0),
            "simulations_per_match": ensemble.get("simulations_per_match", 100_000),
            "model_count": len(ensemble.get("models", [])),
            "quality_status": quality.get("quality_status", "unknown"),
            "quality_generated_at_utc": quality.get("generated_at_utc", ""),
            "models": ensemble.get("models", []),
            "player_effect_coverage": players.get("confirmed_lineup_coverage", 0),
            "player_stats_rows": players.get("source_rows", {}).get("player_stats", 0),
            "confirmed_lineup_rows": pitch.get("lineups_confirmed", 0),
            "unconfirmed_lineup_rows": pitch.get("lineups_unconfirmed", 0),
            "odds_coverage_status": odds.get("status", "unknown"),
            "fixtures_with_pre_kickoff_odds": odds.get("games_with_pre_kickoff_odds", 0),
            "xg_status": xg.get("status", "unknown"),
            "xg_fresh_snapshot_downloaded": xg.get("fresh_snapshot_downloaded", False),
            "xg_matches": xg.get("matches", 0),
            "xg_current_season_available": xg.get("current_season_available", False),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "ui/data/dashboard.json")
    args = parser.parse_args()
    report = build(args.output)
    print(json.dumps({"fixture_rows": report["summary"]["fixture_rows"],
                      "prediction_rows": report["summary"]["prediction_rows"],
                      "output": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()


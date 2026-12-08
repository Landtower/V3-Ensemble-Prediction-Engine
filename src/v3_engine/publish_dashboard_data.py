"""Build a compact, public-safe JSON snapshot for the match-analysis dashboard."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from math import isclose, isfinite
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from v3_engine.match_count_markets import count_markets
from v3_engine.monte_carlo import simulate_match

LINES = ("0_5", "1_5", "2_5", "3_5", "4_5", "5_5")
SIDE_LINES = LINES[:3]
JOINT = ("home_win_btts_yes", "draw_btts_yes", "away_win_btts_yes",
         "home_clean_sheet", "away_clean_sheet", "odd_goals")


def score_output(pred):
    if pred.get("score_1"):
        return pred
    # Existing snapshots did not persist the rank table. Replay the same seeded
    # engine, but only accept its ranks if the saved first score agrees.
    try:
        h, a = float(pred["expected_home_goals"]), float(pred["expected_away_goals"])
        n = int(pred["simulation_iterations"])
        if not all(isfinite(x) and 0 <= x <= 20 for x in (h, a)) or not 0 < n <= 100_000:
            return {}
        sim = simulate_match(h, a, match_id=pred["match_id"], model_id="ensemble_v3_1",
                             iterations=n, include_top_scores=True)
        return sim if (
            sim["most_likely_score"] == pred["most_likely_score"]
            and isclose(sim["most_likely_score_probability"],
                        float(pred["most_likely_score_probability"]), abs_tol=1e-7)
        ) else {}
    except (KeyError, ValueError, TypeError):
        return {}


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
    half_by_id = {r["match_id"]: r for r in rows(ROOT / "data/predictions/first_half_walk_forward_2627.csv")}
    stats_by_id = {r["match_id"]: r for r in rows(ROOT / "data/processed/team_match_stats_2627.csv")}
    completed_ids = {r["match_id"] for r in fixtures if r.get("match_status", "").casefold() == "completed"}
    counts = count_markets(fixtures, stats_by_id, completed_ids)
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
    dashboard_fields.update(f"prob_{side}_{line}" for side in ("over", "under") for line in LINES)
    dashboard_fields.update(f"prob_{side}_over_{line}" for side in ("home", "away") for line in SIDE_LINES)
    dashboard_fields.update(("top_scores", "top3_score_probability", "count_markets", "first_half"))
    for match_id, fixture in fixture_by_id.items():
        if not fixture.get("home_team") or not fixture.get("away_team"):
            continue
        pred = forecast_by_id.get(match_id)
        merged = dict(fixture)
        if pred:
            for key, value in pred.items():
                if key not in merged:
                    merged[key] = value
            score_data = score_output(pred)
            merged["top_scores"] = [
                {"score": score_data[f"score_{i}"], "probability": float(score_data[f"score_{i}_probability"])}
                for i in range(1, 4) if score_data.get(f"score_{i}")
            ]
            if score_data.get("top3_score_probability") is not None:
                merged["top3_score_probability"] = float(score_data["top3_score_probability"])
            for key in JOINT:
                field = f"prob_{key}"
                if score_data.get(field) not in (None, ""):
                    merged[field] = float(score_data[field])
                    dashboard_fields.add(field)
        ht = half_by_id.get(match_id, {})
        if int(ht.get("prior_completed_matches_with_ht") or 0) >= 20:
            merged["first_half"] = {
                key.removeprefix("ht_mc_"): value for key, value in ht.items()
                if key.startswith("ht_mc_") and value != ""
            }
            merged["first_half"]["prior_matches"] = int(ht["prior_completed_matches_with_ht"])
        if match_id in counts:
            merged["count_markets"] = counts[match_id]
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
        "live_calibration": read_json(ROOT / "config/live_calibration.json"),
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


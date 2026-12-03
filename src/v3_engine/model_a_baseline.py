"""Generate leakage-safe Model A score and 1X2 predictions from canonical match tables.

Model A is a transparent Poisson baseline using only final scores from earlier calendar
dates in the same competition. Same-day matches are excluded because source kickoff UTC
offsets are unavailable. Current-match outcomes are attached only after predictions exist.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from v3_engine.monte_carlo import DEFAULT_ITERATIONS, simulate_match

DEFAULT_FIXTURES = ROOT / "data" / "processed" / "fixtures_2627.csv"
DEFAULT_RESULTS = ROOT / "data" / "processed" / "results_2627.csv"
DEFAULT_PREDICTIONS = ROOT / "data" / "predictions" / "model_a_walk_forward_2627.csv"
DEFAULT_REPORT = ROOT / "data" / "reports" / "model_a_backtest_2627.json"
MAX_GOALS = 10
LEAGUE_PRIOR_HOME = 1.45
LEAGUE_PRIOR_AWAY = 1.15
LEAGUE_PRIOR_STRENGTH = 20.0
TEAM_PRIOR_STRENGTH = 5.0

PREDICTION_FIELDS = [
    "match_id", "competition_id", "season", "kickoff_date_local",
    "kickoff_time_local", "home_team", "away_team", "prior_matches",
    "expected_home_goals", "expected_away_goals", "prob_home_win",
    "prob_draw", "prob_away_win", "predicted_outcome",
    "league_baseline_expected_home_goals", "league_baseline_expected_away_goals",
    "league_baseline_prob_home_win", "league_baseline_prob_draw",
    "league_baseline_prob_away_win", "league_baseline_predicted_outcome",
    "monte_carlo_iterations", "mc_prob_home_win", "mc_prob_draw", "mc_prob_away_win",
    "mc_predicted_outcome", "mc_prob_btts_yes", "mc_prob_btts_no",
    "mc_most_likely_score", "mc_most_likely_score_probability",
    *[f"mc_prob_{side}_over_{line}" for side in ("home", "away") for line in ("0_5", "1_5", "2_5")],
    *[f"mc_prob_{direction}_{line}" for line in ("0_5", "1_5", "2_5", "3_5", "4_5", "5_5") for direction in ("over", "under")],
    "league_mc_prob_home_win", "league_mc_prob_draw", "league_mc_prob_away_win",
    "league_mc_predicted_outcome", "league_mc_most_likely_score",
    "league_mc_most_likely_score_probability",
    "actual_home_goals",
    "actual_away_goals", "actual_outcome", "source_url", "retrieved_at_utc",
]


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def team_key(name: str) -> str:
    return " ".join(name.casefold().split())


def poisson_probabilities(rate: float) -> list[float]:
    rate = max(0.05, min(float(rate), 8.0))
    values = [math.exp(-rate)]
    for goals in range(1, MAX_GOALS + 1):
        values.append(values[-1] * rate / goals)
    total = sum(values)
    return [value / total for value in values]


def outcome_probabilities(home_rate: float, away_rate: float) -> tuple[float, float, float]:
    home = poisson_probabilities(home_rate)
    away = poisson_probabilities(away_rate)
    home_win = draw = away_win = 0.0
    for home_goals, p_home in enumerate(home):
        for away_goals, p_away in enumerate(away):
            probability = p_home * p_away
            if home_goals > away_goals:
                home_win += probability
            elif home_goals == away_goals:
                draw += probability
            else:
                away_win += probability
    total = home_win + draw + away_win
    return home_win / total, draw / total, away_win / total


def league_rates_for(
    history: list[dict[str, object]],
    competition_id: str,
) -> tuple[int, float, float]:
    comp_matches = [match for match in history if match["competition_id"] == competition_id]
    n = len(comp_matches)
    sum_home = sum(int(match["home_goals"]) for match in comp_matches)
    sum_away = sum(int(match["away_goals"]) for match in comp_matches)
    league_home = (sum_home + LEAGUE_PRIOR_STRENGTH * LEAGUE_PRIOR_HOME) / (
        n + LEAGUE_PRIOR_STRENGTH
    )
    league_away = (sum_away + LEAGUE_PRIOR_STRENGTH * LEAGUE_PRIOR_AWAY) / (
        n + LEAGUE_PRIOR_STRENGTH
    )
    return n, league_home, league_away


def rates_for(
    history: list[dict[str, object]],
    competition_id: str,
    home_team: str,
    away_team: str,
) -> tuple[int, float, float]:
    n, league_home, league_away = league_rates_for(history, competition_id)
    comp_matches = [match for match in history if match["competition_id"] == competition_id]

    teams: dict[str, dict[str, float]] = defaultdict(
        lambda: {"home_for": 0, "home_against": 0, "home_n": 0,
                 "away_for": 0, "away_against": 0, "away_n": 0}
    )
    for match in comp_matches:
        h = teams[team_key(str(match["home_team"]))]
        a = teams[team_key(str(match["away_team"]))]
        hg, ag = int(match["home_goals"]), int(match["away_goals"])
        h["home_for"] += hg
        h["home_against"] += ag
        h["home_n"] += 1
        a["away_for"] += ag
        a["away_against"] += hg
        a["away_n"] += 1

    home = teams[team_key(home_team)]
    away = teams[team_key(away_team)]
    home_attack = (home["home_for"] + TEAM_PRIOR_STRENGTH * league_home) / (
        home["home_n"] + TEAM_PRIOR_STRENGTH
    )
    away_defence = (away["away_against"] + TEAM_PRIOR_STRENGTH * league_home) / (
        away["away_n"] + TEAM_PRIOR_STRENGTH
    )
    away_attack = (away["away_for"] + TEAM_PRIOR_STRENGTH * league_away) / (
        away["away_n"] + TEAM_PRIOR_STRENGTH
    )
    home_defence = (home["home_against"] + TEAM_PRIOR_STRENGTH * league_away) / (
        home["home_n"] + TEAM_PRIOR_STRENGTH
    )
    expected_home = max(0.15, min(5.0, home_attack * away_defence / league_home))
    expected_away = max(0.15, min(5.0, away_attack * home_defence / league_away))
    return n, expected_home, expected_away


def actual_outcome(home_goals: int, away_goals: int) -> str:
    if home_goals > away_goals:
        return "H"
    if home_goals == away_goals:
        return "D"
    return "A"


def score_metrics(
    rows: list[dict[str, str]], prefix: str = ""
) -> dict[str, float | int | None]:
    evaluated = [row for row in rows if row["actual_outcome"]]
    if not evaluated:
        return {
            "matches": 0, "accuracy": None, "log_loss": None,
            "brier_score": None, "home_goals_mae": None, "away_goals_mae": None,
        }
    eps = 1e-15
    losses, briers, correct, home_errors, away_errors = [], [], 0, [], []
    for row in evaluated:
        probabilities = [
            float(row[f"{prefix}prob_home_win"]),
            float(row[f"{prefix}prob_draw"]),
            float(row[f"{prefix}prob_away_win"]),
        ]
        target = {"H": 0, "D": 1, "A": 2}[row["actual_outcome"]]
        losses.append(-math.log(max(eps, probabilities[target])))
        briers.append(sum((p - (1.0 if i == target else 0.0)) ** 2 for i, p in enumerate(probabilities)))
        correct += row[f"{prefix}predicted_outcome"] == row["actual_outcome"]
        home_errors.append(abs(int(row["actual_home_goals"]) - float(row[f"{prefix}expected_home_goals"])))
        away_errors.append(abs(int(row["actual_away_goals"]) - float(row[f"{prefix}expected_away_goals"])))
    count = len(evaluated)
    return {
        "matches": count,
        "accuracy": correct / count,
        "log_loss": sum(losses) / count,
        "brier_score": sum(briers) / count,
        "home_goals_mae": sum(home_errors) / count,
        "away_goals_mae": sum(away_errors) / count,
    }


def metric_delta(
    model: dict[str, float | int | None],
    baseline: dict[str, float | int | None],
) -> dict[str, float | None]:
    """Return score differences; negative means improvement for error metrics."""
    keys = ("accuracy", "log_loss", "brier_score", "home_goals_mae", "away_goals_mae")
    return {
        key: (
            float(model[key]) - float(baseline[key])
            if model.get(key) is not None and baseline.get(key) is not None
            else None
        )
        for key in keys
    }


def run_backtest(
    fixtures_path: Path = DEFAULT_FIXTURES,
    results_path: Path = DEFAULT_RESULTS,
    predictions_path: Path = DEFAULT_PREDICTIONS,
    report_path: Path = DEFAULT_REPORT,
) -> dict:
    fixtures = read_rows(fixtures_path)
    results = read_rows(results_path)
    results_by_id = {row["match_id"]: row for row in results}

    by_comp_and_day: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for fixture in fixtures:
        by_comp_and_day[(fixture["competition_id"], fixture["kickoff_date_local"])].append(fixture)

    history: list[dict[str, object]] = []
    predictions: list[dict[str, str]] = []
    for competition_id, date in sorted(by_comp_and_day):
        day_fixtures = sorted(
            by_comp_and_day[(competition_id, date)],
            key=lambda row: (row["kickoff_time_local"], row["match_id"]),
        )
        # Snapshot history before processing the date. No same-day result can leak
        # into another fixture because source UTC kickoff offsets are unavailable.
        for fixture in day_fixtures:
            prior_count, lambda_home, lambda_away = rates_for(
                history, competition_id, fixture["home_team"], fixture["away_team"]
            )
            _, league_home, league_away = league_rates_for(history, competition_id)
            p_home, p_draw, p_away = outcome_probabilities(lambda_home, lambda_away)
            base_home, base_draw, base_away = outcome_probabilities(league_home, league_away)
            monte_carlo = simulate_match(
                lambda_home, lambda_away, match_id=fixture["match_id"],
                model_id="poisson_model_a", iterations=DEFAULT_ITERATIONS,
            )
            league_monte_carlo = simulate_match(
                league_home, league_away, match_id=fixture["match_id"],
                model_id="league_average_benchmark", iterations=DEFAULT_ITERATIONS,
            )
            mc_probs = {
                "H": float(monte_carlo["prob_home_win"]),
                "D": float(monte_carlo["prob_draw"]),
                "A": float(monte_carlo["prob_away_win"]),
            }
            league_mc_probs = {
                "H": float(league_monte_carlo["prob_home_win"]),
                "D": float(league_monte_carlo["prob_draw"]),
                "A": float(league_monte_carlo["prob_away_win"]),
            }
            probs = {"H": p_home, "D": p_draw, "A": p_away}
            predictions.append({
                "match_id": fixture["match_id"],
                "competition_id": competition_id,
                "season": fixture["season"],
                "kickoff_date_local": date,
                "kickoff_time_local": fixture["kickoff_time_local"],
                "home_team": fixture["home_team"],
                "away_team": fixture["away_team"],
                "prior_matches": str(prior_count),
                "expected_home_goals": f"{lambda_home:.6f}",
                "expected_away_goals": f"{lambda_away:.6f}",
                "prob_home_win": f"{p_home:.8f}",
                "prob_draw": f"{p_draw:.8f}",
                "prob_away_win": f"{p_away:.8f}",
                "predicted_outcome": max(probs, key=probs.get),
                "league_baseline_expected_home_goals": f"{league_home:.6f}",
                "league_baseline_expected_away_goals": f"{league_away:.6f}",
                "league_baseline_prob_home_win": f"{base_home:.8f}",
                "league_baseline_prob_draw": f"{base_draw:.8f}",
                "league_baseline_prob_away_win": f"{base_away:.8f}",
                "league_baseline_predicted_outcome": max(
                    {"H": base_home, "D": base_draw, "A": base_away},
                    key={"H": base_home, "D": base_draw, "A": base_away}.get,
                ),
                "monte_carlo_iterations": DEFAULT_ITERATIONS,
                **{f"mc_{key}": value for key, value in monte_carlo.items() if key != "iterations"},
                "mc_predicted_outcome": max(mc_probs, key=mc_probs.get),
                "league_mc_predicted_outcome": max(league_mc_probs, key=league_mc_probs.get),
                **{
                    f"league_mc_{key}": value for key, value in league_monte_carlo.items()
                    if key not in ("iterations", "prob_btts_yes", "prob_btts_no")
                    and not key.startswith(("prob_over_", "prob_under_", "prob_home_over_", "prob_away_over_"))
                },
                "actual_home_goals": "",
                "actual_away_goals": "",
                "actual_outcome": "",
                "source_url": fixture["source_url"],
                "retrieved_at_utc": fixture["retrieved_at_utc"],
            })
        for fixture in day_fixtures:
            actual = results_by_id.get(fixture["match_id"])
            if actual:
                history.append({
                    "competition_id": competition_id,
                    "home_team": fixture["home_team"],
                    "away_team": fixture["away_team"],
                    "home_goals": int(actual["home_goals"]),
                    "away_goals": int(actual["away_goals"]),
                })

    predictions.sort(key=lambda row: (row["competition_id"], row["kickoff_date_local"],
                                      row["kickoff_time_local"], row["match_id"]))
    # Attach labels only after every forecast has been constructed from pre-date history.
    for row in predictions:
        actual = results_by_id.get(row["match_id"])
        if actual:
            row["actual_home_goals"] = actual["home_goals"]
            row["actual_away_goals"] = actual["away_goals"]
            row["actual_outcome"] = actual_outcome(
                int(actual["home_goals"]), int(actual["away_goals"])
            )
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PREDICTION_FIELDS)
        writer.writeheader()
        writer.writerows(predictions)

    per_competition = {}
    for competition_id in sorted({row["competition_id"] for row in predictions}):
        subset = [row for row in predictions if row["competition_id"] == competition_id]
        team_model = score_metrics(subset)
        league_baseline = score_metrics(subset, prefix="league_baseline_")
        per_competition[competition_id] = {
            "model_a": team_model,
            "league_average_benchmark": league_baseline,
            "delta_model_a_minus_benchmark": metric_delta(team_model, league_baseline),
        }
    overall = score_metrics(predictions)
    league_baseline_overall = score_metrics(predictions, prefix="league_baseline_")
    completed = [row for row in predictions if row["actual_outcome"]]
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": "Model A score-only independent-Poisson baseline",
        "method": (
            "Expanding same-competition history; only matches on earlier source-local "
            "calendar dates are used. All matches on the target date are excluded because "
            "source kickoff UTC offsets are unavailable."
        ),
        "feature_inputs": ["prior full-time home and away goals"],
        "market_odds_used": False,
        "simulation": {
            "method": "Independent Poisson Monte Carlo with deterministic match/model seeds",
            "iterations_per_match_per_model": DEFAULT_ITERATIONS,
            "streams": [
                "team-rate Poisson Model A",
                "league-average benchmark",
                "separate leakage-safe first-half Poisson baseline",
            ],
            "simulated_markets": [
                "full-time 1X2", "full-time totals 0.5-5.5", "BTTS",
                "team goals 0.5-2.5", "most likely exact score",
                "first-half 1X2", "first-half totals 0.5-5.5",
                "first-half BTTS", "first-half team goals", "most likely half-time score",
            ],
            "not_yet_available": ["confirmed pre-match lineup inputs", "point-in-time xG inputs", "timestamped odds"],
        },
        "fixture_predictions": len(predictions),
        "completed_matches_evaluated": len(completed),
        "cold_start_predictions": sum(int(row["prior_matches"]) == 0 for row in predictions),
        "overall": overall,
        "league_average_benchmark": league_baseline_overall,
        "delta_model_a_minus_benchmark": metric_delta(overall, league_baseline_overall),
        "by_competition": per_competition,
        "limitations": [
            "Only the available 2026/27 season-to-date outcomes are used; there is no prior-season warm start.",
            "This is a baseline, not a tuned or validated production model.",
            "No bookmaker odds or confirmed lineups are used.",
            "Same-day matches are excluded from history due to unavailable reliable UTC offsets.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--predictions", type=Path, default=DEFAULT_PREDICTIONS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    print(json.dumps(run_backtest(args.fixtures, args.results, args.predictions, args.report), indent=2))


if __name__ == "__main__":
    main()

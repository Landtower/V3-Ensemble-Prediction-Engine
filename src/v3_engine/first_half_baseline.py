"""Leakage-safe first-half score forecasts from prior half-time results."""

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

FIXTURES = ROOT / "data" / "processed" / "fixtures_2627.csv"
RESULTS = ROOT / "data" / "processed" / "results_2627.csv"
PREDICTIONS = ROOT / "data" / "predictions" / "first_half_walk_forward_2627.csv"
REPORT = ROOT / "data" / "reports" / "first_half_backtest_2627.json"
PRIOR_STRENGTH = 12.0
PRIOR_HOME_HT = 0.67
PRIOR_AWAY_HT = 0.50


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def key(name: str) -> str:
    return " ".join(name.casefold().split())


def outcome(home: int, away: int) -> str:
    return "H" if home > away else "A" if home < away else "D"


def rates_for(history: list[dict], competition: str, home_team: str, away_team: str):
    matches = [m for m in history if m["competition_id"] == competition]
    n = len(matches)
    sum_home = sum(int(m["ht_home"]) for m in matches)
    sum_away = sum(int(m["ht_away"]) for m in matches)
    league_home = (sum_home + PRIOR_STRENGTH * PRIOR_HOME_HT) / (n + PRIOR_STRENGTH)
    league_away = (sum_away + PRIOR_STRENGTH * PRIOR_AWAY_HT) / (n + PRIOR_STRENGTH)
    teams = defaultdict(lambda: {
        "hf": 0.0, "ha": 0.0, "hn": 0.0, "af": 0.0, "aa": 0.0, "an": 0.0,
    })
    for m in matches:
        home = teams[key(m["home_team"])]
        away = teams[key(m["away_team"])]
        hg, ag = int(m["ht_home"]), int(m["ht_away"])
        home["hf"] += hg
        home["ha"] += ag
        home["hn"] += 1
        away["af"] += ag
        away["aa"] += hg
        away["an"] += 1
    h, a = teams[key(home_team)], teams[key(away_team)]
    home_attack = (h["hf"] + PRIOR_STRENGTH * league_home) / (h["hn"] + PRIOR_STRENGTH)
    away_defence = (a["aa"] + PRIOR_STRENGTH * league_home) / (a["an"] + PRIOR_STRENGTH)
    away_attack = (a["af"] + PRIOR_STRENGTH * league_away) / (a["an"] + PRIOR_STRENGTH)
    home_defence = (h["ha"] + PRIOR_STRENGTH * league_away) / (h["hn"] + PRIOR_STRENGTH)
    expected_home = max(0.03, min(3.0, home_attack * away_defence / max(0.05, league_home)))
    expected_away = max(0.03, min(3.0, away_attack * home_defence / max(0.05, league_away)))
    return n, expected_home, expected_away


def main_run(fixtures_path: Path, results_path: Path, predictions_path: Path, report_path: Path):
    fixtures, results = read_csv(fixtures_path), read_csv(results_path)
    results_by_id = {r["match_id"]: r for r in results}
    by_day = defaultdict(list)
    for fixture in fixtures:
        by_day[(fixture["competition_id"], fixture["kickoff_date_local"])].append(fixture)
    history, predictions = [], []
    for (competition, date), day in sorted(by_day.items()):
        for fixture in sorted(day, key=lambda r: (r["kickoff_time_local"], r["match_id"])):
            prior_n, home_rate, away_rate = rates_for(
                history, competition, fixture["home_team"], fixture["away_team"]
            )
            simulation = simulate_match(
                home_rate, away_rate, match_id=fixture["match_id"],
                model_id="first_half_poisson", iterations=DEFAULT_ITERATIONS,
            )
            row = {
                "match_id": fixture["match_id"], "competition_id": competition,
                "kickoff_date_local": date, "kickoff_time_local": fixture["kickoff_time_local"],
                "home_team": fixture["home_team"], "away_team": fixture["away_team"],
                "prior_completed_matches_with_ht": str(prior_n),
                "expected_ht_home_goals": f"{home_rate:.6f}",
                "expected_ht_away_goals": f"{away_rate:.6f}",
                "simulation_iterations": str(DEFAULT_ITERATIONS),
                "actual_ht_home_goals": "", "actual_ht_away_goals": "", "actual_ht_outcome": "",
            }
            row.update({f"ht_mc_{name}": value for name, value in simulation.items()})
            predictions.append(row)
        for fixture in day:
            actual = results_by_id.get(fixture["match_id"])
            if actual and actual.get("half_time_home_goals", "").strip() and actual.get("half_time_away_goals", "").strip():
                history.append({
                    "competition_id": competition, "home_team": fixture["home_team"],
                    "away_team": fixture["away_team"],
                    "ht_home": int(actual["half_time_home_goals"]),
                    "ht_away": int(actual["half_time_away_goals"]),
                })
    predictions.sort(key=lambda r: (r["competition_id"], r["kickoff_date_local"], r["kickoff_time_local"], r["match_id"]))
    for row in predictions:
        actual = results_by_id.get(row["match_id"])
        if actual and actual.get("half_time_home_goals", "").strip() and actual.get("half_time_away_goals", "").strip():
            home, away = int(actual["half_time_home_goals"]), int(actual["half_time_away_goals"])
            row["actual_ht_home_goals"], row["actual_ht_away_goals"] = str(home), str(away)
            row["actual_ht_outcome"] = outcome(home, away)
    fields = list(predictions[0]) if predictions else [
        "match_id", "competition_id", "kickoff_date_local", "home_team", "away_team",
        "prior_completed_matches_with_ht", "expected_ht_home_goals", "expected_ht_away_goals",
        "simulation_iterations", "actual_ht_home_goals", "actual_ht_away_goals", "actual_ht_outcome",
    ]
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(predictions)
    evaluated = [r for r in predictions if r["actual_ht_outcome"]]
    if evaluated:
        eps = 1e-15
        losses, briers, correct, home_abs, away_abs = [], [], 0, [], []
        for row in evaluated:
            probs = [float(row[f"ht_mc_prob_{name}"]) for name in ("home_win", "draw", "away_win")]
            target = {"H": 0, "D": 1, "A": 2}[row["actual_ht_outcome"]]
            losses.append(-math.log(max(eps, probs[target])))
            briers.append(sum((p - (i == target)) ** 2 for i, p in enumerate(probs)))
            correct += max(range(3), key=lambda i: probs[i]) == target
            home_abs.append(abs(int(row["actual_ht_home_goals"]) - float(row["expected_ht_home_goals"])))
            away_abs.append(abs(int(row["actual_ht_away_goals"]) - float(row["expected_ht_away_goals"])))
        n_eval = len(evaluated)
        metrics = {
            "matches": n_eval, "accuracy": correct / n_eval,
            "log_loss": sum(losses) / n_eval, "brier_score": sum(briers) / n_eval,
            "home_goals_mae": sum(home_abs) / n_eval, "away_goals_mae": sum(away_abs) / n_eval,
        }
    else:
        metrics = {"matches": 0, "accuracy": None, "log_loss": None, "brier_score": None,
                   "home_goals_mae": None, "away_goals_mae": None}
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": "Team-shrunk independent Poisson first-half score model",
        "information_cutoff": "Earlier source-local calendar dates only; target-day results excluded.",
        "feature_inputs": ["prior half-time home and away goals"],
        "fixtures_predicted": len(predictions), "matches_evaluated": len(evaluated),
        "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "simulated_markets": ["first-half 1X2", "first-half totals 0.5-5.5", "first-half BTTS",
                              "first-half team goals", "most likely first-half score"],
        "metrics": metrics,
        "limitations": ["Only current 2026/27 half-time results are used; no prior-season warm start.",
                        "This is a first-half baseline, not the final calibrated ensemble."],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    print(json.dumps(main_run(args.fixtures, args.results, args.predictions, args.report), indent=2))


if __name__ == "__main__":
    main()

"""Leakage-safe expanding-window XGBoost and LightGBM goal-rate models."""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from v3_engine.model_a_baseline import DEFAULT_FIXTURES, DEFAULT_RESULTS, actual_outcome, read_rows, team_key
from v3_engine.monte_carlo import DEFAULT_ITERATIONS, simulate_match
from v3_engine.statistical_models import weighted_rates

PREDICTIONS = ROOT / "data" / "predictions" / "ml_model_suite_2627.csv"
REPORT = ROOT / "data" / "reports" / "ml_model_suite_2627.json"
MIN_TRAINING_ROWS = 60
K_FACTOR = 20.0
HOME_ADVANTAGE_ELO = 60.0


def feature_vector(history: list[dict], competition: str, cutoff: date,
                   home: str, away: str, home_elo: float, away_elo: float,
                   competition_index: int) -> list[float]:
    prior_n, home_rate, away_rate = weighted_rates(history, competition, cutoff, home, away)
    return [
        float(competition_index), float(prior_n), home_rate, away_rate,
        home_elo, away_elo, home_elo - away_elo,
    ]


def market_rows(predictions: list[dict]) -> dict:
    evaluated = [r for r in predictions if r["actual_outcome"]]
    if not evaluated:
        return {"matches": 0, "accuracy": None, "log_loss": None, "brier_score": None}
    loss = brier = 0.0
    correct = 0
    for row in evaluated:
        probs = [float(row[k]) for k in ("prob_home_win", "prob_draw", "prob_away_win")]
        target = {"H": 0, "D": 1, "A": 2}[row["actual_outcome"]]
        loss -= math.log(max(1e-15, probs[target]))
        brier += sum((p - (i == target)) ** 2 for i, p in enumerate(probs))
        correct += max(range(3), key=lambda i: probs[i]) == target
    n = len(evaluated)
    return {"matches": n, "accuracy": correct / n, "log_loss": loss / n, "brier_score": brier / n}


def run(fixtures_path: Path = DEFAULT_FIXTURES, results_path: Path = DEFAULT_RESULTS,
        predictions_path: Path = PREDICTIONS, report_path: Path = REPORT) -> dict:
    fixtures, results = read_rows(fixtures_path), read_rows(results_path)
    result_by_id = {r["match_id"]: r for r in results}
    groups = defaultdict(list)
    competitions = sorted({f["competition_id"] for f in fixtures})
    comp_index = {name: i for i, name in enumerate(competitions)}
    for f in fixtures:
        groups[f["kickoff_date_local"]].append(f)

    history: list[dict] = []
    training_x, training_home, training_away = [], [], []
    elo = defaultdict(lambda: 1500.0)
    predictions = []
    cold_start_rows = 0
    for day, day_fixtures in sorted(groups.items()):
        cutoff = date.fromisoformat(day)
        features_by_id = {}
        for f in sorted(day_fixtures, key=lambda r: (r["competition_id"], r["kickoff_time_local"], r["match_id"])):
            competition = f["competition_id"]
            home_key = (competition, team_key(f["home_team"]))
            away_key = (competition, team_key(f["away_team"]))
            features_by_id[f["match_id"]] = feature_vector(
                history, competition, cutoff, f["home_team"], f["away_team"],
                elo[home_key], elo[away_key], comp_index[competition],
            )

        trained = len(training_x) >= MIN_TRAINING_ROWS
        if trained:
            xgb_home = xgb.XGBRegressor(
                n_estimators=80, max_depth=3, learning_rate=0.04, subsample=0.85,
                colsample_bytree=0.9, objective="reg:squarederror", n_jobs=2,
                random_state=31415, verbosity=0,
            )
            xgb_away = xgb.XGBRegressor(
                n_estimators=80, max_depth=3, learning_rate=0.04, subsample=0.85,
                colsample_bytree=0.9, objective="reg:squarederror", n_jobs=2,
                random_state=27182, verbosity=0,
            )
            lgb_home = lgb.LGBMRegressor(
                n_estimators=80, max_depth=3, learning_rate=0.04, verbosity=-1,
                n_jobs=2, random_state=31415,
            )
            lgb_away = lgb.LGBMRegressor(
                n_estimators=80, max_depth=3, learning_rate=0.04, verbosity=-1,
                n_jobs=2, random_state=27182,
            )
            x_train = np.asarray(training_x, dtype=float)
            xgb_home.fit(x_train, np.asarray(training_home, dtype=float))
            xgb_away.fit(x_train, np.asarray(training_away, dtype=float))
            lgb_home.fit(x_train, np.asarray(training_home, dtype=float))
            lgb_away.fit(x_train, np.asarray(training_away, dtype=float))

        for f in sorted(day_fixtures, key=lambda r: (r["competition_id"], r["kickoff_time_local"], r["match_id"])):
            competition = f["competition_id"]
            features = features_by_id[f["match_id"]]
            _, fallback_home, fallback_away = weighted_rates(
                history, competition, cutoff, f["home_team"], f["away_team"]
            )
            if trained:
                xgb_rates = (
                    max(0.15, min(5.0, float(xgb_home.predict(np.asarray(features, dtype=float).reshape(1, -1))[0]))),
                    max(0.15, min(5.0, float(xgb_away.predict(np.asarray(features, dtype=float).reshape(1, -1))[0]))),
                )
                lgb_rates = (
                    max(0.15, min(5.0, float(lgb_home.predict(np.asarray(features, dtype=float).reshape(1, -1))[0]))),
                    max(0.15, min(5.0, float(lgb_away.predict(np.asarray(features, dtype=float).reshape(1, -1))[0]))),
                )
            else:
                xgb_rates = (fallback_home, fallback_away)
                lgb_rates = (fallback_home, fallback_away)
                cold_start_rows += 2

            for model, rates in (("xgboost", xgb_rates), ("lightgbm", lgb_rates)):
                sim = simulate_match(
                    rates[0], rates[1], match_id=f["match_id"], model_id=model,
                    iterations=DEFAULT_ITERATIONS,
                )
                row = {
                    "model": model, "match_id": f["match_id"], "competition_id": competition,
                    "kickoff_date_local": day, "home_team": f["home_team"], "away_team": f["away_team"],
                    "prior_training_matches": len(training_x), "fit_status": "trained" if trained else "cold_start_poisson_fallback",
                    "expected_home_goals": f"{rates[0]:.6f}", "expected_away_goals": f"{rates[1]:.6f}",
                    "simulation_iterations": str(DEFAULT_ITERATIONS),
                    "actual_home_goals": "", "actual_away_goals": "", "actual_outcome": "",
                }
                row.update(sim)
                predictions.append(row)

        # Freeze every target-day forecast before appending any outcomes from this date.
        for f in day_fixtures:
            competition = f["competition_id"]
            actual = result_by_id.get(f["match_id"])
            if not actual or not actual.get("home_goals", "").strip() or not actual.get("away_goals", "").strip():
                continue
            hg, ag = int(actual["home_goals"]), int(actual["away_goals"])
            training_x.append(features_by_id[f["match_id"]])
            training_home.append(hg)
            training_away.append(ag)
            history.append({
                "competition_id": competition, "match_date": day,
                "home_team": f["home_team"], "away_team": f["away_team"],
                "home_goals": hg, "away_goals": ag,
            })
            hkey, akey = (competition, team_key(f["home_team"])), (competition, team_key(f["away_team"]))
            expected_home = 1 / (1 + 10 ** (-(elo[hkey] - elo[akey] + HOME_ADVANTAGE_ELO) / 400))
            actual_home = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
            elo[hkey] += K_FACTOR * (actual_home - expected_home)
            elo[akey] -= K_FACTOR * (actual_home - expected_home)

    for row in predictions:
        actual = result_by_id.get(row["match_id"], {})
        hg, ag = actual.get("home_goals", ""), actual.get("away_goals", "")
        if hg and ag:
            row["actual_home_goals"], row["actual_away_goals"] = hg, ag
            row["actual_outcome"] = actual_outcome(int(hg), int(ag))
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(predictions[0]) if predictions else ["model", "match_id", "competition_id"]
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(predictions)
    models = {}
    for model in ("xgboost", "lightgbm"):
        subset = [r for r in predictions if r["model"] == model]
        models[model] = {"predictions": len(subset), **market_rows(subset)}
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "information_cutoff": "Earlier source-local calendar dates only; target-day results excluded.",
        "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "minimum_training_matches": MIN_TRAINING_ROWS, "available_prior_match_rows": len(training_x),
        "cold_start_fallback_rows": cold_start_rows, "models": models,
        "feature_inputs": ["competition", "prior full-time goals", "time-decayed expected goals", "pre-match Elo"],
        "limitations": [
            "Current-season results are the only supervised score-training labels.",
            "Cold-start forecasts use the time-decayed Poisson rate until 60 settled prior matches exist.",
            "No odds, lineup, xG or player-availability features are used in these tree models.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    report = run(args.fixtures, args.results, args.predictions, args.report)
    print(json.dumps({"models": report["models"], "fallback_rows": report["cold_start_fallback_rows"]}, indent=2))


if __name__ == "__main__":
    main()

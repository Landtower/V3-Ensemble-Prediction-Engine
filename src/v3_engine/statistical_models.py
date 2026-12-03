"""Leakage-safe alternative full-time score models with per-match Monte Carlo outputs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from v3_engine.model_a_baseline import (
    DEFAULT_FIXTURES, DEFAULT_RESULTS, MAX_GOALS, actual_outcome, poisson_probabilities,
    read_rows, team_key,
)
from v3_engine.monte_carlo import DEFAULT_ITERATIONS, TOTAL_LINES, TEAM_GOAL_LINES

PREDICTIONS = ROOT / "data" / "predictions" / "statistical_model_suite_2627.csv"
REPORT = ROOT / "data" / "reports" / "statistical_model_suite_2627.json"
HALF_LIFE_DAYS = 365.0
DIXON_COLES_RHO = -0.08


def weighted_rates(history: list[dict], competition: str, cutoff: date,
                   home_name: str, away_name: str) -> tuple[int, float, float]:
    matches = []
    for row in history:
        if row["competition_id"] != competition:
            continue
        played = date.fromisoformat(str(row["match_date"]))
        if played >= cutoff:
            continue
        age = (cutoff - played).days
        weight = math.exp(-math.log(2.0) * age / HALF_LIFE_DAYS)
        matches.append((row, weight))
    if not matches:
        return 0, 1.45, 1.15
    total_w = sum(w for _, w in matches)
    league_home = sum(int(m["home_goals"]) * w for m, w in matches) / total_w
    league_away = sum(int(m["away_goals"]) * w for m, w in matches) / total_w
    league_home, league_away = max(0.15, league_home), max(0.15, league_away)
    teams = defaultdict(lambda: {"hf":0.0,"ha":0.0,"hw":0.0,"af":0.0,"aa":0.0,"aw":0.0})
    for row, weight in matches:
        h = teams[team_key(row["home_team"])]
        a = teams[team_key(row["away_team"])]
        hg, ag = int(row["home_goals"]), int(row["away_goals"])
        h["hf"] += hg * weight; h["ha"] += ag * weight; h["hw"] += weight
        a["af"] += ag * weight; a["aa"] += hg * weight; a["aw"] += weight
    h, a = teams[team_key(home_name)], teams[team_key(away_name)]
    prior = 5.0
    ha = (h["hf"] + prior * league_home) / (h["hw"] + prior)
    ad = (a["aa"] + prior * league_home) / (a["aw"] + prior)
    aa = (a["af"] + prior * league_away) / (a["aw"] + prior)
    hd = (h["ha"] + prior * league_away) / (h["hw"] + prior)
    return len(matches), max(0.15, min(5.0, ha * ad / league_home)), max(0.15, min(5.0, aa * hd / league_away))


def stable_rng(model: str, match_id: str) -> np.random.Generator:
    seed = int.from_bytes(hashlib.sha256(f"{model}:{match_id}".encode()).digest()[:8], "big")
    return np.random.default_rng(seed)


def summarize(home: np.ndarray, away: np.ndarray) -> dict:
    total = home + away
    base = int(max(home.max(initial=0), away.max(initial=0))) + 1
    counts = np.bincount(home * base + away, minlength=base * base)
    modal = int(np.argmax(counts))
    mh, ma = divmod(modal, base)
    result = {
        "iterations": int(home.size),
        "prob_home_win": float((home > away).mean()),
        "prob_draw": float((home == away).mean()),
        "prob_away_win": float((home < away).mean()),
        "prob_btts_yes": float(((home > 0) & (away > 0)).mean()),\n        "prob_btts_no": float(((home == 0) | (away == 0)).mean()),
        "most_likely_score": f"{mh}-{ma}",
        "most_likely_score_probability": float(counts[modal] / home.size),
    }
    for line in TOTAL_LINES:
        k = str(line).replace(".", "_")
        result[f"prob_over_{k}"] = float((total > line).mean())
        result[f"prob_under_{k}"] = float((total < line).mean())
    for side, goals in (("home", home), ("away", away)):
        for line in TEAM_GOAL_LINES:
            k = str(line).replace(".", "_")
            result[f"prob_{side}_over_{k}"] = float((goals > line).mean())
    return result


def dixon_coles(home_rate: float, away_rate: float, rng: np.random.Generator,
                iterations: int) -> tuple[np.ndarray, np.ndarray]:
    hp, ap = poisson_probabilities(home_rate), poisson_probabilities(away_rate)
    matrix = np.outer(hp, ap)
    for h in range(2):
        for a in range(2):
            if (h, a) == (0, 0):
                tau = 1.0 - home_rate * away_rate * DIXON_COLES_RHO
            elif (h, a) == (0, 1):
                tau = 1.0 + home_rate * DIXON_COLES_RHO
            elif (h, a) == (1, 0):
                tau = 1.0 + away_rate * DIXON_COLES_RHO
            else:
                tau = 1.0 - DIXON_COLES_RHO
            matrix[h, a] *= max(1e-9, tau)
    flat = matrix.ravel()
    flat /= flat.sum()
    picks = rng.choice(flat.size, size=iterations, p=flat)
    return picks // len(ap), picks % len(ap)


def bivariate_poisson(home_rate: float, away_rate: float, rng: np.random.Generator,
                      iterations: int) -> tuple[np.ndarray, np.ndarray]:
    shared = min(0.15, home_rate * 0.15, away_rate * 0.15)
    home_private = rng.poisson(max(0.01, home_rate - shared), size=iterations)
    away_private = rng.poisson(max(0.01, away_rate - shared), size=iterations)
    common = rng.poisson(shared, size=iterations)
    return home_private + common, away_private + common


def bayesian_predictive(home_rate: float, away_rate: float, rng: np.random.Generator,
                        iterations: int) -> tuple[np.ndarray, np.ndarray]:
    # Gamma-Poisson posterior predictive: rates themselves vary across simulations.
    prior_strength = 8.0
    home_lambda = rng.gamma(shape=max(0.1, home_rate * prior_strength), scale=1 / prior_strength, size=iterations)
    away_lambda = rng.gamma(shape=max(0.1, away_rate * prior_strength), scale=1 / prior_strength, size=iterations)
    return rng.poisson(home_lambda), rng.poisson(away_lambda)


def metrics(rows: list[dict]) -> dict:
    evaluated = [r for r in rows if r["actual_outcome"]]
    if not evaluated:
        return {"matches": 0, "accuracy": None, "log_loss": None, "brier_score": None}
    loss = brier = 0.0
    correct = 0
    for row in evaluated:
        p = [float(row[k]) for k in ("prob_home_win", "prob_draw", "prob_away_win")]
        target = {"H": 0, "D": 1, "A": 2}[row["actual_outcome"]]
        loss -= math.log(max(1e-15, p[target]))
        brier += sum((x - (i == target)) ** 2 for i, x in enumerate(p))
        correct += max(range(3), key=lambda i: p[i]) == target
    n = len(evaluated)
    return {"matches": n, "accuracy": correct / n, "log_loss": loss / n, "brier_score": brier / n}


def run(fixtures_path: Path = DEFAULT_FIXTURES, results_path: Path = DEFAULT_RESULTS,
        predictions_path: Path = PREDICTIONS, report_path: Path = REPORT) -> dict:
    fixtures, results = read_rows(fixtures_path), read_rows(results_path)
    results_by_id = {r["match_id"]: r for r in results}
    groups = defaultdict(list)
    for f in fixtures:
        groups[(f["competition_id"], f["kickoff_date_local"])].append(f)

    history: list[dict] = []
    predictions: list[dict] = []
    elo: dict[tuple[str, str], float] = defaultdict(lambda: 1500.0)
    for (competition, day), day_fixtures in sorted(groups.items()):
        cutoff = date.fromisoformat(day)
        # Snapshot Elo before all same-day matches.
        for f in sorted(day_fixtures, key=lambda r: (r["kickoff_time_local"], r["match_id"])):
            _, h_rate, a_rate = weighted_rates(history, competition, cutoff, f["home_team"], f["away_team"])
            h_elo = elo[(competition, team_key(f["home_team"]))]
            a_elo = elo[(competition, team_key(f["away_team"]))]
            elo_mult = 10 ** ((h_elo - a_elo) / 1600.0)
            elo_home = max(0.15, min(5.0, h_rate * (elo_mult ** 0.18)))
            elo_away = max(0.15, min(5.0, a_rate * (elo_mult ** -0.18)))
            variants = {
                "time_decayed_poisson": (h_rate, a_rate),
                "elo_adjusted_poisson": (elo_home, elo_away),
                "dixon_coles": (h_rate, a_rate),
                "bivariate_poisson": (h_rate, a_rate),
                "bayesian_gamma_poisson": (h_rate, a_rate),
            }
            for model, (rh, ra) in variants.items():
                rng = stable_rng(model, f["match_id"])
                if model == "dixon_coles":
                    sh, sa = dixon_coles(rh, ra, rng, DEFAULT_ITERATIONS)
                elif model == "bivariate_poisson":
                    sh, sa = bivariate_poisson(rh, ra, rng, DEFAULT_ITERATIONS)
                elif model == "bayesian_gamma_poisson":
                    sh, sa = bayesian_predictive(rh, ra, rng, DEFAULT_ITERATIONS)
                else:
                    sh, sa = rng.poisson(rh, DEFAULT_ITERATIONS), rng.poisson(ra, DEFAULT_ITERATIONS)
                sim = summarize(sh, sa)
                out = {
                    "model": model, "match_id": f["match_id"], "competition_id": competition,
                    "kickoff_date_local": day, "home_team": f["home_team"], "away_team": f["away_team"],
                    "prior_matches": str(sum(m["competition_id"] == competition for m in history)),
                    "expected_home_goals": f"{rh:.6f}", "expected_away_goals": f"{ra:.6f}",
                    "simulation_iterations": str(DEFAULT_ITERATIONS), "actual_outcome": "",
                    "actual_home_goals": "", "actual_away_goals": "",
                }
                out.update(sim)
                predictions.append(out)
        # Append only fully scored matches, and only after all predictions on the date exist.
        for f in day_fixtures:
            result = results_by_id.get(f["match_id"])
            if not result or not result.get("home_goals", "").strip() or not result.get("away_goals", "").strip():
                continue
            hg, ag = int(result["home_goals"]), int(result["away_goals"])
            history.append({"competition_id": competition, "match_date": day,
                            "home_team": f["home_team"], "away_team": f["away_team"],
                            "home_goals": hg, "away_goals": ag})
            key_h, key_a = (competition, team_key(f["home_team"])), (competition, team_key(f["away_team"]))
            expected = 1.0 / (1.0 + 10 ** (-(elo[key_h] - elo[key_a] + 60) / 400.0))
            actual = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
            elo[key_h] += 20.0 * (actual - expected)
            elo[key_a] -= 20.0 * (actual - expected)

    # Join actuals only after the expanding walk-forward simulation has finished.
    for row in predictions:
        actual = results_by_id.get(row["match_id"], {})
        hg, ag = actual.get("home_goals", ""), actual.get("away_goals", "")
        if hg and ag:
            row["actual_home_goals"], row["actual_away_goals"] = hg, ag
            row["actual_outcome"] = actual_outcome(int(hg), int(ag))
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    if predictions:
        fields = list(predictions[0])
    else:
        fields = ["model", "match_id", "competition_id", "kickoff_date_local", "home_team", "away_team"]
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(predictions)
    by_model = {}
    for model in sorted({r["model"] for r in predictions}):
        rows = [r for r in predictions if r["model"] == model]
        by_model[model] = {"predictions": len(rows), **metrics(rows)}
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "information_cutoff": "Earlier source-local calendar dates only; target-day results excluded.",
        "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "models": by_model, "prediction_rows": len(predictions),
        "markets": ["1X2", "total goals 0.5-5.5", "BTTS", "team goals 0.5-2.5", "most likely score"],
        "limitations": [
            "Elo uses a transparent fixed K-factor and is not yet optimized.",
            "Dixon-Coles rho is a documented fixed prior and is not yet fitted.",
            "Player availability and lineup timing are unavailable and are not inferred.",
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
    print(json.dumps({"prediction_rows": report["prediction_rows"], "models": report["models"]}, indent=2))


if __name__ == "__main__":
    main()

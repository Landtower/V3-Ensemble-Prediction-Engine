"""Chronological model stacking, calibration, bootstrap and scenario reporting."""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PREDICTIONS = ROOT / "data" / "predictions" / "ensemble_v3_1_2627.csv"
SCENARIOS = ROOT / "data" / "reports" / "ensemble_scenarios_2627.csv"
REPORT = ROOT / "data" / "reports" / "ensemble_validation_2627.json"
ITERATIONS = 100_000
MODEL_NAMES = (
    "model_a_poisson", "xg_skellam", "time_decayed_poisson", "elo_adjusted_poisson",
    "dixon_coles", "bivariate_poisson", "bayesian_gamma_poisson", "xgboost", "lightgbm", "player_effect", "market_odds",
)
FILES = {
    "model_a_poisson": ("data/predictions/model_a_walk_forward_2627.csv", ""),
    "xg_skellam": ("data/predictions/xg_skellam_2627.csv", ""),
    "time_decayed_poisson": ("data/predictions/statistical_model_suite_2627.csv", "time_decayed_poisson"),
    "elo_adjusted_poisson": ("data/predictions/statistical_model_suite_2627.csv", "elo_adjusted_poisson"),
    "dixon_coles": ("data/predictions/statistical_model_suite_2627.csv", "dixon_coles"),
    "bivariate_poisson": ("data/predictions/statistical_model_suite_2627.csv", "bivariate_poisson"),
    "bayesian_gamma_poisson": ("data/predictions/statistical_model_suite_2627.csv", "bayesian_gamma_poisson"),
    "xgboost": ("data/predictions/ml_model_suite_2627.csv", "xgboost"),
    "lightgbm": ("data/predictions/ml_model_suite_2627.csv", "lightgbm"),
    "player_effect": ("data/predictions/player_effect_2627.csv", "player_effect"),
    "market_odds": ("data/predictions/market_odds_2627.csv", "market_odds"),
}
OUTCOME = {"H": 0, "D": 1, "A": 2}


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def probability(row: dict[str, str], key: str) -> float:
    value = row.get("mc_" + key) or row.get(key) or "0"
    return float(value)


def simplex(values: np.ndarray) -> np.ndarray:
    """Euclidean projection onto the probability simplex."""
    ordered = np.sort(values)[::-1]
    cssv = np.cumsum(ordered) - 1
    candidates = np.nonzero(ordered - cssv / np.arange(1, len(values) + 1) > 0)[0]
    theta = cssv[candidates[-1]] / (candidates[-1] + 1) if len(candidates) else 0.0
    return np.maximum(values - theta, 0.0)


def compatible_training_rows(history: list[tuple[tuple[str, ...], np.ndarray, int]],
                            model_names: list[str]) -> list[tuple[np.ndarray, int]]:
    """Select past rows that contain the same eligible model set as the target."""
    selected = []
    for prior_names, probabilities, label in history:
        if all(name in prior_names for name in model_names):
            indices = [prior_names.index(name) for name in model_names]
            selected.append((probabilities[indices], label))
    return selected


def optimize_weights(rows: list[tuple[np.ndarray, int]], count: int) -> np.ndarray:
    """Fit stacking weights using only already-settled chronological forecasts."""
    w = np.full(count, 1.0 / count)
    if len(rows) < 30:
        return w
    matrix = np.stack([r[0] for r in rows])
    labels = np.array([r[1] for r in rows], dtype=int)
    step = 0.25
    for _ in range(180):
        mixed = np.einsum("m,nmk->nk", w, matrix)
        chosen = np.clip(mixed[np.arange(len(labels)), labels], 1e-8, 1.0)
        grad = np.zeros(count)
        for m in range(count):
            grad[m] = -np.mean(matrix[np.arange(len(labels)), m, labels] / chosen)
        w = simplex(w - step * grad)
        step *= 0.995
    return w


def temperature_scale(p: np.ndarray, temperature: float) -> np.ndarray:
    z = np.log(np.clip(p, 1e-8, 1.0)) / temperature
    z -= z.max(axis=-1, keepdims=True)
    q = np.exp(z)
    return q / q.sum(axis=-1, keepdims=True)


def choose_temperature(rows: list[tuple[np.ndarray, int]]) -> float:
    if len(rows) < 30:
        return 1.0
    matrix = np.stack([r[0] for r in rows])
    y = np.array([r[1] for r in rows])
    candidates = [0.60 + i * 0.025 for i in range(49)]
    scores = []
    for t in candidates:
        q = temperature_scale(matrix, t)
        scores.append(float(-np.log(np.clip(q[np.arange(len(y)), y], 1e-8, 1)).mean()))
    return candidates[int(np.argmin(scores))]


def poisson_score_summary(home_rate: float, away_rate: float, max_goals: int = 30) -> dict:
    """Deterministic score-grid markets for rate sensitivity (separate from MC forecasts)."""
    def pmf(rate: float) -> np.ndarray:
        values = [math.exp(-max(0.0, rate))]
        for goals in range(1, max_goals + 1):
            values.append(values[-1] * max(0.0, rate) / goals)
        result = np.asarray(values, dtype=float)
        return result / result.sum()

    home_p, away_p = pmf(home_rate), pmf(away_rate)
    grid = np.outer(home_p, away_p)
    total = np.convolve(home_p, away_p)
    result = {
        "prob_home_win": float(np.tril(grid, k=-1).sum()),
        "prob_draw": float(np.trace(grid)),
        "prob_away_win": float(np.triu(grid, k=1).sum()),
        "prob_btts_yes": float(grid[1:, 1:].sum()),
    }
    for line in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        index = int(line + 0.5)
        result[f"prob_over_{str(line).replace('.', '_')}"] = float(total[index:].sum())
        result[f"prob_under_{str(line).replace('.', '_')}"] = float(total[:index].sum())
    for side, probabilities in (("home", home_p), ("away", away_p)):
        for line in (0.5, 1.5, 2.5):
            index = int(line + 0.5)
            result[f"prob_{side}_over_{str(line).replace('.', '_')}"] = float(probabilities[index:].sum())
    flat = int(np.argmax(grid))
    home_score, away_score = np.unravel_index(flat, grid.shape)
    result["most_likely_score"] = f"{home_score}-{away_score}"
    result["most_likely_score_probability"] = float(grid[home_score, away_score])
    return result


def bootstrap_metrics(rows: list[tuple[np.ndarray, int]], seed: int = 1031, reps: int = 1000) -> dict:
    if not rows:
        return {"resamples": 0}
    rng = random.Random(seed)
    scores = []
    for _ in range(reps):
        sample = [rows[rng.randrange(len(rows))] for _ in range(len(rows))]
        pred = np.stack([r[0] for r in sample])
        y = np.array([r[1] for r in sample])
        brier = float(np.mean(np.sum((pred - np.eye(3)[y]) ** 2, axis=1)))
        logloss = float(-np.log(np.clip(pred[np.arange(len(y)), y], 1e-8, 1)).mean())
        scores.append((brier, logloss))
    a = np.asarray(scores)
    return {
        "resamples": reps,
        "brier_95pct": [float(x) for x in np.quantile(a[:, 0], [0.025, 0.975])],
        "log_loss_95pct": [float(x) for x in np.quantile(a[:, 1], [0.025, 0.975])],
    }


def prediction_fieldnames(rows: list[dict]) -> list[str]:
    """Keep optional stream metadata even when it occurs after the first fixture."""
    return list(dict.fromkeys(key for row in rows for key in row))


def run(predictions_path: Path = PREDICTIONS, scenarios_path: Path = SCENARIOS,
        report_path: Path = REPORT) -> dict:
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from v3_engine.monte_carlo import simulate_match

    by_model: dict[str, dict[str, dict[str, str]]] = {}
    metadata: dict[str, dict[str, str]] = {}
    for name, (rel, filter_model) in FILES.items():
        for row in load_rows(ROOT / rel):
            if filter_model and row.get("model") != filter_model:
                continue
            if name == "player_effect" and row.get("player_effect_available", "").casefold() != "true":
                continue
            by_model.setdefault(row["match_id"], {})[name] = row
            metadata.setdefault(row["match_id"], row)
    # The first-half table is independently generated from earlier completed HT scores.
    first_half = {r["match_id"]: r for r in load_rows(ROOT / "data/predictions/first_half_walk_forward_2627.csv")}
    days: dict[str, list[str]] = defaultdict(list)
    for match_id, meta in metadata.items():
        days[meta["kickoff_date_local"]].append(match_id)

    history: list[tuple[np.ndarray, int]] = []
    calibrated_history: list[tuple[np.ndarray, int]] = []
    output, scenario_rows = [], []
    for day in sorted(days):
        temp = choose_temperature(calibrated_history)
        todays = []
        for match_id in sorted(days[day]):
            rows = by_model[match_id]
            available = [m for m in MODEL_NAMES if m in rows]
            if not available:
                continue
            training_rows = compatible_training_rows(history, available)
            weights = optimize_weights(training_rows, len(available))
            model_probs = np.array([
                [probability(rows[m], "prob_home_win"), probability(rows[m], "prob_draw"),
                 probability(rows[m], "prob_away_win")] for m in available
            ], dtype=float)
            model_probs = np.maximum(model_probs, 1e-8)
            model_probs /= model_probs.sum(axis=1, keepdims=True)
            raw = weights @ model_probs
            calibrated = temperature_scale(raw[None, :], temp)[0]
            rates_h = np.array([float(rows[m]["expected_home_goals"]) for m in available])
            rates_a = np.array([float(rows[m]["expected_away_goals"]) for m in available])
            lam_h, lam_a = float(weights @ rates_h), float(weights @ rates_a)
            sim = simulate_match(lam_h, lam_a, match_id=match_id, model_id="ensemble_v3_1",
                                 iterations=ITERATIONS, include_top_scores=True)
            out = dict(metadata[match_id])
            out.update({
                "model": "ensemble_v3_1", "stacking_models": "|".join(available),
                "weight_training_matches": len(training_rows), "model_weights": "|".join(f"{x:.6f}" for x in weights),
                "calibration_temperature": f"{temp:.4f}", "expected_home_goals": f"{lam_h:.6f}",
                "expected_away_goals": f"{lam_a:.6f}", "simulation_iterations": ITERATIONS,
                "raw_prob_home_win": f"{raw[0]:.8f}", "raw_prob_draw": f"{raw[1]:.8f}",
                "raw_prob_away_win": f"{raw[2]:.8f}", "prob_home_win": f"{calibrated[0]:.8f}",
                "prob_draw": f"{calibrated[1]:.8f}", "prob_away_win": f"{calibrated[2]:.8f}",
                "predicted_outcome": ("H", "D", "A")[int(np.argmax(calibrated))],
                "actual_outcome": metadata[match_id].get("actual_outcome", ""),
            })
            for key in list(out):
                if key.startswith("mc_"):
                    del out[key]
            out.update({k: v for k, v in sim.items() if k not in {"prob_home_win", "prob_draw", "prob_away_win"}})
            out.update({
                "mc_prob_home_win": sim["prob_home_win"],
                "mc_prob_draw": sim["prob_draw"],
                "mc_prob_away_win": sim["prob_away_win"],
            })
            ht = first_half.get(match_id, {})
            for key in ("expected_ht_home_goals", "expected_ht_away_goals", "ht_mc_prob_home_win",
                        "ht_mc_prob_draw", "ht_mc_prob_away_win", "ht_mc_most_likely_score"):
                out[key] = ht.get(key, "")
            output.append(out)
            todays.append((tuple(available), model_probs, match_id))

            # Deterministic score-grid sensitivity to plausible goal-rate perturbations.
            base_scenario = poisson_score_summary(lam_h, lam_a)
            stresses = (
                ("overall_attack_minus_20pct", .8, .8),
                ("overall_attack_plus_20pct", 1.2, 1.2),
                ("home_attack_minus_10pct", .9, 1.0),
                ("home_attack_plus_10pct", 1.1, 1.0),
                ("away_attack_minus_10pct", 1.0, .9),
                ("away_attack_plus_10pct", 1.0, 1.1),
                ("both_attacks_minus_10pct", .9, .9),
                ("both_attacks_plus_10pct", 1.1, 1.1),
            )
            market_keys = [
                "prob_home_win", "prob_draw", "prob_away_win", "prob_btts_yes",
                "prob_over_2_5", "prob_under_2_5", "prob_home_over_1_5",
                "prob_away_over_1_5", "most_likely_score_probability",
            ]
            for label, fh, fa in stresses:
                scenario = poisson_score_summary(lam_h * fh, lam_a * fa)
                row = {
                    "match_id": match_id, "kickoff_date_local": day, "scenario": label,
                    "stacking_models": "|".join(available),
                    "expected_home_goals": f"{lam_h * fh:.6f}", "expected_away_goals": f"{lam_a * fa:.6f}",
                    "home_goal_delta": f"{lam_h * (fh - 1):.6f}", "away_goal_delta": f"{lam_a * (fa - 1):.6f}",
                    "most_likely_score": scenario["most_likely_score"],
                    "source": "counterfactual rate stress; deterministic independent-Poisson score grid",
                }
                for key, value in scenario.items():
                    row[key] = f"{value:.8f}" if isinstance(value, float) else value
                for key in market_keys:
                    row[f"delta_{key}"] = f"{scenario[key] - base_scenario[key]:.8f}"
                scenario_rows.append(row)
        # Add settled outcomes only after every forecast on this local date was frozen.
        for available, model_probs, match_id in todays:
            row = next(r for r in reversed(output) if r["match_id"] == match_id)
            label = row.get("actual_outcome", "")
            if label in OUTCOME:
                history.append((available, model_probs, OUTCOME[label]))
                calibrated_history.append((np.array([float(row["raw_prob_home_win"]), float(row["raw_prob_draw"]),
                                                      float(row["raw_prob_away_win"])]), OUTCOME[label]))

    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    if output:
        with predictions_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=prediction_fieldnames(output))
            writer.writeheader()
            writer.writerows(output)
    scenarios_path.parent.mkdir(parents=True, exist_ok=True)
    with scenarios_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(scenario_rows[0]) if scenario_rows else ["match_id", "scenario"])
        writer.writeheader()
        writer.writerows(scenario_rows)
    settled = []
    for row in output:
        label = row.get("actual_outcome", "")
        if label in OUTCOME:
            settled.append((np.array([float(row["prob_home_win"]), float(row["prob_draw"]),
                                      float(row["prob_away_win"])]), OUTCOME[label]))
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "prediction_rows": len(output), "settled_rows": len(settled),
        "models": list(MODEL_NAMES), "simulations_per_match": ITERATIONS,
        "model_coverage": "Model availability is fixture-specific; xG is limited to the five competitions with licensed historical xG coverage.",
        "stacking": "chronological simplex-weighted probability and expected-goal blend; each fixture uses every available base model; minimum 30 compatible earlier settled matches else equal weights",
        "calibration": "temperature scaling fit only to earlier dates' out-of-sample ensemble predictions; minimum 30 else identity",
        "markets": ["1X2", "over/under goals", "BTTS", "correct score", "first half", "team goals"],
        "bootstrap": bootstrap_metrics(settled),
        "sensitivity_analysis": "Eight deterministic independent-Poisson score-grid perturbations per fixture (overall ±20%, home/away ±10%); each row reports 1X2, totals, BTTS, team goals, correct score, and deltas from baseline rates.",
        "limitations": ["Player and market-odds models are included only where their point-in-time sources qualify; current coverage is reported in the dedicated source reports.",
                        "Base-model probabilities and score rates are averaged; independent model dependence is not explicitly modeled."],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--scenarios", type=Path, default=SCENARIOS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    report = run(args.predictions, args.scenarios, args.report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

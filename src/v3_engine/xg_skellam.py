"""Leakage-safe xG/Skellam forecasts using the pinned OpenPlay history.

OpenPlay xG is carried forward from prior seasons with exponential time decay. Any
same-day fixture is excluded because exact kickoff offsets are unavailable.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from v3_engine.monte_carlo import DEFAULT_ITERATIONS, simulate_match

FIXTURES = ROOT / "data" / "processed" / "fixtures_2627.csv"
RESULTS = ROOT / "data" / "processed" / "results_2627.csv"
XG_HISTORY = ROOT / "data" / "processed" / "openplay_xg_history.csv"
PREDICTIONS = ROOT / "data" / "predictions" / "xg_skellam_2627.csv"
REPORT = ROOT / "data" / "reports" / "xg_skellam_backtest_2627.json"
PRIOR_STRENGTH = 8.0
HALF_LIFE_DAYS = 730.0
MAX_RATE = 5.0


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def team_key(name: str) -> str:
    return " ".join(name.casefold().split())


def xg_rates(history: list[dict[str, str]], competition: str, cutoff: date,
             home_team: str, away_team: str) -> tuple[int, float, float]:
    eligible = []
    for row in history:
        if row["competition_id"] != competition or not row.get("home_xg") or not row.get("away_xg"):
            continue
        available = date.fromisoformat(row["features_available_after_local_date"])
        if available >= cutoff:
            continue
        age_days = max(0, (cutoff - available).days)
        weight = math.exp(-math.log(2.0) * age_days / HALF_LIFE_DAYS)
        eligible.append((row, weight))
    if not eligible:
        return 0, 1.45, 1.15

    league_home_sum = sum(float(r["home_xg"]) * w for r, w in eligible)
    league_away_sum = sum(float(r["away_xg"]) * w for r, w in eligible)
    total_weight = sum(w for _, w in eligible)
    league_home = max(0.15, league_home_sum / total_weight)
    league_away = max(0.15, league_away_sum / total_weight)
    teams = defaultdict(lambda: {"hf": 0.0, "ha": 0.0, "hw": 0.0,
                                 "af": 0.0, "aa": 0.0, "aw": 0.0})
    for row, weight in eligible:
        h, a = teams[team_key(row["home_team"])], teams[team_key(row["away_team"])]
        hxg, axg = float(row["home_xg"]), float(row["away_xg"])
        h["hf"] += hxg * weight
        h["ha"] += axg * weight
        h["hw"] += weight
        a["af"] += axg * weight
        a["aa"] += hxg * weight
        a["aw"] += weight
    h, a = teams[team_key(home_team)], teams[team_key(away_team)]
    h_attack = (h["hf"] + PRIOR_STRENGTH * league_home) / (h["hw"] + PRIOR_STRENGTH)
    a_defence = (a["aa"] + PRIOR_STRENGTH * league_home) / (a["aw"] + PRIOR_STRENGTH)
    a_attack = (a["af"] + PRIOR_STRENGTH * league_away) / (a["aw"] + PRIOR_STRENGTH)
    h_defence = (h["ha"] + PRIOR_STRENGTH * league_away) / (h["hw"] + PRIOR_STRENGTH)
    rate_home = h_attack * a_defence / league_home
    rate_away = a_attack * h_defence / league_away
    return len(eligible), max(0.15, min(MAX_RATE, rate_home)), max(0.15, min(MAX_RATE, rate_away))


def outcome(home: int, away: int) -> str:
    return "H" if home > away else "A" if home < away else "D"


def main_run(fixtures_path: Path = FIXTURES, results_path: Path = RESULTS,
             xg_path: Path = XG_HISTORY, predictions_path: Path = PREDICTIONS,
             report_path: Path = REPORT) -> dict:
    fixtures, results, xg_history = read_csv(fixtures_path), read_csv(results_path), read_csv(xg_path)
    result_by_id = {r["match_id"]: r for r in results}
    supported = {r["competition_id"] for r in xg_history}
    day_groups = defaultdict(list)
    for fixture in fixtures:
        day_groups[(fixture["competition_id"], fixture["kickoff_date_local"])].append(fixture)

    predictions = []
    for (competition, day), day_fixtures in sorted(day_groups.items()):
        if competition not in supported:
            continue
        cutoff = date.fromisoformat(day)
        for fixture in sorted(day_fixtures, key=lambda r: (r["kickoff_time_local"], r["match_id"])):
            prior_n, home_rate, away_rate = xg_rates(
                xg_history, competition, cutoff, fixture["home_team"], fixture["away_team"]
            )
            simulation = simulate_match(
                home_rate, away_rate, match_id=fixture["match_id"],
                model_id="openplay_xg_skellam", iterations=DEFAULT_ITERATIONS,
            )
            actual = result_by_id.get(fixture["match_id"], {})
            hg, ag = actual.get("home_goals", ""), actual.get("away_goals", "")
            row = {
                "match_id": fixture["match_id"], "competition_id": competition,
                "kickoff_date_local": day, "home_team": fixture["home_team"],
                "away_team": fixture["away_team"], "prior_xg_matches": str(prior_n),
                "expected_home_goals": f"{home_rate:.6f}",
                "expected_away_goals": f"{away_rate:.6f}",
                "simulation_iterations": str(DEFAULT_ITERATIONS),
                "prob_home_win": simulation["prob_home_win"],
                "prob_draw": simulation["prob_draw"], "prob_away_win": simulation["prob_away_win"],
                "prob_btts_yes": simulation["prob_btts_yes"], "most_likely_score": simulation["most_likely_score"],
                "actual_home_goals": hg, "actual_away_goals": ag,
                "actual_outcome": outcome(int(hg), int(ag)) if hg and ag else "",
            }
            for line in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
                key = str(line).replace(".", "_")
                row[f"prob_over_{key}"] = simulation[f"prob_over_{key}"]
                row[f"prob_under_{key}"] = simulation[f"prob_under_{key}"]
            for side in ("home", "away"):
                for line in (0.5, 1.5, 2.5):
                    row[f"prob_{side}_over_{str(line).replace('.', '_')}"] = simulation[
                        f"prob_{side}_over_{str(line).replace('.', '_')}"
                    ]
            predictions.append(row)

    fields = list(predictions[0]) if predictions else [
        "match_id", "competition_id", "kickoff_date_local", "home_team", "away_team",
        "prior_xg_matches", "expected_home_goals", "expected_away_goals",
        "simulation_iterations", "prob_home_win", "prob_draw", "prob_away_win",
        "prob_btts_yes", "most_likely_score", "actual_home_goals", "actual_away_goals",
        "actual_outcome",
    ]
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(predictions)

    evaluated = [r for r in predictions if r["actual_outcome"]]
    if evaluated:
        eps, loss, brier, correct = 1e-15, 0.0, 0.0, 0
        for row in evaluated:
            probs = [float(row[k]) for k in ("prob_home_win", "prob_draw", "prob_away_win")]
            target = {"H": 0, "D": 1, "A": 2}[row["actual_outcome"]]
            loss += -math.log(max(eps, probs[target]))
            brier += sum((p - (i == target)) ** 2 for i, p in enumerate(probs))
            correct += max(range(3), key=lambda i: probs[i]) == target
        n = len(evaluated)
        metrics = {"matches": n, "accuracy": correct / n,
                   "log_loss": loss / n, "brier_score": brier / n}
    else:
        metrics = {"matches": 0, "accuracy": None, "log_loss": None, "brier_score": None}
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": "OpenPlay xG time-decayed independent-Poisson / Skellam score-difference model",
        "information_cutoff": "Historical xG availability date must be strictly earlier than fixture local date.",
        "historical_xg_rows": len(xg_history), "supported_competitions": sorted(supported),
        "fixture_predictions": len(predictions), "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "half_life_days": HALF_LIFE_DAYS, "prior_strength": PRIOR_STRENGTH,
        "evaluated_completed_matches": len(evaluated), "overall": metrics,
        "source": "OpenPlay data-v0.1.0 (Noah Bair), CC BY 4.0",
        "limitations": [
            "Pinned xG ends in 2025/26; no current-season xG is available.",
            "Coverage is limited to five competitions; unsupported leagues are omitted.",
            "This is an xG score-difference model, not a player or lineup model.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument("--results", type=Path, default=RESULTS)
    parser.add_argument("--xg-history", type=Path, default=XG_HISTORY)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    result = main_run(args.fixtures, args.results, args.xg_history, args.predictions, args.report)
    print(json.dumps({"fixture_predictions": result["fixture_predictions"],
                      "evaluated_completed_matches": result["evaluated_completed_matches"],
                      "overall": result["overall"]}, indent=2))


if __name__ == "__main__":
    main()

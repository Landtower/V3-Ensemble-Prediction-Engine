"""Leakage-safe lineup player-impact score model.

It requires confirmed pre-kickoff lineups and prior player xG/xA/minute history.
Without those source rows it emits the statistical baseline and reports zero coverage.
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

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from v3_engine.model_a_baseline import (  # noqa: E402
    DEFAULT_FIXTURES, DEFAULT_RESULTS, actual_outcome, read_rows, team_key,
)
from v3_engine.monte_carlo import DEFAULT_ITERATIONS  # noqa: E402
from v3_engine.statistical_models import weighted_rates  # noqa: E402

PLAYER_STATS = ROOT / "data/processed/pitchapi_player_match_stats.csv"
LINEUPS = ROOT / "data/processed/pitchapi_lineups.csv"
PREDICTIONS = ROOT / "data/predictions/player_effect_2627.csv"
REPORT = ROOT / "data/reports/player_effect_2627.json"
REFERENCE_ATTACK = 1.45
SHRINKAGE = 0.12
MIN_PRIOR_MINUTES = 180


def load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def player_rates(rows: list[dict[str, str]], competition: str, cutoff: date) -> dict[str, float]:
    totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for row in rows:
        if row.get("competition_id") != competition:
            continue
        try:
            played = date.fromisoformat(row.get("match_date_utc", "")[:10])
            minutes = float(row.get("minutes") or 0)
            xg = float(row.get("xg") or 0)
            xa = float(row.get("xa") or 0)
        except (TypeError, ValueError):
            continue
        if played >= cutoff or minutes <= 0 or not row.get("player_id"):
            continue
        age = (cutoff - played).days
        weight = math.exp(-math.log(2) * age / 365.0)
        item = totals[row["player_id"]]
        item[0] += weight * xg
        item[1] += weight * xa
        item[2] += weight * minutes
    result = {}
    for player, (xg, xa, minutes) in totals.items():
        if minutes >= MIN_PRIOR_MINUTES:
            result[player] = max(0.0, (xg + 0.25 * xa) * 90 / minutes)
    return result


def lineup_attack(rows: list[dict[str, str]], match_id: str, side: str,
                  player_rates_by_id: dict[str, float]) -> tuple[float | None, int]:
    selected = [
        row for row in rows
        if row.get("match_id") == match_id and row.get("side") == side
        and row.get("confirmed", "").casefold() == "true"
        and row.get("is_starting", "").casefold() == "true"
    ]
    if not selected:
        return None, 0
    # Unknown starters receive a conservative league-average prior rather than zero impact.
    rates = [player_rates_by_id.get(row.get("player_id", ""), REFERENCE_ATTACK / 11) for row in selected]
    return sum(rates), len(selected)


def run(fixtures_path: Path = DEFAULT_FIXTURES, results_path: Path = DEFAULT_RESULTS,
        player_stats_path: Path = PLAYER_STATS, lineups_path: Path = LINEUPS,
        predictions_path: Path = PREDICTIONS, report_path: Path = REPORT) -> dict:
    fixtures, results = read_rows(fixtures_path), read_rows(results_path)
    stats, lineups = load_csv(player_stats_path), load_csv(lineups_path)
    result_by_id = {r["match_id"]: r for r in results}
    history: list[dict] = []
    predictions = []
    lineup_covered = 0
    player_history_covered = 0
    for day in sorted({f["kickoff_date_local"] for f in fixtures}):
        cutoff = date.fromisoformat(day)
        todays = [f for f in fixtures if f["kickoff_date_local"] == day]
        for f in todays:
            comp = f["competition_id"]
            _, base_home, base_away = weighted_rates(history, comp, cutoff, f["home_team"], f["away_team"])
            rates = player_rates(stats, comp, cutoff)
            h_attack, h_count = lineup_attack(lineups, f["match_id"], "home", rates)
            a_attack, a_count = lineup_attack(lineups, f["match_id"], "away", rates)
            # Apply a restrained multiplicative attack adjustment around the league mean.
            adj_h = base_home * math.exp(SHRINKAGE * (h_attack - REFERENCE_ATTACK)) if h_attack is not None else base_home
            adj_a = base_away * math.exp(SHRINKAGE * (a_attack - REFERENCE_ATTACK)) if a_attack is not None else base_away
            adj_h = max(0.15, min(5.0, adj_h))
            adj_a = max(0.15, min(5.0, adj_a))
            available = bool(h_count >= 11 and a_count >= 11 and rates)
            if available:
                lineup_covered += 1
                player_history_covered += 1
            rng_seed = sum((i + 1) * ord(c) for i, c in enumerate(f["match_id"] + "player_effect"))
            rng = np.random.default_rng(rng_seed)
            home = rng.poisson(adj_h, DEFAULT_ITERATIONS)
            away = rng.poisson(adj_a, DEFAULT_ITERATIONS)
            total = home + away
            base = int(max(home.max(initial=0), away.max(initial=0))) + 1
            counts = np.bincount(home * base + away, minlength=base * base)
            modal = int(np.argmax(counts))
            mh, ma = divmod(modal, base)
            sim = {
                "iterations": DEFAULT_ITERATIONS,
                "prob_home_win": float((home > away).mean()),
                "prob_draw": float((home == away).mean()),
                "prob_away_win": float((home < away).mean()),
                "prob_btts_yes": float(((home > 0) & (away > 0)).mean()),
                "prob_btts_no": float(((home == 0) | (away == 0)).mean()),
                "most_likely_score": f"{mh}-{ma}",
                "most_likely_score_probability": float(counts[modal] / DEFAULT_ITERATIONS),
            }
            for line in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
                k = str(line).replace(".", "_")
                sim[f"prob_over_{k}"] = float((total > line).mean())
                sim[f"prob_under_{k}"] = float((total < line).mean())
            for side, goals in (("home", home), ("away", away)):
                for line in (0.5, 1.5, 2.5):
                    sim[f"prob_{side}_over_{str(line).replace('.', '_')}"] = float((goals > line).mean())
            row = {
                "model": "player_effect", "match_id": f["match_id"], "competition_id": comp,
                "kickoff_date_local": day, "home_team": f["home_team"], "away_team": f["away_team"],
                "expected_home_goals": f"{adj_h:.6f}", "expected_away_goals": f"{adj_a:.6f}",
                "confirmed_home_starters": h_count, "confirmed_away_starters": a_count,
                "player_effect_available": str(available).lower(),
                "simulation_iterations": str(DEFAULT_ITERATIONS), "actual_outcome": "",
                "actual_home_goals": "", "actual_away_goals": "",
            }
            row.update(sim)
            predictions.append(row)
        for f in todays:
            actual = result_by_id.get(f["match_id"])
            if not actual or not actual.get("home_goals", "").strip() or not actual.get("away_goals", "").strip():
                continue
            history.append({
                "competition_id": f["competition_id"], "match_date": day,
                "home_team": f["home_team"], "away_team": f["away_team"],
                "home_goals": int(actual["home_goals"]), "away_goals": int(actual["away_goals"]),
            })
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
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "fixture_predictions": len(predictions),
        "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "confirmed_lineup_coverage": lineup_covered,
        "prior_player_history_coverage": player_history_covered,
        "information_cutoff": "Player match stats strictly earlier than target local kickoff date; only confirmed starting XIs are used.",
        "cold_start": "Missing player history or confirmed lineups yields the existing time-decayed team baseline without an invented player adjustment.",
        "source_rows": {"player_stats": len(stats), "lineup_players": len(lineups)},
        "limitations": ["This is a shrinkage-based player-lineup impact model, not an independently trained player-value estimator.",
                        "Lineups are used only when the source marks them confirmed."],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--player-stats", type=Path, default=PLAYER_STATS)
    parser.add_argument("--lineups", type=Path, default=LINEUPS)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    print(json.dumps(run(args.fixtures, args.results, args.player_stats, args.lineups,
                         args.predictions, args.report), indent=2))


if __name__ == "__main__":
    main()

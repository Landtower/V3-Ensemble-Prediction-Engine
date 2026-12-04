"""Monte Carlo score forecasts importance-weighted to pre-kickoff 1X2 odds."""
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
from v3_engine.ingest_strikerapi_odds import fair_probabilities  # noqa: E402
from v3_engine.model_a_baseline import (  # noqa: E402
    DEFAULT_FIXTURES, DEFAULT_RESULTS, actual_outcome, read_rows,
)
from v3_engine.monte_carlo import DEFAULT_ITERATIONS  # noqa: E402
from v3_engine.statistical_models import weighted_rates  # noqa: E402

ODDS = ROOT / "data/processed/strikerapi_odds_today.csv"
PREDICTIONS = ROOT / "data/predictions/market_odds_2627.csv"
REPORT = ROOT / "data/reports/market_odds_2627.json"


def normalize(value: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def odds_by_fixture(fixtures: list[dict], odds_rows: list[dict[str, str]]) -> dict[str, list[dict]]:
    indexed = defaultdict(list)
    for row in odds_rows:
        key = (normalize(row.get("home_team", "")), normalize(row.get("away_team", "")))
        if key[0] and key[1]:
            indexed[key].append(row)
    result = {}
    for fixture in fixtures:
        key = (normalize(fixture["home_team"]), normalize(fixture["away_team"]))
        try:
            fixture_day = date.fromisoformat(fixture["kickoff_date_local"])
        except ValueError:
            continue
        candidates = []
        for row in indexed.get(key, []):
            try:
                odds_day = date.fromisoformat(row.get("date_utc", ""))
            except ValueError:
                continue
            difference = abs((fixture_day - odds_day).days)
            if difference <= 1:
                candidates.append((difference, row))
        if candidates:
            best = min(d for d, _ in candidates)
            selected = [r for d, r in candidates if d == best]
            probs = [fair_probabilities(r.get("home_ml"), r.get("draw_ml"), r.get("away_ml")) for r in selected]
            probs = [p for p in probs if p is not None]
            if probs:
                result[fixture["match_id"]] = [dict(row, _fair_probs=probs[i])
                                               for i, row in enumerate([r for r in selected
                                                   if fair_probabilities(r.get("home_ml"), r.get("draw_ml"), r.get("away_ml")) is not None])]
    return result


def weighted_summary(home: np.ndarray, away: np.ndarray, target: tuple[float, float, float]) -> dict:
    observed = np.array([
        (home > away).mean(), (home == away).mean(), (home < away).mean(),
    ], dtype=float)
    weights_by_outcome = np.array(target, dtype=float) / np.maximum(observed, 1e-8)
    outcome = np.where(home > away, 0, np.where(home == away, 1, 2))
    weights = weights_by_outcome[outcome]
    weights /= weights.sum()
    total = home + away
    base = int(max(home.max(initial=0), away.max(initial=0))) + 1
    counts = np.bincount(home * base + away, weights=weights, minlength=base * base)
    modal = int(np.argmax(counts))
    mh, ma = divmod(modal, base)
    summary = {
        "iterations": int(home.size),
        "prob_home_win": float(target[0]),
        "prob_draw": float(target[1]),
        "prob_away_win": float(target[2]),
        "prob_btts_yes": float(np.sum(weights * ((home > 0) & (away > 0)))),
        "prob_btts_no": float(np.sum(weights * ((home == 0) | (away == 0)))),
        "most_likely_score": f"{mh}-{ma}",
        "most_likely_score_probability": float(counts[modal]),
        "expected_home_goals": float(np.sum(weights * home)),
        "expected_away_goals": float(np.sum(weights * away)),
    }
    for line in (0.5, 1.5, 2.5, 3.5, 4.5, 5.5):
        k = str(line).replace(".", "_")
        summary[f"prob_over_{k}"] = float(np.sum(weights * (total > line)))
        summary[f"prob_under_{k}"] = float(np.sum(weights * (total < line)))
    for side, goals in (("home", home), ("away", away)):
        for line in (0.5, 1.5, 2.5):
            summary[f"prob_{side}_over_{str(line).replace('.', '_')}"] = float(np.sum(weights * (goals > line)))
    return summary


def predict_row(fixture: dict, odds_rows: list[dict], history: list[dict],
                match_date: date) -> dict:
    probabilities = np.mean([row["_fair_probs"] for row in odds_rows], axis=0)
    probabilities = probabilities / probabilities.sum()
    _, home_rate, away_rate = weighted_rates(
        history, fixture["competition_id"], match_date, fixture["home_team"], fixture["away_team"]
    )
    seed = int.from_bytes(hashlib.sha256(f"market_odds:{fixture['match_id']}".encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    home = rng.poisson(home_rate, DEFAULT_ITERATIONS)
    away = rng.poisson(away_rate, DEFAULT_ITERATIONS)
    sim = weighted_summary(home, away, tuple(float(p) for p in probabilities))
    return {
        "model": "market_odds", "match_id": fixture["match_id"],
        "competition_id": fixture["competition_id"], "kickoff_date_local": fixture["kickoff_date_local"],
        "home_team": fixture["home_team"], "away_team": fixture["away_team"],
        "expected_home_goals": f"{sim['expected_home_goals']:.6f}",
        "expected_away_goals": f"{sim['expected_away_goals']:.6f}",
        "market_books": len(odds_rows), "simulation_iterations": str(DEFAULT_ITERATIONS),
        "actual_outcome": "", "actual_home_goals": "", "actual_away_goals": "",
        **sim,
    }


def run(fixtures_path: Path = DEFAULT_FIXTURES, results_path: Path = DEFAULT_RESULTS,
        odds_path: Path = ODDS, predictions_path: Path = PREDICTIONS,
        report_path: Path = REPORT) -> dict:
    fixtures, results, odds_rows = read_rows(fixtures_path), read_rows(results_path), read_csv(odds_path)
    results_by_id = {row["match_id"]: row for row in results}
    matched = odds_by_fixture(fixtures, odds_rows)
    history = []
    new = {}
    groups = defaultdict(list)
    for fixture in fixtures:
        groups[fixture["kickoff_date_local"]].append(fixture)
    for day, day_fixtures in sorted(groups.items()):
        cutoff = date.fromisoformat(day)
        for fixture in day_fixtures:
            market_rows = matched.get(fixture["match_id"], [])
            if market_rows:
                new[fixture["match_id"]] = predict_row(fixture, market_rows, history, cutoff)
        for fixture in day_fixtures:
            result = results_by_id.get(fixture["match_id"], {})
            if result.get("home_goals", "").strip() and result.get("away_goals", "").strip():
                history.append({
                    "competition_id": fixture["competition_id"], "match_date": day,
                    "home_team": fixture["home_team"], "away_team": fixture["away_team"],
                    "home_goals": int(result["home_goals"]), "away_goals": int(result["away_goals"]),
                })
    retained = {row["match_id"]: row for row in read_csv(predictions_path)}
    retained.update(new)
    for row in retained.values():
        actual = results_by_id.get(row["match_id"], {})
        hg, ag = actual.get("home_goals", ""), actual.get("away_goals", "")
        if hg and ag:
            row["actual_home_goals"], row["actual_away_goals"] = hg, ag
            row["actual_outcome"] = actual_outcome(int(hg), int(ag))
    output = sorted(retained.values(), key=lambda row: (row["kickoff_date_local"], row["match_id"]))
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(output[0]) if output else ["model", "match_id", "competition_id", "simulation_iterations"]
    with predictions_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provider": "StrikerAPI", "status": "success" if new else "no_eligible_pre_kickoff_odds",
        "fixture_predictions_total_retained": len(output), "new_fixture_predictions": len(new),
        "current_source_rows": len(odds_rows), "iterations_per_match_per_model": DEFAULT_ITERATIONS,
        "point_in_time_rule": "Only provider snapshots captured strictly before scheduled UTC kickoff are eligible.",
        "historical_odds_backfill": False,
        "free_plan": "Daily odds cost 10 credits; when empty, one pre-match schedule fallback adds 2 credits, up to 12 of the 500 monthly free credits; coverage is provider- and league-specific.",
        "storage": "Raw bookmaker prices are not committed; only derived match forecasts are retained.",
        "limitations": ["The market model exists only for fixtures with pre-kickoff captured prices.",
                        "The current free-tier sync captures today's UTC date only; it does not backfill historical odds."],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--odds", type=Path, default=ODDS)
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    print(json.dumps(run(args.fixtures, args.results, args.odds, args.predictions, args.report), indent=2))


if __name__ == "__main__":
    main()

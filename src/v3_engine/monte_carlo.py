"""Reproducible Monte Carlo score simulation for football match forecasts."""

from __future__ import annotations

import hashlib

import numpy as np

DEFAULT_ITERATIONS = 100_000
TOTAL_LINES = (0.5, 1.5, 2.5, 3.5, 4.5, 5.5)
TEAM_GOAL_LINES = (0.5, 1.5, 2.5)


def simulate_match(
    expected_home_goals: float,
    expected_away_goals: float,
    *,
    match_id: str,
    model_id: str,
    iterations: int = DEFAULT_ITERATIONS,
    include_top_scores: bool = False,
) -> dict[str, float | int | str]:
    """Sample scorelines and return market probabilities with a stable per-match seed."""
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    seed_material = f"{model_id}:{match_id}".encode("utf-8")
    seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    home = rng.poisson(max(0.0, expected_home_goals), size=iterations)
    away = rng.poisson(max(0.0, expected_away_goals), size=iterations)
    total = home + away

    home_win = home > away
    draw = home == away
    away_win = home < away
    score_base = int(max(home.max(initial=0), away.max(initial=0))) + 1
    score_counts = np.bincount(home * score_base + away, minlength=score_base * score_base)
    most_likely_score = int(np.argmax(score_counts))
    home_score, away_score = divmod(most_likely_score, score_base)

    result: dict[str, float | int | str] = {
        "iterations": iterations,
        "prob_home_win": float(home_win.mean()),
        "prob_draw": float(draw.mean()),
        "prob_away_win": float(away_win.mean()),
        "prob_btts_yes": float(((home > 0) & (away > 0)).mean()),
        "prob_btts_no": float(((home == 0) | (away == 0)).mean()),
        "most_likely_score": f"{home_score}-{away_score}",
        "most_likely_score_probability": float(score_counts[most_likely_score] / iterations),
    }
    if include_top_scores:
        # Stable ties preserve the same home/away ordering as np.argmax.
        ranked = np.argsort(-score_counts, kind="stable")[:3]
        for rank, index in enumerate(ranked, 1):
            if score_counts[index]:
                h, a = divmod(int(index), score_base)
                result[f"score_{rank}"] = f"{h}-{a}"
                result[f"score_{rank}_probability"] = float(score_counts[index] / iterations)
        result["top3_score_probability"] = float(score_counts[ranked].sum() / iterations)
        both_score = (home > 0) & (away > 0)
        for key, mask in {
            "home_win_btts_yes": home_win & both_score, "draw_btts_yes": draw & both_score,
            "away_win_btts_yes": away_win & both_score, "home_clean_sheet": away == 0,
            "away_clean_sheet": home == 0, "odd_goals": (total % 2) == 1,
        }.items():
            result[f"prob_{key}"] = float(mask.mean())
    for line in TOTAL_LINES:
        key = str(line).replace(".", "_")
        result[f"prob_over_{key}"] = float((total > line).mean())
        result[f"prob_under_{key}"] = float((total < line).mean())
    for side, goals in (("home", home), ("away", away)):
        for line in TEAM_GOAL_LINES:
            key = str(line).replace(".", "_")
            result[f"prob_{side}_over_{key}"] = float((goals > line).mean())

    return result

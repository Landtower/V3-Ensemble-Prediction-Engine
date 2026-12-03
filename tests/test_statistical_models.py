from datetime import date

import numpy as np

from v3_engine.statistical_models import (
    bayesian_predictive,
    bivariate_poisson,
    dixon_coles,
    stable_rng,
    weighted_rates,
)


def test_weighted_rates_excludes_target_day():
    history = [
        {"competition_id": "L", "match_date": "2026-09-01", "home_team": "H",
         "away_team": "A", "home_goals": 2, "away_goals": 1},
        {"competition_id": "L", "match_date": "2026-09-10", "home_team": "H",
         "away_team": "A", "home_goals": 9, "away_goals": 0},
    ]
    n, home, away = weighted_rates(history, "L", date(2026, 9, 10), "H", "A")
    assert n == 1
    assert home < 5.0 and away < 5.0


def test_dixon_coles_returns_requested_draws():
    home, away = dixon_coles(1.4, 1.1, stable_rng("dc", "m1"), 2000)
    assert len(home) == len(away) == 2000
    assert np.all(home >= 0) and np.all(away >= 0)


def test_bivariate_poisson_has_shared_goal_component():
    home, away = bivariate_poisson(1.6, 1.2, stable_rng("bp", "m2"), 20000)
    assert len(home) == len(away) == 20000
    assert np.cov(home, away, ddof=0)[0, 1] > 0


def test_bayesian_predictive_returns_nonnegative_score_samples():
    home, away = bayesian_predictive(1.3, 0.9, stable_rng("bayes", "m3"), 2000)
    assert len(home) == len(away) == 2000
    assert np.all(home >= 0) and np.all(away >= 0)

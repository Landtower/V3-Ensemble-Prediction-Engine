import math

from v3_engine.ensemble import poisson_score_summary


def test_sensitivity_score_grid_covers_half_goal_lines_and_outcome_simplex():
    result = poisson_score_summary(1.4, 1.1)
    assert abs(result["prob_home_win"] + result["prob_draw"] + result["prob_away_win"] - 1) < 1e-12
    assert math.isclose(result["prob_over_0_5"], 1 - math.exp(-2.5), rel_tol=1e-9)
    assert math.isclose(result["prob_home_over_0_5"], 1 - math.exp(-1.4), rel_tol=1e-9)
    assert result["prob_over_2_5"] > result["prob_over_3_5"]
    assert result["prob_under_2_5"] < result["prob_under_3_5"]


def test_home_rate_sensitivity_moves_home_win_probability_in_expected_direction():
    baseline = poisson_score_summary(1.4, 1.1)
    stronger_home = poisson_score_summary(1.54, 1.1)
    weaker_home = poisson_score_summary(1.26, 1.1)
    assert stronger_home["prob_home_win"] > baseline["prob_home_win"]
    assert weaker_home["prob_home_win"] < baseline["prob_home_win"]

from datetime import date, timedelta

from v3_engine.match_count_markets import count_markets, observed_count
from v3_engine.monte_carlo import simulate_match
from v3_engine.publish_dashboard_data import score_output


def test_count_markets_exclude_same_day_future_and_incomplete_stats():
    day = date(2026, 8, 1)
    def f(i, delta):
        return dict(match_id=str(i), competition_id="test", home_team="H", away_team="A",
                    kickoff_date_local=str(day + timedelta(days=delta)))
    fixtures = [f(i, i) for i in range(33)] + [f("rival", 30), f("other", 30)]
    stats = {str(i): {"home_corners": "5", "away_corners": "5", "home_yellow_cards": "0"}
             for i in range(30)}
    stats.update({"rival": {"home_corners": "0", "away_corners": "0"},
                  "30": {"home_corners": "0", "away_corners": "0"},
                  "31": {"home_corners": "0", "away_corners": "0"}})
    out = count_markets(fixtures, stats, set(stats)-{"31"})
    assert "29" not in out
    assert "yellow_cards" not in out["30"]
    assert out["30"] == out["rival"] == out["other"]
    assert out["30"]["corners"]["over"]["9.5"]  > .98
    assert out["32"]["corners"]["league_matches"] == 32
    assert out["32"]["corners"]["over"]["9.5"] < 1
    assert observed_count({"home_red_cards": "0", "away_red_cards": "0"}, "red_cards") == 0
    assert observed_count({"home_red_cards": "", "away_red_cards": "0"}, "red_cards") is None


def test_scores_are_ranked_probabilities_from_same_simulation():
    s = simulate_match(3.9, 0.7, match_id="m", model_id="ensemble_v3_1",
                       iterations=100_000, include_top_scores=True)
    assert s["score_1"] == s["most_likely_score"]
    assert s["score_1_probability"] == s["most_likely_score_probability"]
    assert len({s[f"score_{i}"] for i in (1, 2, 3)}) == 3
    assert abs(sum(s[f"score_{i}_probability"] for i in (1, 2, 3)) - s["top3_score_probability"]) < 1e-12
    assert s["prob_over_4_5"] <= s["prob_over_3_5"] <= s["prob_over_2_5"]
    assert abs(s["prob_home_win_btts_yes"] + s["prob_draw_btts_yes"]
               + s["prob_away_win_btts_yes"] - s["prob_btts_yes"]) < 1e-12
    old = dict(match_id="m", expected_home_goals="3.9", expected_away_goals="0.7",
               simulation_iterations="100000", most_likely_score=s["score_1"],
               most_likely_score_probability=s["score_1_probability"])
    assert score_output(old)["score_3"] == s["score_3"]
    assert score_output({**old, "most_likely_score": "7-7"}) == {}

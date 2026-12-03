from datetime import date

from v3_engine.ml_models import feature_vector


def test_ml_features_exclude_target_day_results():
    history = [
        {"competition_id": "L", "match_date": "2026-09-01", "home_team": "H",
         "away_team": "A", "home_goals": 2, "away_goals": 1},
        {"competition_id": "L", "match_date": "2026-09-10", "home_team": "H",
         "away_team": "A", "home_goals": 8, "away_goals": 0},
    ]
    features = feature_vector(history, "L", date(2026, 9, 10), "H", "A", 1500, 1500, 0)
    assert len(features) == 7
    assert features[0] == 0
    assert features[1] == 1
    assert features[2] < 5
    assert features[3] < 5

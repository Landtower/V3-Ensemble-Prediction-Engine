import pandas as pd

from v3_engine.ingest_openplay_xg import normalize_tables


def test_openplay_xg_normalization_is_competition_scoped_and_date_safe():
    matches = pd.DataFrame([
        {
            "match_id": 10, "comp": "eng", "season": "2526", "date": "2025-08-15",
            "home_team": "Home FC", "away_team": "Away FC", "home_score_90": 2,
            "away_score_90": 1, "home_ht_score": None, "away_ht_score": 0,
            "url": "https://example.test/10", "xg_model": "test-xg",
            "in_v1_scope": True, "score_matches_events": True,
        },
        {
            "match_id": 11, "comp": "ucl", "season": "2526", "date": "2025-08-16",
            "home_team": "Other FC", "away_team": "Another FC", "home_score_90": 0,
            "away_score_90": 0, "home_ht_score": 0, "away_ht_score": 0,
            "url": "https://example.test/11", "xg_model": "test-xg",
            "in_v1_scope": True, "score_matches_events": True,
        },
    ])
    shots = pd.DataFrame([
        {"match_id": 10, "comp": "eng", "is_home": True, "is_shootout": False,
         "is_own_goal": False, "xg": 0.2},
        {"match_id": 10, "comp": "eng", "is_home": True, "is_shootout": False,
         "is_own_goal": False, "xg": 0.4},
        {"match_id": 10, "comp": "eng", "is_home": False, "is_shootout": False,
         "is_own_goal": False, "xg": 0.3},
        {"match_id": 10, "comp": "eng", "is_home": True, "is_shootout": True,
         "is_own_goal": False, "xg": 0.8},
        {"match_id": 10, "comp": "eng", "is_home": True, "is_shootout": False,
         "is_own_goal": True, "xg": 0.5},
    ])

    rows, report = normalize_tables(matches, shots)

    assert len(rows) == 1
    assert rows[0]["competition_id"] == "ENG-PREMIER-LEAGUE"
    assert rows[0]["home_xg"] == "0.600000"
    assert rows[0]["away_xg"] == "0.300000"
    assert rows[0]["half_time_home_goals"] == ""
    assert rows[0]["features_available_after_local_date"] == "2025-08-16"
    assert rows[0]["license_attribution"] == "openplay (Noah Bair), data-v0.1.0, CC BY 4.0"
    assert report["current_season_available"] is False
    assert report["matches"] == 1

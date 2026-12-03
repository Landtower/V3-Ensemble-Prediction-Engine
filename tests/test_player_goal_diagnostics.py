from v3_engine.player_goal_diagnostics import key, match_key


def test_team_match_key_normalizes_accents_and_spacing():
    assert match_key("L", "2026-08-01", "VfB Stuttgart", "FC Bayern München") == match_key(
        "L", "2026-08-01T00:00", "vfb   stuttgart", "FC Bayern Munchen"
    )


def test_key_keeps_distinct_tokens():
    assert key("A.C. Milan") == "a c milan"

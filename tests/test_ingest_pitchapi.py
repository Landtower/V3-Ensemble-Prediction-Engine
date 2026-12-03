from v3_engine.ingest_pitchapi import lineup_rows, player_rows, scalar_stats


def test_scalar_stats_reads_stable_keys_and_nullable_fields():
    values = scalar_stats({
        "stats": [
            {"group": "top_stats", "items": [
                {"key": "minutes", "value": 82},
                {"key": "rating", "value": 7.4},
                {"key": "xG", "value": 0.31},
                {"key": "xA", "value": 0.12},
                {"key": "goals", "value": 1},
            ]},
        ]
    })
    assert values == {
        "minutes": 82, "rating": 7.4, "xg": 0.31,
        "xa": 0.12, "goals": 1, "assists": None,
    }


def test_player_rows_preserve_provider_and_player_identifiers():
    rows = player_rows(
        {"data": [{
            "player": {"id": "p_1", "name": "A Player"},
            "team": {"id": "t_1"},
            "stats": [{"items": [{"key": "minutes", "value": 90},
                                 {"key": "expected_goals", "value": 0.5}]}],
        }]},
        {
            "id": "m_1", "date": "2026-08-01", "starts_at": "2026-08-01T15:00:00Z",
            "home_team": {"id": "t_1", "name": "Home"}, "away_team": {"id": "t_2", "name": "Away"},
        },
        "ENG-PREMIER-LEAGUE", "2026/2027", "2026-08-01T16:00:00+00:00",
    )
    assert len(rows) == 1
    assert rows[0]["player_id"] == "p_1"
    assert rows[0]["team_id"] == "t_1"
    assert rows[0]["xg"] == 0.5


def test_lineup_rows_keep_confirmed_flag_and_do_not_promote_prediction():
    rows = lineup_rows(
        {"data": {
            "home": {"confirmed": False, "lineup_type": "lastStarting11",
                     "formation": "4-3-3",
                     "starters": [{"id": "p_1", "name": "Starter", "position_id": 1}],
                     "bench": [{"id": "p_2", "name": "Sub"}]},
            "away": {"confirmed": True, "formation": "4-4-2",
                     "starting_xi": [{"id": "p_3", "name": "Away starter"}],
                     "substitutes": []},
        }},
        {"id": "m_1", "date": "2026-08-01", "home_team": {"id": "t_1", "name": "Home"},
         "away_team": {"id": "t_2", "name": "Away"}},
        "ENG-PREMIER-LEAGUE", "2026/2027", "2026-08-01T14:30:00+00:00",
    )
    assert len(rows) == 3
    assert {row["confirmed"] for row in rows if row["side"] == "home"} == {"false"}
    assert next(row for row in rows if row["player_id"] == "p_1")["is_starting"] == "true"
    assert next(row for row in rows if row["player_id"] == "p_2")["is_starting"] == "false"
    assert next(row for row in rows if row["player_id"] == "p_3")["confirmed"] == "true"

from datetime import datetime, timezone

from v3_engine.ingest_pitchapi import (
    LEAGUES, completed_match, latest_seasons, league_country_matches, league_name_matches,
    lineup_in_window, lineup_rows, matching_leagues, player_rows, scalar_stats,
)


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



def test_sync_selection_uses_recent_completed_matches_and_four_day_lineup_window():
    from datetime import timedelta

    from v3_engine.ingest_pitchapi import match_datetime

    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    old = {"id": "old", "status": "finished", "starts_at": "2026-11-01T12:00:00Z"}
    upcoming = {"id": "soon", "status": "not_started", "starts_at": "2026-12-06T12:00:00Z"}
    distant = {"id": "later", "status": "scheduled", "starts_at": "2026-12-10T12:01:00Z"}
    assert completed_match(old, now)
    assert not completed_match(upcoming, now)
    assert not lineup_in_window(old, now)
    assert lineup_in_window(upcoming, now)
    assert not lineup_in_window(distant, now)
    assert match_datetime(upcoming) == datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def test_jsonl_cache_appends_without_rewriting_previous_payload(tmp_path):
    from v3_engine.ingest_pitchapi import append_jsonl, read_jsonl

    cache = tmp_path / "cache.jsonl"
    first = {"match_id": "m1", "retrieved_at_utc": "2026-12-04T12:00:00+00:00", "payload": {"ok": 1}}
    second = {"match_id": "m2", "retrieved_at_utc": "2026-12-04T12:01:00+00:00", "payload": {"ok": 2}}
    append_jsonl(cache, [first])
    append_jsonl(cache, [first, second])
    assert read_jsonl(cache) == [first, second]


def test_latest_seasons_ignores_unsorted_archive_entries():
    assert latest_seasons(["2022/2023", "2025/2026", "2023/2024", "2026/2027"]) == (
        "2025/2026", "2026/2027",
    )


def test_league_country_matching_accepts_netherlands_and_portugal_iso3_codes():
    assert league_country_matches({"country_code": "NED"}, "Netherlands")
    assert league_country_matches({"country_code": "POR"}, "Portugal")


def test_pitchapi_turkish_first_division_catalogue_name_matches():
    country, names = LEAGUES["TUR-1-LIG"]
    league = {"name": "1. Lig Türkiye", "country_code": "TUR"}
    assert league_name_matches(league, names)
    assert league_country_matches(league, country)


def test_unique_pitchapi_league_name_falls_back_when_country_metadata_differs():
    country, names = LEAGUES["TUR-1-LIG"]
    league = {"id": "turkish-second-tier", "name": "1. Lig"}
    assert matching_leagues([league], country, names) == [league]


def test_pitchapi_league_country_match_still_wins_over_same_name_other_country():
    target = {"id": "german-bundesliga", "name": "Bundesliga", "country_code": "GER"}
    other = {"id": "austrian-bundesliga", "name": "Bundesliga", "country_code": "AUT"}
    country, names = LEAGUES["GER-BUNDESLIGA"]
    assert matching_leagues([other, target], country, names) == [target]


def test_nested_stats_preserve_missing_values_and_valid_zero():
    assert scalar_stats({"stats": [{"stats": {
        "Mins": {"key": "minutes_played", "stat": {"value": 90}},
        "Expected goals": {"key": "expected_goals", "stat": {"value": 0}},
        "Expected assists": {"key": "expected_assists", "stat": {"value": None}},
    }}]}) == {"minutes": 90, "xg": 0, "xa": None, "goals": None, "assists": None, "rating": None}


def test_cached_stats_backfill_preserves_original_timestamp_and_does_not_borrow_a_later_snapshot():
    from v3_engine.ingest_pitchapi import recover_cached_player_stats

    base = {"match_id": "m1", "player_id": "p1", "minutes": ""}
    rows = [dict(base, retrieved_at_utc="earlier"), dict(base, retrieved_at_utc="later", goals="2")]
    cached = [{"match_id": "m1", "retrieved_at_utc": "later", "payload": {"data": [
        {"player": {"id": "p1"}, "stats": {"minutes": 90, "goals": 1}},
    ]}}]
    assert recover_cached_player_stats(rows, cached) == 1
    assert rows[0]["minutes"] == ""
    assert rows[1]["minutes"] == 90 and rows[1]["goals"] == "2"
    assert rows[1]["retrieved_at_utc"] == "later"

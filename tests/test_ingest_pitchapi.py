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


def test_scalar_stats_nested_keeps_zero_and_rejects_bad_numeric_data():
    assert scalar_stats({"stats":[{"stats":[
        {"key":"expected_goals","stat":{"type":"double","value":0}},
        {"key":"expected_assists","stat":{"value":0.14}},
        {"key":"minutes_played","stat":{"value":90}},
        {"key":"goals","value":True},
        {"key":"assists","value":1.5},
        {"key":"rating","value":"nan"},
    ]}]}) == {"minutes":90,"rating":None,"xg":0.0,"xa":0.14,"goals":None,"assists":None}


def test_cache_repair_uses_original_observation_and_does_not_overwrite_existing_fields():
    from v3_engine.ingest_pitchapi import reprocess_cached_player_stats

    at = "2026-12-08T23:00:00Z"
    fields = {"competition_id":"TUR-SUPER-LIG","match_id":"m_1","retrieved_at_utc":at}
    row = {**fields,"team_id":"t_1","player_id":"p_1","xg":"","minutes":"85"}
    raw = {**fields,"payload":{"data":[{
        "team_id":"t_1","player":{"id":"p_1"},
        "stats":[{"items":[{"key":"expected_goals","stat":{"value":0.42}},{"key":"minutes","value":90}]}],
    }]}}
    wrong = {**row,"retrieved_at_utc":"2026-12-08T19:00:00Z"}
    repaired,summary = reprocess_cached_player_stats([row,wrong],[raw])
    assert repaired == [{**row,"xg":0.42},wrong]
    assert summary["recovered_values"] == {"xg":1}
    assert summary["xg_matches_recovered"] == {"TUR-SUPER-LIG":1}
    assert reprocess_cached_player_stats(repaired,[raw])[1]["recovered_values"] == {}
    assert reprocess_cached_player_stats([row],[raw,raw])[0] == [row]


def test_scalar_stats_reads_nested_dictionary_in_a_named_stat_group():
    actual = scalar_stats({"stats":[{"key":"top_stats","stats":{
        "Expected goals (xG)":{"key":"expected_goals","stat":{"type":"double","value":0.12}},
        "Minutes played":{"key":"minutes_played","stat":{"type":"integer","value":75}},
        "Assists":{"key":"assists","stat":{"type":"integer","value":0}},
    }}]})
    assert (actual["xg"],actual["minutes"],actual["assists"]) == (0.12,75,0)

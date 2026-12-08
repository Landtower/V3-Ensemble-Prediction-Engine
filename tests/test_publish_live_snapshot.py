from datetime import datetime, timezone

from v3_engine.publish_live_snapshot import snapshot

NOW = datetime(2026, 12, 8, 19, 30, tzinfo=timezone.utc)
MATCH = {
    "id": "m_B8x2K9", "status": "started", "league": {"name": "UEFA Champions League", "id": "l_u1"},
    "home_team": {"name": "Home FC"}, "away_team": {"name": "Away FC"},
    "time_utc": "2026-12-08T19:00:00Z",
}
LIVE = {"match_id": MATCH["id"], "status": "started", "live": True,
        "fetched_at": "2026-12-08T19:29:00Z", "score_home": 1, "score_away": 0,
        "clock": {"minute": 28, "display": "28'", "period": "1H"}, "stats": ["not published"]}


def fake_fetch(live_payload):
    def fetch(path, api_key, params=None):
        assert api_key == "secret"
        if path == "/leagues":
            return {"data": {"leagues": [MATCH["league"]]}}
        if path.startswith("/date/"):
            assert params == {"status": "all"}
            return {"data": {"matches": [MATCH, {**MATCH, "id": "m_future", "status": "not_started"},
                                              {**MATCH, "id": "m_other", "league": {"id": "l_other", "name": "UEFA Champions League"}}]}}
        assert path == "/matches/m_B8x2K9/live"
        return {"data": live_payload}
    return fetch


def test_only_verified_live_score_clock_and_timestamp_are_public():
    data = snapshot("secret", NOW, fake_fetch(LIVE))
    assert data["unavailable_count"] == 0 and len(data["matches"]) == 1
    row = data["matches"][0]
    assert (row["home_goals"], row["away_goals"], row["minute"]) == (1, 0, 28)
    assert row["competition_id"] == "UEFA-CHAMPIONS-LEAGUE"
    assert "stats" not in row and "secret" not in str(data)


def test_never_publish_a_stale_finished_or_unverified_live_score():
    for change in ({"stale": True}, {"status": "finished"}, {"match_id": "m_other"},
                   {"fetched_at": "2026-12-08T19:20:00Z"}, {"score_home": None}):
        report = snapshot("secret", NOW, fake_fetch({**LIVE, **change}))
        assert report["matches"] == []
        assert report["active_count"] == report["unavailable_count"] == 1


def test_optional_xg_and_cards_are_context_only_and_blanks_stay_missing():
    raw = {**LIVE, "stats": [
        {"key": "expected_goals", "home": 0.42, "away": 0},
        {"key": "red_cards", "home": 1, "away": 0},
        {"key": "total_shots", "home": 1, "away": 2},
    ]}
    assert snapshot("secret", NOW, fake_fetch(raw))["matches"][0]["context"] == {
        "xg": [0.42, 0], "red_cards": [1, 0],
    }
    raw["stats"][0]["away"] = None
    assert "xg" not in snapshot("secret", NOW, fake_fetch(raw))["matches"][0]["context"]

def test_unavailable_cards_have_reason_but_never_score_or_clock():
    for change,reason in (({"stale": True},"delayed"),({"score_home": None},"unverified"),
                          ({"fetched_at":"2026-12-08T19:00:00Z"},"delayed"),
                          ({"match_id":"m_other","stale":True},"unverified")):
        report=snapshot("secret",NOW,fake_fetch({**LIVE,**change}))
        assert not report["matches"]
        card,=report["unavailable_matches"]
        assert card=={"id":MATCH["id"],"competition_id":"UEFA-CHAMPIONS-LEAGUE",
                      "home_team":"Home FC","away_team":"Away FC","reason":reason}

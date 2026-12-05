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



def test_openplay_reuses_committed_snapshot_when_release_is_unavailable(tmp_path, monkeypatch):
    import json
    import urllib.error

    from v3_engine import ingest_openplay_xg as importer

    output = tmp_path / "openplay_xg_history.csv"
    output.write_text("source_match_id,home_xg,away_xg\n1,1.2,0.8\n", encoding="utf-8")
    report_path = tmp_path / "openplay_xg_import.json"
    report_path.write_text(json.dumps({
        "release": "data-v0.1.0",
        "matches": 1,
        "generated_at_utc": "2026-12-04T00:00:00+00:00",
        "limitations": [],
    }), encoding="utf-8")

    def unavailable(*args, **kwargs):
        raise urllib.error.HTTPError(
            "https://github.com/nlbair/openplay/releases/download/data-v0.1.0/matches.parquet",
            404, "Not Found", hdrs=None, fp=None,
        )

    monkeypatch.setattr(importer, "fetch_verified", unavailable)
    report = importer.ingest(
        raw_dir=tmp_path / "raw",
        output_csv=output,
        report_json=report_path,
    )

    assert report["status"] == "success_cached_snapshot"
    assert report["fresh_snapshot_downloaded"] is False
    assert report["generated_at_utc"] == "2026-12-04T00:00:00+00:00"
    assert "HTTPError" in report["source_download_error"]
    assert output.read_text(encoding="utf-8") == "source_match_id,home_xg,away_xg\n1,1.2,0.8\n"
    assert json.loads(report_path.read_text(encoding="utf-8"))["status"] == "success_cached_snapshot"


def test_openplay_does_not_hide_release_failure_without_cached_snapshot(tmp_path, monkeypatch):
    import urllib.error
    import pytest

    from v3_engine import ingest_openplay_xg as importer

    def unavailable(*args, **kwargs):
        raise urllib.error.HTTPError("https://example.test/matches.parquet", 404, "Not Found", None, None)

    monkeypatch.setattr(importer, "fetch_verified", unavailable)
    with pytest.raises(urllib.error.HTTPError):
        importer.ingest(
            raw_dir=tmp_path / "raw",
            output_csv=tmp_path / "missing.csv",
            report_json=tmp_path / "missing.json",
        )

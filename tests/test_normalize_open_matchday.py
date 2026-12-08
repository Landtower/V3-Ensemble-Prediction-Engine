import csv
import json
from pathlib import Path

from v3_engine import normalize_open_matchday as module


def test_normalize_merges_fixtures_and_results_without_timezone_or_leakage(
    tmp_path, monkeypatch
):
    input_dir = tmp_path / "raw"
    comp_folder = input_dir / "data" / "ENG_1_premier-league"
    comp_folder.mkdir(parents=True)
    output_dir = tmp_path / "processed"

    (input_dir / "sync_report.json").write_text(
        json.dumps(
            {
                "retrieved_at_utc": "2026-12-03T15:00:00+00:00",
                "upstream_commit": "abc123",
            }
        ),
        encoding="utf-8",
    )
    (comp_folder / "fixtures_2627.csv").write_text(
        "gw,date,time,home,away\n"
        "1,2026-08-01,15:00,Home FC,Away FC\n"
        "2,2026-08-08,17:30,Next Home,Next Away\n",
        encoding="utf-8",
    )
    (comp_folder / "results_2627.csv").write_text(
        "gw,date,time,home,away,ft_home,ft_away,ft_result,"
        "ht_home,ht_away,ht_result,source\n"
        "1,2026-08-01,15:00,Home FC,Away FC,2,1,H,1,0,H,fixture-source\n"
        "3,2026-08-15,19:00,Result Only,Other Side,0,0,D,0,0,D,results-source\n",
        encoding="utf-8",
    )

    manifest = {
        "raw_base_url": "https://raw.githubusercontent.com/example/source",
        "competitions": [
            {
                "id": "ENG-PREMIER-LEAGUE",
                "folder": "data/ENG_1_premier-league",
            }
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(module, "MANIFEST", manifest_path)
    monkeypatch.setattr(
        module,
        "LEAGUES",
        Path(__file__).parents[1] / "config" / "leagues.json",
    )

    summary = module.normalize(input_dir, output_dir)

    with (output_dir / "fixtures_2627.csv").open(encoding="utf-8") as handle:
        fixtures = list(csv.DictReader(handle))
    with (output_dir / "results_2627.csv").open(encoding="utf-8") as handle:
        results = list(csv.DictReader(handle))

    by_date = {row["kickoff_date_local"]: row for row in fixtures}
    assert summary == {
        "fixture_count": 3,
        "result_count": 2,
        "result_only_matches": 1,
    }
    assert by_date["2026-08-01"]["match_status"] == "completed"
    assert by_date["2026-08-01"]["kickoff_utc"] == ""
    assert by_date["2026-08-01"]["kickoff_time_local"] == "15:00"
    assert by_date["2026-08-15"]["source_url"].endswith("results_2627.csv")
    result_by_id = {row["match_id"]: row for row in results}
    completed_result = result_by_id[by_date["2026-08-01"]["match_id"]]
    assert completed_result["home_goals"] == "2"
    assert completed_result["half_time_home_goals"] == "1"
    assert completed_result["result_status"] == "final"


def test_uefa_import_skips_qualifiers_and_knockout_scores(tmp_path, monkeypatch):
    folder = tmp_path / "raw" / "cup"
    folder.mkdir(parents=True)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "raw_base_url": "https://example.test",
        "competitions": [{
            "id": "UEFA-CONFERENCE-LEAGUE", "folder": "cup", "league_phase_rounds": 6,
        }],
    }))
    monkeypatch.setattr(module, "MANIFEST", manifest)
    (folder / "fixtures_2627.csv").write_text(
        "gw,date,time,home,away\n6,2026-12-17,20:00,Home FC,Away FC\n"
        "Quarter-final,2027-04-08,20:00,Away FC,Home FC\n"
    )
    (folder / "results_2627.csv").write_text(
        "gw,date,time,home,away,ft_home,ft_away\n"
        "1,2026-10-15,20:00,Home FC,Away FC,1,0\n"
        "Qualifying,2026-08-20,20:00,Home FC,Away FC,5,4\n"
        "7,2027-02-18,20:00,Away FC,Home FC,3,2\n"
    )
    out = tmp_path / "out"
    report = module.normalize(folder.parent, out)
    assert report["result_count"] == 1
    assert report["fixture_count"] == 2
    with (out / "fixtures_2627.csv").open() as handle:
        assert {r["match_type"] for r in csv.DictReader(handle)} == {"cup_league_phase"}

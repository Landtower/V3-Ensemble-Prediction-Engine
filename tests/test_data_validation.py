import csv
import json
from pathlib import Path

from v3_engine.validate_open_matchday import validate


def test_validator_writes_quality_reports(tmp_path):
    root = tmp_path / "raw"
    folder = root / "data" / "ENG_1_premier-league"
    folder.mkdir(parents=True)

    (folder / "fixtures_2627.csv").write_text(
        "gw,date,time,home,away\n1,2026-08-01,15:00,Home FC,Away FC\n",
        encoding="utf-8",
    )
    (folder / "results_2627.csv").write_text(
        "gw,date,time,home,away,ft_home,ft_away,ft_result\n1,2026-08-01,15:00,Home FC,Away FC,2,1,H\n",
        encoding="utf-8",
    )
    (folder / "goals_2627.csv").write_text(
        "gw,date,home,away,minute,score_home,score_away,scorer\\n"
        "1,2026-08-01,Home FC,Away FC,12,1,0,Home Scorer\\n"
        "1,2026-08-01,Home FC,Away FC,44,2,0,Home Scorer\\n"
        "1,2026-08-01,Home FC,Away FC,77,2,1,Away Scorer\\n",
        encoding="utf-8",
    )

    manifest_path = Path(__file__).parents[1] / "config" / "data_sources.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    original = manifest["competitions"]
    manifest["competitions"] = [original[0]]
    temp_manifest = tmp_path / "manifest.json"
    temp_manifest.write_text(json.dumps(manifest), encoding="utf-8")

    import v3_engine.validate_open_matchday as module
    old_manifest = module.MANIFEST
    module.MANIFEST = temp_manifest
    try:
        report = validate(root, tmp_path / "reports")
    finally:
        module.MANIFEST = old_manifest

    assert report["quality_status"] == "pass"
    assert (tmp_path / "reports" / "quality_summary.json").exists()
    assert (tmp_path / "reports" / "import_inventory.csv").exists()
    with (tmp_path / "reports" / "import_inventory.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 3

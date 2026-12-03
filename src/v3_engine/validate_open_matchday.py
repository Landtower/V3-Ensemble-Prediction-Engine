"""Validate the current Open-Matchday raw snapshot and emit quality reports."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "config" / "data_sources.json"
DEFAULT_INPUT = ROOT / "data" / "raw" / "open_matchday" / "current"
DEFAULT_OUTPUT = ROOT / "data" / "reports"


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def validate(input_dir: Path = DEFAULT_INPUT, output_dir: Path = DEFAULT_OUTPUT) -> dict:
    config = json.loads(MANIFEST.read_text(encoding="utf-8"))
    required = {
        "fixtures_2627.csv": {"gw", "date", "time", "home", "away"},
        "results_2627.csv": {"gw", "date", "time", "home", "away", "ft_home", "ft_away", "ft_result"},
        "goals_2627.csv": {"gw", "date", "home", "away", "minute", "score_home", "score_away", "scorer"},
    }
    inventory: list[dict] = []
    issues: list[dict] = []
    totals = Counter()
    today = datetime.now(timezone.utc).date()

    for comp in config["competitions"]:
        folder = input_dir / comp["folder"]
        for filename, required_columns in required.items():
            path = folder / filename
            if not path.exists():
                if filename == "goals_2627.csv":
                    inventory.append({"competition_id": comp["id"], "file": filename, "status": "not_provided", "rows": 0})
                else:
                    inventory.append({"competition_id": comp["id"], "file": filename, "status": "missing_required", "rows": 0})
                    issues.append({"competition_id": comp["id"], "file": filename, "issue": "required_file_missing"})
                    totals["missing_required_files"] += 1
                continue

            try:
                columns, rows = read_csv(path)
            except (OSError, UnicodeError, csv.Error) as exc:
                issues.append({"competition_id": comp["id"], "file": filename, "issue": "read_error", "detail": str(exc)})
                totals["read_errors"] += 1
                continue

            missing_columns = sorted(required_columns - set(columns))
            status = "ok" if not missing_columns else "schema_error"
            inventory.append({
                "competition_id": comp["id"],
                "file": filename,
                "status": status,
                "rows": len(rows),
                "columns": len(columns),
            })
            totals[f"{filename}_rows"] += len(rows)
            if missing_columns:
                issues.append({"competition_id": comp["id"], "file": filename, "issue": "missing_columns", "detail": missing_columns})
                totals["schema_errors"] += 1
                continue

            seen = set()
            for row_number, row in enumerate(rows, start=2):
                # Goal files contain one row per scoring event, so multiple rows per
                # match are expected. Duplicate-match checks apply to match-level files only.
                if filename in {"fixtures_2627.csv", "results_2627.csv"}:
                    match_key = (row.get("date", ""), row.get("home", "").strip(), row.get("away", "").strip())
                    if match_key in seen:
                        issues.append({"competition_id": comp["id"], "file": filename, "row": row_number, "issue": "duplicate_match_key", "detail": match_key})
                        totals["duplicate_rows"] += 1
                    seen.add(match_key)

                try:
                    match_date = date.fromisoformat(row["date"])
                except (ValueError, TypeError):
                    issues.append({"competition_id": comp["id"], "file": filename, "row": row_number, "issue": "invalid_date"})
                    totals["invalid_dates"] += 1
                    continue

                if filename == "results_2627.csv":
                    for score_col in ("ft_home", "ft_away"):
                        try:
                            if int(row[score_col]) < 0:
                                raise ValueError
                        except (ValueError, TypeError):
                            issues.append({"competition_id": comp["id"], "file": filename, "row": row_number, "issue": "invalid_score", "detail": score_col})
                            totals["invalid_scores"] += 1
                    if row.get("ft_result") not in {"H", "D", "A"}:
                        issues.append({"competition_id": comp["id"], "file": filename, "row": row_number, "issue": "invalid_result_code"})
                        totals["invalid_result_codes"] += 1
                    if match_date > today:
                        issues.append({"competition_id": comp["id"], "file": filename, "row": row_number, "issue": "future_dated_result"})
                        totals["future_dated_results"] += 1

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "open-matchday",
        "season": config["season_code"],
        "input_directory": str(input_dir),
        "competition_count": len(config["competitions"]),
        "totals": dict(totals),
        "inventory": inventory,
        "issues": issues,
        "quality_status": "pass" if not issues else "review_required",
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "quality_summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (output_dir / "import_inventory.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["competition_id", "file", "status", "rows", "columns"])
        writer.writeheader()
        writer.writerows(inventory)
    with (output_dir / "import_errors.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["competition_id", "file", "row", "issue", "detail"])
        writer.writeheader()
        writer.writerows(issues)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = validate(args.input_dir, args.output_dir)
    print(json.dumps({
        "quality_status": report["quality_status"],
        "competition_count": report["competition_count"],
        "totals": report["totals"],
        "issue_count": len(report["issues"]),
    }, ensure_ascii=False, indent=2))
    if report["issues"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

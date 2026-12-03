"""Download a reproducible Open-Matchday snapshot for the configured competitions."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "config" / "data_sources.json"
DEFAULT_OUTPUT = ROOT / "data" / "raw" / "open_matchday"


def fetch_bytes(url: str, timeout: int = 45) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "V3-Ensemble-Prediction-Engine/0.1 (+https://github.com/Landtower/V3-Ensemble-Prediction-Engine)"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def get_upstream_commit(repository: str, token: str | None = None) -> str:
    owner_repo = repository.rstrip("/").split("github.com/")[-1]
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"https://api.github.com/repos/{owner_repo}/commits/master",
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        payload = json.loads(response.read())
    return payload["sha"]


def sync(output_root: Path = DEFAULT_OUTPUT) -> dict:
    config = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    retrieved_at = datetime.now(timezone.utc)
    stamp = retrieved_at.strftime("%Y%m%dT%H%M%SZ")
    snapshot_dir = output_root / "current"
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    commit_sha = get_upstream_commit(config["repository"], os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    raw_base = f"https://raw.githubusercontent.com/oladeeayo/open-matchday/{commit_sha}"
    summary_url = f"{raw_base}/build_summary.json"
    summary_bytes = fetch_bytes(summary_url)
    (snapshot_dir / "build_summary.json").write_bytes(summary_bytes)
    summary = json.loads(summary_bytes)

    downloaded: list[dict] = []
    missing: list[dict] = []
    failures: list[dict] = []

    for competition in config["competitions"]:
        folder = competition["folder"]
        local_dir = snapshot_dir / folder
        local_dir.mkdir(parents=True, exist_ok=True)
        for filename in config["file_patterns"]:
            relative_path = f"{folder}/{filename}"
            url = f"{raw_base}/{relative_path}"
            try:
                content = fetch_bytes(url)
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    missing.append({"competition_id": competition["id"], "path": relative_path})
                    continue
                failures.append({"path": relative_path, "error": f"HTTP {exc.code}"})
                continue
            except (urllib.error.URLError, TimeoutError) as exc:
                failures.append({"path": relative_path, "error": str(exc)})
                continue

            destination = local_dir / filename
            destination.write_bytes(content)
            downloaded.append({
                "competition_id": competition["id"],
                "path": relative_path,
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "url": url,
            })

    report = {
        "provider": "open-matchday",
        "season": config["season_code"],
        "retrieved_at_utc": retrieved_at.isoformat(),
        "upstream_commit": commit_sha,
        "summary_generated_utc": summary.get("generated_utc"),
        "snapshot_directory": str(snapshot_dir.relative_to(ROOT)),
        "downloaded_count": len(downloaded),
        "missing_count": len(missing),
        "failure_count": len(failures),
        "downloaded": downloaded,
        "missing": missing,
        "failures": failures,
        "license_note": config.get("license_note"),
    }
    (snapshot_dir / "sync_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = sync(args.output_dir)
    print(json.dumps({
        "snapshot_directory": report["snapshot_directory"],
        "upstream_commit": report["upstream_commit"],
        "summary_generated_utc": report["summary_generated_utc"],
        "downloaded_count": report["downloaded_count"],
        "missing_count": report["missing_count"],
        "failure_count": report["failure_count"],
    }, ensure_ascii=False, indent=2))
    if report["failure_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

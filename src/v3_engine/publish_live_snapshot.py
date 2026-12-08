"""Publish a minimal, timestamped live score snapshot using a server-side key."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__:
    from .ingest_pitchapi import LEAGUES, get_json, matching_leagues, unwrap
else:
    from ingest_pitchapi import LEAGUES, get_json, matching_leagues, unwrap

EXTRA_LEAGUES = {
    "NED-EERSTE-DIVISIE": ("Eerste Divisie", "Keuken Kampioen Divisie"),
    "SAU-PRO-LEAGUE": ("Saudi Pro League", "Roshn Saudi League"),
    "ESP-SEGUNDA-DIVISION": ("LaLiga 2", "LaLiga2", "Segunda División", "LaLiga Hypermotion"),
    "UEFA-CHAMPIONS-LEAGUE": ("UEFA Champions League", "Champions League"),
    "UEFA-EUROPA-LEAGUE": ("UEFA Europa League", "Europa League"),
    "UEFA-CONFERENCE-LEAGUE": ("UEFA Conference League", "Conference League", "UEFA Europa Conference League"),
}
REGISTRY = LEAGUES | {key: (
    "Netherlands" if key.startswith("NED-") else
    "Saudi Arabia" if key.startswith("SAU-") else
    "Spain" if key.startswith("ESP-") else "UEFA", names)
    for key, names in EXTRA_LEAGUES.items()
}
IN_PLAY = {"started", "live", "in_play", "half_time", "halftime", "1h", "2h"}


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def match_context(live):
    """Expose known, numeric provider metrics for context; never impute blanks."""
    keys = {"expected_goals": "xg", "xg": "xg", "red_cards": "red_cards"}
    candidates = {}
    stats = live.get("stats")
    for stat in stats if isinstance(stats, list) else []:
        if not isinstance(stat, dict):
            continue
        feature = keys.get(stat.get("key"))
        if not feature:
            continue
        vals = (stat.get("home"), stat.get("away"))
        if not all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 30 for v in vals):
            continue
        if feature == "red_cards" and not all(type(v) is int and v <= 11 for v in vals):
            continue
        candidates.setdefault(feature, set()).add(vals)
    return {k: list(next(iter(v))) for k, v in candidates.items() if len(v) == 1}


def live_row(summary, live, now, competition_id):
    if live.get("live") is not True or live.get("status") != "started":
        return None
    if live.get("match_id") != summary.get("id"):
        return None
    clock = live.get("clock") or {}
    minute, h, a = clock.get("minute"), live.get("score_home"), live.get("score_away")
    if not all(type(x) is int and x >= 0 for x in (minute, h, a)):
        return None
    observed = timestamp(live.get("fetched_at"))
    kickoff = timestamp(summary.get("time_utc"))
    if (live.get("stale") or not kickoff or not observed or observed < kickoff
            or not -30 <= (now-observed).total_seconds() <= 180):
        return None
    home = (summary.get("home_team") or {}).get("name")
    away = (summary.get("away_team") or {}).get("name")
    if not home or not away:
        return None
    return {
        "id": summary["id"], "competition_id": competition_id,
        "home_team": home, "away_team": away, "home_goals": h, "away_goals": a,
        "minute": minute, "clock": clock.get("display") or str(minute), "period": clock.get("period"),
        "kickoff_utc": kickoff.isoformat(), "observed_at": observed.isoformat(),
        "context": match_context(live),
    }


def unavailable_card(summary, competition_id, reason):
    """Publish fixture identity and a coarse status, never an unverified score."""
    names = [summary.get(key) for key in ("home_team", "away_team")]
    home, away = (team.get("name") if isinstance(team, dict) else None for team in names)
    if not all(isinstance(name, str) and name.strip() for name in (home, away)):
        return None
    return {"id": summary["id"], "competition_id": competition_id,
            "home_team": home, "away_team": away, "reason": reason}


def unavailable_reason(summary, live, now):
    if not isinstance(live, dict) or live.get("match_id") != summary.get("id") or live.get("status") != "started":
        return "unverified"
    observed = timestamp(live.get("fetched_at"))
    if live.get("stale") or (observed and (now-observed).total_seconds() > 180):
        return "delayed"
    return "unverified"


def snapshot(api_key, now, fetch=get_json):
    if not api_key:
        raise ValueError("PitchAPI key unavailable in Actions.")
    catalogue = unwrap(fetch("/leagues", api_key), "leagues")
    if not isinstance(catalogue, list):
        raise ValueError("Unexpected PitchAPI league catalog.")
    comp_by_provider = {}
    for comp, (country, aliases) in REGISTRY.items():
        candidates = matching_leagues(catalogue, country, aliases)
        if len(candidates) == 1 and candidates[0].get("id"):
            comp_by_provider[candidates[0]["id"]] = comp
    if not comp_by_provider:
        raise ValueError("No supported competitions in the PitchAPI catalog.")
    event_ids = {}
    days = [now.date()] if now.hour >= 4 else [(now - timedelta(days=1)).date(), now.date()]
    for d in days:
        payload = fetch(f"/date/{d}", api_key, {"status": "all"})
        matches = unwrap(payload, "matches")
        if not isinstance(payload.get("data"), dict) or not isinstance(matches, list):
            raise ValueError("Unexpected PitchAPI fixture response.")
        for row in matches:
            if not isinstance(row, dict) or not re.fullmatch(r"m_[A-Za-z0-9]{1,32}", str(row.get("id"))):
                continue
            league = (row.get("league") or {}).get("id")
            status = str(row.get("status") or "").casefold().replace(" ", "_").replace("-", "_")
            if status in IN_PLAY and league in comp_by_provider:
                event_ids[row["id"]] = (row, comp_by_provider[league])
    live_matches, unavailable, misses = [], [], 0
    # Even across simultaneous fixtures this stays below the provider's 60/minute live cap.
    bounded_matches = list(event_ids.values())[:40]
    for row, comp in bounded_matches:
        try:
            payload = fetch(f"/matches/{row['id']}/live", api_key)
            live = unwrap(payload)
            score = live_row(row, live, now, comp)
            if score:
                live_matches.append(score)
                continue
            reason = unavailable_reason(row, live, now)
        except (RuntimeError, KeyError, ValueError, AttributeError, TypeError):
            reason = "source_error"
        misses += 1
        card = unavailable_card(row, comp, reason)
        if card:
            unavailable.append(card)
    for row, comp in list(event_ids.values())[40:]:
        card = unavailable_card(row, comp, "queue")
        if card:
            unavailable.append(card)
    return {"version": 1, "generated_at": now.isoformat(), "source": "PitchAPI",
            "active_count": len(event_ids), "unavailable_count": misses + len(event_ids)-len(bounded_matches),
            "matches": live_matches, "unavailable_matches": unavailable}



def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    result = snapshot(os.getenv("PITCHAPI_API_KEY"), datetime.now(UTC))
    args.output.write_text(json.dumps(result, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Live rows: {len(result['matches'])}; unavailable: {result['unavailable_count']}")


if __name__ == "__main__":
    main()

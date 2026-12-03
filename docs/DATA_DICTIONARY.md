# Canonical match data dictionary

## Fixture table: `data/processed/fixtures_2627.csv`

One row per match known from the source fixture or results file. Results-only matches are included so historical outcomes are not dropped when the upstream fixture file contains only the remaining schedule.

- `match_id`: stable project identifier derived from competition, season, local date and normalized team names.
- `source_match_id`: source-provided ID when available; blank for this adapter.
- `competition_id`: stable identifier from `config/data_sources.json`.
- `season`: project season, `2026/27`.
- `kickoff_date_local`, `kickoff_time_local`: source date and time preserved as supplied.
- `kickoff_utc`: blank until a reliable timezone/offset is available for the source record.
- `home_team_id`, `away_team_id`: blank until a stable team crosswalk is introduced.
- `home_team`, `away_team`: source team labels, preserved for auditability.
- `match_status`: `scheduled` or `completed`.
- `match_type`: `league` for the competitions in this source.
- `source`, `source_url`, `retrieved_at_utc`: provenance fields.

## Result table: `data/processed/results_2627.csv`

One row per match with both full-time scores present. It joins to fixtures through `match_id`.

- `home_goals`, `away_goals`: final score.
- `half_time_home_goals`, `half_time_away_goals`: blank when the source does not provide a half-time score.
- `result_status`: `final` for a settled score.
- `source`, `source_url`, `retrieved_at_utc`: provenance fields.

Results and post-match statistics must stay separate from pre-match feature inputs. Goal-event files remain in the raw archive until a separate event-level schema is defined.

## Availability and backtesting

- Source kickoff timestamps are not reliable enough to populate UTC. The normalizer therefore retains source-local date/time and leaves `kickoff_utc` blank instead of guessing.
- Stable team IDs are not supplied by this source; team names are not silently converted to IDs.
- Model A/B backtests must use only features whose availability is known by the prediction cutoff.
- Schemas are versioned contracts; extend them through documented changes.

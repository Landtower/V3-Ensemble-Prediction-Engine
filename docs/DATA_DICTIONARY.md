# Initial data dictionary

- `match_id`: stable canonical match identifier within this project.
- `source_match_id`: provider's original match identifier.
- `competition_id`: stable identifier from `config/leagues.json`.
- `kickoff_utc`: scheduled/actual kickoff timestamp in ISO-8601 UTC.
- `match_type`: official competition type; friendlies are excluded.
- `feature_cutoff_utc`: latest timestamp at which input information was available for a prediction.
- `odds_timestamp_utc`: timestamp at which the quoted price was observed.
- `retrieved_at_utc`: time this project retrieved the source record.

Schemas are initial contracts and may be extended through documented, versioned changes.

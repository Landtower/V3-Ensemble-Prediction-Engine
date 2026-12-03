# V3 Ensemble Prediction Engine

A reproducible football data, prediction and walk-forward backtesting project for the 2026/27 season.

## Project status

This repository is the single source of truth for the project. The initial commit contains the project scaffold and data contracts; it does **not** yet contain imported match data or a validated prediction model.

## Scope

- Official competitive matches only; exclude friendlies and preseason.
- Leagues: Premier League, Championship, Bundesliga, 2. Bundesliga, La Liga, Serie A, Ligue 1, Eredivisie, Primeira Liga, Türkiye Süper Lig, Türkiye 1. Lig and Japan J1 League.
- Chronological walk-forward evaluation: every prediction must use information available before that match's kickoff.
- Model A: pre-match data available before the match.
- Model B: Model A plus confirmed matchday lineups, only where publication time is known to precede kickoff.
- Evaluate all markets for which reliable pre-match odds and settled outcomes are available. Missing market coverage must be reported, not imputed.

## Repository layout

- `config/`: league registry and project settings.
- `data/raw/`: immutable source snapshots, organized by provider.
- `data/processed/`: normalized fixtures, results and team-match features.
- `data/predictions/`: timestamped out-of-sample predictions.
- `data/reports/`: quality and backtest reports.
- `docs/`: data contracts, methodology and source notes.
- `src/v3_engine/`: ingestion, validation, feature engineering, models and backtesting.
- `tests/`: automated tests.

## Data integrity rules

1. Keep source files unchanged under `data/raw/`; record provider, retrieval time and source URL.
2. Store match kickoff in ISO-8601 with timezone; normalize to UTC in processing.
3. Never use post-match or post-kickoff information in pre-match features.
4. Keep source timestamps for odds, lineups and other time-sensitive data.
5. Do not silently fill missing values or infer unavailable odds/results.
6. Preserve source identifiers and maintain a mapping to the canonical match ID.
7. Separate training, validation and test periods chronologically.

## Quick start

Requires Python 3.11 or later.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Current implementation status

The scaffold defines the initial folder structure, league registry and CSV contracts. Provider adapters, ingestion jobs, model implementations and backtest execution are pending. No performance claims should be made until those components have been implemented and tested against verified historical data.

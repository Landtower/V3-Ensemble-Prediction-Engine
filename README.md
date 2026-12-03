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
- `src/v3_engine/`: source synchronization, data validation, feature engineering, models and backtesting.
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

The repository includes the 12-league registry, pinned-commit Open-Matchday sync, data-quality validation, canonical fixtures/results, and a score-only Model A Poisson baseline with date-safe walk-forward evaluation and 100,000 reproducible Monte Carlo score draws per match for Model A and its league-average benchmark. Simulated outputs include 1X2, goal totals, both-teams-to-score, team-goal lines and most-likely score. The richer model families (Dixon–Coles, bivariate Poisson, xG–Skellam, Bayesian, XGBoost, LightGBM, time-dependent goals, player effects), bootstrap/scenario analysis, stacking and calibrated ensemble have not yet been implemented. The latest verified snapshot contains 4,151 matches (1,752 completed and 2,399 scheduled). This is an initial baseline, not a tuned production model. Open-Matchday does not provide reliable kickoff UTC offsets; no odds or timestamped lineup inputs are used, so market-performance claims and Model B evaluation remain pending.

## Data synchronization

The Open-Matchday workflow runs daily at 00:30 UTC and can also be started manually from **Actions → Sync Open-Matchday data → Run workflow**. It downloads the documented fixtures, results and goal-event CSVs into `data/raw/open_matchday/current/`, runs quality checks, and commits the source snapshot plus reports. Large, undocumented odds-market exports are deliberately excluded pending timestamp and rights review.

For a local run:

```bash
v3-sync-open-matchday
v3-validate-open-matchday
```

Open-Matchday is restricted to informational, non-commercial use and requires attribution for public use. Underlying provider terms also apply. Do not use these data in paid products or commercial redistribution without permission; see [docs/OPEN_MATCHDAY_ADAPTER.md](docs/OPEN_MATCHDAY_ADAPTER.md).

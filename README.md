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

The repository includes the 12-league registry, pinned-commit Open-Matchday sync, quality validation and leakage-safe full-time and first-half Poisson baselines. The sync normalizes prior full-time and half-time scores, and preserves post-match shots, shots on target, fouls, corners and cards in a separate table explicitly marked as post-match only. The first-half forecast uses only half-time scores from earlier source-local dates. Both workflows produce 100,000 deterministic Monte Carlo draws per match and report 1X2, totals, BTTS, team goals and modal score markets; first-half outputs are stored separately. Latest committed snapshot: 4,151 fixtures, 1,752 completed, 1,752 team-stat rows, 4,151 full-time forecasts and 4,151 first-half forecasts; only 1,279 completed fixtures have usable half-time labels. These remain baseline models. Dixon–Coles, bivariate Poisson, Bayesian and time-decayed models, xG/Skellam forecasting (historical xG import is available for five leagues only), XGBoost, LightGBM, player-effect modeling, bootstrap/scenario/sensitivity analysis, stacking, optimized ensemble weights and probability calibration are still pending. Open-Matchday does not provide reliable kickoff UTC offsets, timestamped odds or confirmed lineup publication times. A separate pinned OpenPlay source imports historical xG through 2025/26 for five leagues only; it does not provide current-season xG. See [docs/OPENPLAY_ADAPTER.md](docs/OPENPLAY_ADAPTER.md).

## Data synchronization

The Open-Matchday workflow runs daily at 00:30 UTC and can also be started manually from **Actions → Sync Open-Matchday data → Run workflow**. It downloads the documented fixtures, results and goal-event CSVs into `data/raw/open_matchday/current/`, runs quality checks, and commits the source snapshot plus reports. Large, undocumented odds-market exports are deliberately excluded pending timestamp and rights review.

For a local run:

```bash
v3-sync-open-matchday
v3-validate-open-matchday
```

Open-Matchday is restricted to informational, non-commercial use and requires attribution for public use. Underlying provider terms also apply. Do not use these data in paid products or commercial redistribution without permission; see [docs/OPEN_MATCHDAY_ADAPTER.md](docs/OPEN_MATCHDAY_ADAPTER.md).

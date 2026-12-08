# Evaluation methodology

## Walk-forward protocol

For each fixture in chronological kickoff order:

1. Freeze the information set at the prediction cutoff.
2. Exclude any feature whose event/publication timestamp is later than that cutoff.
3. Fit or update the model using only eligible earlier matches.
4. Generate and persist the prediction before joining the final result.
5. After settlement, append the actual outcome and calculate metrics.

## Model definitions

- **Model A:** features demonstrably available before kickoff.
- **Model B:** Model A plus confirmed starting lineups, provided the lineup publication timestamp is before kickoff. If publication time cannot be verified, the lineup feature is excluded.

## Model A baseline

The initial Model A is an independent-Poisson score baseline using only full-time scores from earlier matches in the same competition.

- Home and away scoring/conceding rates are estimated separately, with league averages and fixed pseudo-count priors to shrink small team samples.
- The model uses an expanding history. It excludes every match from the target's source-local calendar date because reliable kickoff UTC offsets are unavailable; this avoids using a same-day result that may have started earlier in another timezone.
- The forecast is generated before actual goals and result labels are attached. The backtest reports 1X2 accuracy, log loss, multiclass Brier score, and home/away goal MAE.
- The current snapshot only includes 2026/27 season-to-date results, so early fixtures have a cold start and there is no previous-season warm start.

- Every fixture is also sampled 100,000 times per current forecast stream (team-rate Poisson Model A and league-average benchmark) using deterministic match/model seeds. These Monte Carlo draws produce 1X2, goals-total, both-teams-to-score, team-goals and most-likely-score estimates; the analytical probabilities remain available for backtest metrics.
- This baseline does not use odds, lineups, or post-match statistics. It is a starting point for comparison, not a performance claim or betting recommendation.

## Historical xG Skellam stream

The pinned OpenPlay CC BY 4.0 snapshot supplies match xG for five competitions from 2014/15 through 2025/26. For each 2026/27 fixture, only xG rows whose conservative availability date is strictly earlier than the fixture's local date are eligible. Team home/away xG for and against rates are exponentially weighted with a 730-day half-life and shrunk toward competition rates. Independent Poisson goals are sampled 100,000 times; their goal difference follows the Skellam distribution. The stream currently forecasts 1,752 fixtures and was evaluated on 598 completed matches across the five supported competitions. It does not provide live 2026/27 xG, confirmed lineups or player availability.

## Additional full-time score models

The statistical suite uses the same strict prior-local-date cutoff as Model A and runs 100,000 deterministic draws per model and fixture. It emits 1X2, totals 0.5–5.5, BTTS, team-goal lines and modal score for each stream.

- Time-decayed Poisson weights earlier same-competition scores with a 365-day half-life.
- Elo-adjusted Poisson updates team ratings only after the target date is forecast; its K-factor and home adjustment are fixed, not optimized.
- Dixon–Coles applies a low-score correction with fixed rho = -0.08; rho has not yet been fitted.
- Bivariate Poisson adds a shared scoring component.
- Bayesian Gamma–Poisson draws rates from a Gamma posterior before sampling goals.

In the current 2026/27 snapshot, every stream forecasts 4,151 fixtures and has 1,752 settled full-time outcomes. Accuracy, log loss and Brier score are recorded per model in `data/reports/statistical_model_suite_2627.json`. The chronological V3.1 ensemble combines all available streams per fixture; xG–Skellam is present only in its five supported leagues. Stacking weights and expected-goal rates are optimized from earlier settled forecasts, and temperature scaling is fit to earlier out-of-sample ensemble predictions. See data/reports/ensemble_validation_2627.json.

## First-half baseline

A separate independent-Poisson first-half score model is evaluated chronologically using only prior half-time goals. It excludes all target-day outcomes for the same timezone reason. Team scoring and conceding rates are shrunk toward competition-level first-half averages with fixed pseudo-count priors. Each fixture receives 100,000 deterministic Monte Carlo draws, producing first-half 1X2, totals 0.5–5.5, BTTS, team-goal lines and the modal half-time score. These outputs and metrics are stored separately from full-time forecasts. The integrated ensemble CSV carries the first-half market fields alongside its full-time markets; the first-half stream itself remains its own Poisson model.

## V3.1 ensemble, calibration and uncertainty

For each fixture, the ensemble uses every base model that has coverage for that fixture. xG–Skellam is limited to five competitions; the other full-time streams cover the 18 registered competitions. Weight fitting uses only compatible settled forecasts from earlier source-local dates, with equal weights until at least 30 compatible matches are available. A target date is frozen before that date's results enter training. Expected goals and 1X2 probabilities are blended with the same chronological simplex weights. Temperature scaling is fitted only to prior out-of-sample ensemble predictions.

The ensemble runs 100,000 deterministic score simulations per fixture and emits 1X2, totals, BTTS, modal correct score, team-goal lines and first-half fields. ensemble_validation_2627.json reports 1,000-resample bootstrap confidence intervals for settled-match Brier score and log loss. ensemble_scenarios_2627.csv records low/high scoring and one-sided attack-rate stress tests; those are rate counterfactuals, not lineup-specific predictions.

## Post-match statistics

The normalized `team_match_stats_2627.csv` table preserves shots, shots on target, fouls, corners and cards from completed Open-Matchday results. Every row carries `feature_timing=post_match_only`; these values are never valid for that match's pre-match forecast. They may only be used for later fixtures after their source-local match date, with same-day results excluded.

## Market coverage

Only evaluate markets with a verifiable pre-match price and a verifiable settled outcome. Store bookmaker, market, selection, odds and odds timestamp separately. Do not synthesize missing odds or outcomes.

## Leakage controls

Every time-dependent feature must carry an availability timestamp. The backtest must assert that feature availability is less than or equal to the prediction cutoff. Final scores, post-match statistics and closing prices published after kickoff are not valid pre-match inputs unless the exact timestamp proves otherwise.

### MatchLab market display

The full-time top three scores, their combined probability, and simulated goal
markets use the same seeded ensemble goal draws. The calibrated 1X2 probabilities
are a separate output; joint outcome-and-BTTS probabilities use the goal draws
and must not be read as calibrated 1X2 prices. Old snapshots are replayed only
when the saved top score and its frequency agree, otherwise only the saved score
can be shown. Displaying three scores does not improve predictive accuracy.

The first-half probabilities are the existing separate half-time model, shown
after 20 earlier same-league results with half-time scores. Cards, corners, shots
and fouls are experimental total-count estimates: combine the observed frequency
from each team's earlier matches with a smoothed league-frequency prior of weight 24.
Require at least 30 prior completed league matches with both sides' counts for
each statistic independently. Exclude the target date, non-completed matches and
missing counts; distinguish valid zeros from blanks. Show no price or forecast
for unsupported markets, and do not infer card or corner forecasts from goals.

### Live MatchLab tab

A separate GitHub Actions workflow uses the existing PitchAPI secret to publish
only active matches' selected live values to a public `live-feed` branch. The
UI fetches the sanitized JSON only while its Live tab is open. Scheduling is
approximately every five minutes, subject to Actions and CDN delays; this is
not a real-time stream. Stale, failed, finished or unverified snapshots must not
be shown as active. The browser never receives the provider credential.

An in-play estimate uses the pre-match V3 expected goal rates, scaling them
by the fraction of regulation time remaining, then adds the already observed
score to each candidate result. Its three score lines, 1X2, totals and BTTS are
separate from the pre-match output. There is no live calibration, red-card
effect, injury or tempo model, and no extra-time or stoppage-time projection.
The estimate is not available when the feed cannot be safely matched to a
single V3 fixture. Manual input is always identified as an illustrative
scenario and does not alter the frozen pre-match data. No bookmaker prices
or actions are involved.

### Performance / live forecast history

The Performance tab calculates 1X2, 3.5-over, BTTS and exact-score top-three
hit rates on settled fixtures with the relevant V3 forecasts. Probability
bins report their sample size, mean forecast and actual frequency. 1X2 bins
use the model's top outcome; 1X2 Brier uses all three outcome probabilities.
Binary hit rates use 50%; top-three confidence uses the sum of probabilities.
These reconstructed historical results are not betting returns or an
immutable prospective forecast archive.

The live job separately records the first eligible fresh score-feed update
per fixture at minutes 30, 60 and 75 (up to four minutes later), and the
actual halftime period. It stores the observed minute, timestamp, V3 snapshot
version, rates, probabilities and available contextual red card/xG numbers.
Missing intervals are never filled from final results. A temporary inability
to obtain a public V3 rate skips the archive entry, not the score update.
The public archive keeps the latest 20,000 records.

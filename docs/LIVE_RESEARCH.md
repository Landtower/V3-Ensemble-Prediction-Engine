# MatchLab live forecast audit (2026-12-08)

## Evidence and operational choices

- [Dixon & Robinson](https://doi.org/10.1111/1467-9884.00152): retain
  pre-match team strengths and condition on time and score; a match need not have
  uniform scoring intensity. The observed score is an already-settled part of
  full-time outcomes, not on its own a new rating of team quality.
- [Maia et al.](https://www.sciencedirect.com/science/article/pii/S0169207025001025):
  red cards, score difference and stoppage time can affect scoring intensity.
  Their fitted coefficients are specific to their data; do not transfer
  them untested to V3 competitions.
- [Klemp et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC8683419/):
  pre-game expectations were a strong anchor for second-half forecasting;
  event and tracking measures did not demonstrate significant incremental
  predictive power in their test. Treat possession, shots and xG as
  hypotheses, not automatic boosts.

## Our chronological test

Inputs were the pre-kickoff V3 goal rates from the 2026-12-08 snapshot,
both verified halftime team scores, then the final regulation result as
label. Nothing played on the target date contributes to its fit. Selection
and evaluation use separate chronological blocks. A study of this stored
snapshot does not replace prospective validation on archived live packets.
Run `python scripts/evaluate_live_matchlab.py --out audit.json`.
See `live_calibration_backtest_2026-12-08.json` for all candidate scores.

| 340 later matches at halftime | Simple time model | Learned halftime rate |
|---|---:|---:|
| 1X2 log loss | 0.83256 | 0.82852 |
| 1X2 Brier (sum across classes) | 0.47922 | 0.47787 |
| Over 3.5 Brier | 0.15256 | 0.15254 |
| Over 4.5 Brier | 0.09756 | 0.09736 |
| Both teams to score Brier | 0.16616 | 0.16762 |

Lower is better. The paired, match-date bootstrap interval for the log-loss
difference includes zero (−0.01184 to +0.00249). Call this a limited pilot, not
a proven accuracy improvement. There were 1,309 matched halftime observations
across ten domestic leagues; the 381-match selection block also favored the
time-only correction on 1X2. The 30/60/75-minute experiment used only the
231 German fixtures whose scored goal sequence was complete. Score-state
adjustment did not win consistently at earlier checkpoints, and there were
only 67 later matches per checkpoint. None of those factors is a default.

The live UI enables the fixed left-to-play rate adjustment only at a confirmed
halftime, for the ten audited competitions, on dates after 2026-12-06.
Other dates, minutes and competitions use the base model. Preserve one coherent
score distribution across markets even though the small BTTS result worsened.
PitchAPI xG and red-card counts appear as context only when provided as
unambiguous numeric values. They do not affect the forecast yet. Extra time,
added minutes and on-pitch effects remain outside this pilot. Next test:
timestamped snapshot replay at 30/45/60/75, stratified by league and time, with
score/clock-only baseline, red cards, then xG increments, then optional odds.

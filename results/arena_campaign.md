# Arena campaign: every attack, many times, with 95% ranges

Numbers: `results/arena_campaign_summary.csv` (one row per attack and per size), runs: `results/arena_campaign.csv`.
Before the false-alarm check: `results/arena_campaign_summary_v1_blind.csv`.
Rebuild: `PYTHONPATH=src python scripts/arena_campaign.py --runs 200` (runs already done with the same code are skipped).

## How it was run

- Each run injects one attack on one home at a clean moment of the test months (August to December 2025, seed 42), at the low, middle or high size of the simulator's own range, and records what VoltTrust said (`arena.self_test`). Homes whose readings were not collected over the attack, or that already had an alert running, are skipped, never counted as misses.
- Attack length: 6 h by default, 24 h for voltage drift, 72 h for slow attacks (theft, current-sensor faults, noise growth) and for the blind attacks. 72 h is the longest span a home can be judged fairly: about 1 reading in 10 is never collected, so past three days almost no home has every reading.
- Inverter attacks run only on the 3 homes that share their inverter reading (M043, M045, M048): no other home has a reading to falsify.
- The five blind attacks were written by a red team that never saw the detector (`docs/blind_attacks.md`).

Columns: **on the home** = an alert names the attacked home (95% range in brackets). **Anywhere** = on the home, or an energy-gap alert on its phase. **Right verdict** = the home's alert says "data problem". **Among 3 to check** = an energy-gap alert lists the home among the three to check first; theft is never pinned on one home.

## Results (detector with the false-alarm check)

| Attack | Runs | On the home | Anywhere | Right verdict | Among 3 to check |
|---|---:|---|---:|---:|---:|
| `coordinated_fdi` | 200 | 100% (98%–100%) | 100% | 100% | 0% |
| `dropout` | 200 | 100% (98%–100%) | 100% | 100% | 0% |
| `stuck` | 200 | 100% (98%–100%) | 100% | 96% | 8% |
| `tamper_report` | 200 | 100% (98%–100%) | 100% | 100% | 18% |
| `meter_end_of_life` | 200 | 100% (98%–100%) | 100% | 100% | 0% |
| `bias_voltage` | 200 | 99% (96%–100%) | 99% | 99% | 0% |
| `clock_skew` | 200 | 94% (90%–97%) | 96% | 94% | 6% |
| `spike` | 200 | 91% (86%–94%) | 91% | 91% | 0% |
| `replay` | 200 | 82% (76%–86%) | 84% | 80% | 11% |
| `noise_growth` | 200 | 71% (64%–77%) | 71% | 71% | 0% |
| `drift_voltage` | 200 | 41% (34%–48%) | 41% | 41% | 0% |
| `pv_inflated_report` | 87 | 41% (32%–52%) | 41% | 41% | 0% |
| `pv_reading_stuck` | 29 | 41% (26%–59%) | 41% | 41% | 0% |
| `theft_bypass` | 200 | 0% (0%–2%) | 81% | 0% | **62%** |
| **Blind red team** | | | | | |
| `weather_matched_replay` | 200 | 100% (98%–100%) | 100% | 76% | 55% |
| `fake_outage_alarm` | 133 | 99% (96%–100%) | 99% | 99% | 0% |
| `band_edge_shaving` | 200 | 82% (76%–87%) | 88% | 76% | 12% |
| `neutral_diversion` | 200 | 19% (14%–25%) | 72% | 0% | 42% |

Theft is caught on the phase, as designed: 81% of thefts raise an energy-gap alert, and 62% put the stolen-from home among the three to check (76% on the full Phase 1 year).

## What the blind red team found, and what changed

- **Fake outage alarm: 0% before, 99% after.** The detector never checked a pushed power-cut alarm against the readings. It now flags a power-cut alarm whose own meter's minimum voltage never drops (`alarm_contradicted`, a data problem: "false alarm"). Of the 240 genuine power-cut alarms in the year, 2 trip it. The check was designed after seeing the blind result; the 99% is measured on the same campaign moments, so read it as "the blind spot is closed", not as a second blind test.
- **Load-correlated read loss: 0% (2% anywhere), kept as a known limit.** The attacker makes the collection of a home's peak batches fail. About 1 batch in 10 is lost anyway, one home at a time, so a rule fast enough to catch it within 72 h would add about as many false alerts as the whole detector raises today. The registers still count every kWh, so no billed energy is hidden. It is left out of the twin's attack menu.
- Every other result is unchanged by the new check.

## Too slow for a 72-hour test

Current-sensor faults build up over days. The Arena cannot judge a home fairly past 72 h, so these come from the full Phase 1 year (test months, `results/recall_by_type.csv`):

| Fault | Caught in 72 h (Arena) | Caught over the year | Median time to detect |
|---|---:|---:|---:|
| `drift_current` | 0% | 7 of 8 | 128 h |
| `bias_ct_gain` | 3% on the home, 32% anywhere | 5 of 6 | 190 h |

## Limits

- Simulated data only (seed 42); the real STEG bills (`phase1/data`, kept private under Zindi's terms) check volume and data problems, not these attacks.
- Inverter attacks rest on 3 homes: 29 and 87 runs, so their ranges are wide.
- Fewer than 200 runs mean too few testable homes at some moments (fake outage alarm: 133).

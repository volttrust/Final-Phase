# Role 3: Governance

**Your job in one line:** make every promise about "who decides" actually true in the code, and give the system an honest "I'm not sure".

Goals 2 and 3 of the brief are yours. Today the policy file promises more than the code does; a judge who reads `router.py` next to `dashboard.py` will notice.

## What you deliver

| # | Item | Done when | Days |
|---|---|---|---|
| A2 | **Wire the router for real** | All hard triggers can fire from real alerts; timeouts and undo are enforced; the circuit breaker survives a page refresh | 3 to 5 |
| A3 | **Trusted data stream** | T1 and T2 actions write a cleaned copy of the readings; error vs true values reported before and after | 5 to 7 |
| A4 | **"I don't know" verdict** | Split conformal on the validation months; alerts with more than one plausible verdict are marked uncertain and go to a person | 6 to 8 |
| B1 | **Incident grouping** | Alerts from one cause on one feeder become one incident and one review; reviews per day before and after | 9 to 11 |
| B2 | **Confidence learns from operators** | Approve or override updates that rule's right/wrong counts; override twice and the next similar alert goes to a person | 11 to 13 |

## A2 in detail: what is broken today

- `Event` fields **`uncertain`, `novelty`, `detectors_agree`, `customers_affected`, `kw_affected`, `proposed_action`** are never set by any caller, so five hard triggers in `policy.yaml` can never fire. Set them in `Event.from_verdict` from the alert record (Detection adds the inputs by day 6).
- `timeouts_minutes` and `undo_window_minutes` in the policy are **read by nothing**. Enforce them: an unanswered T3 falls back to the safe default after its timeout; undo is refused after 15 minutes. Both write a log row.
- The circuit breaker counts in memory (`deque`), and the dashboard builds a new router on each rerun. Count automatic actions from the decision log in SQLite instead.
- Add a test for each fix in `escalation/test_router.py`.

## A3 in detail

- Output: `results/trusted_readings.parquet` — reported readings where suspect values are flagged and replaced by the physics estimate (already computed in `features.py` residuals).
- Measure mean absolute error against `data/meters_true.parquet`, raw vs cleaned, on the test months. This becomes one headline number: "VoltTrust cut the error in the data by X %".

## A4 in detail

- Calibrate on May to July only. Nonconformity score from the rule confidences; target coverage 90 %.
- Report on the test months: share of alerts marked uncertain, and accuracy of the rest.
- The router already turns `uncertain=True` into T3 with the reason "more than one verdict possible".

## The numbers you own

- 822 of 1,446 alerts (57 %) go to a person today, mostly the "5 or more meters" rule. B1 should cut this sharply; report it.
- Confidence calibration error is 0.075 against a 0.08 target. Re-measure after A4 and B2; don't let it get worse.
- One rule (`group_voltage_rise`, single) states 0.73 but was right 0.58 of the time. B2 should pull it down.

## Files you own

`escalation/router.py`, `escalation/policy.yaml`, `escalation/test_router.py`, `src/volttrust/detect/calibrate.py`, new code for the cleaned stream and incidents.

## What you present

Pitch part 5, "who decides". The lines "can be undone" and "I'm not sure" are only said if A2 and A4 are done. Be ready for: "More than half your alerts go to a person. Too many?" Answer with your B1 number.

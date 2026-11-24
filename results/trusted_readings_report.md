# A3: trusted data stream, results on the test months (Aug to Dec)

Numbers: `results/trusted_readings_report.csv`. Stream: `results/trusted_readings.parquet`.
Rebuild: `python scripts/trusted_readings.py`. Method: `src/volttrust/detect/clean.py`.

## Headline

**VoltTrust cut the error in the voltage data by 48 %, and in the data as a whole by 17 %** (the average over voltage, current and power).

## What is cleaned

- Only readings behind an **automatic** decision: alerts whose incident the router decided at **T1 or T2**, with a **data problem** verdict, on one home meter, inside the alert window.
- Alerts waiting for a person (T3) or logged only (T0) are never cleaned. Real grid events and equipment faults are never cleaned either, because their readings are true.
- A suspect value is replaced by the physics estimate already in `features.py`:
  - **voltage**: from the feeder voltage model, fitted on January to April;
  - **power**: from the energy registers;
  - **missing current**: from P / (V × PF).
- A value is replaced only if it is more than K = 2 normal errors away from the estimate. K was chosen on May to July.
- Each row of the stream says whether it was `flagged`, which channels were `replaced`, and `why` (alert, tier, method).

## Results (test months, every reading of every home meter: 629,670 values per channel)

| Channel | Mean abs. error, raw | Mean abs. error, cleaned | Error cut | Values replaced | Better | **Worse** |
|---|---|---|---|---|---|---|
| Voltage (V) | 0.521 | 0.269 | **−48.4 %** | 19,258 | 19,243 | **15** |
| Power (kW) | 0.00273 | 0.00263 | **−3.7 %** | 14,826 | 14,064 | **762** (5 %) |
| Current (A) | 0.00839 | 0.00839 | 0 % | 0 | – | – |

- **Gaps filled:** 869 missing readings per channel now have a value, which the raw data did not have. Their error is 0.22 V for voltage, 0.086 kW for power and 0.37 A for current. They are not in the table above, because raw has no value to compare.
- **T3 never cleaned:** 0 values replaced in a T3 or T0 window, and 0 outside an automatic data-problem window. 580 automatic data-problem alerts were cleaned.

## Honest reading

- **Voltage is where cleaning works:** the feeder model, anchored on the substation meter, recovers voltage bias, drift and spikes almost perfectly. Only 15 of 19,258 replaced values got worse.
- **Power gains little, and 762 power values got worse.** These come mostly from rescaling power along with a corrected voltage: the rescale is right on average but not for every interval. On balance the power error still goes down.
- **Current is not improved.** On May to July, rebuilding a reported current from P / (V × PF) made more values worse than better, so a reported current is never replaced. The same went for a frozen power during a "stuck" alert. This was decided on the validation months, before looking at the test months.
- **Most of the data is clean**, so most values are untouched. The cut is measured over all readings, not only the bad ones. On the replaced values alone, the voltage error falls from 8.4 V to 0.15 V.

## Where the true readings come from

`data/meters_true.parquet` is not in `data/`. The script rebuilds it with the simulator from `data/config.json` in a temporary folder. It uses the rebuilt truth only after checking that the rebuilt `meters.parquet` is identical to ours, and it writes nothing in `data/`.

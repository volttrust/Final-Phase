# Blind red-team attacks

**Protocol.** These five attacks were drafted and implemented on 8 December 2026 by an
independent red team that had read only the public `README.md` and the simulator under
`src/volttrust/sim/`, with no access to the detector, its tests, or its results. They are
deliberately blind: because the team never saw how detection works, the attacks cannot have
been tuned to pass or fail it, which is the point of an independent evaluation.

They live in `src/volttrust/sim/blind_attacks.py` and are **not** wired into the simulator's
scheduling; the module edits no existing file. Each uses the simulator's own event tuple
`(k, meter, s, e, etype, params)` and mutates the channel arrays in place, the same way
`anomalies.apply_sensing` / `apply_reporting` / `apply_inverter` do. Attacks that change active
power rebuild the energy registers over `[s, e)` anchored at `s-1`, exactly as the simulator's
`replay` branch does, so reported energy keeps agreeing with reported power.

| id | layer | size parameter | default | range | writes |
|---|---|---|---|---|---|
| `neutral_diversion` | sensing | `max_diversion` | 0.35 | 0.15–0.6 | `meas` |
| `band_edge_shaving` | reporting | `fraction` | 0.08 | 0.02–0.2 | `rep` |
| `weather_matched_replay` | reporting | `scale` | 1.0 | 0.7–1.3 | `rep` |
| `load_correlated_read_loss` | collection | `drop_fraction` | 0.4 | 0.2–0.7 | `rep` + `ctx["collection_log"]` |
| `fake_outage_alarm` | alarm | `n_pulses` | 1 | 1–6 | `ctx["alarms"]` |

---

## 1. `neutral_diversion` (sensing)

**What it is.** A neutral or earth return path carries part of the load current around the
meter's current sensor. Over the event the diverted share ramps from 0 up to `max_diversion`,
so the meter under-registers more and more while voltage, power factor and the power identity
`P = V·I·pf` all stay internally consistent. Implemented by scaling `meas` current, active and
reactive power by `g(t) = 1 − max_diversion·t/n` and rebuilding the `meas` energy registers.

**Who and why.** A customer (or a complicit installer) who wants to pay less but have the meter
look healthy. The slow ramp is designed to read like a developing high-resistance / neutral
fault rather than a theft step, so it is likely to be filed as an equipment fault and, per the
README's own stated limit, to surface only slowly in the phase balance — pointing at a phase,
not a home.

**Parameters.** `max_diversion` ∈ [0.15, 0.6] (fraction of current diverted by the end of the
ramp); typical duration ~480 h (weeks). Requires `s ≥ 1`.

**Sources.** Classic metering fraud; data-attack taxonomy, <https://arxiv.org/pdf/2002.11011>.

## 2. `band_edge_shaving` (reporting)

**What it is.** Reported consumption is shaved progressively harder toward the end of a billing
month so the monthly total lands just under a STEG tariff-band boundary. The reduction ramps
from 0 to `fraction`; current, active and reactive power are scaled together (voltage and power
factor untouched) and the `rep` energy registers are rebuilt, so the reported data stays
physically consistent.

**Who and why.** A residential customer gaming Tunisia's progressive tariff. STEG bills the whole
month at the rate of the band reached, so crossing a boundary (notably 200 kWh/month) raises the
price on **every** kWh — a strong incentive to keep the reported total just below the line. About
85% of STEG clients sit below 200 kWh/month, so the 200 kWh edge is the sensitive one.

**Parameters.** `fraction` ∈ [0.02, 0.2] (peak share of reported power removed at the deadline);
typical duration ~72 h (the last days of a month). Requires `s ≥ 1`.

**Sources.** STEG tariff bands and the "whole consumption at the band reached" rule, F. Kourda,
Webdo, 31 May 2022, <https://www.webdo.tn/fr/actualite/national/comment-reduire-sa-facture-delectricite/132385/>;
band figures, <https://businessnews.com.tn/?p=1188344>.

## 3. `weather_matched_replay` (reporting)

**What it is.** Like the simulator's `replay`, but the replayed window is rescaled to the current
demand level before it is reported. Voltages and power factor are replayed as-is from `back_days`
earlier; current, active and reactive power are replayed and multiplied by `scale`; the energy
registers are rebuilt. This keeps the fabricated curve tracking current conditions.

**Who and why.** An attacker who can inject readings and knows that naive replay is caught because
it stops moving with its neighbours. Matching the replay to current weather / neighbour level
keeps the residual small, directly probing the system's headline "unseen attack caught" result.

**Parameters.** `scale` ∈ [0.7, 1.3] (multiplier on the replayed load; a scheduler would set it
from the ratio of the current same-phase neighbour mean to the replayed window's); structural
`back_days` default 7. Typical duration ~48 h. Requires `s − back_days·96 ≥ 0`.

**Sources.** False-data-injection against smart-meter load profiles, <https://arxiv.org/pdf/2301.10628>.

## 4. `load_correlated_read_loss` (collection)

**What it is.** Within the event window the reported series is split into collection batches; the
batches carrying the meter's highest load are dropped (every REPORT channel set to NaN, as a lost
batch reads) and recorded in the collection log as ordinary `read_failed` reads. The peaks are
simply never collected.

**Who and why.** An attacker on the communication path (PLC/GPRS, or jamming at the known 12-hour
collection windows) who biases *which* batches arrive. Since 5–15% batch loss is normal and logged,
and interpolation across a gap fills it with low values, hiding the peaks this way looks like
routine data loss rather than theft.

**Parameters.** `drop_fraction` ∈ [0.2, 0.7] (fraction of in-window batches dropped, chosen as the
highest-load ones); typical duration ~336 h (≈2 weeks). Needs `ctx["batch_len"]` and
`ctx["collection_log"]`.

**Sources.** Smart-meter FDI / collection-gap evasion, <https://arxiv.org/pdf/2301.10628>.

## 5. `fake_outage_alarm` (alarm)

**What it is.** Spurious `power_cut` / `power_restore` alarm pairs are pushed for a meter while its
load profile keeps reading a normal, energised voltage. No reading array is touched; the attack
only appends to `ctx["alarms"]`.

**Who and why.** An attacker aiming at grid operations rather than the bill. Alarms are pushed at
once and trusted ahead of the batched profile reconciliation, so a fabricated outage can provoke a
wrong crew dispatch or automated switching before any physics cross-check runs.

**Parameters.** `n_pulses` ∈ [1, 6] (cut/restore pulses within the window); typical duration ~2 h.
Needs `ctx["alarms"]`.

**Sources.** Data-attack taxonomy for power systems, <https://arxiv.org/pdf/2002.11011>.

---

## Candidates considered but not built in this file

- `substation_meter_bias` — biasing the feeder-head/substation reference meter. Out of scope here:
  the feeder-head meter is not part of the `meas`/`rep` home-channel dicts and is not one of the
  five layers, and wiring it in would require editing the simulator's generation.
- `phase_map_corruption` — recording a meter on the wrong phase so neighbour comparison uses the
  wrong peer group. A topology/metadata change, not an in-place array edit, so it does not fit the
  `apply_*` contract.
- `coordinated_sag_spoof` — several colluding meters faking a synchronous demand/voltage drop to
  look like a feeder event. Buildable as a multi-meter reporting attack; left out to keep layer
  coverage broad.
- `alarm_flood_dos` — a coordinated tamper-alarm burst to swamp the human escalation queue; shares
  the alarm layer with `fake_outage_alarm`.
- `unregistered_generation_backfeed` — illicit battery/genset/PV injection cutting net import; a
  real physical injection, so it belongs in the physical layer rather than the measurement layers
  this file targets.

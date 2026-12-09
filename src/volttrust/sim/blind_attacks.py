"""Blind red-team attacks for VoltTrust (Stage 2).

Written 8 December 2026 by an independent red team that had read only the public
README and the simulator under ``src/volttrust/sim/``. The team never saw the
detector, its tests, or its results, so these attacks cannot have been tuned to
how detection works.

They are NOT wired into the simulator's scheduling and this module does NOT edit
``anomalies.py`` or any other existing file. They reuse the simulator's own
injection style: an event is a tuple

    (k, meter, s, e, etype, params)

(the same shape ``anomalies.schedule_measurement`` emits), and the ``apply_*``
functions mutate the channel arrays in place, exactly like
``anomalies.apply_sensing`` / ``apply_reporting`` / ``apply_inverter`` do.

Which dict each attack writes
-----------------------------
- ``neutral_diversion``        (sensing)    -> ``meas``  (current / active / reactive power
                                                          and the ``meas`` energy registers)
- ``band_edge_shaving``        (reporting)  -> ``rep``   (current / active / reactive power
                                                          and the ``rep`` energy registers)
- ``weather_matched_replay``   (reporting)  -> ``rep``   (voltage x3, current, active, reactive,
                                                          power_factor and the energy registers)
- ``load_correlated_read_loss``(collection) -> ``rep``   (every REPORT channel -> NaN on the
                                                          dropped batches) and ``ctx["collection_log"]``
- ``fake_outage_alarm``        (alarm)      -> ``ctx["alarms"]`` only (no reading array is touched)

``ctx`` contract (only the keys an attack actually needs must be present)
-------------------------------------------------------------------------
- ``ctx["batch_len"]``:      int, intervals per collection batch (``load_correlated_read_loss``).
- ``ctx["collection_log"]``: list; ``load_correlated_read_loss`` appends one dict per dropped
                             batch: ``{"meter": m, "start": a, "end": b, "reason": "read_failed"}``
                             (``a``/``b`` are interval indices). A scheduler turns these into
                             rows of ``collection_log.csv`` and aligns ``s`` to a real batch edge.
- ``ctx["alarms"]``:         list; ``fake_outage_alarm`` appends
                             ``{"meter": m, "t": idx, "alarm": "power_cut"|"power_restore",
                               "event_id": etype}`` (``t`` is an interval index).

Energy-register consistency
---------------------------
Every attack that changes active power rebuilds the energy registers over the
event window ``[s, e)`` anchored at the value at ``s - 1``:

    E_import[s:e] = E_import[s-1] + cumsum(clip(P[s:e],  0, None)) * 0.25
    E_export[s:e] = E_export[s-1] + cumsum(clip(-P[s:e], 0, None)) * 0.25

This is exactly the rule ``anomalies.apply_reporting``'s own ``replay`` branch
uses, so the reported energy keeps agreeing with the reported power inside the
window. All such attacks therefore require ``s >= 1``; values outside ``[s, e)``
are left untouched (as in ``replay``, the register is not re-based after ``e``).
"""
from __future__ import annotations

import numpy as np

from .anomalies import DAY, REPORT

STEP_H = 0.25  # one 15-minute interval expressed in hours (energy register step)

# id -> menu/UI metadata and the single size parameter each attack exposes.
CATALOG = {
    "neutral_diversion": {
        "label": "Neutral diversion",
        "description": (
            "A neutral or earth return path carries part of the load current around the "
            "meter, so the meter slowly under-registers while every reported quantity stays "
            "internally consistent."
        ),
        "layer": "sensing",
        "size_param": "max_diversion",
        "default": 0.35,
        "range": [0.15, 0.6],
        "unit": "fraction of current diverted at the end of the ramp",
        "hours": 480,
        "source": "https://arxiv.org/pdf/2002.11011",
    },
    "band_edge_shaving": {
        "label": "Band-edge shaving",
        "description": (
            "Reported consumption is shaved harder toward the end of a month so the monthly "
            "total lands just under a STEG tariff-band boundary (for example 200 kWh/month)."
        ),
        "layer": "reporting",
        "size_param": "fraction",
        "default": 0.08,
        "range": [0.02, 0.2],
        "unit": "peak fraction of reported power removed at the deadline",
        "hours": 72,
        "source": "https://www.webdo.tn/fr/actualite/national/comment-reduire-sa-facture-delectricite/132385/",
    },
    "weather_matched_replay": {
        "label": "Weather-matched replay",
        "description": (
            "Earlier readings are replayed but rescaled to the current demand level, so the "
            "residual against same-phase neighbours stays small."
        ),
        "layer": "reporting",
        "size_param": "scale",
        "default": 1.0,
        "range": [0.7, 1.3],
        "unit": "multiplier applied to the replayed load",
        "hours": 48,
        "source": "https://arxiv.org/pdf/2301.10628",
    },
    "load_correlated_read_loss": {
        "label": "Load-correlated read loss",
        "description": (
            "Only the collection batches that contain a meter's highest load are dropped, "
            "disguised as ordinary read failures, so the peaks are never collected."
        ),
        "layer": "collection",
        "size_param": "drop_fraction",
        "default": 0.4,
        "range": [0.2, 0.7],
        "unit": "fraction of in-window batches dropped (the highest-load ones)",
        "hours": 336,
        "source": "https://arxiv.org/pdf/2301.10628",
    },
    "fake_outage_alarm": {
        "label": "Fake outage alarm",
        "description": (
            "Spurious power-cut and power-restore alarms are pushed for a meter with no "
            "matching voltage collapse in the profile, to trigger a wrong operator dispatch."
        ),
        "layer": "alarm",
        "size_param": "n_pulses",
        "default": 1,
        "range": [1, 6],
        "unit": "cut/restore pulses",
        "hours": 2,
        "source": "https://arxiv.org/pdf/2002.11011",
    },
}

_LAYERS = {"sensing", "reporting", "inverter", "alarm", "collection"}


def _reaccumulate(d: dict, m: int, s: int, e: int) -> None:
    """Rebuild dict ``d``'s energy registers for meter ``m`` over ``[s, e)`` from its own
    (just-modified) active power, anchored at ``s - 1``. Same rule as the simulator's
    ``replay`` branch, so energy keeps agreeing with power inside the window."""
    base_i = d["energy_import_kwh"][s - 1, m]
    d["energy_import_kwh"][s:e, m] = base_i + np.cumsum(np.clip(d["active_power_kw"][s:e, m], 0, None)) * STEP_H
    base_x = d["energy_export_kwh"][s - 1, m]
    d["energy_export_kwh"][s:e, m] = base_x + np.cumsum(np.clip(-d["active_power_kw"][s:e, m], 0, None)) * STEP_H


def apply_sensing(ev: list[tuple], meas: dict, rng: np.random.Generator | None = None,
                  ctx: dict | None = None) -> None:
    """Sensing-layer blind attacks. Mutates ``meas`` only (voltage is left intact; current,
    active and reactive power scale together so ``P = V*I*pf`` holds; the ``meas`` energy
    registers are kept consistent)."""
    for k, m, s, e, etype, p in ev:
        if etype != "neutral_diversion":
            continue
        n = e - s
        frac = p.get("max_diversion", CATALOG["neutral_diversion"]["default"])
        g = 1 - frac * np.linspace(0, 1, n)          # a slow, worsening fault (ramp to `frac`)
        for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
            meas[c][s:e, m] *= g
        _reaccumulate(meas, m, s, e)


def apply_reporting(ev: list[tuple], rep: dict, rng: np.random.Generator | None = None,
                    ctx: dict | None = None) -> None:
    """Reporting-layer blind attacks. Mutates ``rep`` only."""
    for k, m, s, e, etype, p in ev:
        n = e - s
        if etype == "band_edge_shaving":
            frac = p.get("fraction", CATALOG["band_edge_shaving"]["default"])
            g = 1 - frac * np.linspace(0, 1, n)      # shave more as the month-end deadline nears
            for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
                rep[c][s:e, m] *= g
            _reaccumulate(rep, m, s, e)
        elif etype == "weather_matched_replay":
            back = int(p.get("back_days", 7)) * DAY
            scale = p.get("scale", CATALOG["weather_matched_replay"]["default"])
            src = {c: rep[c][s - back:e - back, m].copy() for c in REPORT}
            for c in ("voltage_v", "voltage_min_v", "voltage_max_v", "power_factor"):
                rep[c][s:e, m] = src[c]              # voltage/pf replayed as-is
            for c in ("current_a", "active_power_kw", "reactive_power_kvar"):
                rep[c][s:e, m] = src[c] * scale      # load rescaled to current conditions
            _reaccumulate(rep, m, s, e)


def apply_collection(ev: list[tuple], rep: dict, ctx: dict) -> None:
    """Collection-layer blind attacks. Sets every REPORT channel to NaN on the dropped
    batches of ``rep`` (as a real lost batch would read) and appends to
    ``ctx["collection_log"]``. Needs ``ctx["batch_len"]``."""
    batch_len = int(ctx["batch_len"])
    log = ctx["collection_log"]
    for k, m, s, e, etype, p in ev:
        if etype != "load_correlated_read_loss":
            continue
        frac = p.get("drop_fraction", CATALOG["load_correlated_read_loss"]["default"])
        nb = (e - s) // batch_len
        if nb == 0:
            continue
        bounds = [(s + j * batch_len, s + (j + 1) * batch_len) for j in range(nb)]
        load = [float(np.nansum(np.clip(rep["active_power_kw"][a:b, m], 0, None))) for a, b in bounds]
        k_drop = max(1, int(round(frac * nb)))
        for j in sorted(np.argsort(load)[::-1][:k_drop]):   # drop the highest-load batches
            a, b = bounds[j]
            for c in REPORT:
                rep[c][a:b, m] = np.nan
            log.append({"meter": int(m), "start": int(a), "end": int(b), "reason": "read_failed"})


def apply_alarm(ev: list[tuple], ctx: dict) -> None:
    """Alarm-layer blind attacks. Appends to ``ctx["alarms"]`` only; touches no reading array."""
    alarms = ctx["alarms"]
    for k, m, s, e, etype, p in ev:
        if etype != "fake_outage_alarm":
            continue
        n_pulses = int(p.get("n_pulses", CATALOG["fake_outage_alarm"]["default"]))
        span = e - s
        for i in range(n_pulses):
            cut = s + (span * i) // n_pulses
            restore = min(cut + max(span // (2 * n_pulses), 1), e - 1)
            alarms.append({"meter": int(m), "t": int(cut), "alarm": "power_cut", "event_id": etype})
            alarms.append({"meter": int(m), "t": int(restore), "alarm": "power_restore", "event_id": etype})


def apply(ev: list[tuple], meas: dict, rep: dict, rng: np.random.Generator | None = None,
          ctx: dict | None = None) -> None:
    """Single entry point: dispatch every event to its layer, in the order the simulator
    would (sensing -> reporting -> collection -> alarm). ``ctx`` is required only if the
    event list contains a collection or alarm attack."""
    apply_sensing(ev, meas, rng, ctx)
    apply_reporting(ev, rep, rng, ctx)
    if any(t[4] == "load_correlated_read_loss" for t in ev):
        apply_collection(ev, rep, ctx)
    if any(t[4] == "fake_outage_alarm" for t in ev):
        apply_alarm(ev, ctx)

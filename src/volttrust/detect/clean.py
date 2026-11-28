"""A3: trusted data stream. Suspect readings behind an AUTOMATIC decision are replaced by the physics
estimate; everything else is passed through unchanged.

WHAT IS CLEANED
    Only alerts whose incident the router decided at T1 or T2 (automatic action), whose verdict is
    data_quality (the reading is wrong, not the grid), on one home meter, inside the alert window.
    A grid event or an equipment fault is real: its readings are true and are never touched.
    T3 (a person decides) and T0 (log only) are never cleaned.

HOW (per rule that decided the alert)
    voltage_offset (bias, drift)  voltage   <- feeder physics model (v_hat, features.py), fitted on
                                              Jan to Apr from the substation voltage and currents;
                                              P and Q are computed from voltage inside the meter, so
                                              they are rescaled by v_hat / v
    voltage_spike                 voltage   <- v_hat
    power_identity (spike)        power     <- energy-register increment, when the two disagree
                                              (the registers keep counting through a reporting fault)
    dropout, stuck                voltage   <- v_hat
                                  power     <- register catch-up spread over the gap (P_fill), and
                                  current   <- |P| / (V * PF of the last day), ONLY where missing
    (a reported current, and a frozen power, are kept: on May to Jul replacing them made more
     values worse than better)
    anything else                 flagged only (cause unclear: unusual pattern, solar reading,
                                  register jump): the value is kept

GUARD
    A present value is replaced only when it is more than K times its normal error away from the
    estimate. The normal error of each meter and channel is measured on Jan to Apr (train); K is
    chosen on May to Jul (validation). Nothing here is fitted on the test months.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .features import Data, Residuals, fill_power_from_registers

K = 3.0
CHANNELS = ("voltage_v", "voltage_min_v", "voltage_max_v", "current_a", "active_power_kw", "reactive_power_kvar")
AUTO_TIERS = ("T1", "T2")
VOLTAGE_RULES = ("voltage_offset", "voltage_spike")
GAP_RULES = ("dropout", "stuck")
HANDLED = VOLTAGE_RULES + GAP_RULES + ("power_identity",)


@dataclass
class Cleaned:
    values: dict            # channel -> (T, H) cleaned copy
    replaced: dict          # channel -> (T, H) bool
    flagged: np.ndarray     # (T, H) bool: inside a cleaned (automatic, data_quality) alert window
    why: np.ndarray         # (T, H) object: "" or "AL00123 bias T1: voltage <- feeder physics model; ..."


def _mad(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if len(x) else np.nan


def register_power(D: Data) -> np.ndarray:
    """(T, H) power from the energy-register increments (kW); NaN right after a missing reading."""
    de = np.diff(D.m["energy_import_kwh"], axis=0, prepend=np.nan) - \
        np.diff(D.m["energy_export_kwh"], axis=0, prepend=np.nan)
    p = de / 0.25
    p[np.isnan(np.roll(D.m["active_power_kw"], 1, axis=0))] = np.nan
    return p


def noise_scales(D: Data, R: Residuals, p_reg: np.ndarray) -> dict:
    """Normal error of each estimate, per meter, on the train months only."""
    tr = D.split == "train"
    P = D.m["active_power_kw"]
    floor = {"v": 0.05, "p": 0.004}       # meter resolution: 0.1 V, 1 Wh per 15 min
    out = {"v": np.array([max(R.sigma_v[j], floor["v"]) for j in range(D.H)])}
    out["p"] = np.array([max(np.nan_to_num(_mad((P - p_reg)[tr, j]), nan=1.0), floor["p"]) for j in range(D.H)])
    return out


def _pf_recent(PF: np.ndarray, s: int) -> float:
    w = PF[max(0, s - 96):s]
    w = w[np.isfinite(w) & (w > 0)]
    return float(np.median(w)) if len(w) else 0.95


def clean(D: Data, R: Residuals, alerts, k: float = K) -> Cleaned:
    """alerts: one row per alert with alert_id, asset, rule, subtype, verdict, start_idx, end_idx, tier."""
    vals = {c: D.m[c].copy() for c in CHANNELS}
    rep = {c: np.zeros((D.T, D.H), bool) for c in CHANNELS}
    flagged = np.zeros((D.T, D.H), bool)
    why = np.full((D.T, D.H), "", dtype=object)
    col = {m: j for j, m in enumerate(D.meters)}
    p_reg = register_power(D)
    sig = noise_scales(D, R, p_reg)
    V0, I0, P0, Q0, PF0 = (D.m[c] for c in ("voltage_v", "current_a", "active_power_kw", "reactive_power_kvar",
                                             "power_factor"))

    sel = alerts[alerts.tier.isin(AUTO_TIERS) & (alerts.verdict == "data_quality") & alerts.asset.isin(col)]
    for a in sel.itertuples():
        j, s, e = col[a.asset], int(a.start_idx), int(a.end_idx)
        rows = np.arange(s, e)
        flagged[rows, j] = True
        tag = f"{a.alert_id} {a.subtype} {a.tier}"
        notes = {}

        def put(ch, mask, new, how):
            mask = mask & np.isfinite(new)
            if mask.any():
                vals[ch][rows[mask], j] = new[mask]
                rep[ch][rows[mask], j] = True
                for t in rows[mask]:
                    notes.setdefault(t, []).append(how)

        v, vh = V0[s:e, j], R.v_hat[s:e, j]
        if a.rule in VOLTAGE_RULES:
            bad = np.isfinite(v) & (np.abs(v - vh) > k * sig["v"][j])
            dv = vh - v
            put("voltage_v", bad, vh, "voltage <- feeder physics model")
            put("voltage_min_v", bad, D.m["voltage_min_v"][s:e, j] + dv, "voltage <- feeder physics model")
            put("voltage_max_v", bad, D.m["voltage_max_v"][s:e, j] + dv, "voltage <- feeder physics model")
            if a.rule == "voltage_offset":       # P and Q follow the voltage sensor inside the meter
                scale = vh / np.where(np.abs(v) > 1, v, np.nan)
                put("active_power_kw", bad, P0[s:e, j] * scale, "power rescaled with the voltage")
                put("reactive_power_kvar", bad, Q0[s:e, j] * scale, "power rescaled with the voltage")
        elif a.rule == "power_identity":
            p, pr = P0[s:e, j], p_reg[s:e, j]
            p_bad = np.isfinite(p) & (np.abs(p - pr) > k * sig["p"][j])
            put("active_power_kw", p_bad, pr, "power <- energy registers")
            # a reported current is not replaced: on May to Jul, I <- P / (V x PF) made 26 of 50
            # currents worse (PF is itself built from the readings), so the current stays flagged
        elif a.rule in GAP_RULES:
            # the gap (missing or frozen readings) is rebuilt from the registers around it
            pm = P0[:, j].copy()
            ei, ee = D.m["energy_import_kwh"][:, j].copy(), D.m["energy_export_kwh"][:, j].copy()
            if a.rule == "stuck":
                pm[s:e], ei[s:e], ee[s:e] = np.nan, np.nan, np.nan
            p_hat = fill_power_from_registers(pm[:, None], ei[:, None], ee[:, None])[s:e, 0]
            p, i = P0[s:e, j], I0[s:e, j]
            # power and current are only FILLED where missing. On May to Jul, replacing a frozen
            # (stuck) power or current with the even spread of the register catch-up made 291 of 405
            # powers and 314 of 406 currents worse: the frozen value is closer than a flat average.
            put("active_power_kw", ~np.isfinite(p), p_hat, "power <- energy registers over the gap")
            v_bad = ~np.isfinite(v) | (np.abs(v - vh) > k * sig["v"][j])
            put("voltage_v", v_bad, vh, "voltage <- feeder physics model")
            v_new = vals["voltage_v"][s:e, j]
            i_hat = np.abs(vals["active_power_kw"][s:e, j]) * 1000 / np.maximum(v_new * _pf_recent(PF0[:, j], s), 1e-6)
            put("current_a", ~np.isfinite(i), i_hat, "current <- P / (V x PF)")
        for t in rows:
            prev = why[t, j]
            kept = "checked: agrees with physics, value kept" if a.rule in HANDLED else "flagged only: cause unclear, value kept"
            how = "; ".join(dict.fromkeys(notes.get(t, [kept])))
            why[t, j] = (prev + " | " if prev else "") + f"{tag}: {how}"
    return Cleaned(vals, rep, flagged, why)

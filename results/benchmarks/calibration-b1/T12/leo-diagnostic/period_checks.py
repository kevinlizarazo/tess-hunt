"""Which LEO-Vetter failures follow from the period, from leo_metrics.json's metrics and per-transit arrays.
Usage: period_checks.py LEO_METRICS_JSON TRIAGE_CRITERIA"""
import json, sys
import numpy as np, pandas as pd
from tess_hunt import leo
from tess_hunt.config import load_criteria

rows = json.load(open(sys.argv[1])); th = dict(load_criteria(sys.argv[2])["leo"])
inj = [r for r in rows if r["kind"] == "injection" and "metrics" in r["base"]]
ctl = [r for r in rows if r["kind"] == "control" and "metrics" in r["base"]]
BINS = [40, 60, 90, 135, 200, 500]
print(f"{len(inj)} injections, {len(ctl)} controls with LEO-Vetter metrics\n")

# chases: LEO-Vetter 1.2.0 measures the nearest rival from one duration to 0.1 x P (individual.py) and fails when
# the mean over transits is under [leo] chases with five transits or fewer. With the window fixed at its 40 d size
# (4 d), each transit's value is min(1, distance / 4 d), the distance being chases x 0.1 x P.
out = []
for r in inj:
    b = r["base"]; m = b["metrics"]; ch = np.array(b["chases"]); n = len(ch)
    fixed = np.minimum(1.0, ch * 0.1 * m["per"] / 4.0)
    out.append({"P": r["inj_period"], "N_transit": n, "fa": " ".join(b["fa_failed"]),
                "chases_fail": n <= 5 and ch.mean() < th["chases"], "chases_fixed_fail": n <= 5 and fixed.mean() < th["chases"],
                "rubble_dropped": int(sum(x <= 0.75 for x in b["rubble"])), "gapped": m["N_gap_2.0"] / m["N_transit"] >= th["frac_gap"]})
d = pd.DataFrame(out); d["bin"] = pd.cut(d.P, BINS, right=False)
print("chases failures:", int(d.chases_fail.sum()), "; still failing with a fixed 4 d window:", int((d.chases_fail & d.chases_fixed_fail).sum()))
d["invalid"] = d.fa.str.contains("invalid_transits")
t = d.groupby("bin", observed=False).agg(injections=("P", "size"), median_N_transit=("N_transit", "median"),
    a_transit_dropped_by_rubble=("rubble_dropped", lambda v: int((v > 0).sum())), invalid_transits=("invalid", "sum"),
    data_gapped=("gapped", "sum"), chases=("chases_fail", "sum"), chases_fixed_4d=("chases_fixed_fail", "sum"))
print("\nBy injected period (days):\n" + t.to_string())

# rubble: recompute_MES drops a transit at rubble <= the value, SES < 0, redchi2 > 5, or (five transits or fewer)
# chases < 0.01; invalid_transits fails under three left or new_MES under MES. new_N_transit is exact here; new_MES,
# when the count changes, is approximated as MES x sqrt(new_N / N).
def judged(r, rubble):
    b = r["base"]; m = dict(b["metrics"]); n = len(b["rubble"])
    bad = (np.array(b["rubble"]) <= rubble) | (np.array(b["SES"]) < 0) | (np.array(b["redchi2"]) > 5)
    if n <= 5:
        bad |= np.array(b["chases"]) < 0.01
    new = int((~bad).sum())
    if new != m["new_N_transit"]:
        m["new_N_transit"] = new
        m["new_MES"] = m["MES"] * np.sqrt(new / n) if new else 0.0
    o = leo.evaluate(m, th)
    return o.disposition, "invalid_transits" in o.fa_failed
print("\nrubble sweep (dispositions; invalid_transits verdicts):")
base = {r["tic"] * 10 + r["injection"]: judged(r, 0.75) for r in inj}
for v in (0.75, 0.6, 0.5, 0.4, 0.25, 0.0):
    j = [judged(r, v) for r in inj]
    flips = sum(j[i][0] != judged(r, 0.5)[0] for i, r in enumerate(inj)) if v < 0.5 else None
    print(f"  {v}: PC {sum(x[0] == 'PC' for x in j)}, invalid_transits {sum(x[1] for x in j)}"
          + (f", dispositions differing from 0.5's: {flips}" if flips is not None else "")
          + "; controls not PC: " + str([r["toi"] for r in ctl if judged(r, v)[0] != "PC"]))

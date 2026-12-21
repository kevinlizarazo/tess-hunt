"""Reads leo_metrics.json: why each LEO-Vetter test fails, by period, and the PC share under other [leo] values.
Usage: analyse.py LEO_METRICS_JSON TRIAGE_CRITERIA"""
import json, sys
import numpy as np, pandas as pd
from tess_hunt import leo
from tess_hunt.config import load_criteria

rows = json.load(open(sys.argv[1])); th = dict(load_criteria(sys.argv[2])["leo"])
inj = [r for r in rows if r["kind"] == "injection" and "base" in r and "metrics" in r["base"]]
ctl = [r for r in rows if r["kind"] == "control" and "base" in r and "metrics" in r["base"]]
print(len(rows), "rows;", len(inj), "injections and", len(ctl), "controls with metrics")
bins = [40, 60, 90, 135, 200, 300, 500]

def pc(rs, thresholds, which="base"):
    out = []
    for r in rs:
        m = r[which].get("metrics")
        out.append(None if m is None else leo.evaluate(m, thresholds).disposition)
    return out

def table(label, thresholds, which="base"):
    d = pd.DataFrame({"P": [r["inj_period"] for r in inj], "disp": pc(inj, thresholds, which)})
    d["bin"] = pd.cut(d.P, bins, right=False)
    g = d.groupby("bin", observed=False).disp.agg(n="size", pc=lambda s: int((s == "PC").sum()))
    c = pc(ctl, thresholds, which)
    print(f"{label}: PC {int((d.disp == 'PC').sum())}/{len(d)}; by period", dict(zip([str(b) for b in g.index], g.pc.astype(str) + "/" + g.n.astype(str))),
          "; controls PC", sum(x == "PC" for x in c), "of", len(c), [r["toi"] for r, x in zip(ctl, c) if x != "PC"])

table("draft (base light curve)", th)
table("draft, artefact bins excluded", th, "noart")
for v in (0.5, 0.3, 0.2, 0.1, 0.0):
    table(f"chases {v}", {**th, "chases": v})
for v in (0.75, 1.01):
    table(f"frac_gap {v}", {**th, "frac_gap": v})

# Mechanisms.
def m(r, k, which="base"): return r[which]["metrics"].get(k, np.nan)
d = pd.DataFrame([{**{k: m(r, k) for k in ("per", "N_transit", "mean_chases", "Fred", "FA1", "FA2", "sig_pri", "sig_sec", "sig_ter", "sig_pos",
                    "dep_sec", "dep", "albedo", "transit_b", "Rp", "new_N_transit", "new_MES", "MES", "N_gap_2.0")},
                   "P": r["inj_period"], "snr": r["expected_snr"], "fa": ",".join(r["base"]["fa_failed"]), "fp": ",".join(r["base"]["fp_failed"]),
                   "noart_disp": r["noart"].get("disposition"), "n_art": r.get("n_art_cadences"),
                   "min_chases": min(r["base"]["chases"]) if r["base"].get("chases") else np.nan,
                   "n_rubble_bad": sum(x <= 0.75 for x in r["base"].get("rubble", [])),
                   "n_neg": sum(x < 0 for x in r["base"].get("SES", [])),
                   "n_chi2_bad": sum(x > 5 for x in r["base"].get("redchi2", [])),
                   "n_chases_bad": sum(x < 0.01 for x in r["base"].get("chases", [])) if len(r["base"].get("chases", [])) <= 5 else 0}
                  for r in inj])
d["MS4_red"] = d.Fred > 1.8; d["MS4_sig"] = d.sig_sec / d.Fred - d.FA1 > 0
d["MS1"] = d.sig_pri / d.Fred - d.FA1 < th["MS1"]; d["MS2"] = d.sig_pri - d.sig_ter - d.FA2 < th["MS2"]; d["MS3"] = d.sig_pri - d.sig_pos - d.FA2 < th["MS3"]
pd.set_option("display.width", 250)
sec = d[d.fp.str.contains("secondary")]
print("\nsecondary fails:", len(sec), "MS4 by Fred>1.8:", int(sec.MS4_red.sum()), "by sig:", int(sec.MS4_sig.sum()), "Fred q50", round(sec.Fred.median(), 2),
      "| all judged Fred q50", round(d.Fred.median(), 2), "| noart PC among them", int((sec.noart_disp == "PC").sum()))
nu = d[d.fa.str.contains("non_unique")]
print("non_unique fails:", len(nu), "MS1", int(nu.MS1.sum()), "MS2", int(nu.MS2.sum()), "MS3", int(nu.MS3.sum()), "Fred q50", round(nu.Fred.median(), 2), "noart PC", int((nu.noart_disp == "PC").sum()))
ch = d[d.fa.str.contains("chases")]
print("chases fails:", len(ch), "mean_chases q50", round(ch.mean_chases.median(), 3), "P q50", round(ch.P.median(), 1), "| all judged P q50", round(d.P.median(), 1))
it = d[d.fa.str.contains("invalid_transits")]
print("invalid_transits fails:", len(it), "new_N<3:", int((it.new_N_transit < 3).sum()), "new_MES<6.2:", int((it.new_MES < 6.2).sum()),
      "transits flagged by rubble", int(it.n_rubble_bad.sum()), "SES<0", int(it.n_neg.sum()), "redchi2", int(it.n_chi2_bad.sum()), "chases<0.01", int(it.n_chases_bad.sum()))
print("\nby period bin, Fred median and mean_chases median:")
d["bin"] = pd.cut(d.P, bins, right=False)
print(d.groupby("bin", observed=False)[["Fred", "mean_chases", "N_transit", "snr"]].median().round(2))
d.to_csv(sys.argv[1].replace(".json", "_flat.csv"), index=False)
print("\ncontrols:")
for r in ctl:
    b = r["base"]; mm = b["metrics"]
    print(r["toi"], round(r["period"], 2), b["disposition"], b["fa_failed"], b["fp_failed"], "Fred", round(mm.get("Fred", np.nan), 2), "mean_chases", round(mm.get("mean_chases", np.nan), 3),
          "chases", [round(x, 3) for x in b.get("chases", [])], "rubble", [round(x, 2) for x in b.get("rubble", [])], "SES", [round(x, 1) for x in b.get("SES", [])],
          "new_N", mm.get("new_N_transit"), "| noart", r["noart"].get("disposition"), r["noart"].get("fa_failed"), r["noart"].get("fp_failed"))

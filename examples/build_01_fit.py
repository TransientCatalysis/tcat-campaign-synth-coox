"""Author `01_fit.ipynb` from source, then execute it. EDIT THIS FILE, never the .ipynb.

    python examples/build_01_fit.py --store ~/tcat-stores/synth-coox   # author, guard, execute
    python examples/build_01_fit.py --no-execute                        # author only -> a .draft.ipynb
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "01_fit.ipynb", min_cells=20, min_markdown=9)

nb.md("""
# 1. From a data spoke to a fit you can check

Maturity: **sandbox**. Everything here runs on **synthetic** data: six PRBS CO-oxidation
runs simulated from a known three-step model (`tcat-data-synth-coox`). Because the truth is
recorded beside the data, this notebook can do something a real study cannot: compare what
the tools report with what is actually true.

The chain is three tools, each a command that prints one artifact id:

| Step | Tool | In | Out |
|---|---|---|---|
| declare the hypothesis | `tcat-spec` | a `model-spec` JSON | a spec artifact |
| bring data into the store | `tcat-ingest` | a dataset manifest | a canonical artifact |
| fit | `tcat-fit` | spec + data | a fit artifact |

The reactor model is the gradientless (differential) reactor: the catalyst sees the feed.
""")

nb.code("""
import json
import matplotlib.pyplot as plt
import pandas as pd
from tcat_campaign_synth_coox.session import Session, TEMPERATURES_K, recovery_table

S = Session()
print(f"store: {S.store.name}")
print(f"data:  {S.data.name}")
""")

nb.md("""
## The hypothesis

A mechanism is an artifact, not code. The specification names the steps and the bounds on
each rate constant; `tcat-spec` validates it and gives it an id that covers everything
except its prose.
""")

nb.code("""
spec = S.spec()
doc = S.document(spec, "model-spec.json")
for step in doc["mechanism"]["steps"]:
    print(f"{step['name']:45s} {step['equation']}")
pd.DataFrame(doc["free_parameters"]).set_index("name")
""")

nb.md("""
## The data

`tcat-ingest` verifies each file against the checksum in its manifest and copies it into
the store. Run it twice and the second call is a cache hit: the id is a function of the
inputs.
""")

nb.code("""
conc = S.ingest_all()
for (T, run), aid in conc.items():
    print(T, run, aid)
""")

nb.code("""
fig, axes = plt.subplots(2, 1, figsize=(9, 5), sharex=True)
for T in TEMPERATURES_K:
    df = S.trace(conc[(T, "a")])
    axes[1].plot(df["co2_time_s"], 1e4 * df["co2_frac"], lw=0.8, label=f"{T} K")
axes[0].plot(df["co_time_s"], 100 * df["co_frac"], color="k", lw=0.8)
axes[0].set_ylabel("CO fed (%)")
axes[1].set_ylabel("CO2 out (1e-4)")
axes[1].set_xlabel("time (s)")
axes[1].legend(frameon=False, ncol=3)
axes[0].set_title("Run a: the same CO sequence at three temperatures")
plt.tight_layout()
""")

nb.md("""
More CO gives **less** CO2: CO covers the sites oxygen needs. The response follows the feed
with no visible lag, which already says the surface relaxes faster than the 50 ms sampling.
That observation decides what the fit can determine.
""")

nb.md("""
## The fit

One call fits every run at its own temperature. One run is the anchor: its fit also
determines the scale between rate per site and outlet fraction (the number of sites per
unit of molar flow), which the other runs then hold. The scale is fitted inside a box
centred on the value the dataset record implies, catalyst mass × site density / total
flow, so the search starts from the physical value; the report's `scale_policy` says so.
This takes a few minutes.
""")

nb.code("""
fit = S.fit(spec, list(conc.values()))
report = S.document(fit, "report.json")
record = S.provenance(fit)
""")

nb.code("""
anchor = next(run for run in report["runs"] if run["scale_was_free"])
policy = anchor["scale_policy"]
print(f"anchor run: {anchor['label']}; scale policy: {policy['policy']}, box centred on the "
      f"{policy['centred_on']} value {policy['physical_log10_scale']:.3f} "
      f"(box {policy['bounds'][0]:.2f} to {policy['bounds'][1]:.2f})")
print(f"fitted log10 scale {anchor['log10_scale']:.3f}, held by the other five runs")
truth = S.truth()
table = recovery_table(report, truth)
table.round(3)
""")

nb.md("""
## What the fit determined, and what it did not

Three things to read off the table.

**The fit is good.** R² sits at the level the added noise allows.

**Two combinations are recovered.** The CO adsorption equilibrium constant `K1 = k1/k_1`
and the product of the O2 adsorption constant with the site scale both come back close to
the values the data was simulated from.

**No individual constant is identifiable, and the tool says so.** `k1` and `k_1` are each
near 1e13 and 1e10 per second; only their ratio matters. `k2` and the scale enter only as a
product. The reverse constants of the two strongly exothermic steps do nothing at all. A
fit that reported six tight constants here would be wrong.

One constant needs a closer reading. In the five runs that hold the anchor's scale, `k2`
comes back with a standard error of about a hundredth of a decade: with the scale fixed,
`k2` is the only thing left that sets the size of the CO2 signal. That interval is
CONDITIONAL on the held scale, and the anchor's fit did not determine the scale, only the
product. So the tool does not call `k2` identifiable there. It carries the held value's own
uncertainty into those runs (the anchor established only that the scale lies somewhere in
the box it searched), reads the identifiability rule on the resulting width, and records
the reason by name: `conditional_on: {"k2": ["log10_scale"]}`, beside how `k2` moves with
the held value (`scale_sensitivity`, -1: one decade down for each decade up, which is the
product again). The table below shows why it must: on those runs `k2` is off by exactly
however far the anchor's scale landed from the true one. The product is right; the split
is not, and the next section shows what fixes it.
""")

nb.code("""
err_K1 = (table["log10 K1 fitted"] - table["log10 K1 true"]).abs().max()
err_k2S = (table["log10 (k2 x scale) fitted"] - table["log10 (k2 x scale) true"]).abs().max()
worst_r2 = table["R2"].min()
most_identifiable = int(table["constants the tool calls identifiable"].max())
scale_error = anchor["log10_scale"] - truth["log10_scale"]
k2_error = pd.Series({run["label"]: dict(zip(run["constants"], run["log10_k"]))["k2"]
                      - truth["per_temperature"][f"{run['temperature_K']:.0f}"]["log10_constants"]["k2"]
                      for run in report["runs"]})
print(f"worst R2 {worst_r2:.4f}; largest error in log10 K1 {err_K1:.3f}, "
      f"in log10 (k2 x scale) {err_k2S:.3f}; {most_identifiable} of 6 constants identifiable "
      "in any run")
print(f"the anchor's scale is {scale_error:+.2f} decades from the true one; "
      f"k2 is off by {k2_error.min():+.2f} to {k2_error.max():+.2f} decades")
S.claim("worst R2 over the six runs", worst_r2, 0.98, 1.0)
S.claim("largest error in log10 K1 (decades)", err_K1, 0.0, 0.03)
S.claim("largest error in log10 (k2 x scale) (decades)", err_k2S, 0.0, 0.03)
k2_called = sum(dict(zip(run["constants"], run["identifiable"]))["k2"] for run in report["runs"])
held_runs = [run for run in report["runs"] if not run["scale_was_free"]]
k2_conditional = sum(run["conditional_on"].get("k2") == ["log10_scale"] for run in held_runs)
k2_conditional_se = max(dict(zip(run["constants"], run["log10_k_stderr"]))["k2"] for run in held_runs)
k2_marginal_se = min(dict(zip(run["constants"], run["held_scale"]["log10_k_stderr_marginal"]))["k2"]
                     for run in held_runs)
k2_sensitivity_off = max(abs(dict(zip(run["constants"], run["held_scale"]["scale_sensitivity"]))["k2"] + 1)
                         for run in held_runs)
print(f"on the five runs holding the anchor's scale: k2 stderr at most {k2_conditional_se:.3f} "
      f"decades at the held value, at least {k2_marginal_se:.2f} decades with the scale's "
      f"uncertainty carried; recorded conditional on the scale in {k2_conditional} of them")
S.claim("most constants called identifiable in any run", most_identifiable, 0, 0)
S.claim("runs in which k2 is called identifiable (of six)", k2_called, 0, 0)
S.claim("runs that record k2 as conditional on the held scale", k2_conditional, 5, 5)
S.claim("largest stderr of log10 k2 at the held scale, on those runs (decades)",
        k2_conditional_se, 0.0, 0.03)
S.claim("smallest stderr of log10 k2 with the held scale's uncertainty carried (decades)",
        k2_marginal_se, 0.5, 2.0)
S.claim("largest departure of k2's sensitivity to the held scale from -1", k2_sensitivity_off, 0.0, 0.02)
S.claim("distance of the anchor's fitted scale from the true scale (decades)", abs(scale_error), 0.5, 1.2)
S.claim("spread of k2's error over the runs that hold that scale, about the scale's error (decades)",
        (k2_error[[r["label"] for r in report["runs"] if not r["scale_was_free"]]] + scale_error).abs().max(),
        0.0, 0.03)
""")

nb.md("""
## The intervals behind that verdict

Each run's report carries the standard error of every constant (in decades) and which
columns the guard refused. An infinite or enormous width is the tool declining to quote a
number, not a failure. On a run that held the anchor's scale it carries both widths: the
one at the held value, and the one with the held value's uncertainty carried
(`held_scale`), which is what `identifiable` is read from.
""")

nb.code("""
run = next(run for run in report["runs"] if not run["scale_was_free"])
print(f"{run['label']}: scale held from {run['held_scale']['from_run']}; "
      f"conditional_on {run['conditional_on']}")
pd.DataFrame({"log10 k": run["log10_k"], "stderr at the held scale": run["log10_k_stderr"],
              "stderr, scale uncertainty carried": run["held_scale"]["log10_k_stderr_marginal"],
              "sensitivity to the held scale": run["held_scale"]["scale_sensitivity"],
              "identifiable": run["identifiable"]}, index=run["constants"]).round(3)
""")

nb.md("""
## Holding the scale at its physical value

The scale is not a free parameter of the chemistry: it is the number of sites the catalyst
offers per unit of flow, and each record states the three numbers that give it (catalyst
mass, site density and total flow). `scale=physical` holds it there instead of fitting it.
That is a hypothesis about the site count, made explicit and hashed into the fit's id, and
it splits the product: `k2` itself becomes determined.

The two runs at 450 K, fitted again with the scale held. This takes a minute or two.
""")

nb.code("""
held = S.fit(spec, [conc[(450, "a")], conc[(450, "b")]], scale="physical")
held_report = S.document(held, "report.json")
held_record = S.provenance(held)
true_k2 = truth["per_temperature"]["450"]["log10_constants"]["k2"]
rows = []
for run in held_report["runs"]:
    k = dict(zip(run["constants"], run["log10_k"]))
    se = dict(zip(run["constants"], run["log10_k_stderr"]))
    ok = dict(zip(run["constants"], run["identifiable"]))
    rows.append({"run": run["label"], "scale policy": run["scale_policy"]["policy"],
                 "log10 scale held at": run["log10_scale"], "log10 k2 fitted": k["k2"],
                 "log10 k2 true": true_k2, "stderr (decades)": se["k2"],
                 "k2 identifiable": ok["k2"], "conditional on": run["conditional_on"],
                 "constants identifiable": sum(run["identifiable"])})
held_table = pd.DataFrame(rows).set_index("run")
held_table.round(4)
""")

nb.code("""
k2_err = (held_table["log10 k2 fitted"] - held_table["log10 k2 true"]).abs().max()
print(f"k2 within {k2_err:.4f} decades of the truth in both runs; the held scale is "
      f"{abs(held_table['log10 scale held at'].iloc[0] - truth['log10_scale']):.1e} decades from the true one")
S.claim("largest error in log10 k2 with the scale held at its physical value (decades)", k2_err, 0.0, 0.02)
S.claim("runs at 450 K in which k2 is identifiable with the scale held", int(held_table["k2 identifiable"].sum()), 2, 2)
S.claim("runs at 450 K that record a constant as conditional with the scale held at its physical value",
        sum(bool(run["conditional_on"]) for run in held_report["runs"]), 0, 0)
S.claim("largest stderr of log10 k2 with the scale held (decades)", held_table["stderr (decades)"].max(), 0.0, 0.02)
""")

nb.md("""
With the site count taken from the record, `k2` comes back within a hundredth of a decade
and the tool calls it identifiable in both runs. Set this beside the first fit: the same
constant, from the same traces, with the same hundredth-of-a-decade interval at the held
value. There the held scale was another fit's estimate, one that fit never pinned down, so
the tool carried that uncertainty and declined to call `k2` identifiable. Here the held
scale is a stated assumption about the site count, hashed into the fit's identity, so
there is no estimate to carry and the tool does call it identifiable. Nothing about the
data changed; what changed is where the held number came from. If the site density in the
record were wrong, `k2` would be wrong by the same factor, and the interval would not show
it: it is conditional on the held scale, like every interval here that rests on a fixed
upstream number, and the record is where that assumption is written down.

`k1` and `k_1` stay unresolved individually: no site count fixes a ratio the data never
leaves. That is the reduction tool's subject, in notebook 2.
""")

nb.code("""
S.check_claims()
""")

if __name__ == "__main__":
    import os
    from tcat_campaign_synth_coox.session import DEFAULT_STORE
    os.environ.setdefault("TCAT_STORE", str(DEFAULT_STORE))
    nb.main()

"""Author `01_fit.ipynb` from source, then execute it. EDIT THIS FILE, never the .ipynb.

    python examples/build_01_fit.py --store ~/tcat-stores/synth-coox   # author, guard, execute
    python examples/build_01_fit.py --no-execute                        # author only -> a .draft.ipynb
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "01_fit.ipynb", min_cells=24, min_markdown=12)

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
leaves. The next section shows what the tool does with that ridge when it draws samples.
""")

nb.md("""
## A ridge in the ensemble: hold the direction, not the parameters

Every fit also writes an **ensemble**: 400 parameter vectors drawn from the fit's local
(Laplace) covariance, for anyone who wants to push the uncertainty through a prediction.
Drawing from that covariance needs care exactly where this mechanism is interesting.

CO adsorption is fast. The data fix its equilibrium constant `K1 = k1/k_1` and nothing else
about that step: raise `k1` and `k_1` together by any amount and the traces do not change.
In the covariance that is a ridge. Along it each constant's standard error is thousands of
decades, and across it `K1` is known to thousandths of a decade. A Gaussian draw along the
ridge moves `k1` by thousands of decades, a value no rate constant has and no quadratic
approximation describes, so the tool must not draw there.

There are two ways to stop it, and only one is right:

- **Hold the parameters.** Fix `k1` and `k_1` at their estimates in every draw. The
  thousand-decade moves stop, but `K1` is now the same in every draw, so the quantity the
  data determine best shows **no** spread. Every constant correlated with `K1` is drawn
  conditional on it and comes out too narrow as well. An earlier version of `tcat-fit` did
  this.
- **Hold the direction.** Fix only the ridge, `k1 + k_1` in log space, and draw across it.
  `K1` keeps its spread and the other constants keep theirs. `tcat-fit` does this now, and
  records each ridge in the ensemble. `tcat-design` reads the same ridge the same way in
  notebook 2, where it designs on `log10(k1/k_1)` as one coordinate.

Below, the ensemble of the scale-held fit at 450 K is set against the fit's own covariance.
""")

nb.code("""
import numpy as np

ensemble = S.document(held, "ensemble.json")
samples = pd.read_csv(S.path(held) / "samples.csv")
run = held_report["runs"][0]                       # the anchor run the ensemble is drawn about
cov = np.array(run["covariance"])
names = ["log10_" + c for c in run["constants"]] + ["log10_scale"]
pos = {n: i for i, n in enumerate(names)}
K1_row = np.zeros(len(names)); K1_row[pos["log10_k1"]], K1_row[pos["log10_k_1"]] = 1.0, -1.0

ridge = ensemble["identifiability"]["ridges"][0]
print(f"ridge: {ridge['parameters']} -> drawn as {ridge['drawn']} "
      f"(95% half-width {ridge['drawn_half_width_95']:.4f} decades)")
print(f"held in every draw: {ensemble['identifiability']['not_sampled']}")

K1_draws = samples["log10_k1"] - samples["log10_k_1"]
sum_draws = samples["log10_k1"] + samples["log10_k_1"]
spread = pd.DataFrame({
    "sd in the ensemble": [K1_draws.std(), samples["log10_k1"].std(), samples["log10_k2"].std(),
                           samples["log10_k3"].std(), sum_draws.std()],
    "sd from the fit's covariance": [np.sqrt(K1_row @ cov @ K1_row),
                                     np.sqrt(cov[pos["log10_k1"], pos["log10_k1"]]),
                                     np.sqrt(cov[pos["log10_k2"], pos["log10_k2"]]),
                                     np.sqrt(cov[pos["log10_k3"], pos["log10_k3"]]),
                                     float("nan")],
}, index=["log10 K1 = log10(k1/k_1)", "log10 k1 alone", "log10 k2", "log10 k3",
          "log10(k1*k_1), the ridge"])
spread
""")

nb.md("""
Read the table row by row:

- **`K1`** is drawn at the width the covariance gives it. This is the row the old
  behaviour got wrong: its ensemble showed zero here.
- **`k1` alone** moves only by `K1`'s spread, half of it on each constant. Its own
  covariance entry is thousands of decades. Neither number is an interval for `k1`, and
  the ensemble says so in `identifiability.ridges[].meaning`: `k1` alone is beyond the
  linearisation.
- **`k2`** is drawn at its full width. With `K1` frozen it came out an order of magnitude
  too narrow, because `k2` is correlated with `K1`.
- **`k3`** is drawn with less than its covariance entry. That is correct: part of that
  entry runs along the ridge, which is held, and the draw keeps the part across it.
- **The ridge** does not move at all. That is the held direction.

The picture is `K1` across 400 draws, against the Gaussian the covariance implies, with the
true value marked.
""")

nb.code("""
true450 = truth["per_temperature"]["450"]["log10_constants"]
K1_true = true450["k1"] - true450["k_1"]
sd_K1 = np.sqrt(K1_row @ cov @ K1_row)
K1_hat = run["log10_k"][run["constants"].index("k1")] - run["log10_k"][run["constants"].index("k_1")]
grid = np.linspace(K1_hat - 4 * sd_K1, K1_hat + 4 * sd_K1, 200)
fig, ax = plt.subplots(figsize=(6, 3.2))
ax.hist(K1_draws, bins=30, density=True, color="0.75", label="ensemble draws")
ax.plot(grid, np.exp(-0.5 * ((grid - K1_hat) / sd_K1) ** 2) / (sd_K1 * np.sqrt(2 * np.pi)),
        color="C0", label="Gaussian from the covariance")
ax.axvline(K1_true, color="C3", ls="--", label="truth")
ax.set_xlabel("log10 K1 = log10(k1/k_1)"); ax.set_ylabel("density"); ax.legend(fontsize=8)
fig.tight_layout()
print(f"K1 estimate {K1_hat:.4f}, truth {K1_true:.4f}: {abs(K1_hat - K1_true) / sd_K1:.1f} sd apart")
""")

nb.code("""
ratio_K1 = spread.iloc[0, 0] / spread.iloc[0, 1]
ratio_k2 = spread.iloc[2, 0] / spread.iloc[2, 1]
S.claim("ridges the ensemble holds as a direction", len(ensemble["identifiability"]["ridges"]), 1, 1)
S.claim("ensemble sd of log10 K1 over its covariance sd", ratio_K1, 0.9, 1.1)
S.claim("ensemble sd of log10 k2 over its covariance sd", ratio_k2, 0.9, 1.1)
S.claim("ensemble sd of log10 K1 (decades)", spread.iloc[0, 0], 0.002, 0.008)
S.claim("ensemble sd along the held ridge log10(k1*k_1) (decades)", spread.iloc[4, 0], 0.0, 1e-6)
""")

nb.md("""
The general lesson reaches past this mechanism. "Unidentifiable" is a statement about a
direction, not about a list of parameter names. Here `k1` and `k_1` are each
unidentifiable, and the one combination of them that the data measure is the best-measured
number in the fit. A tool that turns "these two are unidentifiable" into "freeze these two"
throws that number away and quietly narrows everything correlated with it. The reduction
tool in notebook 2 takes the same ridge as a modelling move: it equilibrates step 1, and
`K1` becomes a parameter in its own right.
""")

nb.code("""
S.check_claims()
""")

if __name__ == "__main__":
    import os
    from tcat_campaign_synth_coox.session import DEFAULT_STORE
    os.environ.setdefault("TCAT_STORE", str(DEFAULT_STORE))
    nb.main()

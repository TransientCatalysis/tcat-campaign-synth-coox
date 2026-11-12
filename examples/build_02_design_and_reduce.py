"""Author `02_design_and_reduce.ipynb` from source, then execute it. EDIT THIS FILE.

    python examples/build_02_design_and_reduce.py --store ~/tcat-stores/synth-coox
    python examples/build_02_design_and_reduce.py --no-execute

Run notebook 1 first with the same store: the fit it mints is a cache hit here.
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "02_design_and_reduce.ipynb", min_cells=14, min_markdown=6)

nb.md("""
# 2. What to do with a fit the data cannot fully determine

Maturity: **sandbox**. Synthetic data, as in notebook 1.

Notebook 1 ended with a good fit and no identifiable constants. Two tools take it
from there:

- `tcat-reduce` asks which simpler model the data supports, by taking the fitted
  mechanism to its physical limits one at a time and keeping a limit only when the fit
  does not get worse.
- `tcat-design` asks which experiment would tell us more about what is left.
""")

nb.code("""
import pandas as pd
from tcat_campaign_synth_coox.session import Session

S = Session()
spec = S.spec()
conc = S.ingest_all()
fit = S.fit(spec, list(conc.values()))      # a cache hit after notebook 1
record = S.provenance(fit)
truth = S.truth()
""")

nb.md("""
## Reduction

Each move is a limit of the parent mechanism: a step becomes quasi-equilibrated (its two
constants go to infinity at a fixed ratio, so only the equilibrium constant is left), or a
species becomes scarce enough to drop from the site balance. The tool scores every move by
how strongly the fit resists it along that move's own direction, refits the candidates the
data barely resists, and accepts one only if the residual stays inside a statistical
threshold and the parent could reach the limit inside its own bounds. Among the accepted
candidates of a rung, the least resisted is taken, and the ladder walks on from it.

This takes about five minutes.
""")

nb.code("""
red = S.reduce(spec, fit)
rr = S.document(red, "reduce-report.json")
rows = []
for i, rung in enumerate(rr["rungs"], 1):
    for c in rung["candidates"]:
        rows.append({"rung": i, "move": f"{c['move']}({', '.join(map(str, c['steps']))})",
                     "sensitivity": c["proposed_from"]["sensitivity"],
                     "ratio": c.get("ratio"), "threshold": c.get("threshold"),
                     "verdict": c["verdict"],
                     "chosen": c["move"] == rung["chosen"]["move"] and c["steps"] == rung["chosen"]["steps"]})
ladder = pd.DataFrame(rows)
ladder
""")

nb.code("""
chosen = [f"{r['chosen']['move']}({', '.join(map(str, r['chosen']['steps']))})" for r in rr["rungs"]
          if r["chosen"]["move"] is not None]
n_parent = len(S.document(spec, "model-spec.json")["free_parameters"])
child = S.document(red, "model-spec.json")
print("chosen, rung by rung:", ", ".join(chosen))
print(f"accepted rungs: {rr['accepted_rungs']}; the emitted child is rung {rr['child_rung']}'s, "
      f"verdict {rr['child_verdict']}")
print("stopped because:", rr["stop_reason"])
print(f"free constants: {n_parent} -> {rr['child_n_free_constants']}")
pd.DataFrame(child["free_parameters"]).set_index("name")[["units", "bounds"]]
""")

nb.md("""
## Reading the ladder against the truth

The ladder takes two limits, and both are true of the model the data was simulated from:

- **Equilibrate CO adsorption** (step 1). The data resists it least, not at all to the
  precision of the fit: in the true model CO adsorption is at the Eyring limit and only
  the ratio `K1 = k1/k_1` matters.
- **Equilibrate the surface reaction** (step 3). Its reverse is negligible and its
  forward fast compared with the sampling, so on these traces it behaves as a step at
  equilibrium with an equilibrium constant that is only known to be large.

The emitted child has four free constants: `K1`, the two O2 adsorption constants and
`K3`. The ladder was asked for three and stopped at four. The only move left was to
equilibrate O2 adsorption too, and with all three steps of the catalytic cycle at
equilibrium nothing would turn over: the three equilibrium relations would be dependent,
one the product of the other two, and the child could not be integrated. The tool refuses
that rewrite before scoring it, records the third rung with the move and that reason
(`rewrite-refused`), and stops there. The data resists the move strongly anyway (its
sensitivity is several times the proposal cut, which is why it was proposed only as the
last move left). Four constants the data supports are worth more than three it does not.

The test of a reduction on synthetic data is whether the constants it keeps mean what they
say. `K1` is the combination notebook 1 recovered, now a parameter in its own right.
""")

nb.code("""
chosen_row = rr["rungs"][rr["child_rung"] - 1]["candidates"]
chosen_row = next(c for c in chosen_row if c["verdict"] == "accepted"
                  and c["move"] == rr["rungs"][rr["child_rung"] - 1]["chosen"]["move"])
bounds = {p["name"]: p["bounds"] for p in child["free_parameters"]}
rows = []
for run in chosen_row["child_fit"]["runs"]:
    k = dict(zip(run["constants"], run["log10_k"]))
    t = truth["per_temperature"][run["label"].split("-")[2].rstrip("k")]
    rows.append({"run": run["label"], "R2": run["r_squared"],
                 "log10 K1 child": k["K1"], "log10 K1 true": t["log10_K1"],
                 "log10 K3 child": k["K3"],
                 "log10 K3 true": t["log10_constants"]["k3"] - t["log10_constants"]["k_3"],
                 "identifiable": ", ".join(c for c, ok in zip(run["constants"], run["identifiable"]) if ok),
                 "conditional on the scale": ", ".join(run.get("conditional_on", {}))})
child_table = pd.DataFrame(rows).set_index("run")
child_table.round(4)
""")

nb.code("""
err_K1 = (child_table["log10 K1 child"] - child_table["log10 K1 true"]).abs().max()
K3_from_top = (bounds["K3"][1] - child_table["log10 K3 child"]).abs().max()
print(f"K1 within {err_K1:.4f} decades of the truth in every run; K3 within {K3_from_top:.1e} "
      f"of its upper bound {bounds['K3'][1]} (true log10 K3 near "
      f"{child_table['log10 K3 true'].min():.0f} to {child_table['log10 K3 true'].max():.0f})")
last = rr["rungs"][-1]
refused = [c for c in last["candidates"] if c["verdict"] == "rewrite-refused"]
print(f"rung {len(rr['rungs'])}: chosen verdict {last['chosen']['verdict']}; "
      + "; ".join(f"{c['move']}({', '.join(map(str, c['steps']))}): {c['message']}" for c in refused))
k2_conditional = int(sum(run.get("conditional_on", {}).get("k2") == ["log10_scale"]
                         for run in chosen_row["child_fit"]["runs"]))
k2_identifiable = int(sum(dict(zip(run["constants"], run["identifiable"])).get("k2", False)
                          for run in chosen_row["child_fit"]["runs"]))
S.claim("rungs the ladder accepted", rr["accepted_rungs"], 2, 2)
S.claim("rungs recorded, the last with its refused move", len(rr["rungs"]), 3, 3)
S.claim("runs of the reduced model in which k2 is called identifiable", k2_identifiable, 0, 0)
S.claim("runs of the reduced model that record k2 as conditional on the held scale",
        k2_conditional, 5, 5)
S.claim("free constants of the emitted child", rr["child_n_free_constants"], 4, 4)
S.claim("largest error of the reduced model's log10 K1 over the six runs (decades)", err_K1, 0.0, 0.02)
S.claim("worst R2 of the reduced model over the six runs", child_table["R2"].min(), 0.98, 1.0)
S.claim("largest distance of log10 K3 from its upper bound (decades)", K3_from_top, 0.0, 0.01)
left = {f"{m['move']}({', '.join(map(str, m['steps']))})": m for m in last["ranked_moves"]}
S.claim("sensitivity of equilibrate(2), the only move left on the emitted child",
        left["equilibrate(2)"]["sensitivity"], 0.2, 0.5)
assert not left["equilibrate(2)"]["proposed"], left["equilibrate(2)"]
assert last["chosen"]["verdict"] == "no-scorable-candidate", last["chosen"]
assert [(c["move"], c["steps"]) for c in refused] == [("equilibrate", [2])], refused
assert "dependent" in refused[0]["message"], refused[0]["message"]
assert chosen == ["equilibrate(1)", "equilibrate(3)"], chosen
assert rr["child_verdict"] == "accepted", rr["child_verdict"]
""")

nb.md("""
`K1` comes back within about a hundredth of a decade of the truth in every run. `K3` sits
at the upper bound of its box, 10^25, in every run, while the true value is near 10^18: the
traces cannot tell one large equilibrium constant from another, so the fit drifts to the
bound, and the honest reading is "large", not either number. `k2` is identifiable in no
run, for the reason notebook 1 gave: on the five runs that hold the scale the anchor fitted,
the report records it as conditional on that scale, which the anchor did not determine.
Holding the scale at its physical value would carry over here exactly as it did there.
""")

nb.md("""
## Design

`tcat-design` ranks candidate PRBS experiments by how much they would tighten what the fit
left open. It re-derives nothing the fit decided:

- **The free set is the fit's.** What the fit held, or its guards refused, stays held, with
  the reason recorded. A constant the fit recorded as determined only through a held scale
  it did not identify (`conditional_on`) is designed on as the product it stands for,
  never under its own name.
- **One degree of freedom is designed on as one.** `k1` and `k_1` are one flat direction of
  the fit, so they become a single coordinate, `log10(k1/k_1)`; nothing is pinned to make
  the ridge invertible.
- **One temperature, one posterior.** A per-temperature fit predicts only the temperatures
  it fitted, so candidates are generated at the three fitted temperatures and each is
  scored against its own temperature's run.
- **Ds targets** are the worst-determined coordinates of each block, and the ranking is by
  the gain per target, so blocks of different sizes compare.

The candidates come from this campaign's rig table, `pipeline/rig/synthetic-rig.json`: a
file the campaign supplies, which the tool validates and hashes by content. It keeps every
candidate inside the conditions the data was simulated under (440-460 K, CO between 1% and
3%, O2 at 10%), where this model stays in the differential regime the fit assumes. Its
numbers are invented, like the data. A real study writes its own rig's limits in the same
form.
""")

nb.code("""
des = S.design(fit)
dr = S.document(des, "design-report.json")
blocks = dr["blocks"]
for b in blocks:
    print(f"{b['temperature_K']:.0f} K, scored against {b['run']}")
    print("   coordinates:", ", ".join(c["name"] for c in b["coordinates"]),
          "| Ds targets:", ", ".join(b["ds_targets"]))
    for h in b["held"]:
        print(f"   held {h['name']} = {h['value']:.3f}: {h['reason']}")
""")

nb.code("""
ranking = pd.DataFrame(dr["ranking"])
ranking["temperature_K"] = ranking["temperature_C"] + 273.15
ranking[["rank", "run", "temperature_K", "bit_period_s", "register_length", "high_mol_frac",
         "ds_gain_per_target"]].head(6).round(3)
""")

nb.md("""
## Reading the design

The tool held what the fit held, each with its reason: the reverse O2 and CO2 constants,
which the fit could not see, and, at the two temperatures whose runs took the anchor's
scale, the scale itself. At 460 K the anchor run fitted the scale, and there `k2` and the
scale are one more flat direction, designed on as the product `log10(k2*scale)`. At 440 K
and 450 K the same fact arrives the other way round: the scale is held, `k2` comes back
narrow, and the fit records it as conditional on the scale with a sensitivity of -1, so the
design names that coordinate `log10(k2*scale)` too. One quantity, one name, in all three
blocks. In every block the least determined coordinate is `k3`, so that is the target.

A gain per target of 1.8, the top candidate's, means one more such run would divide the
variance of `k3` by about that factor (its standard error by the square root). Every
candidate's gain lies between about 1.5 and 1.8: modest, because the rig table allows only
conditions close to those already run. Treat the ranking as a direction, not a prescription: inside so
narrow a box the candidates differ mostly in how long the sequence runs, and long sequences
rank first. The parts that transfer are the blocks: from the fit alone, the tool found which
constants are one degree of freedom and which are not resolvable at all, and designed only
on what an experiment could change.
""")

nb.code("""
block_of = {b["run"]: b["temperature_K"] for b in blocks}
mismatched = int(sum(abs(block_of[r] - t) > 0.5 for r, t in zip(ranking["run"], ranking["temperature_K"])))
combined = sum(any(c["name"] == "log10(k1/k_1)" for c in b["coordinates"]) for b in blocks)
k3_target = sum(b["ds_targets"] == ["log10_k3"] for b in blocks)
scale_product = sum(any(c["name"] == "log10(k2*scale)" for c in b["coordinates"]) for b in blocks)
k2_conditional_product = sum(any(c["name"] == "log10(k2*scale)" and "conditional_on" in c["from"]
                                 for c in b["combinations"]) for b in blocks)
top = dr["ranking"][0]
gains = ranking["ds_gain_per_target"]
print(f"{len(blocks)} blocks; {combined} design on log10(k1/k_1); {k3_target} target k3 alone; "
      f"gain per target {gains.min():.3f} to {gains.max():.3f}")
S.claim("temperatures designed at (one block each)", len(blocks), 3, 3)
S.claim("blocks that design on log10(k1/k_1) as one coordinate", combined, 3, 3)
S.claim("blocks whose only Ds target is k3", k3_target, 3, 3)
S.claim("blocks designing on log10(k2*scale)", scale_product, 3, 3)
S.claim("blocks where that product comes from k2 recorded conditional on the held scale",
        k2_conditional_product, 2, 2)
S.claim("candidates scored against a run at another temperature", mismatched, 0, 0)
S.claim("Ds gain per target of the top-ranked candidate", top["ds_gain_per_target"], 1.7, 1.85)
S.claim("lowest Ds gain per target in the ranking", gains.min(), 1.45, 1.6)
S.claim("length of the top-ranked sequence (s)",
        top["bit_period_s"] * (2 ** top["register_length"] - 1), 240, 260)
assert dr["bounds_name"] == "synthetic-rig", dr["bounds_name"]
S.check_claims()
""")

if __name__ == "__main__":
    import os
    from tcat_campaign_synth_coox.session import DEFAULT_STORE
    os.environ.setdefault("TCAT_STORE", str(DEFAULT_STORE))
    nb.main()

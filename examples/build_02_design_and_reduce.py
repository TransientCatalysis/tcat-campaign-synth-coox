"""Author `02_design_and_reduce.ipynb` from source, then execute it. EDIT THIS FILE.

    python examples/build_02_design_and_reduce.py --store ~/tcat-stores/synth-coox
    python examples/build_02_design_and_reduce.py --no-execute

Run notebook 1 first with the same store: the fit it mints is a cache hit here.
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "02_design_and_reduce.ipynb", min_cells=11, min_markdown=5)

nb.md("""
# 2. What to do with a fit the data cannot fully determine

Maturity: **sandbox**. Synthetic data, as in notebook 1.

Notebook 1 ended with a good fit and almost no identifiable constants. Two tools take it
from there:

- `tcat-reduce` asks which simpler model the data supports, by taking the fitted
  mechanism to its physical limits one at a time and keeping a limit only when the fit
  does not get worse.
- `tcat-design` asks which experiment would tell us more.
""")

nb.code("""
import pandas as pd
from tcat_campaign_synth_coox.session import Session

S = Session()
spec = S.spec()
conc = S.ingest_all()
fit = S.fit(spec, list(conc.values()))      # a cache hit after notebook 1
record = S.provenance(fit)
""")

nb.md("""
## Reduction

Each move is a limit of the parent mechanism: a step becomes quasi-equilibrated, or a
species becomes scarce enough to treat as quasi-steady. The tool scores every move by how
much the fit resists it, refits the candidates, and accepts one only if the residual stays
inside a statistical threshold.
""")

nb.code("""
red = S.reduce(spec, fit)
rr = S.document(red, "reduce-report.json")
rows = []
for i, rung in enumerate(rr["rungs"], 1):
    for c in rung["candidates"]:
        move = f"{c['move']}({', '.join(map(str, c['steps']))})"
        rows.append({"rung": i, "move": move,
                     "sensitivity": c["proposed_from"]["sensitivity"],
                     "ratio": c["ratio"], "threshold": c["threshold"],
                     "verdict": c["verdict"]})
ladder = pd.DataFrame(rows)
ladder
""")

nb.code("""
accepted = ladder[ladder["verdict"] == "accepted"]
n_parent = len(S.document(spec, "model-spec.json")["free_parameters"])
print("accepted:", ", ".join(accepted["move"]) or "nothing")
print("stopped because:", rr["stop_reason"])
print("free constants:", n_parent, "->", n_parent - len(accepted))
""")

nb.md("""
## Reading the ladder against the truth

The move the data resists least is **equilibrating CO adsorption**, which is exactly what
the true model does: its adsorption constants are at the Eyring limit and only their ratio
matters. The move the tool **accepts** is treating adsorbed oxygen as quasi-steady, which
is also true of the model: oxygen is consumed as fast as it lands.

One honest note. The equilibrated-adsorption candidate is the physically expected answer,
and its refit can fail to start: from a clean surface the equilibrated form can settle on
the oxygen-covered branch of this bistable model. When that happens the ladder records the
candidate as `refit-failed` and moves on. The table above shows what happened in this run.

Note that the report's `child_spec_id` names the LAST child tried, including a rejected
one, so the count of free constants is taken here from the accepted rows.
""")

nb.code("""
proposed_first = ladder.sort_values("sensitivity").iloc[0]["move"]
print("least-resisted move:", proposed_first)
S.claim("limits accepted by the ladder", len(accepted), 1, 2)
assert "vanish(O*)" in set(accepted["move"]), accepted
assert proposed_first.startswith("equilibrate(1"), proposed_first
""")

nb.md("""
## Design

`tcat-design` ranks candidate PRBS experiments by how much they would tighten the
constants the fit left open. It first sets aside directions no local design can help:
two constants that are one degree of freedom, and constants the fit carried no
information about.
""")

nb.code("""
des = S.design(fit)
dr = S.document(des, "design-report.json")
print("pinned before designing:")
for p in dr["pinned"]:
    print("  ", p)
print("targets:", dr["ds_targets"])
pd.DataFrame(dr["ranking"])[["rank", "temperature_C", "bit_period_s", "register_length",
                              "high_mol_frac", "ds_gain"]].head(6)
""")

nb.md("""
## Reading the design

The candidates come from this campaign's rig table, `pipeline/rig/synthetic-rig.json`: a
file the campaign supplies, which `tcat-design` validates and hashes by content. It keeps
every candidate inside the conditions the data was simulated under (440-460 K, CO between
1% and 3%, O2 at 10%), where this model stays in the differential regime the fit assumes.
Its numbers are invented, like the data. A real study writes its own rig's limits in the
same form.

Treat the ranking as a direction, not a prescription. Inside so narrow a box the candidates
differ mostly in how long the sequence runs, and the longest sequences the table allows rank
first. The part that transfers is the first block: the tool identified, from the fit alone,
that `k1` and `k_1` are one degree of freedom and that `k2` and the scale are another.
""")

nb.code("""
S.claim("candidates scored", dr["n_candidates"], 1, 1000)
top = dr["ranking"][0]
S.claim("length of the top-ranked sequence (s)",
        top["bit_period_s"] * (2 ** top["register_length"] - 1), 240, 260)
assert dr["bounds_name"] == "synthetic-rig", dr["bounds_name"]
S.check_claims()
""")

if __name__ == "__main__":
    nb.main()

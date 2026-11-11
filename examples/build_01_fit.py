"""Author `01_fit.ipynb` from source, then execute it. EDIT THIS FILE, never the .ipynb.

    python examples/build_01_fit.py --store ~/tcat-stores/synth-coox   # author, guard, execute
    python examples/build_01_fit.py --no-execute                        # author only -> a .draft.ipynb
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "01_fit.ipynb", min_cells=14, min_markdown=7)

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

One call fits every run at its own temperature. The first run is the anchor: its fit also
determines the scale between rate per site and outlet fraction, which the other runs then
hold. This takes a few minutes.
""")

nb.code("""
fit = S.fit(spec, list(conc.values()))
report = S.document(fit, "report.json")
record = S.provenance(fit)
""")

nb.code("""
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

**Almost no individual constant is identifiable, and the tool says so.** `k1` and `k_1`
are each near 1e13 and 1e10 per second; only their ratio matters. `k2` and the scale enter
only as a product. The reverse constants of the two strongly exothermic steps do nothing at
all. A fit that reported six tight constants here would be wrong.
""")

nb.code("""
err_K1 = (table["log10 K1 fitted"] - table["log10 K1 true"]).abs().max()
err_k2S = (table["log10 (k2 x scale) fitted"] - table["log10 (k2 x scale) true"]).abs().max()
worst_r2 = table["R2"].min()
most_identifiable = int(table["constants the tool calls identifiable"].max())
print(f"worst R2 {worst_r2:.4f}; largest error in log10 K1 {err_K1:.3f}, "
      f"in log10 (k2 x scale) {err_k2S:.3f}; at most {most_identifiable} of 6 identifiable")
S.claim("worst R2 over the six runs", worst_r2, 0.98, 1.0)
S.claim("largest error in log10 K1 (decades)", err_K1, 0.0, 0.05)
S.claim("largest error in log10 (k2 x scale) (decades)", err_k2S, 0.0, 0.05)
S.claim("most constants called identifiable in any run", most_identifiable, 0, 2)
""")

nb.md("""
## The intervals behind that verdict

Each run's report carries the standard error of every constant (in decades) and which
columns the guard refused. An infinite or enormous width is the tool declining to quote a
number, not a failure.
""")

nb.code("""
run = report["runs"][0]
pd.DataFrame({"log10 k": run["log10_k"], "stderr (decades)": run["log10_k_stderr"],
              "identifiable": run["identifiable"]}, index=run["constants"]).round(3)
""")

nb.code("""
S.check_claims()
""")

if __name__ == "__main__":
    nb.main()

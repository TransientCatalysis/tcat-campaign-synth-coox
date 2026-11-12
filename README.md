# tcat-campaign-synth-coox

A worked example of the tcat toolchain on **synthetic data only**: calibrate, fit, reduce
and design on six PRBS CO-oxidation runs simulated from a known three-step model, and
read band areas out of transient IR spectra of the same runs, with every result checked
against the truth the data was made from.

Start here if you want to see what the tools do before pointing them at your own data.

## What you will see

| Notebook | Question | What it shows | Cold run |
|---|---|---|---|
| [`examples/01_fit.ipynb`](examples/01_fit.ipynb) | Can the tools recover a known model? | `tcat-spec` → `tcat-ingest` → `tcat-fit`. The fit recovers the two combinations the data determines and reports the individual constants as not identifiable, which is correct. The O2 adsorption constant is narrow on the runs that hold the anchor's fitted scale, and the tool records it as conditional on that scale rather than identifiable; held at the physical site count the records state (`scale=physical`), it is identifiable, and comes back right. The fit's sample ensemble holds the `k1`/`k_1` ridge as a direction and draws `K1` across it at the width the covariance gives, rather than freezing `K1` with the two constants. | 3.4 min |
| [`examples/02_design_and_reduce.ipynb`](examples/02_design_and_reduce.ipynb) | What do you do with a fit the data cannot fully determine? | `tcat-reduce` takes the two limits the true model sits in (CO adsorption and the surface reaction at equilibrium) and returns a four-constant model whose `K1` matches the truth; `tcat-design` designs on the fit's own free set, one temperature at a time, and names what the next experiment would sharpen. | 5.3 min |
| [`examples/03_ms_calibration.ipynb`](examples/03_ms_calibration.ipynb) | Does the chain hold from raw mass-spectrometer counts? | `tcat-ingest` → `tcat-calibrate-ms` → `tcat-fit`. Raw count rates from an invented instrument are calibrated to mole fractions, which agree with the exact ones to the counting noise; the fit of the calibrated traces recovers the same two combinations. | 1.0 min |
| [`examples/04_ir.ipynb`](examples/04_ir.ipynb) | Can transient IR spectra be read band by band? | `tcat-ingest` → `tcat-calibrate-ir` → `tcat-peaks-ir` → `tcat-calibrate-ir`. Discovery with the defaults finds the three bands (a strong band, a partly resolved shoulder, a weak band) and nothing else; each band's area comes back as its own population's, and the strong band's coverage shift is followed. The notebook also shows what an absent band reports on the clean surface, why the candidate floor is a fraction of the median saliency, and what a deliberately incomplete hand-written band list costs. | 0.6 min |

The notebooks are committed executed. Each is built from `examples/build_*.py`; edit the
builder, never the notebook. Every number the prose states is a claim the notebook checks
against its own executed value, and a notebook whose numbers drift fails instead of
publishing. Cold run: wall time of each builder into an empty store, on a 10-core laptop
(notebook 2 reuses notebook 1's fit; notebooks 3 and 4 stand alone).

## Run it

Python 3.11. Nothing here is on PyPI. Clone this repository and the data spoke **side by
side** first, then install from inside the campaign:

```bash
git clone https://github.com/TransientCatalysis/tcat-data-synth-coox.git
git clone https://github.com/TransientCatalysis/tcat-campaign-synth-coox.git
cd tcat-campaign-synth-coox

python3.11 -m venv .venv && source .venv/bin/activate
pip install -r toolchain.txt          # the standards, libraries and tools, each pinned to a commit
pip install -e ".[notebook,dev]"      # this campaign, editable (see below)

python examples/build_01_fit.py
python examples/build_02_design_and_reduce.py
python examples/build_03_ms_calibration.py
python examples/build_04_ir.py
tcat-campaign check . --store ~/tcat-stores/synth-coox
```

- **The store.** Every builder and every notebook here uses one store: `--store` if given,
  else `$TCAT_STORE`, else `~/tcat-stores/synth-coox`. Notebook 2 finds notebook 1's fit
  there as a cache hit, so run them against the same store.
- **The data spoke** is found as the sibling directory `../tcat-data-synth-coox`, or
  wherever `TCAT_SYNTH_DATA` points.
- **Why the campaign is installed editable.** The session reads the specifications
  (`specs/`), the rig table (`pipeline/rig/`) and the data spoke relative to its own
  source file, which only an editable install keeps inside the repository; and the
  notebook kit refuses to execute while the campaign's code has uncommitted changes, which
  it can only see in a working tree.
- **The kernel.** A builder executes its notebook in a kernel started with the interpreter
  that runs the builder, so run the builders with the virtual environment's Python (as
  above, after `source .venv/bin/activate`). Inside the kernel, the session runs each tool
  from the same environment's `bin/` before anything on `PATH`. If a user-level Jupyter
  kernel named `python3` points at another interpreter (`jupyter kernelspec list`), it
  takes precedence: remove it or run from an environment where it is the right one.
- **Provenance.** The tools record the commit they were built from, whether installed
  from `toolchain.txt` or from an editable clone, so the artifacts are durable either way
  and `tcat-campaign check` can trace each one to its code.

A builder refuses to execute while any installed tool or this campaign has uncommitted
changes, because the artifacts it mints record the commit of the code that made them.

## What is in the repository

| Path | What |
|---|---|
| `campaign.json` | The study's record and lockfile: the data spoke and the tool identities it ran on |
| `toolchain.txt` | What to install: every standard, library and tool, pinned to a commit. CI installs exactly this |
| `specs/model-spec-co-ox-3step-lh.json` | The hypothesis that is fitted, with reasoned bounds |
| `specs/ir-band-linear-co.json` | A band hypothesis for the IR spectra, written by hand and deliberately incomplete: one band where the spectra hold three |
| `pipeline/rig/synthetic-rig.json` | The (invented) rig table every design runs inside |
| `src/tcat_campaign_synth_coox/session.py` | The recipe: one method per tool call. It implements no tool |
| `examples/build_*.py` | Notebook sources |

## Reading the results

The data comes from a model in which CO adsorption is at equilibrium and adsorbed oxygen
never accumulates. So the traces determine the CO adsorption equilibrium constant and the
product of the O2 adsorption constant with the site scale, and not the six individual
constants. The example is chosen to show the tools saying so, and to show what a stated
assumption (the site count) or a model reduction does about it.

Notebooks 3 and 4 run on instruments that are invented, like the data. The mass
spectrometer's response factors and cracking fractions, and the infrared bands' positions,
widths and strengths, are round numbers recorded in the data spoke. They show that the
calibration tools return what was put in; they say nothing about a real instrument or a
real catalyst.

## Continuous integration

`.github/workflows/campaign.yml` checks out the data spoke beside this repository at a
pinned commit, installs exactly `toolchain.txt` (no credential: every repository is
public), runs the tests and the static guards of every builder, runs `tcat-campaign check`
on the committed notebooks, executes notebook 1 from scratch, and checks what it minted
against the pins.

## Licence

MIT for the code, CC-BY-4.0 for the notebooks and prose. See `CITATION.cff`.

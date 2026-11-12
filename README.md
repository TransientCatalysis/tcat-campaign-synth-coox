# tcat-campaign-synth-coox

A worked example of the tcat toolchain on **synthetic data only**: calibrate, fit, reduce
and design on six PRBS CO-oxidation runs simulated from a known three-step model, and
read a coverage trace out of transient IR spectra of the same runs, with every result
checked against the truth the data was made from.

Start here if you want to see what the tools do before pointing them at your own data.

## What you will see

| Notebook | Question | What it shows |
|---|---|---|
| [`examples/01_fit.ipynb`](examples/01_fit.ipynb) | Can the tools recover a known model? | `tcat-spec` → `tcat-ingest` → `tcat-fit`. The fit recovers the two combinations the data determines and reports the individual constants as not identifiable, which is correct. |
| [`examples/02_design_and_reduce.ipynb`](examples/02_design_and_reduce.ipynb) | What do you do with a fit the data cannot fully determine? | `tcat-reduce` proposes the limits the true model actually sits in; `tcat-design` names the degenerate directions and ranks next experiments. |
| [`examples/03_ms_calibration.ipynb`](examples/03_ms_calibration.ipynb) | Does the chain hold from raw mass-spectrometer counts? | `tcat-ingest` → `tcat-calibrate-ms` → `tcat-fit`. Count rates from an invented instrument are calibrated to mole fractions, which agree with the exact ones to the counting noise; the fit of the calibrated traces recovers the same two combinations. |
| [`examples/04_ir.ipynb`](examples/04_ir.ipynb) | Can transient IR spectra give a coverage trace? | `tcat-ingest` → `tcat-calibrate-ir` → `tcat-peaks-ir` → `tcat-calibrate-ir`. The discovery keeps one band, by a model comparison; the band area the tools recover is proportional to the simulated CO* coverage; its scale depends on the baseline assumed (the default, fitted with the band, recovers it; the lower envelope reads it low), and the notebook measures by how much. A band hypothesis written by hand gives the same areas. |

The notebooks are committed executed. Each is built from `examples/build_*.py`; edit the
builder, never the notebook.

## Run it

Python 3.11. Nothing here is on PyPI, so install from GitHub in this order:

```bash
git clone https://github.com/TransientCatalysis/tcat-data-synth-coox.git
git clone https://github.com/TransientCatalysis/tcat-campaign-synth-coox.git
cd tcat-campaign-synth-coox

python -m venv .venv && source .venv/bin/activate
pip install "git+https://github.com/TransientCatalysis/tcat-data-standard.git"
pip install "git+https://github.com/TransientCatalysis/tcat-tool-standard.git"
pip install "git+https://github.com/TransientCatalysis/tcat-campaign-standard.git"
pip install -r toolchain.txt
pip install -e ".[notebook,dev]"

python examples/build_01_fit.py --store ~/tcat-stores/synth-coox
python examples/build_02_design_and_reduce.py --store ~/tcat-stores/synth-coox
python examples/build_03_ms_calibration.py --store ~/tcat-stores/synth-coox
python examples/build_04_ir.py --store ~/tcat-stores/synth-coox
```

The data spoke is found as a sibling directory, or through `TCAT_SYNTH_DATA`. Notebook 1
takes a few minutes; notebook 2 reuses its fit. Notebooks 3 and 4 each stand alone and
take a minute or two.

A builder refuses to execute while this repository or any installed tool has uncommitted
changes, because the artifacts it mints record the commit of the code that made them.

To have the executed notebooks record which commit of each tool ran (which
`tcat-campaign check` requires), install the tools from clones with `pip install -e`
instead of from the URLs above.

## What is in the repository

| Path | What |
|---|---|
| `campaign.json` | The study's record and lockfile: the data spoke and the tool identities it ran on |
| `specs/model-spec-co-ox-3step-lh.json` | The hypothesis that is fitted, with reasoned bounds |
| `specs/ir-band-linear-co.json` | A band hypothesis for the IR spectra, written by hand: one band in a stated range |
| `src/tcat_campaign_synth_coox/session.py` | The recipe: one method per tool call. It implements no tool |
| `examples/build_*.py` | Notebook sources |
| `toolchain.txt` | What CI installs |

## Reading the results

The data comes from a model in which CO adsorption is at equilibrium and adsorbed oxygen
never accumulates. So the traces determine the CO adsorption equilibrium constant and the
product of the O2 adsorption constant with the site scale, and not the six individual
constants. The example is chosen to show the tools saying so.

Notebooks 3 and 4 run on instruments that are invented, like the data. The mass
spectrometer's response factors and cracking fractions, and the infrared band's position,
width and strength, are round numbers recorded in the data spoke. They show that the
calibration tools return what was put in; they say nothing about a real instrument or a
real catalyst.

## Licence

MIT for the code, CC-BY-4.0 for the notebooks and prose. See `CITATION.cff`.

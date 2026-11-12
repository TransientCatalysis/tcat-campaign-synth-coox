"""Author `04_ir.ipynb` from source, then execute it. EDIT THIS FILE.

    python examples/build_04_ir.py --store ~/tcat-stores/synth-coox
    python examples/build_04_ir.py --no-execute
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "04_ir.ipynb", min_cells=21, min_markdown=9)

nb.md("""
# 4. Transient IR: from spectra to a coverage trace

Maturity: **sandbox**. Synthetic data, and an invented spectrometer.

The mass spectrometer of notebook 3 watches the gas. Infrared spectroscopy watches the
surface: adsorbed CO has a stretching band, here near 2070 cm⁻¹, and the area of that
band grows with the amount adsorbed. The data spoke carries the two runs at 450 K a third time, as transient
IR: one spectrum per second in which one band has an area proportional to the CO*
coverage of the same simulation. The model's coverage is recorded, so the band area the
tools recover can be checked against it.

| Step | Tool | In | Out |
|---|---|---|---|
| bring the spectra into the store | `tcat-ingest`, `ir-spectra` | a manifest naming the container | a dataset artifact |
| place the reference spectrum in the store | a deposit, no tool | an `ir_reference` record | a calibration artifact |
| intensity to absorbance | `tcat-calibrate-ir`, `ir-absorbance` | spectra + reference | absorbance, frames × wavenumbers |
| which bands does the series support? | `tcat-peaks-ir` | absorbance | a band model-spec |
| band areas against time | `tcat-calibrate-ir`, `ir-band-area` | absorbance + a band model-spec | one row per frame |

The band list is a hypothesis about the sample, so it is an artifact: the one the
discovery tool mints and one written by hand go into the same call.
""")

nb.code("""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from tcat_campaign_synth_coox.session import Session

BLUE, ORANGE, GREY = "#2a78d6", "#eb6834", "#6b6b66"
S = Session()
ir = S.truth()["infrared"]
scale = ir["band"]["area_per_monolayer_cm1"]
print(f"store: {S.store.name}")
print(f"data:  {S.data.name}")
print("datasets:", ", ".join(ir["datasets"]))
""")

nb.md("""
## The spectra

Everything about the spectrometer is **invented** and recorded in the data spoke: the
band's position, width and strength, a baseline that drifts during the run, the reference
spectrum and the noise. The band does not shift or broaden with coverage, as a real one
would, so that area against coverage is a clean test.

The container is a (frames × wavenumbers) array of single-beam intensity with the
reference spectrum beside it. `tcat-ingest --converter ir-spectra` checks it before
copying it into the store: the checksum, that the arrays the dataset record declares are
there, and that their shapes and the quantity are the ones the record states. The first
frames precede the experiment: the surface is clean, and those replicates are what the
tool reads the noise from.
""")

nb.code("""
canon = S.ingest_ir(450, "a")
reference = S.ir_reference()
raw = S.spectra(canon)
truth = S.ir_truth(450, "a")
print("spectra:  ", canon)
print("reference:", reference)
print(f"{raw.quantity}: {raw.values.shape[0]} frames x {raw.values.shape[1]} wavenumbers, "
      f"{raw.wavenumber.max():.0f} to {raw.wavenumber.min():.0f} cm-1")
print(f"frames before t = 0: {int((truth['time_s'] < 0).sum())}; one frame every "
      f"{raw.attrs['frame_period_s']} s")
""")

nb.md("""
## Intensity to absorbance

Absorbance is −log10 of the ratio to the reference spectrum. Which reference defines it
is a decision that changes every number downstream, so the reference is a cited
calibration, and the tool checks the container's reference against the checksum that
calibration carries before it divides. No baseline is removed here: a baseline is a
modelling assumption, and it is made, and recorded, where a model is fitted.
""")

nb.code("""
absorbance = S.absorbance(canon, reference)
record = S.identity(absorbance)
spectra = S.spectra(absorbance)
noise = spectra.attrs["noise"]
print(f"noise read from frames {noise['quiet_frames'][0]} to {noise['quiet_frames'][1] - 1}: "
      f"{noise['mean_sigma']:.2e} absorbance")
""")

nb.code("""
first_in_run = int((truth["time_s"] <= 0).sum())
shown = [(0, "before the run", GREY), (first_in_run, "first second of the run", BLUE),
         (len(truth) - 1, "last frame", ORANGE)]
fig, ax = plt.subplots(figsize=(9, 3.6))
for frame, label, colour in shown:
    ax.plot(spectra.wavenumber, spectra.values[frame], color=colour, lw=1.0,
            label=f"{label} (coverage {truth['theta_co'][frame]:.2f})")
ax.invert_xaxis()
ax.set_xlabel("wavenumber (cm$^{-1}$)")
ax.set_ylabel("absorbance")
ax.legend(frameon=False)
ax.grid(alpha=0.25, lw=0.5)
ax.set_title("450 K run a: the band appears with the CO, and the baseline drifts under it")
plt.tight_layout()
""")

nb.md("""
## Which bands does the series support?

One spectrum cannot say how many bands it holds. A time series can: `tcat-peaks-ir`
decomposes the frames, keeps the components whose scores evolve smoothly in time, and
reports the wavenumbers where that time-correlated variance lives, the *saliency*. It
knows no chemistry. What it mints is a band model-spec.

Two steps decide the list. Peaks of the saliency above a floor are the **candidates**.
The floor is a fraction of the median saliency, and on a window that is mostly empty the
median is noise, so several ripples pass beside the real band. Then `count=bic` decides
how many of them are bands: it fits the one, two, three... most salient candidates to a
sample of frames, under the noise the absorbance step measured, and keeps the count with
the lowest Bayesian information criterion, which charges every band its three parameters.
""")

nb.code("""
found = S.peaks(absorbance, count="bic")
found_record = S.identity(found)
found_spec = S.document(found, "model-spec.json")
count = pd.DataFrame(found_spec["extensions"]["band_count"]["bic"]).set_index("k")
count[["anchors_cm1", "bic"]]
""")

nb.md("""
The floor passed several candidates and the comparison keeps one: every further band
raises the criterion. The band that remains is at the wavenumber the spectra were
generated with.

A specification also says where each band may go in a fit: a box for its centre and one
for its width. The tool sizes those from the distance to the neighbouring band. A lone
band has no neighbour, so it takes a declared spacing instead, which the specification
records beside the rule. Heights carry no box: the fit bounds each by its frame's maximum,
which a specification written before the fit cannot know.
""")

nb.code("""
bands = found_spec["extensions"]["bands"]
band = bands[0]
tag = f"{band['anchor_cm1']:.0f}"
rule = found_spec["extensions"]["bounds_rule"]
boxes = pd.DataFrame(found_spec["free_parameters"]).set_index("name")
boxes["bounds"] = boxes["bounds"].apply(lambda b: b if isinstance(b, list) else "frame maximum")
best = count["bic"].idxmin()
print(f"{len(count)} candidates; BIC keeps {best}; the band is at {band['anchor_cm1']:.0f} cm-1")
print(f"a lone band's spacing: {rule['lone_band_spacing_cm1']:.0f} cm-1")
S.claim("candidates the prominence floor passes, run a", len(count), 2, 8)
S.claim("bands the BIC comparison keeps, run a", len(bands), 1, 1)
S.claim("distance of the band from the true band centre (cm-1)",
        abs(band["anchor_cm1"] - ir["band"]["centre_cm1"]), 0.0, 2.0)
S.claim("BIC of two bands minus BIC of one, run a", count["bic"][2] - count["bic"][1], 100, 1000)
S.claim("half-width of the lone band's centre box (cm-1)",
        (boxes["bounds"][f"mu_{tag}"][1] - boxes["bounds"][f"mu_{tag}"][0]) / 2, 12.5, 12.5)
S.claim("upper bound of the lone band's width (cm-1)", boxes["bounds"][f"w_{tag}"][1], 100, 100)
boxes
""")

nb.md("""
## Band areas against time

`tcat-calibrate-ir` with `sensor_model=ir-band-area` fits the bands of a model-spec to
every frame and writes one row per frame: area, height, width and centre of each band,
with a convergence flag. Two calls on the discovered specification, differing in one
parameter:

- the default baseline, `joint-spline`: a smooth curve fitted together with the band;
- `baseline=rubberband`: the lower envelope of each spectrum, removed before the band is
  fitted -- the baseline of the walkthrough the tool ports.

Each is a different artifact id, because each is a different claim about the spectra.
""")

nb.code("""
runs = {
    "joint-spline": S.band_areas(absorbance, found),
    "rubberband": S.band_areas(absorbance, found, baseline="rubberband"),
}
for label, aid in runs.items():
    print(f"{label:14s} {aid}")
areas_record = S.identity(runs["joint-spline"])
""")

nb.code("""
def against_coverage(areas_id, tag, truth):
    \"\"\"The recovered area of one band against the coverage the spectra were generated with.\"\"\"
    table = S.trace(areas_id)
    assert (table["frame"] == truth["frame"]).all()
    area, theta = table[f"area_{tag}"], truth["theta_co"]
    in_run = truth["time_s"] > 0
    slope, intercept = np.polyfit(theta, area, 1)
    return {
        "frames converged": table["converged"].mean(),
        "correlation, all frames": np.corrcoef(theta, area)[0, 1],
        "correlation, during the run": np.corrcoef(theta[in_run], area[in_run])[0, 1],
        "slope / true scale": slope / scale,
        "intercept (cm-1)": intercept,
        "median chi2 per point": table["chi2_per_n"].median(),
        "median centre (cm-1)": table[f"centre_{tag}"][in_run].median(),
        "median FWHM (cm-1)": table[f"fwhm_{tag}"][in_run].median(),
    }

recovery = pd.DataFrame({label: against_coverage(aid, tag, truth) for label, aid in runs.items()}).T
recovery.round(5)
""")

nb.code("""
in_run = truth["time_s"] > 0
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [2, 1]})
axes[0].plot(truth["time_s"], truth["band_area_cm1"], color=GREY, lw=1.2, label="true scale x coverage")
for label, colour in (("joint-spline", ORANGE), ("rubberband", BLUE)):
    table = S.trace(runs[label])
    axes[0].plot(truth["time_s"], table[f"area_{tag}"], color=colour, lw=0.8, label=label)
    axes[1].plot(truth["theta_co"], table[f"area_{tag}"], ".", color=colour, ms=3, label=label)
axes[1].plot([0, 1], [0, scale], color=GREY, lw=1.0, label="true scale x coverage")
axes[0].set_xlim(-25, 60)
axes[0].set_xlabel("time (s); the run starts at 0")
axes[0].set_ylabel("band area (cm$^{-1}$)")
axes[0].legend(frameon=False, fontsize=8, loc="lower right")
axes[0].set_title("The first minute of run a")
axes[1].set_xlabel("CO* coverage")
axes[1].set_ylabel("band area (cm$^{-1}$)")
axes[1].set_title("Every frame of run a")
for ax in axes:
    ax.grid(alpha=0.25, lw=0.5)
plt.tight_layout()
""")

nb.md("""
## Reading the comparison

**The band area follows the coverage.** Under either baseline the recovered area is
proportional to the CO* coverage, over the clean surface before the run and through
every switch of the feed. That is the claim a coverage trace rests on, and it holds.

**The factor of proportionality depends on the baseline.** The default baseline is
fitted jointly with the band, and it recovers the scale, the centre and the width, and
fits to the noise. The rubberband baseline is the lower envelope of the spectrum. A band
with Lorentzian wings never quite returns to zero inside the window, so the envelope
passes through the wings and removes them with the baseline: the area reads several per
cent low, the fitted band is too narrow, and the fit misses the spectrum by many times
the noise. That is why the tool's default is the jointly fitted one.

That is not a general verdict on the two baselines. The invented baseline here is a
smooth low-order curve under one isolated band, which is the case a jointly fitted spline
suits best; with one very broad band a spline and the band can become hard to tell apart,
and the tool's certificates say so when they do. The transferable point is the tool's:
the baseline is a hashed assumption, so both answers exist side by side and the
difference between them is a number.

An area is not yet a coverage. Going from one to the other needs the scale, which a real
study does not know without an independent measurement; the sensor model that would
apply it, `ir-coverage`, is declared and not implemented.
""")

nb.code("""
rubber, spline = recovery.loc["rubberband"], recovery.loc["joint-spline"]
print(f"rubberband:   slope {rubber['slope / true scale']:.3f} of the true scale, correlation "
      f"{rubber['correlation, all frames']:.5f}, chi2 per point {rubber['median chi2 per point']:.1f}")
print(f"joint-spline: slope {spline['slope / true scale']:.3f} of the true scale, correlation "
      f"{spline['correlation, all frames']:.5f}, chi2 per point {spline['median chi2 per point']:.2f}")
S.claim("correlation of area with coverage, rubberband, run a", rubber["correlation, all frames"], 0.9995, 1.0)
S.claim("correlation of area with coverage, joint-spline, run a", spline["correlation, all frames"], 0.9995, 1.0)
S.claim("lowest correlation during the run alone, run a", recovery["correlation, during the run"].min(), 0.998, 1.0)
S.claim("slope over the true scale, rubberband, run a", rubber["slope / true scale"], 0.90, 0.95)
S.claim("slope over the true scale, joint-spline, run a", spline["slope / true scale"], 0.99, 1.01)
S.claim("median chi2 per point, rubberband, run a", rubber["median chi2 per point"], 10, 25)
S.claim("median chi2 per point, joint-spline, run a", spline["median chi2 per point"], 0.8, 1.3)
S.claim("fitted centre minus the true centre, joint-spline (cm-1)",
        abs(spline["median centre (cm-1)"] - ir["band"]["centre_cm1"]), 0.0, 0.2)
S.claim("fitted FWHM over the true FWHM, joint-spline", spline["median FWHM (cm-1)"] / ir["band"]["fwhm_cm1"], 0.98, 1.02)
S.claim("fitted FWHM over the true FWHM, rubberband", rubber["median FWHM (cm-1)"] / ir["band"]["fwhm_cm1"], 0.94, 0.99)
S.claim("frames converged, both baselines, run a", recovery["frames converged"].min(), 0.999, 1.0)
""")

nb.md("""
## A hypothesis written by hand

A band list need not come from the data. `specs/ir-band-linear-co.json` is one written
by hand, in the manner of a literature assignment: one band of linearly adsorbed CO,
somewhere between 2050 and 2090 cm⁻¹, between 8 and 60 cm⁻¹ wide. `tcat-spec` registers
it like the mechanism of notebook 1, and it goes into the same call in place of the
discovered one.
""")

nb.code("""
registered = S.band_spec()
by_hand = S.trace(S.band_areas(absorbance, registered))
discovered = S.trace(runs["joint-spline"])
difference = (by_hand["area_2070"] - discovered[f"area_{tag}"]).abs()
print("registered:", registered)
print(f"largest difference in area during the run: {difference[in_run].max():.1e} cm-1")
print(f"largest difference before the run:          {difference[~in_run].max():.1e} cm-1")
S.claim("largest area difference between the two hypotheses during the run (cm-1)",
        difference[in_run].max(), 0.0, 1e-5)
S.claim("largest area difference between the two hypotheses before the run (cm-1)",
        difference[~in_run].max(), 0.0, 0.05)
""")

nb.md("""
During the run the two hypotheses give the same area: the band is well inside both
boxes, so the boxes do not matter. (The hand-written one states a height bound of 0.5;
the tool reads it as a cap, and it never binds here.) Before the run there is no band, and the fit of an
absent band takes whatever the box allows; the two differ there, by a small fraction of
the area at full coverage. A box is part of the hypothesis, and where the data does not
constrain a band the box is what the answer shows.
""")

nb.md("""
## The second run

Run b drives the same catalyst with 4 s bits for twice as long. The same calls, and the
same comparison.
""")

nb.code("""
canon_b = S.ingest_ir(450, "b")
absorbance_b = S.absorbance(canon_b, reference)
found_b = S.peaks(absorbance_b, count="bic")
spec_b = S.document(found_b, "model-spec.json")
count_b = pd.DataFrame(spec_b["extensions"]["band_count"]["bic"]).set_index("k")
bands_b = spec_b["extensions"]["bands"]
tag_b = f"{bands_b[0]['anchor_cm1']:.0f}"
truth_b = S.ir_truth(450, "b")
runs_b = {
    "joint-spline": S.band_areas(absorbance_b, found_b),
    "rubberband": S.band_areas(absorbance_b, found_b, baseline="rubberband"),
}
recovery_b = pd.DataFrame({label: against_coverage(aid, tag_b, truth_b) for label, aid in runs_b.items()}).T
print(f"{len(truth_b)} frames; {len(count_b)} candidates, BIC keeps {count_b['bic'].idxmin()}, "
      f"at {bands_b[0]['anchor_cm1']:.0f} cm-1")
recovery_b.round(5)
""")

nb.code("""
rubber_b, spline_b = recovery_b.loc["rubberband"], recovery_b.loc["joint-spline"]
S.claim("bands the BIC comparison keeps, run b", len(bands_b), 1, 1)
S.claim("distance of the band from the true band centre, run b (cm-1)",
        abs(bands_b[0]["anchor_cm1"] - ir["band"]["centre_cm1"]), 0.0, 2.0)
S.claim("correlation of area with coverage, rubberband, run b", rubber_b["correlation, all frames"], 0.9995, 1.0)
S.claim("correlation of area with coverage, joint-spline, run b", spline_b["correlation, all frames"], 0.9995, 1.0)
S.claim("lowest correlation during the run alone, run b", recovery_b["correlation, during the run"].min(), 0.998, 1.0)
S.claim("slope over the true scale, rubberband, run b", rubber_b["slope / true scale"], 0.90, 0.95)
S.claim("slope over the true scale, joint-spline, run b", spline_b["slope / true scale"], 0.99, 1.01)
S.check_claims()
""")

if __name__ == "__main__":
    nb.main()

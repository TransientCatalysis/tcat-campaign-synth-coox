"""Author `04_ir.ipynb` from source, then execute it. EDIT THIS FILE.

    python examples/build_04_ir.py --store ~/tcat-stores/synth-coox
    python examples/build_04_ir.py --no-execute
"""
from __future__ import annotations

from tcat_campaign.notebook import Notebook

nb = Notebook(__file__, "04_ir.ipynb", min_cells=33, min_markdown=15)

nb.md("""
# 4. Transient IR: from spectra to band areas you can check

Maturity: **sandbox**. Synthetic data, and an invented spectrometer.

The mass spectrometer of notebook 3 watches the gas. Infrared spectroscopy watches the
surface: adsorbed CO has stretching bands near 2000 cm⁻¹, and the area of each band grows
with the amount of CO in the configuration that makes it. The data spoke carries the two
runs at 450 K a third time, as transient IR: one spectrum per second, in which the CO*
coverage of the same simulation is split into **three** populations, each with its own
band. Every frame's populations and band areas are recorded, so what the tools recover can
be checked band by band.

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

BLUE, ORANGE, GREY, GREEN = "#2a78d6", "#eb6834", "#6b6b66", "#2f9e6a"
S = Session()
ir = S.truth()["infrared"]
print(f"store: {S.store.name}")
print(f"data:  {S.data.name}")
print("datasets:", ", ".join(ir["datasets"]))
pd.DataFrame(ir["bands"]).set_index("name")[["population", "centre_cm1", "fwhm_cm1", "area_cm1"]]
""")

nb.md("""
## The spectra

Everything about the sample's spectrum and the spectrometer is **invented** and recorded in
the data spoke. The CO* coverage θ splits three ways:

- **CO atop on terraces**, the strong band. Its centre moves up with the total coverage,
  2058 + 18 θ cm⁻¹, as dipole coupling moves a real atop-CO band.
- **CO atop on edge sites**, a shoulder 38 cm⁻¹ below it at 2034 cm⁻¹ and only partly
  resolved. The edge sites are a fixed share of the surface and fill ahead of the terraces,
  so during a run this population hardly changes while the terrace one does.
- **Bridge-bonded CO**, a weak band far away at 1870 cm⁻¹, a tenth of the coverage.

Every band has the same integrated area per monolayer, so the three areas add up to that
scale times θ. Under them sit a baseline that drifts during the run, detector noise
correlated along the wavenumber axis, and a slow wander of the throughput from frame to
frame.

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
clean = truth["theta_co"] == 0
in_run = truth["time_s"] > 0
print("spectra:  ", canon)
print("reference:", reference)
print(f"{raw.quantity}: {raw.values.shape[0]} frames x {raw.values.shape[1]} wavenumbers, "
      f"{raw.wavenumber.max():.0f} to {raw.wavenumber.min():.0f} cm-1")
print(f"clean-surface frames: {int(clean.sum())}; frames during the run: {int(in_run.sum())}; "
      f"one frame every {raw.attrs['frame_period_s']} s")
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
def true_centres(truth):
    \"\"\"Each band's true centre over a run; the strong band's at the run's mean coverage.\"\"\"
    theta = truth["theta_co"][truth["time_s"] > 0].mean()
    return {"atop_terrace": 2058 + 18 * theta, "atop_edge": 2034.0, "bridge": 1870.0}

centres = true_centres(truth)
mean_in_run = spectra.values[in_run.to_numpy()].mean(axis=0)
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [3, 2]})
for frame, label, colour in [(0, "a clean-surface frame", GREY),
                             (int(np.argmax(in_run)), "first second of the run", BLUE),
                             (len(truth) - 1, "last frame", ORANGE)]:
    axes[0].plot(spectra.wavenumber, spectra.values[frame], color=colour, lw=0.9,
                 label=f"{label} (coverage {truth['theta_co'][frame]:.2f})")
axes[1].plot(spectra.wavenumber, mean_in_run - np.median(mean_in_run), color=BLUE, lw=1.0)
for (name, centre), colour in zip(centres.items(), (ORANGE, GREEN, GREY)):
    axes[1].axvline(centre, color=colour, lw=0.8, ls="--", label=name)
for ax in axes:
    ax.invert_xaxis()
    ax.set_xlabel("wavenumber (cm$^{-1}$)")
    ax.grid(alpha=0.25, lw=0.5)
axes[0].set_ylabel("absorbance")
axes[0].legend(frameon=False, fontsize=8)
axes[0].set_title("450 K run a: single frames")
axes[1].set_title("Mean of the run's frames, offset; true centres")
axes[1].legend(frameon=False, fontsize=8)
plt.tight_layout()
""")

nb.md("""
In a single frame the strong band and its shoulder stand out, and the weak band near
1870 cm⁻¹ is no larger than the wiggles of the baseline. Averaged over the run it shows as
a small bump. Which of these features are bands is the discovery step's question.
""")

nb.md("""
## Which bands does the series support?

One spectrum cannot say how many bands it holds. A time series can: `tcat-peaks-ir`
decomposes the frames, keeps the components whose scores evolve smoothly in time, and
reports the wavenumbers where that time-correlated variance lives, the *saliency*. It
knows no chemistry. What it mints is a band model-spec.

Two steps decide the list, and the tool's defaults are used for both:

- **Candidates**: peaks of the saliency above a floor that is a fraction of the *median*
  saliency (`prominence_reference=median`). On a window that is mostly empty the median is
  noise, so ripples pass beside the real bands; that is deliberate.
- **How many are bands**: `count=bic` fits the one, two, three... most salient candidates
  to a sample of frames, under the noise the absorbance step measured, and keeps the count
  with the lowest Bayesian information criterion, which charges every band its three
  parameters.
""")

nb.code("""
found = S.peaks(absorbance)
found_record = S.identity(found)
found_spec = S.document(found, "model-spec.json")
count = pd.DataFrame(found_spec["extensions"]["band_count"]["bic"]).set_index("k")
count[["anchors_cm1", "bic", "chi2_per_n"]]
""")

nb.code("""
def match(spec_document, centres):
    \"\"\"Each true band's nearest discovered anchor, as the tag its columns carry.\"\"\"
    anchors = [b["anchor_cm1"] for b in spec_document["extensions"]["bands"]]
    return {name: f"{min(anchors, key=lambda a: abs(a - c)):.0f}" for name, c in centres.items()}

bands = found_spec["extensions"]["bands"]
tags = match(found_spec, centres)
offsets = {name: float(tags[name]) - centres[name] for name in tags}
print(f"{len(count)} candidates; BIC keeps {int(count['bic'].idxmin())}: "
      + ", ".join(f"{b['anchor_cm1']:.0f}" for b in bands) + " cm-1")
for name, offset in offsets.items():
    print(f"  {name:13s} anchor {tags[name]} cm-1, {offset:+.1f} from the true centre")
S.claim("candidates the median floor passes, run a", len(count), 6, 10)
S.claim("bands the BIC comparison keeps, run a", len(bands), 3, 3)
S.claim("bands kept that match distinct true bands, run a", len(set(tags.values())), 3, 3)
S.claim("largest distance of an anchor from its true centre, run a (cm-1)",
        max(abs(o) for o in offsets.values()), 0.0, 6.0)
S.claim("BIC of four bands minus BIC of three, run a", count["bic"][4] - count["bic"][3], 300, 800)
S.claim("BIC of two bands minus BIC of three, run a", count["bic"][2] - count["bic"][3], 4000, 7000)
""")

nb.md("""
The floor passes several candidates and the comparison keeps three: a fourth raises the
criterion, and two leave the spectrum far from fitted. The three it keeps are the three
bands the spectra were generated with, each anchored within a few cm⁻¹ of its true centre
(an anchor is a grid point of the saliency, and the strong band's centre moves).

A specification also says where each band may go in a fit: a box for its centre and one
for its width, sized from the distance to the neighbouring band. The strong band and its
shoulder are each other's neighbours, 38 cm⁻¹ apart, so their boxes are tight. The weak
band's neighbour is far away, so its width box is capped by a declared spacing instead.
Heights carry no box: the fit bounds each by its frame's maximum, which a specification
written before the fit cannot know.
""")

nb.code("""
boxes = pd.DataFrame(found_spec["free_parameters"]).set_index("name")
boxes["bounds"] = boxes["bounds"].apply(lambda b: b if isinstance(b, list) else "frame maximum")
boxes
""")

nb.md("""
## Band areas against time

`tcat-calibrate-ir` with `sensor_model=ir-band-area` fits the bands of a model-spec to
every frame and writes one row per frame: area, height, width, centre and an area
uncertainty for each band, with a convergence flag. Its default baseline, `joint-spline`,
is a smooth curve fitted together with the bands.

Each band is compared with its **own** true area. The strong band's area moves by about a
quarter during the run, so its slope against the truth is a real test. The shoulder and
the weak band barely move during a run, by less than the per-frame uncertainty of their
areas, so for them the test is the mean area during the run and whether the scatter about
the truth is the scatter the tool itself reports.
""")

nb.code("""
areas = S.band_areas(absorbance, found)
areas_record = S.identity(areas)
table = S.trace(areas)
assert (table["frame"] == truth["frame"]).all()

def recovery(table, truth, tags):
    \"\"\"Per band, the recovered area against the true area of the same population,
    over the frames of the run.\"\"\"
    run = truth["time_s"] > 0
    rows = {}
    for name, tag in tags.items():
        got, true = table[f"area_{tag}"][run], truth[f"area_{name}_cm1"][run]
        rows[name] = {
            "true area, lowest": true.min(),
            "true area, highest": true.max(),
            "mean recovered / mean true": got.mean() / true.mean(),
            "slope against the true area": np.polyfit(true, got, 1)[0],
            "correlation": np.corrcoef(true, got)[0, 1],
            "rms error / median reported sigma":
                np.sqrt(((got - true) ** 2).mean()) / table[f"area_sigma_{tag}"][run].median(),
        }
    return pd.DataFrame(rows).T

per_band = recovery(table, truth, tags)
per_band.round(3)
""")

nb.code("""
fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
for ax, (name, colour) in zip(axes, (("atop_terrace", ORANGE), ("atop_edge", GREEN), ("bridge", BLUE))):
    ax.plot(truth["time_s"], table[f"area_{tags[name]}"], ".", color=colour, ms=3, label="recovered")
    ax.plot(truth["time_s"], truth[f"area_{name}_cm1"], color=GREY, lw=1.2, label="true")
    ax.set_title(f"{name} (anchor {tags[name]} cm$^{{-1}}$)")
    ax.set_xlabel("time (s); the run starts at 0")
    ax.grid(alpha=0.25, lw=0.5)
axes[0].set_ylabel("band area (cm$^{-1}$)")
axes[0].legend(frameon=False, fontsize=8)
plt.tight_layout()
""")

nb.code("""
strong, shoulder, weak = (per_band.loc[n] for n in ("atop_terrace", "atop_edge", "bridge"))
S.claim("slope of the strong band's area against its true area, run a",
        strong["slope against the true area"], 0.96, 1.01)
S.claim("correlation of the strong band's area with its true area during the run, run a",
        strong["correlation"], 0.990, 1.0)
S.claim("mean area over the true mean, strong band, run a", strong["mean recovered / mean true"], 0.99, 1.005)
S.claim("mean area over the true mean, shoulder, run a", shoulder["mean recovered / mean true"], 0.975, 0.995)
S.claim("mean area over the true mean, weak band, run a", weak["mean recovered / mean true"], 0.95, 0.99)
S.claim("largest rms error over the median reported sigma, three bands, run a",
        per_band["rms error / median reported sigma"].max(), 0.9, 1.3)
S.claim("frames converged, run a", table["converged"].mean(), 0.999, 1.0)
S.claim("median chi2 per point during the run, run a", table["chi2_per_n"][in_run].median(), 0.75, 0.95)
""")

nb.md("""
**Each band comes back as its own population.** The strong band's area follows its
coverage through every switch of the feed, with a slope close to one. The shoulder and the
weak band come back at their true mean areas to within a few per cent, and the scatter of
every band about its truth is about the uncertainty the tool reports for it. The fit as a
whole leaves residuals at the noise; the χ² per point sits a little below one because the
noise is estimated from frame-to-frame differences of clean frames, which include some of
the throughput wander that the band fit's baseline absorbs.

The shoulder and the weak band each read a little low on average. Their correlation with
the truth during the run is low too, and that is the data, not the tool: their areas move
less during a run than one frame can resolve.
""")

nb.md("""
## The strong band's shift

The band fit fits each band's centre in each frame, so a band that moves is followed. The
strong band was generated at 2058 + 18 θ cm⁻¹; the fitted centre against the coverage should
recover both numbers.
""")

nb.code("""
centre = table[f"centre_{tags['atop_terrace']}"][in_run]
theta = truth["theta_co"][in_run]
shift, at_zero = np.polyfit(theta, centre, 1)
print(f"fitted centre = {at_zero:.1f} + {shift:.2f} x coverage cm-1 (true 2058 + 18 x coverage); "
      f"over the run the centre moves {(theta.max() - theta.min()) * shift:.1f} cm-1")
S.claim("shift of the strong band's centre per monolayer, run a (cm-1)", shift, 17.5, 18.2)
S.claim("strong band's centre extrapolated to zero coverage, run a (cm-1)", at_zero, 2057.8, 2058.5)
fig, ax = plt.subplots(figsize=(5, 3.4))
ax.plot(theta, centre, ".", color=ORANGE, ms=3, label="fitted, each frame")
ax.plot(theta, 2058 + 18 * theta, color=GREY, lw=1.2, label="2058 + 18 θ (true)")
ax.set_xlabel("CO* coverage")
ax.set_ylabel("strong band centre (cm$^{-1}$)")
ax.legend(frameon=False, fontsize=8)
ax.grid(alpha=0.25, lw=0.5)
plt.tight_layout()
""")

nb.md("""
## The clean-surface frames

Before the run there is no CO and no band. The fit is still asked for three bands in every
frame, and a band that is absent takes whatever its box allows: noise and baseline wander
dressed as a band. How much depends on the box. The strong band and the shoulder have tight
boxes and come back near zero. The weak band's box is wide, because its neighbours are far
away, and in clean frames it often settles on a broad, shallow shape under the baseline.
""")

nb.code("""
def clean_frames(table, truth, tags):
    \"\"\"Per band, the area the fit reports on frames where the band does not exist.\"\"\"
    none = truth["theta_co"] == 0
    rows = {}
    for name, tag in tags.items():
        a = table[f"area_{tag}"][none]
        peak = truth[f"area_{name}_cm1"].max()
        z = (a / table[f"area_sigma_{tag}"][none]).replace(np.inf, np.nan)
        rows[name] = {"median area / largest true area": a.median() / peak,
                      "largest area / largest true area": a.max() / peak,
                      "median area / its reported sigma": z.median()}
    return pd.DataFrame(rows).T

pedestal = clean_frames(table, truth, tags)
pedestal.round(3)
""")

nb.code("""
S.claim("median clean-frame area of the weak band over its largest true area, run a",
        pedestal.loc["bridge", "median area / largest true area"], 0.03, 0.12)
S.claim("median clean-frame area of the strong band over its largest true area, run a",
        pedestal.loc["atop_terrace", "median area / largest true area"], 0.0, 0.01)
S.claim("largest clean-frame area of the weak band over its largest true area, run a",
        pedestal.loc["bridge", "largest area / largest true area"], 0.8, 1.6)
S.claim("median clean-frame area of the weak band over its reported sigma, run a",
        pedestal.loc["bridge", "median area / its reported sigma"], 0.6, 1.6)
""")

nb.md("""
In the median clean frame the weak band's area is a pedestal of several per cent of its
largest true area (run b, below, has a larger one), and in a single frame it can reach the
size of the band itself. It is not hidden: in the median clean frame it is about one
reported standard deviation, so the area column says what it is worth. Two things follow
for a real study. A weak, well-separated band's area is only as good as its uncertainty
column says, frame by frame. And the clean frames are where to look before trusting any
band: a band the sample does not have still gets a number.
""")

nb.md("""
## Why the floor is a fraction of the median

`prominence_reference=max` puts the candidate floor at a fraction of the *largest*
saliency instead. That is the intuitive choice, and on this data it is the wrong one: the
strong band dominates the saliency, so the shoulder and the weak band fall under the floor
and never become candidates. No count rule can add a band that was never a candidate.
""")

nb.code("""
found_max = S.peaks(absorbance, prominence_reference="max")
max_anchors = [b["anchor_cm1"] for b in S.document(found_max, "model-spec.json")["extensions"]["bands"]]
max_table = S.trace(S.band_areas(absorbance, found_max))
print("prominence_reference=max keeps:", ", ".join(f"{a:.0f}" for a in max_anchors), "cm-1")
print(f"median chi2 per point during the run: {max_table['chi2_per_n'][in_run].median():.2f} "
      f"(three bands: {table['chi2_per_n'][in_run].median():.2f})")
S.claim("bands prominence_reference=max finds, run a", len(max_anchors), 1, 1)
S.claim("median chi2 per point with that one band, run a", max_table["chi2_per_n"][in_run].median(), 3.5, 6.0)
""")

nb.md("""
## A hypothesis written by hand

A band list need not come from the data. `specs/ir-band-linear-co.json` is one written by
hand, in the manner of a literature assignment: one band of linearly adsorbed CO, somewhere
between 2050 and 2090 cm⁻¹, between 8 and 60 cm⁻¹ wide. `tcat-spec` registers it like the
mechanism of notebook 1, and it goes into the same call in place of the discovered one.

It is kept here **deliberately incomplete**: it names one band where the sample has three,
which is what a single literature assignment often does. The question is what that costs.
""")

nb.code("""
registered = S.band_spec()
by_hand = S.trace(S.band_areas(absorbance, registered))
hand_area = by_hand["area_2070"][in_run]
true_strong = truth["area_atop_terrace_cm1"][in_run]
hand_ratio = hand_area.mean() / true_strong.mean()
hand_chi2 = by_hand["chi2_per_n"][in_run].median()
print("registered:", registered)
print(f"one-band area / the strong band's true area: {hand_ratio:.3f} (mean over the run); "
      f"correlation {np.corrcoef(hand_area, true_strong)[0, 1]:.4f}")
print(f"median chi2 per point: {hand_chi2:.2f} (three bands: {table['chi2_per_n'][in_run].median():.2f})")
S.claim("one-band area over the strong band's true area, run a", hand_ratio, 0.85, 0.92)
S.claim("correlation of the one-band area with the strong band's true area, run a",
        np.corrcoef(hand_area, true_strong)[0, 1], 0.990, 1.0)
S.claim("median chi2 per point of the one-band hypothesis, run a", hand_chi2, 3.5, 6.0)
""")

nb.md("""
The one-band hypothesis still tracks the coverage (its area correlates with the strong
band's truth), but it reads the strong band about a tenth low, and its residuals are several
times the noise. The areas do not say the hypothesis is missing something; the χ² does,
which is why it is the column to read first. A real study would look for the missing bands,
which here is what discovery found. The same one-band answer is what
`prominence_reference=max` produced above, by a different route.
""")

nb.md("""
## The second run

Run b drives the same catalyst with 4 s bits for twice as long. The same calls with the
same defaults, and the same comparisons.
""")

nb.code("""
truth_b = S.ir_truth(450, "b")
in_run_b = truth_b["time_s"] > 0
absorbance_b = S.absorbance(S.ingest_ir(450, "b"), reference)
found_b = S.peaks(absorbance_b)
spec_b = S.document(found_b, "model-spec.json")
centres_b = true_centres(truth_b)
tags_b = match(spec_b, centres_b)
table_b = S.trace(S.band_areas(absorbance_b, found_b))
per_band_b = recovery(table_b, truth_b, tags_b)
pedestal_b = clean_frames(table_b, truth_b, tags_b)
shift_b, at_zero_b = np.polyfit(truth_b["theta_co"][in_run_b],
                                table_b[f"centre_{tags_b['atop_terrace']}"][in_run_b], 1)
max_b = [b["anchor_cm1"] for b in S.document(S.peaks(absorbance_b, prominence_reference="max"),
                                              "model-spec.json")["extensions"]["bands"]]
print(f"{len(truth_b)} frames; BIC keeps {len(spec_b['extensions']['bands'])}: "
      + ", ".join(tags_b.values()) + " cm-1")
print(f"strong band centre = {at_zero_b:.1f} + {shift_b:.2f} x coverage; weak band clean-frame "
      f"median {pedestal_b.loc['bridge', 'median area / largest true area']:.3f} of its largest true area")
print("prominence_reference=max keeps:", ", ".join(f"{a:.0f}" for a in max_b), "cm-1")
per_band_b.round(3)
""")

nb.code("""
S.claim("bands the BIC comparison keeps, run b", len(spec_b["extensions"]["bands"]), 3, 3)
S.claim("bands kept that match distinct true bands, run b", len(set(tags_b.values())), 3, 3)
S.claim("largest distance of an anchor from its true centre, run b (cm-1)",
        max(abs(float(tags_b[n]) - centres_b[n]) for n in tags_b), 0.0, 6.0)
S.claim("slope of the strong band's area against its true area, run b",
        per_band_b.loc["atop_terrace", "slope against the true area"], 0.98, 1.03)
S.claim("mean area over the true mean, shoulder, run b",
        per_band_b.loc["atop_edge", "mean recovered / mean true"], 0.975, 0.997)
S.claim("mean area over the true mean, weak band, run b",
        per_band_b.loc["bridge", "mean recovered / mean true"], 0.94, 0.99)
S.claim("largest rms error over the median reported sigma, three bands, run b",
        per_band_b["rms error / median reported sigma"].max(), 0.7, 1.3)
S.claim("shift of the strong band's centre per monolayer, run b (cm-1)", shift_b, 17.5, 18.2)
S.claim("median clean-frame area of the weak band over its largest true area, run b",
        pedestal_b.loc["bridge", "median area / largest true area"], 0.10, 0.25)
S.claim("distance of the band prominence_reference=max keeps from the strong band, run b (cm-1)",
        min(abs(a - centres_b["atop_terrace"]) for a in max_b), 0.0, 6.0)
S.claim("candidates prominence_reference=max keeps near the shoulder, run b",
        sum(abs(a - centres_b["atop_edge"]) <= 10 for a in max_b), 0, 0)
S.check_claims()
""")

nb.md("""
## What carries over

- Discovery with the defaults (median floor, BIC count) found the three bands, including a
  partly resolved shoulder and a weak band, and nothing else.
- Every band's area comes back as its own population, with an uncertainty that describes
  its scatter; the strong band's shift with coverage is followed.
- An absent band still gets a number; the clean frames show how big, and the uncertainty
  column says so.
- An incomplete band list does not show in the areas, which still track the coverage. It
  shows in the χ², which is the column to read first.

An area is not yet a coverage. Going from one to the other needs the extinction scale,
which a real study does not know without an independent measurement; the sensor model that
would apply it, `ir-coverage`, is declared and not implemented.
""")

if __name__ == "__main__":
    import os
    from tcat_campaign_synth_coox.session import DEFAULT_STORE
    os.environ.setdefault("TCAT_STORE", str(DEFAULT_STORE))
    nb.main()

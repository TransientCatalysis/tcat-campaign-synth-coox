"""The campaign's recipe: which data, which specification, which parameters -- so a
notebook cell shows the science and not the shell.

Nothing here changes what a tool computes: every id a Session mints comes from the
tool's own command line, so a notebook that uses this and one that spells the argv
out by hand mint the same artifacts.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from tcat_campaign.claims import ClaimRegister

HERE = Path(__file__).resolve().parents[2]
TEMPERATURES_K = (440, 450, 460)
RUNS = ("a", "b")
#: The rig table every design here runs inside: what the (imaginary) instrument can do.
#: `tcat-design` takes it as a file the campaign supplies and hashes its CONTENT, so an
#: edit to it mints new designs and its path is free to move. Its numbers are invented,
#: like the data: the conditions the runs were simulated under, slightly widened.
RIG_TABLE = HERE / "pipeline" / "rig" / "synthetic-rig.json"


def inputs(ids) -> list[str]:
    return [flag for aid in ids for flag in ("--in", aid)]


def params(**kv) -> list[str]:
    return [flag for k, v in kv.items() if v is not None for flag in ("--param", f"{k}={v}")]


def data_spoke() -> Path:
    """The synthetic data spoke: `TCAT_SYNTH_DATA`, else a sibling checkout."""
    root = Path(os.environ.get("TCAT_SYNTH_DATA") or HERE.parent / "tcat-data-synth-coox")
    if not (root / ".standard-version").exists():
        raise FileNotFoundError(
            f"no data spoke at {root}: clone tcat-data-synth-coox beside this campaign, "
            "or point TCAT_SYNTH_DATA at it")
    return root


class Session(ClaimRegister):
    def __init__(self, store=None):
        super().__init__()
        # Not /tmp: on a shared machine that directory is shared, and a store is
        # written to by whatever this session runs.
        self.store = Path(store or os.environ.get("TCAT_STORE")
                          or Path.home() / "tcat-stores" / "synth-coox")
        self.store.mkdir(parents=True, exist_ok=True)
        self.data = data_spoke()

    # -- plumbing ------------------------------------------------------------------
    def run(self, *argv) -> str:
        """Run a conforming tool; return the ONE artifact id it prints."""
        done = subprocess.run([*map(str, argv), "--store", str(self.store)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"{argv[0]} failed:\n{done.stderr[-3000:]}")
        return done.stdout.strip().splitlines()[-1]

    def path(self, artifact_id: str) -> Path:
        from tcat_tool.sdk.store.local import LocalStore
        return Path(LocalStore(self.store).get(artifact_id))

    def document(self, artifact_id: str, name: str) -> dict:
        return json.loads((self.path(artifact_id) / name).read_text())

    def provenance(self, artifact_id: str) -> dict:
        """Print and return which code made an artifact (`tcat-campaign check` reads it)."""
        from tcat_tool.sdk.store.local import LocalStore
        record = LocalStore(self.store).provenance(artifact_id)
        tool = record.get("tool", {})
        print(f"artifact {artifact_id}")
        print(f"tool     {tool.get('name')} {tool.get('version')}")
        print(f"git_sha  {tool.get('git_sha')}")
        return record

    # -- the recipe ----------------------------------------------------------------
    def truth(self) -> dict:
        """The constants the data was simulated from. A real campaign has no such file."""
        return json.loads((self.data / "truth" / "truth.json").read_text())

    def spec(self) -> str:
        return self.run("tcat-spec", "--spec", HERE / "specs" / "model-spec-co-ox-3step-lh.json")

    def ingest(self, temperature_K: int, run: str) -> str:
        manifest = self.data / "manifests" / f"synth-coox-{temperature_K}k-{run}.json"
        return self.run("tcat-ingest", "--manifest", manifest, "--converter", "csv")

    def ingest_all(self) -> dict:
        return {(T, r): self.ingest(T, r) for T in TEMPERATURES_K for r in RUNS}

    def trace(self, artifact_id: str):
        """The ingested CSV as a DataFrame."""
        import pandas as pd
        (csv,) = self.path(artifact_id).glob("*.csv")
        return pd.read_csv(csv)

    def fit(self, spec_id: str, conc_ids, *, multistart=8, **overrides) -> str:
        return self.run("tcat-fit", "--in", spec_id, *inputs(conc_ids),
                        "--multistart", multistart, *params(**overrides))

    def design(self, fit_id: str, *, n_candidates=24, **overrides) -> str:
        return self.run("tcat-design", "--in", fit_id, "--bounds", RIG_TABLE,
                        "--n-candidates", n_candidates, *params(**overrides))

    def reduce(self, spec_id: str, fit_id: str, *, target_parameters=3) -> str:
        return self.run("tcat-reduce", "--method", "limit-ladder", "--in", spec_id,
                        "--in", fit_id, "--target-parameters", target_parameters)


def recovery_table(report: dict, truth: dict):
    """What the fit determined against what the data was simulated from, per run.

    Two combinations, not six constants: K1 = k1/k_1 and k2 x scale are what this
    data determines (see the data spoke's README), so those are what is compared.
    """
    import pandas as pd
    rows = []
    for run in report["runs"]:
        k = dict(zip(run["constants"], run["log10_k"]))
        t = truth["per_temperature"][f"{run['temperature_K']:.0f}"]["log10_constants"]
        rows.append({
            "run": run["label"], "R2": run["r_squared"],
            "log10 K1 fitted": k["k1"] - k["k_1"], "log10 K1 true": t["k1"] - t["k_1"],
            "log10 (k2 x scale) fitted": k["k2"] + run["log10_scale"],
            "log10 (k2 x scale) true": t["k2"] + truth["log10_scale"],
            "constants the tool calls identifiable": sum(run["identifiable"]),
        })
    return pd.DataFrame(rows).set_index("run")

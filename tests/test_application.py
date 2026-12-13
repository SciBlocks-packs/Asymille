"""The application: one job run directly, then the same job through a HAPS.

    ASYMILLE_HOME=/path/to/asymille uv run pytest -q
    ASYMILLE_HOME=/path/to/asymille uv run --python 3.12 --group devstack pytest -q     # with the HAPS

Skipped without a checkout of Asymille (ASYMILLE_HOME), its libraries (the
`application` group) and Node. The second half also needs the `devstack` group:
it starts ebservice and ebuffer on this machine, serves `asymille` with
application/runtime.py, and submits with execution-kit's own agent tools — the
path a pack's agent takes, with no platform in between.
"""
from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[1]
APPLICATION = PACK / "application"
HOME = os.environ.get("ASYMILLE_HOME", "")

pytestmark = pytest.mark.skipif(
    not HOME or not (Path(HOME) / "asymille" / "fitting.py").is_file() or shutil.which("node") is None,
    reason="needs ASYMILLE_HOME (a checkout of Asymille) and Node",
)
pytest.importorskip("lmfit")
pytest.importorskip("matplotlib")


def table(path: Path, errors: bool = False) -> None:
    """Two Gaussian peaks on a sloping line, with noise: what the jobs below fit."""
    rng = random.Random(0)
    lines = ["Energy (eV);Counts" + (";err" if errors else "")]
    for i in range(400):
        x = 10 * i / 399
        y = 3 * math.exp(-(x - 4) ** 2 / (2 * 0.5 ** 2)) + 1.5 * math.exp(-(x - 6.5) ** 2 / (2 * 0.8 ** 2)) + 0.2 + 0.05 * x + rng.gauss(0, 0.05)
        lines.append(f"{x:.6f};{y:.6f}" + (";0.05" if errors else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def job(rundir: Path, name: str, asked: dict) -> dict:
    (rundir / f"{name}.json").write_text(json.dumps(asked), encoding="utf-8")
    done = subprocess.run([sys.executable, str(APPLICATION / "asymille_job.py"), str(rundir), name], capture_output=True, text=True, timeout=180,
                          env={**os.environ, "ASYMILLE_HOME": HOME})
    assert done.returncode == 0, done.stderr
    said = json.loads((rundir / "out" / "result.json").read_text(encoding="utf-8"))
    said["line"] = done.stdout.strip()
    return said


def test_a_job_fits_from_names_alone_and_draws_at_a_journals_size(tmp_path: Path) -> None:
    table(tmp_path / "peaks.csv", errors=True)
    said = job(tmp_path, "two", {"data": "peaks.csv", "x": "Energy", "y": "Counts", "yerr": "err",
                                 "fit": {"model": "p1:gaussian + p2:gaussian + bg:linear"},
                                 "figure": {"journal": "nature-1", "format": "pdf", "band": True, "components": True}})
    assert said["ok"], said.get("error")
    fit = said["fit"]
    found = {p["name"]: p for p in fit["params"]}
    assert fit["success"] and not fit["warnings"] and fit["weights"] == "instrumental"
    assert abs(found["p1_center"]["value"] - 4) < 0.02 and abs(found["p2_center"]["value"] - 6.5) < 0.05 and abs(found["bg_slope"]["value"] - 0.05) < 0.02
    assert all(p["stderr"] is not None for p in fit["params"]) and 0.5 < fit["redchi"] < 1.5
    assert set(fit["starting_values"].values()) == {"read from the data"}          # the job wrote no number
    assert said["data"]["columns"][0] == {"place": 1, "title": "Energy", "unit": "eV"}
    figure = said["figure"]
    assert figure["width_mm"] == 89 and figure["journal"] == "nature-1" and figure["type_pt"] == {"label": 7, "tick": 6}
    assert figure["x"]["label"] == "Energy (eV)" and {c["label"] for c in figure["curves"] if c["label"]} >= {"Counts", "Fit"}
    assert "not re-read" in figure["journal_preset"]["checked"]                     # the reserve travels with the preset
    assert (tmp_path / "out" / "figure.pdf").read_bytes().startswith(b"%PDF")
    heads = (tmp_path / "out" / "curve.csv").read_text(encoding="utf-8").splitlines()[0]
    assert heads == "x,fit,p1,p2,bg,band_lower,band_upper"
    assert said["line"].startswith("fit converged, reduced chi2")


def test_a_figure_alone_and_a_value_the_job_wrote(tmp_path: Path) -> None:
    table(tmp_path / "peaks.csv")
    drawn = job(tmp_path, "look", {"data": "peaks.csv", "x": "1", "y": "2", "figure": {"format": "png", "dpi": 100, "y_label": "Counts (a.u.)", "log_y": True}})
    assert drawn["ok"] and "fit" not in drawn and drawn["figure"]["y"] == {"label": "Counts (a.u.)", "scale": "log"}
    assert (tmp_path / "out" / "figure.png").read_bytes().startswith(b"\x89PNG")
    kept = job(tmp_path, "kept", {"data": "peaks.csv", "x": "Energy", "y": "Counts", "range": [2, 5.5], "fit": {"model": "p1:gaussian(center=4, sigma~0.4) + bg:constant"}})
    assert kept["ok"] and kept["fit"]["starting_values"] == {"p1_amplitude": "read from the data", "p1_center": "fixed by the job", "p1_sigma": "written in the job", "bg_c": "read from the data"}
    lo, hi = kept["fit"]["range"]                                                 # the x of the points that were fitted
    assert kept["data"]["range"] == [2.0, 5.5] and 2 <= lo < 2.03 and 5.47 < hi <= 5.5 and next(p for p in kept["fit"]["params"] if p["name"] == "p1_center")["value"] == 4


@pytest.mark.parametrize("change, said", [
    ({"y": "Count"}, "no column 'Count'. The file holds 1: Energy, 2: Counts"),
    ({"fit": {"model": "p1:gausian"}}, "gausian"),
    ({"fit": {"model": "p1:gaussian", "weights": "instrumental"}}, "name the column of the errors of y"),
    ({"figure": {"journal": "nature"}}, "no preset 'nature'. There are: nature-1"),
    ({"figure": {"format": "pdf", "colour": "red"}}, "figure holds colour, which is not read"),
    ({"data": "../peaks.csv"}, "there is no file"),
    ({"fit": None}, "a fit, a figure, or both"),
])
def test_a_job_that_cannot_be_done_says_why(tmp_path: Path, change: dict, said: str) -> None:
    table(tmp_path / "peaks.csv")
    answer = job(tmp_path, "bad", {"data": "peaks.csv", "x": "Energy", "y": "Counts", "fit": {"model": "p1:gaussian"}, **change})
    assert answer["ok"] is False and said in answer["error"] and answer["line"].startswith("refused: ")


# ── through a HAPS ───────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def haps(tmp_path_factory):
    pytest.importorskip("ebservice")
    pytest.importorskip("ebuffer")
    pytest.importorskip("haps_runtime_executor")
    from execution_kit.devstack import ACCOUNTS, DevStack

    state = tmp_path_factory.mktemp("haps")
    with DevStack(state / "stack", runtime=False) as stack:
        log = (state / "runtime.log").open("ab")
        served = subprocess.Popen([sys.executable, str(APPLICATION / "runtime.py"), "--ebservice", stack.ebservice_url, "--ebuffer", stack.ebuffer_url,
                                   "--username", "maintainer", "--password", ACCOUNTS["maintainer"], "--workdir", str(state / "runs")],
                                  env={**os.environ, "ASYMILLE_HOME": HOME}, stdout=log, stderr=subprocess.STDOUT)
        # the agent's side: one user, their target and key in local files, as execution-kit reads them without a platform
        config = state / "execution-kit"
        (config / "keys").mkdir(parents=True)
        (config / "targets.json").write_text(json.dumps({"default": "here", "targets": {"here": {
            "ebservice_url": stack.ebservice_url, "ebuffer_url": stack.ebuffer_url, "username": "user", "publisher": "maintainer@devstack.localhost"}}}))
        (config / "keys" / "here").write_text(ACCOUNTS["user"])
        try:
            yield {"config": config, "served": served, "log": state / "runtime.log"}
        finally:
            served.terminate()
            served.wait(timeout=20)


@pytest.mark.devstack
def test_an_agent_runs_a_job_with_the_run_tools(haps, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from execution_kit import tools

    monkeypatch.setenv("EXECUTION_KIT_HOME", str(haps["config"]))
    root = tmp_path / "workdir"
    run = root / "peaks" / "two"
    run.mkdir(parents=True)
    table(run / "peaks.csv")
    (run / "two.json").write_text(json.dumps({"data": "peaks.csv", "x": "Energy", "y": "Counts", "fit": {"model": "p1:gaussian + p2:gaussian + bg:linear"},
                                              "figure": {"journal": "aps-1", "format": "pdf"}}))
    deadline = time.monotonic() + 90
    while True:                                                           # the runtime publishes the application once it is up
        listed = tools.run_applications(_root=str(root))
        if "- asymille  (application/x-asymille)  served" in listed:
            break
        assert haps["served"].poll() is None and time.monotonic() < deadline, listed + "\n" + haps["log"].read_text()[-2000:]
        time.sleep(0.5)
    assert "arguments ['job']" in listed and "results ['exit_code', 'ok', 'summary']" in listed

    submitted = tools.run_submit("asymille", {"job": "two"}, "peaks/two", _root=str(root))
    assert submitted.startswith("[SUBMITTED]"), submitted
    handle = submitted.split()[1].rstrip(":")
    came = tools.run_result(handle, wait_s=120, _root=str(root))
    assert came.startswith("[COMPLETED]") and "ok=true" in came and "summary=fit converged" in came, came + "\n" + haps["log"].read_text()[-2000:]
    assert "written into peaks/two" in came and "out/result.json" in came and "out/figure.pdf" in came
    said = json.loads((run / "out" / "result.json").read_text(encoding="utf-8"))
    assert said["ok"] and said["fit"]["success"] and said["figure"]["width_mm"] == 86
    assert (run / "out" / "figure.pdf").read_bytes().startswith(b"%PDF")

    # what is not a job is refused by the runtime, before anything runs
    (run / "notes.md").write_text("not a file of numbers")
    refused = tools.run_result(tools.run_submit("asymille", {"job": "two"}, "peaks/two", _root=str(root)).split()[1].rstrip(":"), wait_s=60, _root=str(root))
    assert refused.startswith("[FAILED]") and "notes.md not accepted" in refused, refused

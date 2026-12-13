"""tools/jobs.py: a job written before a run, a result read after it. Standard library only."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("jobs", PACK / "tools" / "jobs.py")
assert spec is not None and spec.loader is not None
jobs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jobs)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "peaks.csv").write_text("Energy (eV);Counts;err\n1;2;0.1\n2;3;0.1\n", encoding="utf-8")
    return tmp_path


def test_a_job_is_a_directory_with_its_description_and_a_copy_of_the_data(root: Path) -> None:
    said = json.loads(jobs.prepare_job("two", "data/peaks.csv", "Energy", "Counts", "p1:gaussian + bg:linear", yerr="err", x_from="", x_to="5",
                                       journal="aps-1", format="PDF", width_mm="80", band="true", components=False, _root=root))
    assert said["directory"] == "jobs/two" and sorted(said["files"]) == ["peaks.csv", "two.json"]
    assert 'run_submit("asymille", {"name": "two", "timeout": "120"}, "jobs/two")' in said["next"]
    written = json.loads((root / "jobs" / "two" / "two.json").read_text(encoding="utf-8"))
    assert written == {"data": "peaks.csv", "x": "Energy", "y": "Counts", "yerr": "err", "range": [None, 5.0],
                       "fit": {"model": "p1:gaussian + bg:linear"}, "figure": {"format": "pdf", "journal": "aps-1", "width": 80.0, "band": True}}
    assert (root / "jobs" / "two" / "peaks.csv").read_bytes() == (root / "data" / "peaks.csv").read_bytes()


def test_a_figure_alone_and_a_job_prepared_again_before_it_ran(root: Path) -> None:
    jobs.prepare_job("look", "data/peaks.csv", "1", "2", "p1:gaussian", _root=root)
    said = json.loads(jobs.prepare_job("look", "data/peaks.csv", "1", "2", log_y="yes", _root=root))
    assert said["job"] == {"data": "peaks.csv", "x": "1", "y": "2", "figure": {"format": "pdf", "log_y": True}}


@pytest.mark.parametrize("change, said", [
    ({"name": "../two"}, "name: letters, digits"), ({"data_file": "../../etc/passwd"}, "relative to your working directory"),
    ({"data_file": "data/none.csv"}, "no such file"), ({"model": "", "figure": False}, "asks for neither"),
    ({"x_from": "5", "x_to": "2"}, "x_from must be below x_to"), ({"x_to": "five"}, "x_to is a number"), ({"y": ""}, "each name a column"),
    ({"width_mm": "5"}, "between 20 and 500"),
])
def test_what_is_not_a_job_is_said_back(root: Path, change: dict, said: str) -> None:
    asked = {"name": "bad", "data_file": "data/peaks.csv", "x": "Energy", "y": "Counts", "model": "p1:gaussian", **change}
    assert said in json.loads(jobs.prepare_job(**asked, _root=root))["error"]
    assert not (root / "jobs" / "bad" / "bad.json").exists()


def test_a_file_that_is_not_numbers_is_refused(root: Path) -> None:
    (root / "notes.md").write_text("x")
    assert "not a file of numbers" in json.loads(jobs.prepare_job("n", "notes.md", "1", "2", "p1:gaussian", _root=root))["error"]


RESULT = {
    "ok": True, "job": "two", "asymille": "2.0.0", "elapsed_s": 0.6,
    "data": {"file": "peaks.csv", "rows": 400, "columns": [{"place": 1, "title": "Energy", "unit": "eV"}, {"place": 2, "title": "Counts", "unit": ""}], "x": "Energy", "y": "Counts",
             "yerr": None, "range": None},
    "fit": {"success": True, "message": "converged", "method_label": "Levenberg–Marquardt", "weights": "none", "npoints": 400, "nvarys": 2, "errorbars": True,
            "model_fitted": "p1:gaussian(center~4.01)", "starting_values": {"p1_center": "read from the data", "p1_sigma": "fixed by the job"},
            "params": [{"name": "p1_center", "value": 4.0123456789, "stderr": 0.0123, "vary": True, "expr": "", "init": 4.0},
                       {"name": "p1_sigma", "value": 0.5, "stderr": None, "vary": False, "expr": "", "init": 0.5}],
            "derived": [{"name": "p1_fwhm", "label": "full width at half maximum", "value": 1.1774, "stderr": 0.02}],
            "rsquared": 0.998, "rmse": 0.05, "aic": -10.0, "bic": -5.0, "redchi": 3e-3, "p_value": None,
            "correlations": [{"a": "p1_center", "b": "p1_amplitude", "value": 0.97}],
            "warnings": ["p1_amplitude is not determined by the data: its uncertainty (3) is larger than its value (2)."], "curve_columns": ["x", "fit", "p1"]},
    "figure": {"file": "figure.pdf", "format": "pdf", "width_mm": 86, "height_mm": 61.4, "font_used": "Liberation Sans", "type_pt": {"label": 8, "tick": 7},
               "x": {"label": "Energy (eV)", "scale": "linear"}, "y": {"label": "Counts", "scale": "log"}, "title": "",
               "curves": [{"kind": "data", "part": None, "draws": "scatter", "label": "Counts", "points": 400, "x": [0, 10], "y": [0.1, 3.2], "shown": True},
                          {"kind": "fit", "part": "total", "draws": "line", "label": "Fit", "points": 1600, "x": [0, 10], "y": [0.2, 3.1], "shown": True}],
               "journal_preset": {"id": "aps-1", "publisher": "APS (Physical Review, PRL)", "column": "single column", "max_height_mm": 240, "note": "",
                                  "checked": "written from memory of the guides in 2026, not re-read from the publishers' sites"},
               "notes": ["Arial is not installed on the server: the file holds Liberation Sans, which has the same metrics."]},
}


def test_a_result_is_read_with_its_warnings_and_its_reserves_word_for_word(root: Path) -> None:
    out = root / "jobs" / "two" / "out"
    out.mkdir(parents=True)
    (out / "result.json").write_text(json.dumps(RESULT), encoding="utf-8")
    said = jobs.read_result("jobs/two", _root=root)
    assert said.startswith("[DONE] job two") and "FIT CONVERGED" in said
    assert "p1_center = 4.0123457 ± 0.012   (started at 4, read from the data)" in said and "p1_sigma = 0.5   (fixed)" in said
    assert "p1_fwhm = 1.1774 ± 0.02   (derived: full width at half maximum)" in said
    assert RESULT["fit"]["warnings"][0] in said and "WARNINGS (1), word for word" in said
    assert "reduced χ² is not a measure of agreement here" in said and "reduced χ² 0.003" not in said      # no error bars: the number is not shown as a verdict
    assert "FIGURE jobs/two/out/figure.pdf: 86 x 61.4 mm" in said and "drawn: fitted total 'Fit', as line, 1600 points, x 0 to 10, y 0.2 to 3.1" in said
    assert "not re-read from the publishers' sites" in said and "Liberation Sans, which has the same metrics" in said
    assert "jobs/two/out/curve.csv (columns x, fit, p1)" in said


def test_a_refusal_and_a_job_that_has_not_come_back(root: Path) -> None:
    assert "has not come back" in json.loads(jobs.read_result("jobs/none", _root=root))["error"]
    out = root / "jobs" / "bad" / "out"
    out.mkdir(parents=True)
    (out / "result.json").write_text(json.dumps({"ok": False, "job": "bad", "error": "y: no column 'Count'. The file holds 1: Energy, 2: Counts"}), encoding="utf-8")
    said = jobs.read_result("jobs/bad", _root=root)
    assert said.startswith("[REFUSED] y: no column 'Count'. The file holds 1: Energy, 2: Counts") and "Nothing was computed" in said
    # a job that was run is not written over
    assert "already run" in json.loads(jobs.prepare_job("bad", "data/peaks.csv", "1", "2", "p1:gaussian", _root=root))["error"]


# ── the contract with the application, which lives in another repository ─────

def _job_image() -> str:
    import os
    import shutil
    import subprocess

    image = os.environ.get("ASYMILLE_JOB_IMAGE", "")
    if not image or shutil.which("docker") is None:
        return ""
    return image if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0 else ""


@pytest.mark.skipif(not _job_image(), reason="needs ASYMILLE_JOB_IMAGE: the image of the asymille service (SciBlocks-packs/haps) in a local Docker")
def test_what_prepare_job_writes_is_what_the_application_reads_and_what_it_answers_is_what_read_result_reads(root: Path) -> None:
    """Two repositories, one format: every option prepare_job can write, run by the real job program."""
    import math
    import os
    import random
    import subprocess

    rng = random.Random(0)
    rows = ["Energy (eV);Counts;err"]
    for i in range(300):
        x = 10 * i / 299
        rows.append(f"{x:.5f};{3 * math.exp(-(x - 4) ** 2 / 0.5) + 0.2 + 0.05 * x + rng.gauss(0, 0.05):.5f};0.05")
    (root / "data" / "peak.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    said = json.loads(jobs.prepare_job("all", "data/peak.csv", "Energy", "Counts", "p1:gaussian + bg:linear", yerr="err", x_from="1", x_to="8",
                                       weights="instrumental", journal="nature-1", format="png", width_mm="80", height_mm="60",
                                       x_label="E (eV)", y_label="Counts", title="A peak", log_y=True, band=True, components=True, _root=root))
    where = root / said["directory"]
    done = subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp", "--user", f"{os.getuid()}:{os.getgid()}",
                           "-e", "HOME=/nonexistent", "-v", f"{where}:{where}", "-w", str(where), "--entrypoint", "asymille-job", _job_image(), ".", "all"],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0 and done.stdout.startswith("fit converged"), done.stdout + done.stderr
    read = jobs.read_result(said["directory"], _root=root)
    assert read.startswith("[DONE] job all") and "FIT CONVERGED" in read and "p1_center = " in read and "reduced χ² " in read
    assert "FIGURE jobs/all/out/figure.png: 80 x 60 mm, png at 600 dpi" in read and "y axis: 'Counts', log" in read and "title 'A peak'" in read
    assert "drawn: fitted band" in read and "journal preset nature-1" in read and "not re-read from the publishers' sites" in read

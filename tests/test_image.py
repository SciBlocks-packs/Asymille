"""The application's IMAGE: a job run inside it, then served from it on a local HAPS.

    docker build -f application/Dockerfile --build-context asymille=/path/to/asymille -t asymille-application .
    ASYMILLE_IMAGE=asymille-application uv run --python 3.12 --group devstack pytest -q tests/test_image.py

Skipped unless ASYMILLE_IMAGE names an image a local Docker holds. No checkout
of Asymille is needed here, and none of its libraries: everything the
application runs with is in the image, which is what is being tested.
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
import uuid
from pathlib import Path

import pytest

IMAGE = os.environ.get("ASYMILLE_IMAGE", "")


def image_id() -> str:
    if not IMAGE or shutil.which("docker") is None:
        return ""
    done = subprocess.run(["docker", "inspect", "-f", "{{.Id}}", IMAGE], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


DIGEST = image_id()
pytestmark = pytest.mark.skipif(not DIGEST, reason="needs ASYMILLE_IMAGE: an image of the application in a local Docker")


def table(path: Path) -> None:
    """Two Gaussian peaks on a sloping line, with noise."""
    rng = random.Random(0)
    lines = ["Energy (eV);Counts"]
    for i in range(400):
        x = 10 * i / 399
        y = 3 * math.exp(-(x - 4) ** 2 / (2 * 0.5 ** 2)) + 1.5 * math.exp(-(x - 6.5) ** 2 / (2 * 0.8 ** 2)) + 0.2 + 0.05 * x + rng.gauss(0, 0.05)
        lines.append(f"{x:.6f};{y:.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


JOB = {"data": "peaks.csv", "x": "Energy", "y": "Counts", "fit": {"model": "p1:gaussian + p2:gaussian + bg:linear"}, "figure": {"journal": "aps-1", "format": "pdf"}}


def test_a_job_runs_inside_the_image_as_an_ordinary_user(tmp_path: Path) -> None:
    table(tmp_path / "peaks.csv")
    (tmp_path / "two.json").write_text(json.dumps(JOB), encoding="utf-8")
    tmp_path.chmod(0o777)                                   # the image runs as `runner`, not as whoever owns this directory
    done = subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", f"{tmp_path}:/job", "--entrypoint", "python", IMAGE,
                           "/opt/application/asymille_job.py", "/job", "two"], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0 and done.stdout.startswith("fit converged"), done.stdout + done.stderr
    said = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    found = {p["name"]: p["value"] for p in said["fit"]["params"]}
    assert said["ok"] and abs(found["p1_center"] - 4) < 0.02 and abs(found["p2_center"] - 6.5) < 0.05
    # the journal's font is not in the image; the one that stands in has its metrics, and the result says so
    assert said["figure"]["font_used"] == "Liberation Sans" and said["figure"]["width_mm"] == 86
    assert (tmp_path / "out" / "figure.pdf").read_bytes().startswith(b"%PDF")


@pytest.fixture(scope="module")
def haps(tmp_path_factory):
    pytest.importorskip("ebservice")
    pytest.importorskip("ebuffer")
    from execution_kit.devstack import ACCOUNTS, DevStack

    state = tmp_path_factory.mktemp("haps")
    name = f"asymille-test-{uuid.uuid4().hex[:8]}"
    with DevStack(state / "stack", runtime=False) as stack:
        log = (state / "runtime.log").open("ab")
        # --network host: the two services listen on this machine's loopback
        served = subprocess.Popen(["docker", "run", "--rm", "--name", name, "--network", "host", "-e", f"HAPS_PASSWORD={ACCOUNTS['maintainer']}", "-e", f"ASYMILLE_IMAGE={DIGEST}",
                                   IMAGE, "--ebservice", stack.ebservice_url, "--ebuffer", stack.ebuffer_url, "--username", "maintainer", "--workdir", "/runs"],
                                  stdout=log, stderr=subprocess.STDOUT)
        config = state / "execution-kit"
        (config / "keys").mkdir(parents=True)
        (config / "targets.json").write_text(json.dumps({"default": "here", "targets": {"here": {
            "ebservice_url": stack.ebservice_url, "ebuffer_url": stack.ebuffer_url, "username": "user", "publisher": "maintainer@devstack.localhost"}}}))
        (config / "keys" / "here").write_text(ACCOUNTS["user"])
        try:
            yield {"config": config, "served": served, "log": state / "runtime.log"}
        finally:
            subprocess.run(["docker", "kill", name], capture_output=True)
            served.wait(timeout=30)


@pytest.mark.devstack
def test_the_image_serves_the_application_and_a_job_names_it(haps, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from execution_kit import tools

    monkeypatch.setenv("EXECUTION_KIT_HOME", str(haps["config"]))
    root = tmp_path / "workdir"
    run = root / "jobs" / "two"
    run.mkdir(parents=True)
    table(run / "peaks.csv")
    (run / "two.json").write_text(json.dumps(JOB), encoding="utf-8")
    deadline = time.monotonic() + 120
    while True:
        listed = tools.run_applications(_root=str(root))
        if "- asymille  (application/x-asymille)  served" in listed:
            break
        assert haps["served"].poll() is None and time.monotonic() < deadline, listed + "\n" + haps["log"].read_text()[-2000:]
        time.sleep(0.5)

    submitted = tools.run_submit("asymille", {"job": "two"}, "jobs/two", _root=str(root))
    assert submitted.startswith("[SUBMITTED]"), submitted
    came = tools.run_result(submitted.split()[1].rstrip(":"), wait_s=180, _root=str(root))
    assert came.startswith("[COMPLETED]") and "ok=true" in came and "summary=fit converged" in came, came + "\n" + haps["log"].read_text()[-2000:]
    said = json.loads((run / "out" / "result.json").read_text(encoding="utf-8"))
    assert said["ok"] and said["fit"]["success"] and (run / "out" / "figure.pdf").read_bytes().startswith(b"%PDF")
    # the record of the job says which code ran: Asymille's commit, and this image by its digest
    record = json.loads(next((haps["config"] / "jobs").rglob("*.json")).read_text(encoding="utf-8"))
    code = record["application"]["code"]
    assert DIGEST in code and "Asymille at commit" in code and "commit unknown" not in code, code

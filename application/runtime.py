"""The `asymille` application, published on a HAPS and served from this machine.

    python runtime.py --ebservice URL --ebuffer URL --username U --password P --workdir DIR

Publishes the application below if it is not there, then serves it until
stopped: each job is one run of `asymille_job.py` (see its docstring for what a
job holds and what comes back).

What is fixed here, and therefore not in any job:

  - the command: `python asymille_job.py RUNDIR JOB`, an argv, never a shell;
  - the code: the checkout of Asymille named by ASYMILLE_HOME, whose commit is
    written into the published `code` — a record of a job says what ran;
  - what a job may bring: JOB.json and files of numbers, by name (ACCEPTED), a
    few of them, at the top of the archive. Anything else is refused before
    anything runs.

A job runs in its own directory, with an environment rebuilt from three names
(PATH, ASYMILLE_HOME, MPLCONFIGDIR): nothing of whoever serves it comes in.

Modelled on execution-kit's `devstack/echo.py`, which is the smallest runtime
there is. Needs: haps-client, haps-runtime-executor, execution-kit (its
archive rules), and what asymille_job.py needs (the engine's libraries, Node).
"""
from __future__ import annotations

import argparse
import fnmatch
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from execution_kit import archive
from haps_client import HapsClient as PublisherClient
from haps_runtime import HapsClient
from haps_runtime_executor import RuntimeJob, RuntimeJobError, RuntimeService

log = logging.getLogger("asymille.runtime")

HERE = Path(__file__).resolve().parent
NAME = "asymille"
MIME_TYPE = "application/x-asymille"
ARGUMENTS = ["job"]
RESULTS = ["exit_code", "ok", "summary"]
INPUT, OUTPUT = "inputs.tar.gz", "outputs.tar.gz"
JOB_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
#: What a job may bring, `{job}` being its one argument. The same list is in the
#: pack's prompt and in DESIGN.md; the runtime is the authority.
ACCEPTED = ["{job}.json", "*.txt", "*.csv", "*.tsv", "*.dat", "*.asc", "*.xy"]
MAX_FILES = 8
JOB_TIMEOUT_S = 300


def commit(home: Path) -> str:
    """The commit of the checkout of Asymille that is served, or `unknown`.

    ASYMILLE_COMMIT says it where the checkout has no .git (an image built from a copy)."""
    if os.environ.get("ASYMILLE_COMMIT"):
        return os.environ["ASYMILLE_COMMIT"]
    try:
        said = subprocess.run(["git", "-C", str(home), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return said.stdout.strip() if said.returncode == 0 and said.stdout.strip() else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def request(home: Path, mime_type: str, image: str) -> dict:
    code = f"python asymille_job.py RUNDIR JOB — Asymille at commit {commit(home)}, engine and page"
    if image:
        code += f", image {image}"
    return {"name": NAME, "mime_type": mime_type, "code": code, "argument_names": ARGUMENTS, "result_names": RESULTS,
            "ebin_names": [INPUT], "ebout_names": [OUTPUT], "runtime_uuid": "", "policy_uid": "",
            "tags": ["pack::asymille", "accepts::" + ",".join(ACCEPTED)]}


class AsymilleJob(RuntimeJob):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.args: dict[str, str] = {}
        self.rundir = Path(self.config["workdir"]) / self.job_uuid
        self.exit_code = ""
        self.summary = ""
        self.ok = "false"

    def vinput(self, index: int, name: str, value: str) -> None:
        self.args[name] = value

    def ebinput(self, index: int, name: str, buffer_uuid: str) -> None:
        job = self.args.get("job", "")
        if not JOB_NAME.match(job):
            raise RuntimeJobError("argument job: letters, digits, _ and - (it names JOB.json)")
        data = self.client.buffers.get(buffer_uuid).fetch()
        try:
            names = archive.members(data)
        except Exception as exc:  # noqa: BLE001 - whatever tarfile says of bytes that are not an archive
            raise RuntimeJobError(f"input {name}: not a usable tar.gz ({exc})") from exc
        patterns = [p.format(job=job) for p in ACCEPTED]
        refused = [n for n in names if "/" in n or n.startswith(".") or not any(fnmatch.fnmatchcase(n, p) for p in patterns)]
        if refused:
            raise RuntimeJobError(f"input {name}: {', '.join(refused[:5])} not accepted. A job brings {', '.join(patterns)}, at the top of the archive")
        if len(names) > MAX_FILES:
            raise RuntimeJobError(f"input {name}: {len(names)} files; a job brings {MAX_FILES} at most")
        if f"{job}.json" not in names:
            raise RuntimeJobError(f"input {name}: no {job}.json in it")
        try:
            archive.unpack(data, self.rundir)
        except archive.ArchiveError as exc:
            raise RuntimeJobError(f"input {name}: {exc}") from exc

    def execute(self) -> None:
        began = time.monotonic()
        env = {"PATH": os.environ.get("PATH", ""), "ASYMILLE_HOME": self.config["home"], "MPLCONFIGDIR": str(self.rundir / ".mpl")}
        argv = [sys.executable, str(HERE / "asymille_job.py"), str(self.rundir), self.args["job"]]
        proc = subprocess.Popen(argv, cwd=self.rundir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = began + JOB_TIMEOUT_S
        while proc.poll() is None:
            if self.wait(0.2) or time.monotonic() > deadline:        # cancelled, or too long
                proc.kill()
                proc.wait()
                self.exit_code, self.summary = "-1", "stopped before it finished"
                return
        out, err = proc.communicate()
        self.exit_code = str(proc.returncode)
        self.summary = (out.strip().splitlines() or [""])[-1][:400] if proc.returncode == 0 else ("the job program stopped: " + err.strip()[-300:])
        self.ok = "true" if proc.returncode == 0 and not self.summary.startswith("refused:") else "false"
        self.set_runtime_metadata({"command": "python asymille_job.py RUNDIR " + self.args["job"], "elapsed_s": round(time.monotonic() - began, 3)})

    def voutput(self, index: int, name: str) -> str:
        return {"exit_code": self.exit_code, "ok": self.ok, "summary": self.summary}.get(name, "")

    def eboutput(self, index: int, name: str, buffer_uuid: str) -> None:
        made = self.rundir / "out"
        files = {"out/" + p.relative_to(made).as_posix(): p for p in sorted(made.rglob("*")) if p.is_file()} if made.is_dir() else {}
        self.client.buffers.get(buffer_uuid).fill(archive.pack(files))

    def cleanup(self) -> None:
        shutil.rmtree(self.rundir, ignore_errors=True)


def ensure_runtime(client: HapsClient, mime_type: str):
    for runtime in client.runtimes.find(accepted_mime_type=mime_type):
        if runtime.state is not None and runtime.state >= 0:
            return runtime
        runtime.delete()
    runtime = client.runtimes.create({"name": "asymille-runtime", "accepted_mime_type": mime_type, "tags": ["pack::asymille"]}, blocking=True)
    if runtime.state is None or runtime.state < 0:
        raise RuntimeError(f"the server put the runtime in error: {runtime.state_desc}")
    return runtime


def ensure_application(publisher: PublisherClient, wanted: dict) -> None:
    for published in publisher.mservices.find(mime_type=wanted["mime_type"]):
        if published.state is not None and published.state >= 0 and published.name == NAME:
            return
    publisher.mservices.create(wanted, blocking=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ebservice", required=True)
    parser.add_argument("--ebuffer", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", default=os.environ.get("HAPS_PASSWORD", ""), help="or the HAPS_PASSWORD variable")
    parser.add_argument("--workdir", required=True, help="where each job gets its directory")
    parser.add_argument("--instance", default="", help="appended to the mime type on a shared server: application/x-asymille-<instance>")
    parser.add_argument("--image", default=os.environ.get("ASYMILLE_IMAGE", ""), help="the digest of the image this runs in, written into the published code")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    home = Path(os.environ.get("ASYMILLE_HOME", "")).expanduser().resolve()
    if not (home / "asymille" / "fitting.py").is_file():
        parser.error("ASYMILLE_HOME does not name a checkout of Asymille")
    if shutil.which("node") is None:
        parser.error("node is not on PATH: the page's code lays the figures out")
    mime_type = MIME_TYPE + (f"-{args.instance}" if args.instance else "")
    kwargs = {"ebservice_url": args.ebservice, "ebuffer_url": args.ebuffer, "username": args.username, "password": args.password}
    client = HapsClient(**kwargs)
    publisher = PublisherClient(**kwargs)
    try:
        runtime = ensure_runtime(client, mime_type)
        ensure_application(publisher, request(home, mime_type, args.image))
    finally:
        publisher.close()
    Path(args.workdir).mkdir(parents=True, exist_ok=True)
    service = RuntimeService(runtime, AsymilleJob, {"workdir": args.workdir, "home": str(home)}, polltime=0.5)
    signal.signal(signal.SIGTERM, lambda *_: service.stop())
    signal.signal(signal.SIGINT, lambda *_: service.stop())
    log.info("serving %s (%s) from %s", NAME, mime_type, home)
    service.start()
    while service.is_alive():
        service.join(timeout=1)
    client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

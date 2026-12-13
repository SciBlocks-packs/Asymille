"""Jobs for the `asymille` application: written before a run, read after it.

Two tools, on either side of execution-kit's `run_submit` and `run_result`:

    prepare_job(name, data_file, x, y, model, …)   write jobs/NAME/NAME.json beside a copy of the data
    read_result(directory)                         what came back: the fit in a few lines, what the figure shows

Neither computes anything, and neither knows Asymille: they write and read
JSON. Whether a model can be read, whether a column exists, whether a journal
has a preset is said by the application, which holds the code that decides —
a second copy of those rules here would drift from it within a release. What
is checked here is what concerns files: names, places, that a job is not
written over a run.

Standard library only. Nothing is executed and nothing leaves the working
directory: every path is resolved against `_root` and refused outside it.
"""

import json
import re
import shutil
from pathlib import Path
from typing import Optional, Union

SUPPORTS_EXPLICIT_ROOT = True
_RootArg = Optional[Union[str, Path]]

JOBS = "jobs"
JOB_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
#: The names the application's runtime accepts for a file of numbers
#: (asymille_haps/inputs.py of the service, in SciBlocks-packs/haps, which is
#: the authority: this list saves a round trip, it decides nothing).
DATA_SUFFIXES = (".txt", ".csv", ".tsv", ".dat", ".asc", ".xy")
MAX_BYTES = 50_000_000


class _Refused(ValueError):
    """Something the agent can fix in its call: said back to it as text."""


def _root_of(_root: _RootArg) -> Path:
    return Path(_root).resolve() if _root else Path.cwd().resolve()


def _inside(root: Path, name: str, what: str) -> Path:
    path = (root / str(name or "")).resolve()
    if not str(name or "").strip() or not path.is_relative_to(root):
        raise _Refused(f"{what}: give a path relative to your working directory")
    return path


def _flag(value) -> bool:
    """A yes or a no, as models send them: true, "true", "yes", 1, ""."""
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "1", "on")
    return bool(value)


def _number(value, what: str):
    """A number or nothing: "" and None mean no limit on that side."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise _Refused(f"{what} is a number, or empty for no limit: got {value!r}") from None


def prepare_job(name: str, data_file: str, x: str, y: str, model: str = "", yerr: str = "", x_from: str = "", x_to: str = "",
                weights: str = "", figure: bool = True, journal: str = "", format: str = "pdf", width_mm: str = "", height_mm: str = "",
                x_label: str = "", y_label: str = "", title: str = "", log_x: bool = False, log_y: bool = False, band: bool = False,
                components: bool = False, *, _root: _RootArg = None) -> str:
    """Write one job for the `asymille` application: a fit, a figure, or both, of one y column against one x column.

    Use it before run_submit. It makes the directory jobs/NAME holding NAME.json
    and a copy of the data file, and answers with the run_submit call to make.
    It checks names and files only: the application says whether the model, the
    columns and the journal can be read, and its refusal says what to change.

    Args:
        name: The job's name: letters, digits, _ and -. One name per run; a job that was run is not rewritten, choose another name.
        data_file: The file of numbers (.txt, .csv, .tsv, .dat, .asc, .xy), relative to your working directory. Columns of text or CSV, with or without a line of headings.
        x: The x column: its title as the file writes it (without the unit), or its place counted from 1 ("1").
        y: The y column, the same way.
        model: The model to fit, on one line: "p1:gaussian + bg:linear". Names of functions only is enough, starting values are then read from the data. Empty: no fit, only a figure.
        yerr: The column of the errors of y, when the file has one. The fit then weighs each point by it.
        x_from: Fit only the x above this value. Empty: no limit.
        x_to: Fit only the x below this value. Empty: no limit.
        weights: none, instrumental, statistical or relative. Empty: instrumental when yerr is given, none otherwise.
        figure: Draw the figure: the data, and the fitted curve when there is a fit.
        journal: The id of a journal preset (e.g. "aps-1", "nature-2"), which sets the width, the type and the line widths. Empty: Asymille's own size, 120 x 85 mm.
        format: pdf, svg, eps, png or tiff.
        width_mm: The width of the figure in millimetres, when the user gives one. It replaces the preset's width; the type sizes of the preset stay. Empty: the preset's.
        height_mm: The height of the figure in millimetres. Empty: the preset's.
        x_label: The title of the x axis. Empty: the column's title and unit.
        y_label: The title of the y axis. Empty: the column's title and unit.
        title: A title above the figure. Empty: none.
        log_x: A logarithmic x axis.
        log_y: A logarithmic y axis.
        band: Also draw the confidence band of the fitted curve.
        components: Also draw each component of the model.
    """
    try:
        root = _root_of(_root)
        name = str(name or "").strip()
        if not JOB_NAME.match(name):
            raise _Refused("name: letters, digits, _ and -, 64 at most, starting with a letter or a digit")
        source = _inside(root, data_file, "data_file")
        if not source.is_file():
            raise _Refused(f"data_file: no such file: {data_file}")
        if source.suffix.lower() not in DATA_SUFFIXES:
            raise _Refused(f"data_file: {source.name} is not a file of numbers the application accepts ({', '.join(DATA_SUFFIXES)})")
        if source.stat().st_size > MAX_BYTES:
            raise _Refused(f"data_file: {source.name} is larger than {MAX_BYTES // 1_000_000} MB")
        if source.name == f"{name}.json":
            raise _Refused("data_file and the job would have the same name")
        model, draw = str(model or "").strip(), _flag(figure)
        if not model and not draw:
            raise _Refused("a job asks for a fit (model), a figure, or both: this one asks for neither")
        if not str(x or "").strip() or not str(y or "").strip():
            raise _Refused("x and y each name a column, by its title or by its place counted from 1")

        asked = {"data": source.name, "x": str(x).strip(), "y": str(y).strip()}
        if str(yerr or "").strip():
            asked["yerr"] = str(yerr).strip()
        low, high = _number(x_from, "x_from"), _number(x_to, "x_to")
        if low is not None or high is not None:
            if low is not None and high is not None and low >= high:
                raise _Refused("x_from must be below x_to")
            asked["range"] = [low, high]
        if model:
            asked["fit"] = {"model": model}
            if str(weights or "").strip():
                asked["fit"]["weights"] = str(weights).strip()
        if draw:
            drawn = {"format": str(format or "pdf").strip().lower() or "pdf"}
            if str(journal or "").strip():
                drawn["journal"] = str(journal).strip()
            for key, value in (("width", width_mm), ("height", height_mm)):
                side = _number(value, key + "_mm")
                if side is not None:
                    if not 20 <= side <= 500:
                        raise _Refused(f"{key}_mm is between 20 and 500 millimetres")
                    drawn[key] = side
            for key, value in (("x_label", x_label), ("y_label", y_label), ("title", title)):
                if str(value or "").strip():
                    drawn[key] = str(value).strip()
            for key, value in (("log_x", log_x), ("log_y", log_y), ("band", band), ("components", components)):
                if _flag(value):
                    drawn[key] = True
            asked["figure"] = drawn

        where = root / JOBS / name
        if (where / "out").exists():
            raise _Refused(f"{JOBS}/{name} was already run: its results are in {JOBS}/{name}/out. Choose another name for a new job")
        where.mkdir(parents=True, exist_ok=True)
        for old in where.iterdir():                       # a job prepared again before being run: start from nothing
            if old.is_file():
                old.unlink()
        shutil.copyfile(source, where / source.name)
        (where / f"{name}.json").write_text(json.dumps(asked, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    except _Refused as exc:
        return json.dumps({"error": str(exc)})
    return json.dumps({
        "directory": f"{JOBS}/{name}", "files": [f"{name}.json", source.name], "job": asked,
        "next": f'run_submit("asymille", {{"name": "{name}", "timeout": "120"}}, "{JOBS}/{name}") then run_result(handle), '
                f'then read_result("{JOBS}/{name}")',
    }, ensure_ascii=False)


def _value(value, error=None) -> str:
    if value is None:
        return "not a number"
    text = f"{value:.8g}"
    return text + (f" ± {error:.2g}" if error is not None else "")


def read_result(directory: str, *, _root: _RootArg = None) -> str:
    """What a job of the `asymille` application found: the fit in a few lines, and what its figure shows.

    Use it after run_result says the job completed. It reads out/result.json of
    the job's directory. Warnings are given word for word: pass them on as they
    are. The full numbers stay in out/result.json, the fitted curve in
    out/curve.csv, the lmfit report in out/report.txt.

    Args:
        directory: The job's directory, as given to run_submit (e.g. "jobs/peak1").
    """
    try:
        root = _root_of(_root)
        where = _inside(root, directory, "directory")
        path = where / "out" / "result.json"
        if not path.is_file():
            raise _Refused(f"no out/result.json in {directory}: the job has not come back (call run_result), or it was never submitted")
        try:
            said = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _Refused(f"{directory}/out/result.json cannot be read: {exc}") from None
    except _Refused as exc:
        return json.dumps({"error": str(exc)})

    shown = lambda name: f"{directory.rstrip('/')}/out/{name}"          # noqa: E731
    if not said.get("ok"):
        return (f"[REFUSED] {said.get('error', 'no reason given')}\n"
                "Nothing was computed. Prepare a new job, under another name, with this corrected.")
    lines = [f"[DONE] job {said.get('job')}, Asymille {said.get('asymille')}, {said.get('elapsed_s')} s"]
    data = said.get("data") or {}
    columns = ", ".join(f"{c['place']}: {c['title'] or '(no title)'}" + (f" ({c['unit']})" if c.get("unit") else "") for c in data.get("columns", []))
    lines.append(f"data: {data.get('file')}, {data.get('rows')} rows; columns {columns}; y = {data.get('y')} against x = {data.get('x')}"
                 + (f", errors {data['yerr']}" if data.get("yerr") else "") + (f", x within {data['range']}" if data.get("range") else ""))

    fit = said.get("fit")
    if fit:
        lines.append("")
        lines.append(("FIT CONVERGED" if fit.get("success") else "FIT DID NOT CONVERGE") + f" ({fit.get('method_label')}, weights {fit.get('weights')}, "
                     f"{fit.get('npoints')} points, {fit.get('nvarys')} free parameters): {fit.get('message')}")
        lines.append(f"  model fitted: {fit.get('model_fitted')}")
        origins = fit.get("starting_values") or {}
        for p in fit.get("params", []):
            how = "fixed" if not p.get("vary") else ("tied: " + p["expr"] if p.get("expr") else f"started at {_value(p.get('init'))}, {origins.get(p['name'], '')}")
            lines.append(f"  {p['name']} = {_value(p.get('value'), p.get('stderr'))}   ({how})")
        for d in fit.get("derived", []):
            lines.append(f"  {d['name']} = {_value(d.get('value'), d.get('stderr'))}   (derived: {d.get('label')})")
        stats = [f"R² {_value(fit.get('rsquared'))}", f"rmse {_value(fit.get('rmse'))}", f"AIC {_value(fit.get('aic'))}", f"BIC {_value(fit.get('bic'))}"]
        if fit.get("weights") == "instrumental":
            stats.insert(0, f"reduced χ² {_value(fit.get('redchi'))}" + (f" (p = {_value(fit['p_value'])})" if fit.get("p_value") is not None else ""))
        else:
            stats.append("no error bars were given, so the reduced χ² is not a measure of agreement here")
        lines.append("  " + "; ".join(stats))
        for c in fit.get("correlations", []):
            lines.append(f"  correlation {c['a']} ~ {c['b']}: {c['value']:+.3f}")
        if not fit.get("errorbars"):
            lines.append("  the uncertainties could not be estimated")
        warnings = fit.get("warnings") or []
        lines.append(f"  WARNINGS ({len(warnings)}), word for word:" if warnings else "  no warning")
        lines += [f"    - {w}" for w in warnings]
        lines.append(f"  files: {shown('report.txt')}, {shown('curve.csv')} (columns {', '.join(fit.get('curve_columns', []))})")

    figure = said.get("figure")
    if figure:
        lines.append("")
        lines.append(f"FIGURE {shown(figure['file'])}: {figure['width_mm']:g} x {figure['height_mm']:g} mm, {figure['format']}"
                     + (f" at {figure['dpi']} dpi" if figure.get("dpi") else "") + f", font {figure.get('font_used')}, "
                     f"type {figure['type_pt']['label']:g} pt (axis titles) and {figure['type_pt']['tick']:g} pt (numbers)")
        lines.append(f"  x axis: {figure['x']['label']!r}, {figure['x']['scale']}; y axis: {figure['y']['label']!r}, {figure['y']['scale']}"
                     + (f"; title {figure['title']!r}" if figure.get("title") else ""))
        for c in figure.get("curves", []):
            if not c.get("shown") or not c.get("points"):
                continue
            what = {"data": "data", "fit": "fitted " + str(c.get("part") or "curve")}.get(c["kind"], c["kind"])
            lines.append(f"  drawn: {what}" + (f" {c['label']!r}" if c.get("label") else "") + f", as {c['draws']}, {c['points']} points, "
                         f"x {c['x'][0]:.6g} to {c['x'][1]:.6g}, y {c['y'][0]:.6g} to {c['y'][1]:.6g}" if c.get("x") and c.get("y") else f"  drawn: {what}, nothing finite")
        preset = figure.get("journal_preset")
        if preset:
            lines.append(f"  journal preset {preset['id']}: {preset['publisher']}, {preset['column']}; page {preset['max_height_mm']:g} mm high at most."
                         + (f" {preset['note']}" if preset.get("note") else ""))
            lines.append(f"  SAY THIS WITH THE FIGURE: the preset's sizes were {preset['checked']}; the journal's guide is to be checked before submitting.")
        for note in figure.get("notes", []):
            lines.append(f"  note: {note}")
    return "\n".join(lines)

# The `asymille` application

What the pack's agent runs: Asymille, published on a HAPS under a fixed
command. A job brings data only.

    asymille_job.py   one job: reads JOB.json and the file of numbers, writes out/
    page.js           the page's own importer.js, plot.js and model.js, loaded in Node
    runtime.py        publishes the application on a HAPS and serves it
    Dockerfile        the three above with Asymille, as an image

It lives in the pack because the pack was made without changing Asymille's
repository. Its place is beside the code it runs: DESIGN.md §9 says what moves
there, and when.

## Run one job, with no HAPS

```bash
export ASYMILLE_HOME=/path/to/a/checkout/of/asymille      # holds asymille/ and page/js/
uv run python application/asymille_job.py /some/run/dir peak1    # reads peak1.json there
```

It prints one line (`fit converged, R2 0.99812, 0 warning(s); figure.pdf 86 x 61.4 mm`,
or `refused: …`) and writes `out/` in the run directory.

## A job

```json
{"data": "spectrum.txt",
 "x": "Frequence", "y": "Puissance", "yerr": null,
 "range": [1500, 2500],
 "fit":    {"model": "p1:lorentzian + bg:constant", "weights": "none"},
 "figure": {"journal": "aps-1", "format": "pdf", "band": true}}
```

| | |
|---|---|
| `data` | the file of numbers, beside the job: text or CSV columns, read by the page's importer (headings, units, decimal commas) |
| `x`, `y`, `yerr` | a column by its title (without the unit, case aside) or by its place counted from 1 |
| `range` | `[from, to]` of the x fitted; `null` on a side without limit |
| `fit.model` | the model on one line. A parameter the line gives no value takes one read from the data |
| `fit.weights` | `none`, `instrumental`, `statistical`, `relative`. Default: `instrumental` when `yerr` is given |
| `fit.method`, `fit.loss`, `fit.level`, `fit.intervals`, `fit.points` | passed to the engine as they are |
| `figure.journal` | the id of a preset of `asymille/journals.py` |
| `figure.format`, `figure.dpi` | `pdf`, `svg`, `eps`, `png`, `tiff`; 50 to 1200 dpi for the last two |
| `figure.width`, `figure.height` | millimetres, over the preset's |
| `figure.x_label`, `y_label`, `title`, `log_x`, `log_y`, `x_range`, `y_range`, `style`, `band`, `components`, `legend` | choices of the one panel |

`fit` and `figure` are each optional; one at least. A key that is not listed
is refused, with the list of those that are.

## What comes back, under `out/`

| | |
|---|---|
| `result.json` | everything said of the job. `ok: false` with `error` when it was refused |
| `report.txt` | lmfit's report |
| `curve.csv` | the fitted curve, each component, the confidence band |
| `figure.<format>` | the figure |
| `figure.json` | what is on the figure: size, type, each curve and its ranges, the preset and its reserve |

A refusal is a result: the process exits 0, `ok` is false, and the sentence
says what to change. Exit codes other than 0 mean the program itself failed.

## As a HAPS application

| | |
|---|---|
| name, mime type | `asymille`, `application/x-asymille` (`-<instance>` appended on a shared server) |
| arguments | `job`: the name of the job, hence of `JOB.json` |
| input | `inputs.tar.gz`: `JOB.json` and files `*.txt *.csv *.tsv *.dat *.asc *.xy`, 8 at most, at the top of the archive |
| output | `outputs.tar.gz`: the files above, under `out/` |
| results | `exit_code`, `ok`, `summary` (the one line) |
| code | `python asymille_job.py RUNDIR JOB`, with the commit of Asymille served, and the image digest when `--image` gives one |

```bash
export ASYMILLE_HOME=/path/to/a/checkout/of/asymille
HAPS_PASSWORD=… uv run python application/runtime.py \
    --ebservice https://…/api/v1 --ebuffer https://…/api/v1 --username maintainer --workdir /tmp/asymille-runs
```

It publishes the application if it is not there, then serves it until stopped.
Each job runs in its own directory, with an environment of three names (`PATH`,
`ASYMILLE_HOME`, `MPLCONFIGDIR`), and is stopped after 300 s.

## The image

```bash
docker build -f application/Dockerfile \
    --build-context asymille=/path/to/a/checkout/of/asymille \
    --build-arg ASYMILLE_COMMIT=$(git -C /path/to/a/checkout/of/asymille rev-parse HEAD) \
    -t asymille-application .

IMAGE=$(docker inspect -f '{{.Id}}' asymille-application)
docker run --rm -e HAPS_PASSWORD -e ASYMILLE_IMAGE=$IMAGE asymille-application \
    --ebservice https://…/api/v1 --ebuffer https://…/api/v1 --username maintainer --workdir /runs
```

Run from the root of the pack, with a checkout of Asymille given as a build
context: the image holds its `asymille/` and `page/js/` and nothing else of it.
The base image is named by its digest and the libraries installed are listed in
`/opt/application/installed.txt`. The runtime runs as the user `runner`.

`ASYMILLE_IMAGE` is what makes a job's record name the image: the runtime
writes it into the published `code`, beside Asymille's commit. Give the id
Docker shows for the image, or its digest in a registry once it is pushed.

Behind a proxy that intercepts TLS, add `--secret id=ca,src=/path/to/ca-bundle.crt`
(and `--network host` if the proxy listens on the machine itself): the
certificate is used during the build and is not in the image.

The image is not published anywhere: build it where the application is served.

## Tests

```bash
ASYMILLE_HOME=/path/to/asymille uv run pytest -q tests/test_application.py                                  # jobs, run directly
ASYMILLE_HOME=/path/to/asymille uv run --python 3.12 --group devstack pytest -q tests/test_application.py   # and through a local HAPS
```

The second starts ebservice and ebuffer on this machine (execution-kit's
devstack), serves the application with `runtime.py`, and submits with
execution-kit's agent tools.

```bash
ASYMILLE_IMAGE=asymille-application uv run --python 3.12 --group devstack pytest -q tests/test_image.py
```

runs a job inside the image, then serves the application FROM the image on the
same local HAPS. It needs Docker and neither Asymille nor its libraries.

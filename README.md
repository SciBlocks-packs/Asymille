# asymille

An agent pack for **Asymille**: it fits a model to a table of measurements,
draws the data and the fitted curve, and gives the figure the size and type of
a journal's column.

It is made for a **SciBlocks platform**, on the model of the `pybigdft` pack,
and computes nothing itself. The fit and the figure are done by Asymille,
**published as an application on a HAPS**: the agent writes a *job* (a small
JSON beside the file of numbers), sends it with `execution_kit.tools`
(`run_*`) to the execution target the user chose, and reads what comes back.
No command, script, server, account or key appears in the agent's
configuration: the command was fixed when the application was published.

`DESIGN.md` says why it is made this way, what was measured, and what is still
owed. Read it before changing anything here.

| | |
|---|---|
| user's agent | `config.yaml` — writes jobs, runs nothing, read-only memory, no network, no shell |
| maintainer's agents | `config_admin.yaml` — the curator and its builder, as pack-kit scaffolds them |
| the application | not here: the service `asymille` of [`SciBlocks-packs/haps`](https://github.com/SciBlocks-packs/haps) (`services/asymille`) — its XGTD, its runtime, its image |
| the memory | `memory/asymille.db` — Asymille's catalogue, loaded from `data/asymille-catalogue.ttl` **without an LLM**. Versioned here: 1.3 MB, and a clone answers at once |

## What the agent does

Three things, on one y column against one x column of one file:

1. **fit** a model written on one line — `p1:gaussian + p2:gaussian + bg:linear`
   — whose starting values Asymille reads from the data;
2. **draw** the data and the fitted curve (PDF, SVG, EPS, PNG, TIFF);
3. give the figure the **width and type of a journal's column** (`aps-1`,
   `nature-2`, `slide`… 28 presets).

Four calls: `prepare_job` → `run_submit` → `run_result` → `read_result`.
What Asymille's own page does beyond this (operations on curves, series of
files, global fits, a measured response, spreadsheets) is deliberately not
reachable from here: DESIGN.md §10.

## Install

```bash
git clone <this repository> asymille && cd asymille
uv sync                                    # .venv/: pack-kit, execution-kit, the memory bricks
uv run agent-slapsci --validate -c config.yaml
uv run pytest -q
```

The memory comes with the clone. `uv run python fetchers/ttl_instances.py`
rebuilds it from `data/asymille-catalogue.ttl`, in seconds, with no LLM and no
key; it leaves the file as it is when nothing changed.

On a platform, the directory goes under its packs root; `use_pack("asymille")`
(or its alias `fit`) attaches it. The host provides `pack-kit` and
`execution-kit`, which it already has, and nothing else: the two tools of the
pack are standard library.

**The application must be published on the user's execution target**, or the
agent says that nothing can run. That is the administrator's gesture, done
with `SciBlocks-packs/haps` before the platform starts: `haps scan` shows this
pack's application matched to its service, `haps pull` fetches the image,
`haps serve` publishes it and runs its jobs.

## The files

```
asymille/
  config.yaml            the agent users get, and the application it uses (pack: applications:)
  config_admin.yaml      the maintainer's agents
  DESIGN.md              the design note
  prompts/lead.md        who the agent is; its first paragraph is the pack's description everywhere
  skills/                choosing-a-model, figure-for-a-journal — read on demand
  tools/jobs.py          prepare_job, read_result — standard library only
  ontology/schema.ttl    the vocabulary of the catalogue
  data/asymille-catalogue.ttl   the catalogue, GENERATED from Asymille's registries — never edited
  data/function-uses.yaml       what a function is asked as, where the registry does not say — the one file written by hand
  fetchers/
    build_catalogue.py   writes the catalogue from a checkout of Asymille
    ttl_instances.py     loads it into the memory (pack-kit's loader, copied as pack-kit asks)
  tests/                 the pack, its tools, its memory asked by description, the application alone and through a local HAPS
  memory/                the graph, versioned: rebuilt by fetchers/ttl_instances.py, never edited by hand
  learn.sh  serve.sh     launchers into pack-kit — never copies, never edited
```

## When Asymille changes

The catalogue and the application must describe the same code. The
application's image names one commit of Asymille (`ASYMILLE_COMMIT` in
`services/asymille/image/Dockerfile` of `SciBlocks-packs/haps`); the catalogue
says in its header which commit it was read from.

```bash
export ASYMILLE_HOME=/path/to/a/checkout/at/that/commit
uv run python fetchers/build_catalogue.py          # rewrites data/asymille-catalogue.ttl
uv run python fetchers/ttl_instances.py --prune    # reloads the memory, drops what vanished
git add data/ memory/                              # the catalogue and its memory are committed together
```

`tests/test_pack.py` fails when the catalogue is not what the registries of
`ASYMILLE_HOME` give, and when the memory does not hold the catalogue.

## Tests

```bash
uv run pytest -q                                              # the pack, its tools, its memory: no Asymille, no HAPS
ASYMILLE_HOME=/path/to/asymille uv run pytest -q              # + the catalogue against the registries
ASYMILLE_JOB_IMAGE=asymille-job uv run pytest -q              # + what prepare_job writes, run by the service's image
```

24 tests with everything present, 22 without Asymille or the image. None calls a model: how the agent behaves
with one has not been measured (DESIGN.md §8). A job from end to end — this
pack's tools, a HAPS, the service — is tested where the service is, in
`SciBlocks-packs/haps`.

`uv run python tests/test_memory.py` prints, for each question of
`tests/data/questions.json`, where its answer came in the memory. Run it after
changing a description: it is how the descriptions were written.

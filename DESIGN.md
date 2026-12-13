# Design note — Asymille as a pack on HAPS

Status: **first version built** (2026-12-13). The pack attaches to a platform,
its memory answers from Asymille's catalogue, and a job written by its tools
goes through execution-kit, a HAPS, the orchestrator of `SciBlocks-packs/haps`
and the service's image, and comes back. Three things were *not* done and are
named in §8: the agent has not been run with a model, the image has not run
under Apptainer itself, and nothing was published on a shared HAPS.

**The application is not in this repository.** It is the service `asymille` of
`SciBlocks-packs/haps` (`services/asymille`): a pack names applications, it
does not ship the runtime that serves them. It was written here first, in an
`application/` directory, and moved there the same day (§5).

Asymille's repository was not changed. Everything the pack needs of it and
does not find there is in §9, as work owed.

---

## 1. What was asked

Make Asymille — curve fitting, analysis and publication figures, today a page
in a browser over a Python engine — usable by an agent of the platform, as a
pack "like the pybigdft pack", carrying the functions an agent can use.

## 2. The decisions

Taken in conversation on 2026-12-13, in this order. Each one narrowed the next.

| | decision | by |
|---|---|---|
| 1 | **Asymille runs as a HAPS application**, not as native tools in the host's process | the maintainer, "without hesitation" |
| 2 | **The knowledge is a TTL**, put into the memory database without an LLM call | the maintainer |
| 3 | **The agent is autonomous but narrow**: it uses the fits, the plots and the journal renderings. No chain of operations to compose | the maintainer, against a wider first proposal |
| 4 | **A manual page per pack** (Asymille's own page, served by the platform as it serves a pack's agent or its graph) is wanted, and is **not treated here** | the maintainer |
| 5 | **Asymille's repository is not modified** | the maintainer |

What follows from them, and was chosen while building:

- **One application, not two.** pybigdft has `bigdft` and `bigdft-dryrun`
  (`role: check`). A fit takes milliseconds and its refusals are sentences
  written for a person, so the fit is its own check.
- **The application lives in `SciBlocks-packs/haps`**, as `services/asymille`:
  the repository where an administrator publishes and serves what the packs
  declare. Decision 5 kept it out of Asymille's repository; that repository's
  own rule keeps it out of this one.
- **The page's code is run, not ported.** Reading a file, laying out a figure:
  both are JavaScript in Asymille, written without a DOM and already run in Node
  by Asymille's own tests. The application loads those files as they are.

## 3. Why an application, and not tools in the host

The engine (`asymille/` without `asymille/web`) imports no web framework, takes
arrays and returns a dictionary. Wrapping it as native tools was the short
road. It was not taken, for what the table says.

| | native tools in the pack | **HAPS application** |
|---|---|---|
| what the host installs | scipy, lmfit, matplotlib and Asymille, in the platform's process | nothing: the pack's two tools are standard library |
| latency | milliseconds | seconds (measured: 4 to 8 s on a local HAPS, §8) |
| what a fit leaves behind | nothing | a job record: the digest of every input file, the command as published with the commit of the code, the results — what a capsule and a method are built from |
| reading a file, laying out a figure | to be rewritten in Python: a second importer, a second layout | the image holds Node: Asymille's `importer.js` and `plot.js` run as they are |
| a fit after a calculation | a different kind of step | a step like the others: an `application:` step of a method |

The second and fourth rows decided it. Asymille's own rule is that a figure's
look is decided in one place (`plot.js` `layout`) and that `figures.py` only
draws: a Python layout for the agent would have been the second source that
rule forbids. And a host that must hold a numerical stack for one pack is a
host that pack cannot leave.

The cost is the latency. It is the right trade for an agent, which waits on a
model for longer than that at every turn. It would be the wrong one for a
person dragging a slider: §11.

## 4. What a job is

A job is a directory: `NAME.json` and the file of numbers it names. Nothing in
either is executed.

```json
{"data": "spectrum.txt",
 "x": "Frequence", "y": "Puissance",
 "range": [1500, 2500],
 "fit":    {"model": "p1:lorentzian + bg:constant"},
 "figure": {"journal": "aps-1", "format": "pdf"}}
```

`fit` and `figure` are each optional. The full list of what a job may hold, and
of what comes back, is in `services/asymille/README.md` of `SciBlocks-packs/haps`;
four points carry the design.

**The model is one line of text.** Asymille already reads and writes a model
as `p1:gaussian(center~5, sigma>0) + bg:linear` (`models.parse`, `models.write`).
A string is the one shape a tool schema carries faithfully: a model as a nested
object would reach the LLM as "an object", and it would invent one.

**Names are enough.** A parameter the line gives no value takes one read from
the data (`fitting.guess`); one the line writes is kept. So the agent chooses
functions and estimates nothing. The result says, per parameter, where its
starting value came from.

**A refusal is a result.** An unknown column, a model that cannot be read, a
preset that does not exist: the job completes with `ok: false` and Asymille's
own sentence, which names what to change ("no column 'Count'. The file holds
1: Energy, 2: Counts"). Only a failure of the program itself is a failure of
the job.

**The figure comes back with a description.** Nobody sees the picture before
deciding whether it is the right one, least of all an agent. `figure.json`
says what is on it: size, type, each curve with its number of points and its
ranges, the preset and the reserve Asymille states of its presets.

Left out of a job, on purpose (decision 3): §10.

## 5. How the application is made

It is `services/asymille` of `SciBlocks-packs/haps`; what follows is what this
pack relies on. That repository's README is the reference.

```
NAME.json + data ──► asymille-job . NAME                       in the image, the run directory alone mounted
                      │  read      page.js ─► importer.js          the page's own detection of
                      │                                            headings, units, separators
                      │  fit       asymille.fitting                guess, then fit
                      │  lay out   page.js ─► model.js, plot.js    the graph the page would make,
                      │                                            the preset, the list of things to draw
                      │  draw      asymille.figures                that list, as PDF, EPS, TIFF, PNG, SVG
                      ▼
                    out/  result.json  report.txt  curve.csv  figure.<fmt>  figure.json
```

The job program decides nothing about a fit or a figure: it carries a job to
the code that does. It loads Asymille's scripts the way Asymille's
`tools/check_page.js` does, and builds the graph with the page's own calls
(`sheetFrom`, `plot`, `addFit`, `showFit`, `applyFormat`, `layout`).

**One copy, known.** Applying a journal's preset is `applyJournal`, in
`page/js/inspect.js`, a panel that needs a browser. The job program holds its
five lines as `formatOf` and hands the result to `plot.applyFormat`, which is
the page's own. This is the one place where the application could drift from
the page (§9).

**One choice made there.** The engine draws a fitted curve on 800 points.
Measured on the example spectrum (4001 points over 4000 kHz, a peak 2 kHz
wide): the curve as drawn peaked at 1.61e-7 where the fit puts 2.03e-7 — the
figure showed a fit lower than the one found. The job asks for four points per
point of data fitted (800 at least, 20 000 at most), and the peak is drawn at
2.05e-7. `fit.points` overrides it.

**What the service fixes**, and is therefore in no job: the command
(`asymille-job . NAME`, an argv, never a shell); the image, named by digest in
the published `code`, which holds Asymille at one commit and its libraries at
exact versions; what a job may bring — `NAME.json` and files of numbers, by
name, eight at most, flat. Each job runs with `apptainer exec --containall
--cleanenv`, its run directory alone mounted.

**Three outcomes reach the agent**, and the prompt tells them apart: completed
with `ok=true`; completed with `ok=false`, Asymille's refusal and its sentence;
failed, the service not having run the job. The first version here had only an
exit code and a line of text to tell the first two apart.

**What moving it changed for this pack.** The job is submitted with `name` and
`timeout`, as a BigDFT run is, where it was `job`. `application/` and the two
tests that ran it are gone from this repository; `tests/test_jobs.py` keeps
the one thing two repositories must agree on — what `prepare_job` writes is
what the application reads, and what it answers is what `read_result` reads —
and runs it against the service's image when one is there.

## 6. The agent

`config.yaml`, read-only by construction: no web, no shell, no code execution.

| tool | from | what |
|---|---|---|
| `query_memory` | the memory | Asymille's catalogue: which function, which parameter, which preset |
| `prepare_job` | `tools/jobs.py` | writes `jobs/NAME/NAME.json` beside a copy of the data, from scalar arguments |
| `run_applications`, `run_submit`, `run_result`, `run_cancel` | `execution_kit.tools` | the application, on the user's target |
| `read_result` | `tools/jobs.py` | the fit in a few lines, the warnings word for word, what the figure shows |
| `declare_file` | `pack_kit.outputs` | a figure or a table handed to the caller, who approves it |
| files, search, `read_skill` | builtin | the first lines of a file of numbers; the two skills |

Four calls per question, in a fixed order: `prepare_job`, `run_submit`,
`run_result`, `read_result`.

**The pack's two tools know nothing of Asymille.** They write and read JSON.
Whether a model can be read, a column exists, a journal has a preset is said by
the application, which holds the code that decides. A check of those in
`tools/jobs.py` would be a second parser, wrong within a release. They check
what concerns files: names, places, that a job which was run is not written
over.

**The full result never reaches the model.** Measured on two Gaussians and a
line over 500 points: the engine's result is 203 824 characters of JSON, of
which 146 784 are the curve. What `read_result` hands over for the example
spectrum is under 2 000. The curve is a file.

**What the prompt insists on**, because it is where a fit goes wrong without
anyone noticing: warnings are passed on word for word; "converged" is not
"right" (the description of the figure is how a fit at the wrong place shows);
without error bars a reduced χ² is not a verdict; a preset is applied with its
reserve, every time.

## 7. The memory

The knowledge is Asymille's registries, which are already exact. A model
reading them back out of prose would return an approximation of a file that
states the facts. So (decision 2):

1. `fetchers/build_catalogue.py` writes `data/asymille-catalogue.ttl` from
   what `functions.py`, `fitting.py`, `figures.py` and `journals.py` describe
   of themselves — the descriptions the page draws its lists from. Each
   function's example (`writtenAs`) is a line Asymille wrote and read back.
2. `fetchers/ttl_instances.py` — pack-kit's own loader, copied as pack-kit
   asks — writes the graph into `memory/asymille.db` under
   `ontology/schema.ttl`. The only model that runs is the local one that
   embeds descriptions.

Measured: 116 individuals (55 fit functions, 28 journal presets, 12
publishers, 6 families, 5 methods, 5 formats, 4 weightings, the custom
formula), 947 triplets, 0 rejected, loaded in 8 s, a database of 1.3 MB.

Five choices:

- **The database is versioned with the pack**, where pybigdft attaches its own
  to a release. Decided by the maintainer once it was built: it is small, it
  costs no model call to rebuild, and reading it does not change the file
  (measured: the same sha256 before and after a `query_memory`). A clone then
  answers at once. The cost is a megabyte of history at each new catalogue.
- **A function is one node, and holds its parameters** (`hasParameter`,
  `alsoGives`). See below: they were nodes of their own at first.
- **`binary`**, not `nary`: every fact is pairwise. Prose learned beside the
  catalogue later would bring n-ary facts; that is the day to rebuild in
  `nary`, not to mix two shapes in one graph. `sources.yaml` declares nothing.
- **What a job cannot ask for is not in the memory**: the 18 operations and the
  instrument response are left out of the catalogue. An agent that read them
  would promise them.
- **The reserve travels with every preset** (`hasReserve`): Asymille says its
  presets were written from the guides for authors and not re-read from the
  publishers. The graph says it 28 times, the application says it in
  `figure.json`, `read_result` tells the agent to say it.

### Finding a function by what it is

A question reaches the memory as "an asymmetric peak", never as
`split_gaussian`. `tests/data/questions.json` holds 33 questions asked that
way, written before anything below was changed, and `tests/test_memory.py`
asks them. A function is *first* when it is the closest function to the
question, *found* when it is in the answer at all.

| the catalogue | first | found |
|---|---|---|
| as first shipped | 14 / 33 | 28 / 33 |
| properties labelled, descriptions composed from the registry | 24 / 33 | 28 / 33 |
| parameters as statements of their function, no longer nodes | 24 / 33 | 29 / 33 |
| lines of use written by hand, descriptions cut short | 24 / 33 | 33 / 33 |

Three things were wrong, and each is a rule now written in the schema.

1. **The first catalogue described nothing, and said so nowhere.** The loader
   builds a node's vector from its `has description`, read *by that label*.
   The schema gave its properties no `rdfs:label`, so `hasDescription` was known
   as `hasDescription`, matched nothing, and every vector was built from a bare
   name. The same fault left every parameter unqualified, where this note
   claimed `gaussian.center`. Every property carries a label now, and a test
   holds it.
2. **Parameters were nodes: 192 of them beside 55 functions.** Once described,
   they answered first: a question about a curve brought back the parameters of
   five functions, and the answer was cut at its budget before the right
   function. Nobody asks for `sigma`, and no two functions share a parameter:
   it is a value of its function, not a thing of its own. A function found is
   now a function one can write, in one block.
3. **A long description is a far one.** With the kind, the family and the
   meaning of every parameter in it, a question almost word for word in the
   description of `linear` scored 0.31 against it, and 0.66 against the bare
   family name "Peaks". A vector averages its text. A description is now the
   registry's label and note, and one line of use.

**One file is written by hand**: `data/function-uses.yaml`, a line for each of
the 33 functions the registry describes by an equation and no use ("a bell
curve", "the charging of a capacitor"). It is the only part of the catalogue
that is not generated, and its header says so. In the memory each line is
stated apart (`asked as`) from Asymille's own note (`has note`), and the prompt
tells the agent the difference: the first is how a function is called, not a
reason to choose it. Twelve more questions were written with that file, in
other words than its lines: 8 first, 10 found. So the lines are found by more
than their own wording, and not always.

What still misses, and why it is left: "a line broadened by the lifetime of
the excited state" brings back the decays before the Lorentzian, and
"cooperative binding of oxygen to haemoglobin" does not bring `hill`. The
local model that embeds a question knows words, not physics. The agent asks
again in other words; the skill tells it to.

**What the graph does not know**: which model suits which measurement. That is
a judgement, written nowhere in the registries. It is in `skills/`
(`choosing-a-model`, `figure-for-a-journal`), which are **a first draft
written with the pack**, from Asymille's own notes and warnings — not a
maintainer's practice, and to be reviewed as such.

## 8. What was measured, and what was not

On one machine, 2026-12-13, Asymille at commit `af48778`.

| | |
|---|---|
| the engine alone, two Gaussians and a line on 500 points | `guess` 3 ms, `fit` 12 ms |
| one job in the service's image: the example spectrum (4001 points), a Lorentzian on a constant, a PDF at `aps-1` | 0.5 s inside the program, 2.1 s for the container from start to end (Docker) |
| the whole chain, once: `prepare_job`, `run_submit`, `run_result`, `read_result`, on a local HAPS served by `haps serve` reading THIS pack's `config.yaml` | the job completes in 4 to 9 s and its seven files are written back; a misspelt function comes back as `ok=false` with Asymille's sentence, in 4 s |
| what the job record holds | the sha256 of `NAME.json` and of the data file, the command as published (the image it names), `argv`, the results, the elapsed time |
| the runtime's refusal of a file that is not a job's | the job fails before anything runs, naming the file |
| the image | Asymille at one commit, numpy 2.5.5, scipy 1.18.1, lmfit 1.3.4, matplotlib 3.11.2 pinned, Node 20.19; 768 MB as Docker reports it. A job runs in it with no network, a read-only root and no home |
| attaching the pack | `use_pack("fit")` → `connected`, `delegate_to_asymille`; the agent holds the 8 tools above and no shell, web or code tool |
| both configurations | `agent-slapsci --validate` exits 0 |
| tests | 24 here, none calling a model, one of them against the service's image; 129 in `SciBlocks-packs/haps`, 2 of them real jobs through `haps serve` |
| the memory, asked by description | 24 of 33 questions answered first, 33 found; 14 and 28 before the descriptions were written (§7) |

Not measured, and not to be read as done:

- **The agent with a model.** No key was available. That the prompt leads a
  model to the four calls, to the right function, to passing warnings on, is a
  design, not an observation. This is the first thing to run.
- **Apptainer.** The service starts the image with Apptainer; the machine it
  was written on had none, and installing it was refused. Every job above ran
  with Docker standing in, under the same restrictions (no network, a read-only
  root, no home, the run directory alone mounted). That the image converts to a
  `.sif` and runs under Apptainer itself is the first thing to try on a machine
  that has it.
- **The image, pulled.** A workflow of `SciBlocks-packs/haps` built it on
  GitHub's own machine, ran the service's 42 tests against it there, pushed it
  to `ghcr.io/sciblocks-packs/asymille-job` and pinned its digest
  (`sha256:f73f31e0…`) in the service. The package it made is private, as
  every package a workflow pushes starts: nobody has pulled it yet.
- **A shared HAPS.** Only a HAPS on one machine: password accounts, no queue.
- **The platform's resolver.** The tools ran with execution-kit's local
  resolver (one user, files under `EXECUTION_KIT_HOME`), not with the
  platform's, which reads the user from the workspace path.
- **Fonts.** The machine has no Arial: every figure was drawn in Liberation
  Sans, which has its metrics. The application says so in each result.

## 9. What is owed

**To Asymille's repository** (untouched here, decision 5):

0. **The lines of `data/function-uses.yaml` belong in the registry**, as the
   `note` of each function, where Asymille's page would show them too. A line
   moved there is a line deleted here, and the catalogue is generated whole
   again.
1. **`applyJournal` moves from `inspect.js` to `plot.js`**, beside
   `applyFormat`. `page.js` then calls it and its copy goes. Five lines.
2. **A test of its own for what the application uses of the page.** The job
   program calls `sheetFrom`, `plot`, `addFit`, `showFit`, `applyFormat` and
   `layout` of `model.js` and `plot.js`. Nothing in Asymille's repository says
   so: a change there that breaks a job is seen only when the service's image
   is rebuilt at a newer commit and its tests run. The image names its commit,
   so nothing breaks by itself; but the day to find out is the day of the
   change.
3. **A licence.** The repository has none; the pack has none either, rather
   than choose one for it.

**To execution-kit, or the HAPS** (already noted in `execution-on-haps.md`):

4. **What an application accepts does not travel.** `Application.accepts`
   exists, and `HapsBackend` does not fill it. So `run_submit` sends every
   file of the job's directory, and the runtime is the only check. It is why a
   job is a directory of its own, and why `prepare_job` builds it.

**To serve it** (in `SciBlocks-packs/haps`):

5. Make the package `asymille-job` public (the organisation's Packages), or
   `apptainer pull` needs a login.
6. Try a job under Apptainer itself.
7. Who serves it, and under which instance, on the shared server.

**On the platform:** nothing to install — `pack-kit` and `execution-kit` are
its own dependencies — and nothing to build: the memory comes with the pack.

## 10. Left out, and how each would open

Each is in the engine or the page today. None is reachable from a job, and the
prompt says so rather than letting the agent improvise.

| left out | where it is | what opening it takes |
|---|---|---|
| the 18 operations (smoothing, baselines, derivative, Fourier, peak finding…) | `analysis.run`, by name | an `operations` section of a job, and their entries in the catalogue. The risk is the agent composing a treatment: open them one at a time, with a skill each |
| several curves on one figure | `model.addData` | `y` as a list. Small |
| the same fit over many files | `model.runSeries`, in JavaScript, with the server injected | Node can run it against the engine in the image. The neighbour-to-neighbour rule must not be rewritten |
| a global fit, errors on x, a measured response | `fitting.fit_global`, `sigma_x`, `response` | more columns named in a job |
| spreadsheets, Origin projects | `files.js` | loading it in `page.js`; untested in Node |
| an Asymille project as an output | `model.serialize` | one more file under `out/`. Adding an output breaks nothing, and it is what would let a person open in the page what the agent did |

## 11. The manual page (not treated here)

Decision 4: a pack could also bring a page for people who do not want an
agent — Asymille's own, or the BigDFT workshop — served by the platform as it
serves a pack's agent or its graph. Four remarks for the day it is taken up:

- **Optional.** `hpc_infrastructure` has nothing to show. It would be a fifth
  surface, declared by the packs that have one.
- **The panel contract does not fit as it is.** A panel is published by an
  installed library; a pack is a directory. Either the page becomes a library
  the host installs, or it runs in a container, as JupyterLab does. The second
  keeps what decision 1 bought: the host imports nothing.
- **A tension of Asymille's own.** Its page computes in the request, in
  milliseconds, and that is what makes fitting by hand possible. A HAPS job per
  gesture would break it. Whether a fit made by hand leaves a record, and
  when, is to be decided there. Asymille's standalone server also forbids
  being framed (`frame-ancestors 'none'`).
- **What ties the agent and the page is a file**: the project. See the last
  row of §10.

## 12. Open questions

1. Does the application move to Asymille's repository now, or after the agent
   has been tried with a model? (§9, 2)
2. Which of §10 opens first? Several curves on one figure is the smallest and
   the most likely to be asked.
3. Should a method (`method_library/`) with an `application: asymille` step be
   the acceptance test, as it is for pybigdft — a fit frozen into a capsule
   and replayed?

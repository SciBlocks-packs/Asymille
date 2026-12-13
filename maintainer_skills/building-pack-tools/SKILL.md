---
name: building-pack-tools
description: The contract for a Python tool the pack's user-facing agent calls — its shape, the write/run/validate loop, what it must never do, and how it is wired into config.yaml. Use before writing a tool into tools/, and before reviewing or wiring one.
---

# Building a pack tool

A tool is a plain Python function. agent-slapsci reads its **signature and
docstring** and turns them into the schema the model sees; the model then calls
it with arguments of its own choosing. Two consequences drive everything below:
the docstring is the interface, and every argument is untrusted.

## The shape

```python
"""Log parsing for <pack>: energies and convergence from a run's output."""

import json
from pathlib import Path
from typing import Optional, Union

SUPPORTS_EXPLICIT_ROOT = True           # the tool takes _root, see below
_RootArg = Optional[Union[str, Path]]


def read_energies(log_file: str, last: int = 0, *, _root: _RootArg = None) -> str:
    """Total energies of a run, in Hartree, one per SCF iteration.

    Use after a run to check convergence or report the final energy.

    Args:
        log_file: The run's log, relative to the working directory (e.g. "log-CH4.yaml").
        last: Only the last N energies; 0 for all.
    """
    root = Path(_root).resolve() if _root else Path.cwd().resolve()
    path = (root / str(log_file)).resolve()
    if not path.is_relative_to(root):
        return json.dumps({"error": f"{log_file} is outside the working directory"})
    if not path.is_file():
        return json.dumps({"error": f"no such file: {log_file}"})
    try:
        last = int(last or 0)
    except (TypeError, ValueError):
        last = 0
    energies = _parse(path.read_text(encoding="utf-8", errors="replace"))
    return json.dumps({"file": str(path), "energies": energies[-last:] if last else energies})
```

- **Type annotations on every parameter**: they become the JSON schema
  (`str`, `int`, `float`, `bool`, `list`, `dict`). A `list` gets no item type:
  describe the elements in the docstring and check them on entry.
- **Docstring**: first line = what it does; a sentence on WHEN to use it; an
  `Args:` section, one line per parameter. Never document `_root`.
- **Return a string**, JSON when structured. Large results: write a file under
  `_root` and return its path.
- **Coerce defensively**: models pass `"10"` for `10` and `""` for `None`.
- **Errors come back as text** (`{"error": "…"}`), so the agent can correct its
  call. Raise only for what the agent cannot fix (a missing dependency).
- **`_root`, keyword-only, underscore-prefixed**: agent-slapsci injects the
  agent's sandbox and hides the parameter from the model, which therefore cannot
  choose its own root. Every path is resolved against it and refused if it
  leaves it. The module declares `SUPPORTS_EXPLICIT_ROOT = True`.

## What a pack tool never does

It runs in a **user's** session, with the user's files around it.

- Take a shell command, code, a module name or an arbitrary URL as an argument.
  No `eval`, `exec`, `__import__` of an argument, `subprocess(..., shell=True)`.
- Reach the network, unless the maintainer asked for it in so many words — and
  then it is said at the top of the module, and to the curator.
- Write outside `_root`, or read outside it except fixed files of the pack it
  names itself (resolve those from `Path(__file__)`, never from an argument).
- Depend on something the pack's environment does not hold. Standard library
  first; a third-party import is named in the module docstring AND declared
  with `add_dependency` — see below.

## A library the pack does not have

`ModuleNotFoundError` when you run the tool means the pack's environment lacks
it. Do not `pip install` it with the shell: installed by hand, it exists on this
machine only, the next `uv sync` does not rebuild it, and the published pack
does not have it. Call

    add_dependency("ase>=3.22", why="xyz_downloader: SDF → XYZ")

It writes the requirement into the pack's `pyproject.toml` and installs it into
the interpreter the agents run in. The maintainer is asked first. Give a PyPI
name, with a version constraint when you rely on a recent feature; a URL, a path
or an option is refused — tell the curator in your answer if you need one.

Prefer one well-known library to several small ones, and the standard library
to either when it does the job in a few lines: every dependency is something the
pack's users install too.

## The loop

1. `check_python_syntax` on the whole module, before every `write_file`.
2. `write_file` the module whole — never in pieces.
3. Run it on the task's example, with the Python `validate_pack` reports:

   ```bash
   <python> -c "import json, sys; sys.path.insert(0, '.'); import energies; print(energies.read_energies('example.log', _root='.'))"
   ```

   Compare with the expected output. Fix, run again.
4. `validate_pack("config.yaml")` — `ok`, so nothing already wired broke.

## Wiring (the curator's step)

In `config.yaml`, in the lead's `native:` list, AFTER the existing entries (the
memory must stay first — pack-kit reads it as `native[0]`):

```yaml
        - file: "{here}/tools/energies.py"
          functions: [read_energies]
```

Then `validate_pack("config.yaml")` again: this is the run that imports the new
tool the way a user's session will. `use_pack` refuses a `config.yaml` whose
native tools come from outside the pack (other than pack-kit's and the
memory's), so a tool is always a file under `tools/`.

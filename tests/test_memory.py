"""The memory, asked the way a person asks: by what a curve is, never by a function's name.

    uv run pytest -q tests/test_memory.py
    uv run python tests/test_memory.py          the table: each question, and where its answer came

tests/data/questions.json holds the questions and the names that answer each.
The thresholds below are what was measured when the descriptions were written
(DESIGN.md §7), less a margin: a catalogue that finds fewer has lost words a
question needs, and the place to look is the function's description.

No LLM is called: `query_memory` embeds the question with the local model the
memory was built with, and that model must be there (skipped otherwise).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
ASKED = json.loads((PACK / "tests" / "data" / "questions.json").read_text(encoding="utf-8"))
CLASSES = {"questions": "Fit function", "questions_after": "Fit function", "presets": "Journal preset", "others": None}


# Measured on 2026-12-13: 24 and 33 of 33; 8 and 10 of 12. Before the descriptions: 14 and 28 of 33.
FIRST, FOUND, FIRST_AFTER, FOUND_AFTER = 22, 31, 6, 9


def memory():
    """The pack's memory tool, set as config.yaml sets it. Imported once: it reads its settings at import."""
    import yaml

    env = yaml.safe_load((PACK / "config.yaml").read_text(encoding="utf-8"))["agents"]["asymille_lead"]["tools"]["native"][0]["env"]
    os.environ.update({key: str(value).replace("{here}", str(PACK)) for key, value in env.items()})
    import importlib
    import sys

    # the settings are captured when the module is imported: set first, and import afresh if it was there
    if "memory_tools" in sys.modules:
        return importlib.reload(sys.modules["memory_tools"])
    return importlib.import_module("memory_tools")


def ranks(tools, name: str) -> list[tuple[str, int, list[str]]]:
    """For each question of a list: the place of the first right answer among the nodes of its class (0: absent), and the first five."""
    cls = CLASSES[name]
    out = []
    for question, wanted in ASKED[name]:
        answer = asyncio.run(tools.query_memory(question))
        facts = answer.split("## Related memories")[0]
        found = [label for label, kind in re.findall(r"^- (.+?) \(([^)]+)\)$", facts, flags=re.M) if cls is None or kind == cls]
        out.append((question, next((i + 1 for i, label in enumerate(found) if label in wanted), 0), found[:5]))
    return out


def test_a_function_is_found_by_what_it_is() -> None:
    import pytest

    try:
        tools = memory()
    except ImportError:
        pytest.skip("the memory's library is not installed (the maintain group)")
    try:
        measured = {name: ranks(tools, name) for name in CLASSES}
    except OSError as exc:                                   # the embedding model is not on this machine
        pytest.skip(f"the memory's embedding model cannot be loaded: {exc}")

    def first(name: str) -> int:
        return sum(rank == 1 for _, rank, _ in measured[name])

    def found(name: str) -> int:
        return sum(rank > 0 for _, rank, _ in measured[name])

    missing = {name: [q for q, rank, _ in rows if not rank] for name, rows in measured.items()}
    assert first("questions") >= FIRST and found("questions") >= FOUND, missing["questions"]
    assert first("questions_after") >= FIRST_AFTER and found("questions_after") >= FOUND_AFTER, missing["questions_after"]
    assert found("presets") == len(ASKED["presets"]) and found("others") == len(ASKED["others"]), (missing["presets"], missing["others"])




if __name__ == "__main__":
    tools = memory()
    for name in CLASSES:
        rows = ranks(tools, name)
        print(f"\n── {name}")
        for question, rank, found in rows:
            print(f"{rank or '-':>2}  {question[:62]:62s} {found[:4]}")
        print(f"   first {sum(r == 1 for _, r, _ in rows)}/{len(rows)}   found {sum(r > 0 for _, r, _ in rows)}/{len(rows)}")

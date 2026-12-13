"""The pack as a platform reads it: one config, no refusal, a catalogue that parses.

No Asymille, no HAPS, no network: what is asserted here is what `use_pack` and
the maintainer's loader rely on.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

PACK = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((PACK / "config.yaml").read_text(encoding="utf-8"))
LEAD = CONFIG["agents"][CONFIG["pool"]["entry_agent"]]


def test_a_platform_may_attach_it() -> None:
    registry = pytest.importorskip("pack_kit.registry")
    pack = registry.find_installed(PACK.name, PACK.parent)
    assert pack is not None and pack.refusal() is None and pack.foreign_native == ()
    assert pack.matches("fit") and pack.version == "0.1.0"
    # a head agent routes on the description: it must say what to call the pack FOR
    assert "Fits a model" in pack.description and "journal" in pack.description


def test_it_declares_what_it_runs_and_never_where() -> None:
    assert CONFIG["pack"]["applications"] == [{"name": "asymille", "mime_type": "application/x-asymille", "role": "compute"}]
    text = (PACK / "config.yaml").read_text(encoding="utf-8")
    assert "ebservice" not in text and "api_key" not in text and "http" not in text.split("agents:")[1]


def test_the_users_agent_leaves_no_sandbox_and_computes_nothing() -> None:
    tools = LEAD["tools"]
    assert set(tools["builtin"]) <= {"files", "search", "plan"}                       # no web, no shell, no code
    native = tools["native"]
    assert native[0]["file"] == "{module:memory_tools}" and native[0]["functions"] == ["query_memory"]      # pack-kit reads the memory as native[0]
    named = {entry.get("file") or entry.get("module") for entry in native}
    assert named == {"{module:memory_tools}", "pack_kit.outputs", "{here}/tools/jobs.py", "execution_kit.tools"}
    source = (PACK / "tools" / "jobs.py").read_text(encoding="utf-8")
    imports = {line.split()[1].split(".")[0] for line in source.splitlines() if line.startswith(("import ", "from "))}
    assert imports <= {"json", "re", "shutil", "pathlib", "typing"}                  # standard library: a host installs nothing for it


def test_both_configs_agree_on_the_memory() -> None:
    admin = (PACK / "config_admin.yaml").read_text(encoding="utf-8")
    assert native_env()["MEMORY_TRIPLET_MODE"] == "binary" and "MEMORY_TRIPLET_MODE: binary" in admin and "MEMORY_TRIPLET_MODE: nary" not in admin


def native_env() -> dict:
    return LEAD["tools"]["native"][0]["env"]


def test_the_catalogue_is_a_graph_under_the_schema() -> None:
    rdflib = pytest.importorskip("rdflib")
    schema, graph = rdflib.Graph(), rdflib.Graph()
    schema.parse(PACK / "ontology" / "schema.ttl")
    graph.parse(PACK / "data" / "asymille-catalogue.ttl")
    ns = "https://sciblocks.org/onto/pack/asymille#"
    classes = {str(s) for s in schema.subjects(rdflib.RDF.type, rdflib.OWL.Class)}
    declared = {str(s) for kind in (rdflib.OWL.ObjectProperty, rdflib.OWL.DatatypeProperty) for s in schema.subjects(rdflib.RDF.type, kind)}
    typed = {str(o) for o in graph.objects(None, rdflib.RDF.type)}
    used = {str(p) for p in graph.predicates() if str(p).startswith(ns)}
    assert typed <= classes and used <= declared, (typed - classes, used - declared)
    count = lambda cls: len(set(graph.subjects(rdflib.RDF.type, rdflib.URIRef(ns + cls))))       # noqa: E731
    assert count("FitFunction") == 55 and count("JournalPreset") == 28
    # every preset carries the reserve Asymille states of them
    assert len(set(graph.subjects(rdflib.URIRef(ns + "hasReserve"), None))) == 28
    # one node per function, which holds its parameters: a parameter is not a thing one asks for
    described = set(graph.subjects(rdflib.URIRef(ns + "hasDescription"), None))
    functions = set(graph.subjects(rdflib.RDF.type, rdflib.URIRef(ns + "FitFunction")))
    assert functions <= described and all(len(list(graph.objects(f, rdflib.URIRef(ns + "hasParameter")))) >= 1 for f in functions)
    # every property has a label in plain words: the loader reads "has description" by it
    labelled = {str(s) for s in schema.subjects(rdflib.RDFS.label, None)}
    assert declared <= labelled and "has description" in {str(o) for o in schema.objects(rdflib.URIRef(ns + "hasDescription"), rdflib.RDFS.label)}
    # the lines written by hand name functions that exist, and are stated apart from Asymille's words
    uses = yaml.safe_load((PACK / "data" / "function-uses.yaml").read_text(encoding="utf-8"))
    asked = {str(s).removeprefix(ns + "Function_") for s in graph.subjects(rdflib.URIRef(ns + "askedAs"), None)}
    assert set(uses) == asked and asked <= {str(f).removeprefix(ns + "Function_") for f in functions}
    # what a job cannot ask for is not in the memory: an agent would promise it
    labels = {str(o) for o in graph.objects(None, rdflib.RDFS.label)}
    assert "response" not in labels and "smooth_savgol" not in labels


def test_the_memory_shipped_holds_the_catalogue() -> None:
    """memory/asymille.db is versioned: it must be the reading of data/asymille-catalogue.ttl, whole and of this file."""
    import json
    import re
    import sqlite3

    catalogue = (PACK / "data" / "asymille-catalogue.ttl").read_text(encoding="utf-8")
    individuals = {"data/asymille-catalogue.ttl#" + name for name in re.findall(r"^asymille:(\S+) a asymille:", catalogue, flags=re.M)}
    db = sqlite3.connect(f"file:{PACK / 'memory' / 'asymille.db'}?mode=ro", uri=True)
    try:
        sources = {row[0] for row in db.execute("select source from memories")}
        state = dict(db.execute("select key, value from system_state"))
        triplets = db.execute("select count(*) from triplets").fetchone()[0]
        rejected = db.execute("select count(*) from dead_letters").fetchone()[0]
    finally:
        db.close()
    assert sources == individuals and len(sources) == 116
    assert triplets > 800 and rejected == 0
    assert state["ontology_triplet_mode"] == "binary" == native_env()["MEMORY_TRIPLET_MODE"]
    # the loader's own record of what it read: the same individuals, so a re-run changes nothing
    assert set(json.loads((PACK / "memory" / "ttl_state.json").read_text(encoding="utf-8"))) == individuals


@pytest.mark.skipif(not os.environ.get("ASYMILLE_HOME"), reason="needs ASYMILLE_HOME (a checkout of Asymille)")
def test_the_catalogue_is_what_the_registries_give() -> None:
    pytest.importorskip("lmfit")
    done = subprocess.run([sys.executable, str(PACK / "fetchers" / "build_catalogue.py"), "--check"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_skill_will_load() -> None:
    for path in sorted((PACK / "skills").glob("*/SKILL.md")):
        head = path.read_text(encoding="utf-8").split("---")[1]
        front = yaml.safe_load(head)
        assert front["name"] == path.parent.name and len(front["description"]) > 60, path


def test_a_head_agent_attaches_it_by_an_alias() -> None:
    """`use_pack`, as a platform's head agent calls it: the pack becomes delegate_to_asymille. No LLM is called."""
    pytest.importorskip("agent_slapsci")
    import asyncio
    import json
    import tempfile
    from unittest.mock import MagicMock, patch

    from pack_kit.runtime import pool_context
    from pack_kit.tools import use_pack

    async def attach() -> tuple[dict, set[str], set[str]]:
        from agent_slapsci.pool import AgentPool

        head = Path(tempfile.mkdtemp()) / "head.yaml"
        head.write_text('agents:\n  head:\n    provider: anthropic\n    model: claude-haiku-4-5\n    system_prompt: "head"\n    tools:\n      builtin: [files_read]\n'
                        "pool:\n  entry_agent: head\n  max_depth: 3\n")
        with patch("agent_slapsci.agent.get_llm_provider", return_value=MagicMock()):
            pool = await AgentPool.from_config(head)
            with pool_context(pool):
                said = json.loads(await use_pack("fit"))
            mine = set(pool.entry_agent._registry.get_tool_names())
            theirs = set(pool.get_agent("asymille")._registry.get_tool_names())
        pool.close()
        return said, mine, theirs

    before = os.environ.get("PACK_KIT_PACKS_ROOT")
    os.environ["PACK_KIT_PACKS_ROOT"] = str(PACK.parent)
    try:
        said, mine, theirs = asyncio.run(attach())
    finally:
        if before is None:
            os.environ.pop("PACK_KIT_PACKS_ROOT", None)
        else:
            os.environ["PACK_KIT_PACKS_ROOT"] = before
    assert said["status"] == "connected" and said["tool"] == "delegate_to_asymille" and "delegate_to_asymille" in mine
    # the pack's own agent: what it holds, and what it must not
    assert {"query_memory", "prepare_job", "read_result", "run_applications", "run_submit", "run_result", "run_cancel", "declare_file", "read_skill"} <= theirs
    assert not {"run_command", "fetch_url", "crawl_site", "execute_python", "add_text"} & theirs

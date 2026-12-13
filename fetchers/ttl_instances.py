"""Fill this pack's memory from an ALREADY INSTANTIATED Turtle file. No LLM.

    python fetchers/ttl_instances.py --list      the individuals the file holds, by class
    python fetchers/ttl_instances.py --dry-run   show what would be written, touch nothing
    python fetchers/ttl_instances.py             load data/<your>.ttl into the pack's memory

Why this is not a `fetcher:` in sources.yaml
--------------------------------------------
`pack_kit.learn` is a pipeline that ENDS in `add_text`, and `add_text` is an LLM
extraction: it reads prose and proposes triplets, which are then validated
against the ontology. Every hook the pipeline offers a pack — `fetcher:`,
`preprocess:`, `postprocess:` — sits on one side or the other of that call, and
none of them can replace it. `preprocess:` avoids the per-page SUMMARY call, not
the extraction.

That call is exactly what this source does not need. An instantiated `.ttl` is
not prose ABOUT your subject: it IS the graph, written under the very schema in
`ontology/schema.ttl`, with the IRIs, the types and the units already decided.
Asking a model to read it back out of Turtle costs one call per individual — 140
of them on the pack this was written for — to reconstruct, approximately and
only approximately, facts the file already states exactly. A default of `1.5`
re-read as `1.5 arcsec`, a label "uvmin" attached to the wrong section, a
`hasNoDefault true` summarised as "no default value is needed": every one of
those is a plausible paraphrase and a wrong fact, and the graph would carry it
with no way to tell.

So the reading is done here, in Python, against the same tables `add_text`
writes: `memories`, `triplets`, `triplet_sources`, `node_embeddings`. What the
pack's agents then query is indistinguishable from an ingested graph, minus the
paraphrase. The only model that runs is the local sentence-transformer that
embeds node labels and memory summaries — no API call, no key, no cost.

Which is why it is **not** declared in sources.yaml, and why `./learn.sh` never
runs it. It is a command you run yourself, once the file is in the pack, and
again whenever it changes. `python -m pack_kit.examples --web` lists it and says
so, rather than letting it be declared as a source that would fail on the first
run.

`sources.yaml` stays for what genuinely is prose: documentation pages, a
tutorial, a paper. Those go through `./learn.sh` as usual, and the two fill the
same memory side by side.

What it writes, and what decides it
-----------------------------------
The loader is driven by `ontology/schema.ttl`, never by a list of property names
baked in here — which is what makes it yours rather than its first pack's. For
every subject of the instance file whose `rdf:type` is one of the schema's
classes:

  - one MEMORY, whose text is that individual rendered as readable lines. It is
    what a reader sees when the graph is not enough, and what the semantic
    search over memories ranks;
  - one TRIPLET per statement whose predicate the schema declares. A predicate
    the schema does not declare (`rdfs:label`, `rdfs:comment`, `rdf:type`) is
    not a fact of this graph: it goes into the memory text and nowhere else.

Add a property to `ontology/schema.ttl` and to the instance file, re-run, and it
lands. Nothing here needs to hear about it.

Two choices worth knowing about
-------------------------------
**A parameter's node label is qualified — `image.cellsize`, not `cellsize`.**
`rdfs:label` in the instance file is the bare key name, and the schema says why:
"the same label may occur in several sections (e.g. robust, uvmin), the IRI is
what disambiguates them". The IRI does — for SQL. It does not for the two places
a label is all there is: the vector index that picks entry nodes for a question,
and the subgraph serialised into a prompt, where two stanzas headed "• uvmin"
are two facts the reader cannot tell apart. The bare name is kept in the memory
text, so a question asking for "uvmin" still finds it.

**A literal object is stored with an EMPTY `object_uri`**, its value in
`object_label` — the shape `aom_ingest.db.FACT_KEY` expects. Minting a URI for
the value `1.5` would make every parameter defaulting to 1.5 share a node, and
the graph would answer "cellsize is 1.5, and so is …" with a list of unrelated
parameters hanging off it.

Re-running replaces
-------------------
Each individual is one source label (`data/graph.ttl#image_cellsize`), so
re-running purges that individual's previous reading before writing the new one
— the same rule `learn.sh` follows for a page. An individual that has vanished
from the file keeps its memory: it was not read, so it is not replaced. Use
`--prune` to drop those too.

What to change for your pack
----------------------------
Nothing, to try it: drop your instantiated graph in `data/`, run `--dry-run`,
and read what it proposes. Two constants below are the ones that carry a
convention rather than a rule, and they are where a different ontology parts
company with this one:

- `QUALIFYING_PREDICATES` — which relation means "is part of", used to qualify a
  node's label. `("belongs to",)` here; `("part of",)` or `("in section",)`
  elsewhere. An individual reached by none of them keeps its bare label, which
  is the right answer for the things that contain rather than are contained.
- `_importance` — which property makes an individual matter more than its
  peers. `is mandatory` here. Importance orders retrieval ties; it is not a
  quality score, and a pack with no such property should leave every memory at
  the middle rather than invent a spread.

Both are read by LABEL, as `ontology/schema.ttl` spells it — "belongs to" for
`belongsToSection` — because that is the form `OntologyManager` hands back and
the form the triplets carry.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parent.parent
STATE = PACK / "memory" / "ttl_state.json"

#: Where the instantiated graph lives, inside the pack. A pack that points
#: outside itself stops being a directory you can hand to a colleague.
DATA = PACK / "data"


def default_ttl() -> Path:
    """The instance file to read when `--ttl` says nothing.

    Found rather than named: a pack has one instantiated graph far more often
    than several, and making the maintainer spell its name in a constant here
    is one edit between copying this file and seeing it work. With several, it
    refuses and lists them — picking the alphabetically first would be a guess
    that loads the wrong graph and says nothing.

    The pack's own ontology is not a candidate: `ontology/schema.ttl` is the
    schema these individuals are read UNDER, and reading it as instances would
    find no individual at all.
    """
    found = sorted(p for p in DATA.glob("*.ttl") if p.is_file())
    if len(found) == 1:
        return found[0]
    if not found:
        raise SystemExit(
            f"No .ttl in {DATA}. Put your instantiated graph there, or name it "
            f"with --ttl."
        )
    raise SystemExit(
        f"{len(found)} .ttl files in {DATA} — name the one to read with --ttl:\n  "
        + "\n  ".join(p.name for p in found)
    )


#: Predicate labels whose object QUALIFIES the subject's own label —
#: `image` + `cellsize` becomes the node `image.cellsize`. A convention on the
#: label, not an inference from the schema: `belongsToSection`, `hasUnit` and
#: `hasDataType` are all functional object properties, and only the first one
#: names the thing the parameter is part of. Widen this tuple if the ontology
#: grows another containment relation; an individual reached by none of them
#: keeps its bare `rdfs:label`, which is the behaviour for sections and units.
QUALIFYING_PREDICATES = ("belongs to",)


# ---------------------------------------------------------------------------
# Where the memory is — asked of config.yaml, never spelled twice
# ---------------------------------------------------------------------------


def _memory_env() -> dict[str, str]:
    """MEMORY_DB / MEMORY_ONTOLOGY as the pack's own config.yaml declares them.

    Same rule as `pack_kit.learn._memory_entry`, and for the same reason: this
    loader must write into exactly the database the agents will read, and the
    one place that says where it is is the `env:` block of the memory tool.
    A second copy of that path here is a pack answering from a database nobody
    filled.
    """
    import yaml

    config = yaml.safe_load((PACK / "config.yaml").read_text(encoding="utf-8")) or {}
    for agent in (config.get("agents") or {}).values():
        for entry in ((agent.get("tools") or {}).get("native") or []):
            env = entry.get("env") or {}
            if env.get("MEMORY_DB"):
                return {k: str(v).replace("{here}", str(PACK)) for k, v in env.items()}
    raise SystemExit(
        f"No memory tool with a MEMORY_DB env found in {PACK / 'config.yaml'}. "
        f"This loader takes the database location from there rather than "
        f"duplicating it."
    )


def _load_by_path(path: Path):
    """Import *path* under a private name, so nothing here becomes a singleton."""
    spec = importlib.util.spec_from_file_location(f"packkit_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _import_memory_tools():
    """aom_ingest's memory_tools, for `purge_source` and nothing else.

    The purge is reused rather than reimplemented here: it withdraws a memory's
    facts through `forget_memories`, which keeps a fact another source also
    states — a foreign-key cascade would take it instead, because the fact's
    first source is the memory being deleted.

    The name is resolved and then CHECKED, which is not paranoia. In this
    pack's own venv, `tools_for_agent` installs a `memory_tools/` PACKAGE whose
    `__init__.py` is empty, and a package shadows a module of the same name: on
    that machine `import memory_tools` succeeds and carries no function at all.
    That is the same shadow config.yaml's `{module:memory_tools}` walks into —
    hence the message below naming it, rather than an AttributeError six frames
    down saying a module has no attribute.
    """
    candidates: list[Path] = []
    spec = importlib.util.find_spec("memory_tools")
    if spec is not None and spec.origin and spec.origin != "namespace":
        candidates.append(Path(spec.origin))
    # The file aom-ingest itself installs, beside the package this loader
    # already depends on — reached without the name that may be shadowed.
    package = importlib.util.find_spec("aom_ingest")
    if package is not None and package.origin:
        candidates.append(Path(package.origin).parent.parent / "memory_tools.py")

    for path in candidates:
        if not path.exists():
            continue
        module = _load_by_path(path)
        if hasattr(module, "purge_source"):
            return module

    raise SystemExit(
        "aom_ingest's memory_tools (the one with purge_source) is not "
        "reachable from this Python.\n"
        f"  tried: {', '.join(str(p) for p in candidates) or '(nothing found)'}\n"
        "If `import memory_tools` resolves to a PACKAGE directory, something "
        "else — tools_for_agent ships one — is shadowing the module, and this "
        "pack's config.yaml `{module:memory_tools}` is reading that shadow too."
    )


# ---------------------------------------------------------------------------
# Reading the instance file, under the schema
# ---------------------------------------------------------------------------


def _literal_text(graph, node) -> str:
    """A literal object as the graph should carry it, lists included.

    `rdf:List` is rendered rather than walked into triplets: a default of
    ``( 15 10 10 5 )`` is ONE value of ONE parameter — the solution intervals of
    its four self-calibration cycles, in order. Exploded into four facts it
    becomes four unordered values and the parameter no longer has a default at
    all. Kept as `[15, 10, 10, 5]` it stays readable, and it stays one fact.
    """
    from rdflib import RDF, BNode, Literal

    if isinstance(node, Literal):
        return str(node)
    if isinstance(node, BNode):
        items, seen = [], set()
        while node and node != RDF.nil and node not in seen:
            seen.add(node)                       # a malformed list cannot loop here
            first = graph.value(node, RDF.first)
            if first is not None:
                items.append(str(first))
            node = graph.value(node, RDF.rest)
        return "[" + ", ".join(items) + "]"
    return str(node)


def _label(graph, node, fallback: str = "") -> str:
    from rdflib import RDFS

    value = graph.value(node, RDFS.label)
    if value is not None:
        return str(value)
    return fallback or str(node).rsplit("#", 1)[-1].rsplit("/", 1)[-1]


class Schema:
    """The pack's own ontology, as the two things this loader asks of it."""

    def __init__(self, path: Path):
        from aom_ingest.ontology import OntologyManager

        self.path = path
        self.manager = OntologyManager(path)
        #: class IRI -> label ("https://…/Parameter" -> "Parameter")
        self.classes = dict(self.manager.valid_classes)
        #: predicate IRI -> label ("https://…/hasUnit" -> "has unit")
        self.predicates = {
            uri: info["label"] for uri, info in self.manager.valid_predicates.items()
        }

    def class_of(self, graph, node) -> str | None:
        """The schema class *node* is an instance of, by label; None if it is not."""
        from rdflib import RDF

        for cls in graph.objects(node, RDF.type):
            label = self.classes.get(str(cls))
            if label:
                return label
        return None


class Individual:
    """One subject of the instance file: its memory text and its triplets.

    Built once and used three times — printed by `--list`, hashed for change
    detection, written by `load`. Holding the rendering and the triplets on one
    object is what keeps them from drifting apart: the text a maintainer reads
    in `serve.sh` says the same thing as the facts the agents query.
    """

    def __init__(self, graph, schema: Schema, node, cls: str):
        from rdflib import Literal, RDFS, URIRef

        self.uri = str(node)
        self.cls = cls
        self.name = _label(graph, node)
        self.comment = str(graph.value(node, RDFS.comment) or "")

        # (predicate label, object, object class) sorted by predicate label, so
        # two runs — and two individuals of the same class — render alike. An
        # object class of "" means a literal.
        self.statements: list[tuple[str, object, str]] = []
        for pred_uri, pred_label in sorted(schema.predicates.items(), key=lambda kv: kv[1]):
            for obj in graph.objects(node, URIRef(pred_uri)):
                obj_cls = "" if isinstance(obj, Literal) else (schema.class_of(graph, obj) or "")
                self.statements.append((pred_label, obj, obj_cls))

        self._graph = graph
        self.label = self._node_label(graph)

    # -- naming ------------------------------------------------------------

    def _node_label(self, graph) -> str:
        """The label this individual is known by in the graph and in the index.

        Qualified by the individual it belongs to when one of
        QUALIFYING_PREDICATES names it — a parameter by its section, so that
        `solutions.uvmin` and `image.uvmin` are two readable nodes and not one
        ambiguous word.
        """
        for pred_label, obj, obj_cls in self.statements:
            if obj_cls and pred_label.startswith(QUALIFYING_PREDICATES):
                return f"{_label(graph, obj)}.{self.name}"
        return self.name

    # -- what goes into the memory ----------------------------------------

    def summary(self) -> str:
        """One line, which is what a search result shows and a prompt quotes."""
        described = next(
            (str(o) for p, o, c in self.statements if p == "has description"), ""
        )
        head = f"{self.label} — {self.cls}"
        return f"{head}: {described}" if described else (f"{head}. {self.comment}".strip())

    def embedding_text(self) -> str:
        """What this node's vector is built from — see `embed_node` in `load`."""
        described = next(
            (str(o) for p, o, c in self.statements if p == "has description"), ""
        )
        return f"{self.label} — {described or self.comment}".strip(" —")

    def text(self) -> str:
        """The individual rendered as lines, for a reader and for the index.

        Deliberately verbose where the graph is terse: the bare key name is
        repeated here even though `label` is qualified, because a question that
        says "cellsize" and nothing else must still reach this memory.
        """
        lines = [
            # The pack's own name, not a subject spelled here: this file is
            # copied into packs that know nothing about the one it came from,
            # and a memory reading "of the DDF Pipeline" in another pack is a
            # provenance that lies.
            f"{self.cls} \"{self.name}\" of {PACK.name}.",
            f"  qualified name : {self.label}",
            f"  IRI            : {self.uri}",
        ]
        if self.comment:
            lines.append(f"  note           : {self.comment}")
        for pred_label, obj, obj_cls in self.statements:
            if obj_cls:
                value = f"{_label(self._graph, obj)} ({obj_cls})"
            else:
                value = _literal_text(self._graph, obj)
            lines.append(f"  {pred_label:15s}: {value}")
        return "\n".join(lines)

    def triplets(self) -> list[dict]:
        """One dict per statement, in the shape `store_triplets` writes.

        A literal keeps `object_uri` empty — see the module docstring — and its
        value in `object_label`, which is the half of the unique key that tells
        two values of one property apart.
        """
        out = []
        for pred_label, obj, obj_cls in self.statements:
            if obj_cls:
                out.append({
                    "subject_uri": self.uri, "subject_label": self.label,
                    "subject_class": self.cls, "predicate": pred_label,
                    "object_uri": str(obj), "object_label": _label(self._graph, obj),
                    "object_class": obj_cls,
                })
            else:
                out.append({
                    "subject_uri": self.uri, "subject_label": self.label,
                    "subject_class": self.cls, "predicate": pred_label,
                    "object_uri": "", "object_label": _literal_text(self._graph, obj),
                    "object_class": "",
                })
        return out

    def digest(self) -> str:
        return hashlib.sha256(self.text().encode("utf-8")).hexdigest()


def read_individuals(ttl: Path, schema: Schema) -> list[Individual]:
    """Every subject of *ttl* that the schema recognises as one of its classes.

    What this leaves out is as deliberate as what it keeps: the instance file
    repeats the TBox at its top (`owl:Class`, `owl:ObjectProperty`, the
    `owl:Ontology` node), and none of those is an individual. They are excluded
    by the same test that includes the rest — is this subject's `rdf:type` a
    class the schema declares — rather than by a list of things to skip.
    """
    from rdflib import RDF, Graph

    graph = Graph()
    graph.parse(str(ttl), format="turtle")

    found: list[Individual] = []
    for node in sorted(set(graph.subjects(RDF.type, None)), key=str):
        cls = schema.class_of(graph, node)
        if cls is None:
            continue
        found.append(Individual(graph, schema, node, cls))
    return found


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _source_label(ttl: Path, individual: Individual) -> str:
    """The provenance string a memory carries, and `purge_source`'s key.

    Relative to the pack, like BGE_pack's articles: it becomes the `source`
    column of every memory this individual produces, and must survive the pack
    being moved or handed over. An absolute path would not.
    """
    local = individual.uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
    path = ttl.relative_to(PACK).as_posix() if ttl.is_relative_to(PACK) else ttl.name
    return f"{path}#{local}"


def _record_schema(db: str, schema: Schema, triplet_mode: str) -> str:
    """Label the base with the schema its triplets were written under.

    `MemoryAgent` does this on every start; a base filled by this loader and
    never opened by an agent would otherwise stay undescribed — and the web UI,
    which reads the recorded ontology rather than the config, would show it as
    a base with no vocabulary.
    """
    from aom_ingest.db import record_ontology

    result = record_ontology(
        db,
        schema.path.read_text(encoding="utf-8"),
        source=str(schema.path.resolve()),
        schema_key=hashlib.sha256(
            "\n".join(sorted(schema.classes) + sorted(schema.predicates)).encode("utf-8")
        ).hexdigest(),
        classes=sorted(schema.classes.values()),
        predicates=sorted(schema.predicates.values()),
        triplet_mode=triplet_mode,
        on_divergence="record",
    )
    return str(result.get("status", "?"))


def load(
    ttl: Path | str | None = None,
    *,
    db: str | None = None,
    force: bool = False,
    prune: bool = False,
    dry_run: bool = False,
) -> dict:
    """Load *ttl* into the pack's memory. Returns what it did.

    `force` re-reads individuals whose rendering has not changed since the last
    run; `prune` drops the memories of individuals no longer in the file.
    """
    from aom_ingest.db import (store_dead_letter, store_memory,
                                 store_node_embedding, store_triplets)
    from aom_ingest.embeddings import embed_document, to_bytes
    from aom_ingest.memory_index import index_memories
    from aom_ingest.validation import TripletValidator

    env = _memory_env()
    os.environ.update(env)              # before memory_tools captures it, as agent-slapsci does
    db = db or env["MEMORY_DB"]
    ttl = Path(ttl) if ttl else default_ttl()
    if not ttl.exists():
        raise SystemExit(f"instance file not found: {ttl}")

    schema = Schema(Path(env.get("MEMORY_ONTOLOGY") or PACK / "ontology" / "schema.ttl"))
    individuals = read_individuals(ttl, schema)
    validator = TripletValidator(schema.manager)

    report = {
        "ttl": str(ttl), "db": db, "individuals": len(individuals),
        "written": 0, "unchanged": 0, "replaced": 0, "triplets": 0,
        "rejected": 0, "pruned": 0,
    }

    print(f"pack       : {PACK.name}")
    print(f"instances  : {ttl}  ({len(individuals)} individual(s))")
    print(f"schema     : {schema.path}  "
          f"({len(schema.classes)} classes, {len(schema.predicates)} predicates)")
    print(f"memory     : {db}")

    if dry_run:
        for ind in individuals:
            triplets = ind.triplets()
            print(f"\n── {_source_label(ttl, ind)}")
            print("    " + "\n    ".join(ind.text().splitlines()))
            print(f"    → {len(triplets)} triplet(s)")
            report["triplets"] += len(triplets)
        print(f"\n[dry run] nothing written. "
              f"{len(individuals)} memories and {report['triplets']} triplets would be.")
        return report

    Path(db).parent.mkdir(parents=True, exist_ok=True)
    memory_tools = _import_memory_tools()
    # The mode comes from config.yaml like everything else. It changes nothing
    # this loader does — the shape of these facts is decided by the schema, not
    # by an extractor — but the base's record must say what the base was filled
    # under, or the next tool to open it reads a mode nobody used.
    mode = env.get("MEMORY_TRIPLET_MODE", "")
    print(f"ontology   : recorded in the base ({_record_schema(db, schema, mode)})")

    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}

    # A node's vector is built from its DESCRIPTION, its stored label is not.
    #
    # `find_entry_nodes` picks where a question enters the graph by cosine
    # similarity against these vectors alone, and a parameter's label is a
    # config key — `uvmin`, `HMPsize`, `fpack_q`. Measured on this file, over
    # its 137 nodes, with "Which minimum baseline length is used in
    # self-calibration?": embedding the label alone ranks the answer,
    # `solutions.uvmin`, **106th** of 137, behind every parameter of the
    # `offsets` section. Embedding "solutions.uvmin — Minimum baseline length to
    # use in self-calibration (km)" ranks it **1st**. The text the ontology
    # already carries in `hasDescription` is the only thing here that speaks the
    # language a question is asked in.
    #
    # The label column keeps the terse name: it is what the serialised subgraph
    # prints, and a stanza headed by a full sentence would be unreadable.
    # Nothing requires the two to match — the vector ranks, the label shows.
    descriptions = {ind.uri: ind.embedding_text() for ind in individuals}
    embedded: set[str] = set()

    def embed_node(uri: str, label: str) -> None:
        """Once per URI per run: a section named by forty parameters is one vector."""
        if not uri or uri in embedded:
            return
        embedded.add(uri)
        store_node_embedding(
            db, uri, label, to_bytes(embed_document(descriptions.get(uri) or label))
        )

    seen: set[str] = set()
    for ind in individuals:
        label = _source_label(ttl, ind)
        seen.add(label)
        digest = ind.digest()

        # Unchanged AND already present. The second half matters: a digest
        # recorded for an individual whose write then failed, or whose memory
        # was purged since, would otherwise skip it forever.
        if not force and state.get(label) == digest and _in_memory(db, label):
            report["unchanged"] += 1
            continue

        # Purge first, write second — the order always-on-memory prescribes.
        # Re-writing without it leaves the old and the new value of a default
        # asserted side by side, and nothing flags the contradiction.
        answer = str(memory_tools.purge_source(label, db_path=db))
        if "no memory found" not in answer:
            report["replaced"] += 1

        triplets = ind.triplets()
        accepted, corrected, dead = validator.validate(triplets)
        valid = accepted + corrected

        memory = store_memory(
            db,
            raw_text=ind.text(),
            summary=ind.summary(),
            entities=sorted({ind.label} | {t["object_label"] for t in valid if t["object_uri"]}),
            topics=sorted({t["predicate"] for t in valid}),
            importance=_importance(ind),
            source=label,
        )
        store_triplets(db, memory["memory_id"], valid)
        for t in valid:
            embed_node(t["subject_uri"], t["subject_label"])
            embed_node(t["object_uri"], t["object_label"])

        for t in dead:
            reason = t.pop("rejection_reason", "unknown")
            store_dead_letter(db, memory["memory_id"], t, reason)
            report["rejected"] += 1

        state[label] = digest
        report["written"] += 1
        report["triplets"] += len(valid)
        print(f"    {label:52s} {len(valid):2d} triplet(s)"
              + (f"  {len(dead)} REJECTED" if dead else ""))

    if prune:
        for label in _sources_from(db, ttl):
            if label in seen:
                continue
            memory_tools.purge_source(label, db_path=db)
            state.pop(label, None)
            report["pruned"] += 1
            print(f"    [pruned] {label}")

    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    except OSError as e:          # losing the state costs a re-read, never a wrong skip
        print(f"warning: could not write {STATE}: {e}")

    # Memory embeddings, in one batch at the end. `query_memory` indexes lazily
    # on its first search otherwise, and that backfill lands in the latency of
    # whoever asked the first question.
    indexed = index_memories(db)
    print(f"\nindexed    : {indexed.get('indexed', 0)} memory(ies), "
          f"{len(embedded)} node vector(s)")
    return report


def _importance(individual: Individual) -> float:
    """What a memory is worth, from the file rather than from a model.

    A mandatory parameter is the one a user cannot avoid meeting, so it outranks
    the rest. Everything else sits at the middle: importance orders retrieval
    ties, it is not a quality score, and inventing a spread here would order
    them by nothing.
    """
    for pred, obj, cls in individual.statements:
        if pred == "is mandatory" and str(obj).lower() == "true":
            return 0.8
    return 0.5


def _in_memory(db: str, label: str) -> bool:
    """Whether the base already holds a memory from source *label*."""
    import sqlite3

    if not db or not Path(db).exists():
        return False
    try:
        con = sqlite3.connect(db)
        try:
            row = con.execute(
                "SELECT 1 FROM memories WHERE source = ? LIMIT 1", (label,)
            ).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return False
    return row is not None


def _sources_from(db: str, ttl: Path) -> list[str]:
    """Every source label in the base that this instance file is responsible for."""
    import sqlite3

    if not Path(db).exists():
        return []
    path = ttl.relative_to(PACK).as_posix() if ttl.is_relative_to(PACK) else ttl.name
    con = sqlite3.connect(db)
    try:
        return [r[0] for r in con.execute(
            "SELECT DISTINCT source FROM memories WHERE source LIKE ?", (f"{path}#%",))]
    finally:
        con.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _check_python() -> None:
    """Refuse early, in a sentence, when this Python cannot do the work.

    `rdflib` reads the Turtle and `aom_ingest` holds the ontology manager,
    the validator and the writes; both arrive with always-on-memory, which is
    pack-kit's `[maintainer]` extra. Run under a bare `python` — the one a
    shell picks, not the one the pack runs under — the first of them fails
    eleven frames down as `ModuleNotFoundError`, which names the symptom and
    not the cause. This is the same mix-up the pack launchers were written to
    end; the loader has no launcher, so it says so itself.
    """
    missing = [m for m in ("rdflib", "aom_ingest")
               if importlib.util.find_spec(m) is None]
    if not missing:
        return
    raise SystemExit(
        f"{', '.join(missing)} not importable from {sys.executable}.\n"
        f"This loader writes the memory directly, so it needs always-on-memory "
        f"— pack-kit's [maintainer] extra — in the Python that runs it.\n"
        f"Use the interpreter your pack runs under: the one $PACK_KIT_PYTHON "
        f"names, the activated venv, or the one `python -m pack_kit.examples` "
        f"works with."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ttl_instances.py",
        description="Load an instantiated Turtle file into this pack's memory, "
                    "without any LLM call.",
    )
    # No default computed here: `default_ttl()` refuses when data/ holds none or
    # several, and that refusal must reach the maintainer as its own sentence —
    # not as argparse's help line for a path that does not exist.
    parser.add_argument("--ttl", help="the instance file (default: the one .ttl in data/)")
    parser.add_argument("--db", help="override the memory database (default: config.yaml's)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would be written and touch nothing")
    parser.add_argument("--list", action="store_true", dest="list_only",
                        help="the individuals the file holds, by class")
    parser.add_argument("--force", action="store_true",
                        help="re-read individuals unchanged since the last run")
    parser.add_argument("--prune", action="store_true",
                        help="also drop memories of individuals no longer in the file")
    args = parser.parse_args(argv)
    # After parsing, so that `--help` still answers on any Python.
    _check_python()

    if args.list_only:
        env = _memory_env()
        schema = Schema(Path(env.get("MEMORY_ONTOLOGY") or PACK / "ontology" / "schema.ttl"))
        by_class: dict[str, list[str]] = {}
        for ind in read_individuals(Path(args.ttl) if args.ttl else default_ttl(), schema):
            by_class.setdefault(ind.cls, []).append(ind.label)
        for cls, labels in sorted(by_class.items()):
            print(f"{cls:12s} {len(labels):3d}   {', '.join(sorted(labels)[:6])}"
                  + (" …" if len(labels) > 6 else ""))
        return 0

    report = load(args.ttl, db=args.db, force=args.force,
                  prune=args.prune, dry_run=args.dry_run)
    if args.dry_run:
        return 0

    print("─" * 68)
    print(f"written {report['written']}  unchanged {report['unchanged']}  "
          f"replaced {report['replaced']}  triplets {report['triplets']}  "
          f"rejected {report['rejected']}  pruned {report['pruned']}")

    # Non-zero when nothing landed AND nothing was already there: a run that
    # wrote nothing because the file had not moved is a success, a run that
    # wrote nothing because the file was empty is not, and they must not look
    # the same to a caller.
    if not report["written"] and not report["unchanged"]:
        print("\n⚠ Nothing was loaded. The instance file holds no individual of "
              "any class this pack's ontology/schema.ttl declares.", file=sys.stderr)
        return 1
    if report["rejected"]:
        print(f"\n{report['rejected']} rejected triplet(s) in dead_letters: the "
              f"ontology did not cover them. Inspect them before widening it — "
              f"they are the signal it is too narrow.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

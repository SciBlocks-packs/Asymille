"""Write data/asymille-catalogue.ttl from Asymille's own registries. No LLM.

    ASYMILLE_HOME=/path/to/asymille python fetchers/build_catalogue.py           rewrite the file
    ASYMILLE_HOME=/path/to/asymille python fetchers/build_catalogue.py --check   exit 1 if it would change

What the catalogue holds is what `asymille/functions.py`, `fitting.py`,
`figures.py` and `journals.py` DESCRIBE of themselves — the same descriptions
Asymille's page draws its lists and forms from (`GET …/catalogue`). Nothing is
written here by hand: a label, a default, a bound, a width in millimetres is
read from the registry, and every example of a component (`writtenAs`) is a
line Asymille wrote (`models.write`) and read back (`models.parse`).

**A function is ONE node, and holds everything of it.** Its parameters and
the quantities a fit derives are statements of the function (`hasParameter`,
`alsoGives`), not nodes of their own. They were nodes at first: 192 parameters
and 42 derived quantities beside 55 functions, each with a vector. A question
about a curve then brought back the parameters of five functions before any
function, and the answer was cut at its budget with the right function left
out. A parameter is not a join point — no two functions share one — so it is a
value of its function, and a function found is a function one can write.

**The description of a function is what it is found by.** A question reaches
the memory as "an asymmetric peak", never as `split_gaussian`, and the loader
builds each node's vector from its `hasDescription`. So a function's
description is what the registry says it IS, and nothing else: its label
("Exponentially modified Gaussian") and its note ("A Gaussian convolved with a
one-sided exponential decay: chromatography, time-resolved signals"). Composed,
not written: a function that is hard to find is a function whose registry entry
says too little, and the place to say more is its `note` in Asymille.

**One file is written by hand**: data/function-uses.yaml, a line per function
the registry describes by its equation alone, saying what it is asked as ("a
bell curve", "the charging of a capacitor"). Each line joins the description
and is also stated apart (`askedAs`), so the memory tells Asymille's words from
the pack's. tests/data/questions.json measures all of it.

Then `python fetchers/ttl_instances.py` loads the file into the pack's memory,
under ontology/schema.ttl, again without a model.

Two things are left out, because a job cannot ask for them (DESIGN.md §4):
the operations of `asymille/analysis.py`, and the instrument response, which
needs a column of the measured response. An agent that read them in its memory
would promise them.

Run it again whenever the application moves to another commit of Asymille:
the catalogue must describe the code that is served. The header of the file
says which it was read from. Needs: Asymille's engine libraries (the
`application` group of pyproject.toml).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parent.parent
TARGET = PACK / "data" / "asymille-catalogue.ttl"
PREFIX = "https://sciblocks.org/onto/pack/asymille#"


def lit(text: object) -> str:
    """A Turtle string. JSON's escapes are Turtle's."""
    return json.dumps(str(text), ensure_ascii=False)


def num(value: float) -> str:
    """A number as Turtle writes one: a whole number bare, any other as a double."""
    value = float(value)
    return str(int(value)) if value.is_integer() and abs(value) < 1e15 else f"{value:.12g}" + ("" if "e" in f"{value:.12g}" else "e0")


def iri(kind: str, *parts: str) -> str:
    return "asymille:" + "_".join([kind] + [re.sub(r"[^A-Za-z0-9]+", "_", p).strip("_") for p in parts])


def stanza(subject: str, cls: str, label: str, statements: list[tuple[str, str]], comment: str = "") -> str:
    lines = [f"{subject} a asymille:{cls}", f"    rdfs:label {lit(label)}"]
    if comment:
        lines.append(f"    rdfs:comment {lit(comment)}")
    lines += [f"    asymille:{predicate} {value}" for predicate, value in statements]
    return " ;\n".join(lines) + " .\n"


USES = PACK / "data" / "function-uses.yaml"


def sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def uses(names: set[str]) -> dict[str, str]:
    """data/function-uses.yaml: what a function is asked as, where the registry does not say. By hand; see its header."""
    import yaml

    written = yaml.safe_load(USES.read_text(encoding="utf-8")) or {}
    unknown = sorted(set(written) - names)
    if unknown:
        raise SystemExit(f"{USES.relative_to(PACK)} names {', '.join(unknown)}: not a function of this Asymille. Delete the line, or correct the name.")
    return {name: " ".join(str(text).split()) for name, text in written.items()}


def describe(f: dict, asked_as: str = "") -> str:
    """What a function is: the registry's label and note, then how it is asked for. What a question is compared with.

    SHORT, on purpose. The first version also listed the kind, the family and the meaning of every
    parameter: a question nearly word for word in the description of `linear` then scored 0.31 against
    it and 0.66 against the bare family name "Peaks". A vector is an average of its text, and a short
    question is closest to a short text. Parameters are stated beside (`hasParameter`), not in here."""
    parts = [sentence(f["label"])]
    if f["note"]:
        parts.append(sentence(f["note"]))
    if asked_as:
        parts.append(sentence(asked_as))
    return " ".join(parts)


def parameter(p: dict) -> str:
    """One parameter of a function, whole: name, meaning, default, bounds, how the equation writes it."""
    bounds = [f"at least {num(p['min'])}"] if p["min"] is not None else []
    bounds += [f"at most {num(p['max'])}"] if p["max"] is not None else []
    return f"{p['name']}: {p['label']}. Default {num(p['default'])}" + "".join(", " + b for b in bounds) + f". Written {p['symbol']} in the equation."


def commit(home: Path) -> str:
    try:
        said = subprocess.run(["git", "-C", str(home), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return said.stdout.strip() if said.returncode == 0 and said.stdout.strip() else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def build(home: Path) -> str:
    sys.path.insert(0, str(home))
    from asymille import __version__, figures, fitting, functions, journals, models
    from asymille.expressions import FUNCTIONS

    out = [f"# Generated by fetchers/build_catalogue.py - do not edit.\n# Read from: Asymille {__version__}, commit {commit(home)}.\n"
           f"# Schema: ontology/schema.ttl. Loaded by fetchers/ttl_instances.py, with no LLM.\n",
           f"@prefix asymille: <{PREFIX}> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"]

    described = [f for f in functions.described() if f["kind"] != "response"]
    for family in functions.FAMILIES:
        if any(f["family"] == family for f in described):
            out.append(stanza(iri("Family", family), "Family", family, []))
    asked = uses({f["name"] for f in described})
    for f in described:
        line = models.write(models.parse("f1:" + f["name"]))
        said = [("hasDescription", lit(describe(f, asked.get(f["name"], "")))), ("inFamily", iri("Family", f["family"])), ("hasKind", lit(f["kind"])), ("hasEquation", lit(f["plain"])),
                ("writtenAs", lit(line))]
        if f["note"]:
            said.append(("hasNote", lit(f["note"])))
        if f["name"] in asked:
            said.append(("askedAs", lit(asked[f["name"]])))
        said += [("hasParameter", lit(parameter(p))) for p in f["params"]]
        said += [("alsoGives", lit(f"{d['name']}: {d['label']}")) for d in f["derived"]]
        out.append(stanza(iri("Function", f["name"]), "FitFunction", f["name"], said, comment=f["label"]))
    # A custom formula is one thing to find, not twenty-seven: the functions it
    # may call are its description. The example is read back by Asymille here,
    # so a change of the grammar fails this script and not a user's job.
    example = "u:{a*exp(-x/tau) + c}(a~1, tau~2, c~0)"
    models.parse(example)
    out.append(stanza(iri("Formula", "custom"), "CustomFormula", "custom formula", [
        ("hasDescription", lit("A component written as a formula of x of your own, in braces, when no function of the catalogue is the law to fit: "
                               "any expression, equation or model given by the user. Each name in it other than x is a parameter, to be named and "
                               "started after the braces. It may use + - * / ^, numbers, and these functions: " + ", ".join(sorted(FUNCTIONS)) + ".")),
        ("writtenAs", lit(example))]))

    for name, what in fitting.WEIGHTS.items():
        out.append(stanza(iri("Weighting", name), "Weighting", name, [("hasDescription", lit(what))]))
    for name, what in fitting.METHODS.items():
        out.append(stanza(iri("Method", name), "FitMethod", name, [("hasDescription", lit(what))]))

    for name, what in figures.FORMATS.items():
        out.append(stanza(iri("Format", name), "FigureFormat", name, [("hasDescription", lit(what["label"]))]))
    presets = journals.described()
    for publisher in dict.fromkeys(p["publisher"] for p in presets["presets"]):
        out.append(stanza(iri("Publisher", publisher), "Publisher", publisher, []))
    for p in presets["presets"]:
        about = f"The size and type of a figure for {p['publisher']}, {p['label']}: {p['width']:g} mm wide, {p['font']}, {p['label_size']:g} pt axis titles."
        said = [("hasDescription", lit(about)), ("publishedBy", iri("Publisher", p["publisher"])), ("forColumn", lit(p["label"])), ("widthMm", num(p["width"])), ("heightMm", num(p["height"])),
                ("maxHeightMm", num(p["max_height"])), ("hasFont", lit(p["font"])), ("labelSizePt", num(p["label_size"])), ("tickSizePt", num(p["tick_size"])),
                ("strokePt", num(p["stroke"])), ("linePt", num(p["line"])), ("hasReserve", lit(presets["checked"]))]
        if p["note"]:
            said.append(("hasNote", lit(p["note"])))
        out.append(stanza(iri("Preset", p["id"]), "JournalPreset", p["id"], said, comment=f"{p['publisher']}, {p['label']}"))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if the file is not what the registries give")
    args = parser.parse_args(argv)
    home = Path(os.environ.get("ASYMILLE_HOME", "")).expanduser().resolve()
    if not (home / "asymille" / "functions.py").is_file():
        parser.error("ASYMILLE_HOME does not name a checkout of Asymille")
    text = build(home)
    if args.check:
        same = TARGET.is_file() and TARGET.read_text(encoding="utf-8") == text
        print("the catalogue is what the registries give" if same else f"{TARGET.relative_to(PACK)} is not what the registries give: run fetchers/build_catalogue.py")
        return 0 if same else 1
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(text, encoding="utf-8")
    print(f"{TARGET.relative_to(PACK)}: {text.count(' a asymille:')} individuals")
    return 0


if __name__ == "__main__":
    sys.exit(main())

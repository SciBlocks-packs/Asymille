---
name: writing-pack-skills
description: How to interview the maintainer about their method and turn the answers into a skill the pack's user-facing agent follows. Use before asking the maintainer how a task is done, and before writing or editing anything under skills/.
---

# Writing a pack skill

A skill is a **procedure** the user's agent follows when it recognises a
situation. It is not a fact (that is the memory) and not a computation (that is
a tool). It is the maintainer's practice — the order they do things in, what
they check, what they have seen go wrong — which is exactly what no document
the memory learned from says plainly.

## 1. Find the situations first

Start wide, then pick one. Ask:

- What do users of this pack come with? Name the three most frequent requests.
- Which of them does the agent handle worst today? (If the pack is in use, the
  maintainer knows.)

Write down the list. Take **one** situation per skill, and one skill per
interview round. A skill that covers "everything about X" loads for every
question and helps with none.

## 2. Interview on one situation

Ask one question at a time, and wait. The answers you want:

1. **Recognising it** — how does the request usually arrive? What words, what
   files? This becomes the `description`.
2. **The first move** — what do they look at or ask before doing anything?
3. **The steps**, in order, with the reason for each when it is not obvious.
4. **The checks** — how do they know a step worked? What number, what message?
5. **The pitfalls** — what goes wrong silently? What does a beginner get wrong?
6. **The defaults** — values they use without thinking, and when they change them.
7. **When to stop** — what they would refuse, or hand back to a human.

Ask for an example: a real request and what they did with it. It will end up in
the skill, and it catches what the abstract answers smoothed over.

Then **restate** the procedure in a few lines and ask: is this how you do it?
Write only after a yes. The maintainer's words beat yours: keep their terms,
their units, their order.

## 3. Before writing

- `check_skills`: read the names and descriptions already there. If one covers
  part of this situation, **extend it** rather than add a second one that
  half-overlaps — two skills that match the same request are one too many.
- If a step is a computation the agent would redo by hand every time (parsing a
  log, converting units, generating an input file), it is a **tool**: delegate
  it to the builder and name the tool in the step.
- If a step depends on a fact ("the default is 30 Ry"), check the memory has it
  (`query_memory`). If not, the fact belongs in a source, not in the skill.

## 4. The file

`skills/<name>/SKILL.md`:

```markdown
---
name: converging-a-basis-set
description: How to converge the wavelet basis (hgrid, rmult) for an isolated system before a production run. Use when a user asks which grid to use, why energies drift, or to prepare a convergence study.
---

# Converging a basis set

<one paragraph: what this is for, and the one thing most often done wrong>

## Steps
1. …
## Checks
- …
## Pitfalls
- …
## Example
<the maintainer's real case, short>
```

Rules the loader enforces (a skill that breaks one is **skipped silently**):

- `name`: lowercase letters, digits and hyphens, at most 64 characters, and the
  same as the folder name. Not `anthropic` or `claude`.
- `description`: required, at most 1024 characters. It is the only thing the
  agent sees until it loads the skill, so it must say **what** and **when** —
  "Use when…". A description that only says what the skill is gets it never loaded.

Longer references (a table of defaults, a checklist) go in a second file in the
same folder, named from the body: the agent reads it when the body says to.

## 5. After writing

1. `check_skills` — your skill must be listed, not in `skipped`.
2. `validate_pack("config.yaml")` — `ok`.
3. Tell the maintainer: the skill reaches users at their **next** session (skills
   are read when an agent starts), and how to check it — ask the user's agent
   the example request from the interview.

# Skills

The pack's method: one folder per procedure, each holding a `SKILL.md`
(agent-slapsci's format, the same as Claude Code's). The user's agent sees every
skill's `name: description` in its prompt and loads the body with `read_skill`
when a request matches.

    skills/
      converging-a-basis-set/
        SKILL.md          # frontmatter (name, description) + the procedure
        defaults.md       # optional: a reference the body points to

Written by the curator from the maintainer's answers (`config_admin.yaml`), or by
hand. A `SKILL.md` whose frontmatter is malformed is skipped at startup without
an error — the curator's `check_skills` lists what will actually load.

This README is not a skill: only `*/SKILL.md` is read.

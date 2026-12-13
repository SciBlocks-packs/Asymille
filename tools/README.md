# Tools

The pack's own Python tools, called by the user's agent. Written here by the
builder (`config_admin.yaml`), wired into `config.yaml` by the curator:

```yaml
        - file: "{here}/tools/<module>.py"
          functions: [<name>]
```

A module in this directory is loaded only once `config.yaml` names it. The
contract — shape, `_root`, what a tool never does — is
`maintainer_skills/building-pack-tools/SKILL.md`.

`use_pack` refuses a `config.yaml` whose native tools come from outside the pack
(pack-kit's and the memory's excepted): a tool the user runs is a file here,
where a diff shows it and `publish` carries it.

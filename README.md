# Vera Bishop — the agent core

Vera is a tick-driven agent: each tick she senses a small world, appraises it,
remembers what matters, decides one action, records the outcome, and consolidates
what working memory had to drop. She runs headless, under a terminal, or inside
StitchRIP — the core tree does not depend on any of those hosts.

This repository is the **core only**. It was split out of a larger workspace so
the agent can be worked on without the curriculum, the shell, or the archive.

## Run it

```bash
python3 -m vera_bishop.leaves.headless --ticks 60
python3 -m vera_bishop.leaves.headless --ticks 60 --json report.json
```

## Test it

```bash
python3 -m unittest discover -s vera_bishop/tests -t .
# Ran 539 tests ... OK (skipped=64)
```

This tree is now a byte-for-byte mirror of the workspace's `vera_bishop/`
package — the same code, tests, docs and vendored engine (Codex Möbius 0.3.0).
The 64 skips are material this repository deliberately does not carry:

| Skipped | Why |
|---|---|
| 36 | `StitchReaperOS is not installed` — the StitchRIP builtin and its binding tests drive that sibling shell |
| 20 (`test_recovery_smoke`) | needs `archive_extract/` at the repository root — the recovered core it audits |
| 5 (`test_tools`) | optional `sympy` not installed; the algebra checks are skipped, not faked |
| 2 (`test_services`, curriculum) | needs the `qaz_academy` syllabus corpus |
| 1 (`test_qaz_binding`) | the QAZ persona checkout is not present |

Nothing is stubbed to make the count look better. With the archive, the corpus
or the sibling checkouts present, those tests run; without them they say why.
In the full workspace this package runs 539 tests with 5 skips.

## The map

```
vera_bishop/
├── bark/       contracts, error taxonomy, workspace
├── root/       identity, laws, manifest (the tree describes itself)
├── trunk/      the loop, the bridge between organs
├── branches/   cognition · affect · memory · action · expression
├── limbs/      tools (units, curriculum), terminal, Godot bridge, StitchRIP seat
├── leaves/     entry points: headless, terminal demo, StitchRIP launcher
├── sandbox/    the small world she senses
└── tools/      offline audits — recovery smoke, router evaluation
```

`TREE.md` explains where each recovered Drive asset belongs, `CHANGELOG.md`
records what changed and why, and `vera_bishop/README.md` is the module-level
account of what is real.

## What is honestly not done

- **No model is loaded.** The `direct` route returns `UNAVAILABLE` and says so;
  it does not invent an answer. The same is true of the code sandbox.
- **Curriculum answers depend on `qaz_academy`.** Without it the tool reports
  `UNAVAILABLE` rather than pretending it searched a syllabus.
- **Vision, embeddings and per-subject blobs are not implemented.** The measured
  plan for them lives in the workspace (`catalog/BLOB_INDEX_PLAN.md`); the
  numbers there come with the commands that reproduce them.
- **The router is rule-based and measurably imperfect.** `python3 -m
  vera_bishop.tools.router_eval` reports core 20/20 and known-hard 0/4, with the
  four failures all landing in `curriculum`. That is a known limit, not a bug in
  the harness.

## Licence

None chosen yet. Until one is, this is source you can read, not source you can
reuse.

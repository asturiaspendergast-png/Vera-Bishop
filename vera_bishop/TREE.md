# The tree, and where everything goes

```
vera_bishop/
├── root/                     the ground she grows from
│   ├── identity.py           who she is — name, voice, appearance, values
│   ├── brogue.py             the register: heritage · lexicon · syntax · restraint
│   ├── laws.py               seven invariants, each with a test
│   └── manifest.py           every layer, and a verifier that imports them all
│
├── bark/                     the boundary
│   ├── contracts.py          Percept, PerceptSet, Intent, ActionResult, BodyState, TickReport
│   │                         + Provenance, ToolOutcome, RouteDecision, WorkspaceEntry
│   ├── workspace.py          one typed, append-only workspace; provenance is mandatory
│   ├── ports.py              SensePort, WorldPort, MemoryPort, ActuatorPort, ExpressionPort
│   └── errors.py             typed failures
│
├── trunk/                    the spine
│   ├── bus.py                synchronous, replayable events
│   ├── kernel.py             lifecycle: ordered start, reverse stop, rollback
│   ├── loop.py               THE TICK
│   └── bridge.py             Bridge Trace v0: one verb, one auditable crossing
│
├── branches/                 seven subsystems
│   ├── perception/           organ.py + sight/hearing/touch/scent/taste + big_five.py
│   ├── cognition/            attention.py  appraisal.py  mobius.py  lattice.py
│   ├── memory/               codex_bridge.py  working.py
│   ├── affect/               personality.py  (OCEAN · Plutchik · relationship · Irish voice)
│   ├── learning/             reinforcement.py
│   ├── expression/           avatar.py  voice.py
│   └── action/               executive.py  router.py  front.py
│
├── limbs/                    adapters to bodies and hosts
│   ├── godot_bridge.py       TCP server, newline JSON, loopback only
│   ├── godot_server.py       runs the loop and pushes frames
│   ├── godot_project/        the Godot body (open in Godot 4, press Play)
│   │   ├── project.godot     main_scene = res://main.tscn
│   │   ├── main.tscn         CharacterBody3D + AnimationTree + subtitle Label
│   │   ├── vera_bridge.gd    the Godot half — moves the character
│   │   └── vera_probe.gd     demo-only observer, prints what happened
│   ├── terminal.py           fixed-width body read-out
│   ├── stitchrip.py          the `vera` builtin inside the StitchRIP shell
│   ├── android.py            honest capability probe for Termux/APK
│   └── tools/                deterministic services, each with its own check
│       ├── arithmetic.py     exact rationals, cross-checked against 50-digit decimal
│       ├── algebra.py        sympy solve + substitution; unavailable without sympy
│       ├── units.py          dimensional analysis with a round-trip check
│       └── curriculum.py     the one qaz_academy retriever, with citations
│
├── leaves/                   the things you type
│   ├── headless.py           run N ticks, print, optionally dump JSON
│   ├── ask.py                route one request, print the decision and the answer
│   ├── terminal_demo.py      watch her think
│   └── stitchrip.py          boot StitchRIP with her attached
│
├── sandbox/                  the environment
│   └── world.py              World · MapGraph · LifeGrid · default_world()
│
├── tools/                    harnesses that measure rather than promise
│   ├── recovery_smoke.py     the recovered archive: what imports, what computes
│   └── router_eval.py        routing accuracy on the labelled set
│
├── vendor/veracodex/         Tom's Codex Möbius 0.1.0, unchanged, MIT-licensed
└── tests/                    235 tests
```

## One tick, in order

```
senses.perceive          five organs, four phases each, failures isolated
      ↓
attention.select         bounded; unselected percepts cannot cause action
      ↓
circuit.verify           forward on now, return on the last tick → verified/provisional/conflicted
      ↓
appraise                 threat, social, novelty, pleasantness — distance-weighted, habituated
      ↓
personality.update       OCEAN-modulated Plutchik, valence/energy, relationship
      ↓
executive.decide         ONE intent, with a reason string (register colours the words)
      ↓
avatar.execute           kinematics + protocol frame
      ↓
reinforcement.observe    prediction error → reliability for (action, verdict)
      ↓
codex.remember           percepts, action, conflicts — verbatim, with provenance
      ↓
life.step                the processing trace advances
```

## Where each Drive asset belongs

This is the mapping the migration follows. Left column is where the file is
today; right column is where it goes under `STITCHREAPEROS/08_VERA_BISHOP`.

| Drive asset | Destination | Why |
|---|---|---|
| `Vera_Bishop_Codex_Mobius_0.1.0.zip` | `10_LIVING_TREE/vendor/veracodex/` | it is already the memory engine; keep it as a vendored package |
| `VERA_BISHOP_BUILD_211_RUNTIME_KERNEL.zip` | `10_LIVING_TREE/trunk/` | `app/runtime.py` became `trunk/kernel.py` |
| `Vera_Bishop_Long_Horizon...Starter_Scaffold.zip` | `06_reference_legacy/` | 203 files, 1,167 lines total — it is a naming plan, not code |
| `VERA.zip` (VP 2–73) | `01_core_engine/source_history/` | the real 2 MB of memory/cognition/learning modules, unchanged |
| `VERA.zip` modules 099–109 (`VP (5)…(25).txt`) | `archive_extract/vera_core_v1/` | recovered text, now importable: all 11 modules run, proven by `tools/recovery_smoke.py` |
| `VeraBishopadvancedwork.zip` | `06_reference_legacy/` | the future-skeleton plus the PDFs it was drawn from |
| `01_core_engine/` (brain, memory, personality_v5, GUI) | stays | verified working baseline, still the reference implementation |
| `VBProject/01…19_LIVE_*` | stays under `VBProject/` | version history; not merged, and not pretended to be |
| `VBtree/` | `10_LIVING_TREE/` | it was an empty folder holding the tree idea; the tree now lives here |
| `Art and apk/ArcaneWardrobeRPG-Full-Project-v0.7.0.zip` | `04_art_assets/avatar/` | the body; `vera_bridge.gd` goes beside it |
| `Art and apk/*.glb` (dozens of hair/outfit meshes) | `04_art_assets/avatar/wardrobe/` | wardrobe variants, not separate characters |
| `terminal_vera/` | `02_shell_terminal/` | terminal limb |
| `BookStorage`, `BOOKS`, `book_and_novels`, `storage` | `05_docs_planning/books/` | four names, one thing — see `BOOK_STORAGE_CANON.md` |

## The recovered core, and what of it runs

`archive_extract/vera_core_v1/` holds eleven modules that existed only as
fenced text. They match the recorded sha256 on every run; the only additions are
package markers, because the archive had no package structure at all.

| Module | State |
|---|---|
| 099 integration test | imports; 0/17 checks pass, all for the same reason |
| 100 milestone | imports; verdict `not_ready`, correctly |
| 101 coordinator | imports and runs: 0.8 × 0.5 confidence × 0.1 rate → 0.04 |
| 102 experience | runs; `exp-00000001`, priority 0.5, self-test 6/6 |
| 103 consolidation | runs; `QUALIFIED` 0.6 `REPLAY_SUPPORTED`, self-test 8/8 |
| 104–106 reinforcement, adaptation, association | import and run |
| 107–109 checkpoints, contradictions, identity | import and run |

Module 102 is the one entry `PROVENANCE.json` marks `repaired`, and the repair is
a rule rather than an edit: the paste appended one closing `"""` after the last
line of code, and `text_modules.repair()` strips it only when stripping is what
proves it stray — the body must fail to compile, its last line must be exactly
that quote, and removing it must make the body compile. A module genuinely cut
open fails the third test and stays `truncated`. Both digests are kept
(`sha256_recovered` for the paste, `sha256` for what was written).

The eleven `core.cognition.*` modules (068–079) were never recovered. The archive
holds 4–46 line placeholders that return `None` or `0.0`; `attention.py` at 116
lines is the single real implementation among them, and it is deliberately not
inserted, because seeding one of eleven would make module 099's import checks
partly green for reasons unrelated to the recovery. They are left absent, not
stubbed. `tools/recovery_smoke.py` names all eleven gaps and exits 0 only when
nothing is undeclared.

`deliverables/drive/VERA_CORE_PROVENANCE_2026-10-25.md` records where else the
originals were looked for and what was found: the archives (placeholders), Notion
(an intent register with empty page bodies and no rows at all for 071–079), and
GitHub (empty `Vera-Bishop` and `StitchReaperOS`, plus mirrors of this tree).

## The four rules the loop enforces

1. No percept without a phase trace.
2. No action without an accepted intent.
3. No verified claim from one traversal.
4. No memory write that rewrites the original record.

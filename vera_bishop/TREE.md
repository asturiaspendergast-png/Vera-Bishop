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
│   ├── persistence.py        one atomic write policy for every JSON store
│   ├── ports.py              SensePort, WorldPort, MemoryPort, ActuatorPort, ExpressionPort
│   ├── errors.py             typed failures
│   └── validation.py         typed refusals for a value crossing a boundary
│
├── trunk/                    the spine
│   ├── bus.py                synchronous, replayable events
│   ├── commit.py             the tick's write-ahead journal: stage once, apply as a set
│   ├── kernel.py             lifecycle: ordered start, reverse stop, rollback
│   ├── loop.py               THE TICK
│   └── bridge.py             Bridge Trace v0: one verb, one auditable crossing
│
├── branches/                 seven subsystems
│   ├── perception/           organ.py + sight/hearing/touch/scent/taste + big_five.py
│   ├── cognition/            attention.py  appraisal.py  mobius.py  lattice.py
│   │                         contradiction.py  association.py
│   ├── memory/               codex_bridge.py  working.py  recollection.py  lifecycle.py
│   │                         ingestion.py (bounded folder import)  consolidation.py
│   │                         points.py (where a thing was, flagged true/false)
│   ├── affect/               personality.py  (OCEAN · Plutchik · relationship · Irish voice)
│   ├── learning/             reinforcement.py  adaptation.py
│   ├── expression/           avatar.py  anatomy.py  body_store.py  face.py  rig.py
│   │                         self_image.py  voice.py
│   └── action/               executive.py  goals.py  router.py  front.py
│
├── limbs/                    adapters to bodies and hosts
│   ├── godot_bridge.py       TCP server, newline JSON, loopback only
│   ├── godot_server.py       runs the loop and pushes frames
│   ├── godot_project/        the Godot body (open in Godot 4, press Play)
│   │   ├── project.godot     main_scene = res://main.tscn
│   │   ├── main.tscn         CharacterBody3D avatar + subtitle Label
│   │   ├── main.gd           the room, the light, the camera
│   │   ├── vera_avatar.gd    loads the rig, applies bones + face, owns physics
│   │   ├── vera_bridge.gd    the Godot half — forwards the solved frame
│   │   ├── vera_probe.gd     demo-only observer, prints what happened
│   │   └── assets/characters/  wardrobe_sorceress_source.glb + vera_sorceress.glb (39 bones)
│   ├── terminal.py           fixed-width body read-out
│   ├── stitchrip.py          the `vera` builtin inside the StitchRIP shell
│   ├── qaz.py                the `qaz` builtin: QAZ persona + scope-locked codex reads
│   ├── android.py            honest capability probe for Termux/APK
│   ├── android_host.py       vera-host/1 client: loopback reads of one storage root
│   └── tools/                deterministic services, each with its own check
│       ├── arithmetic.py     exact rationals, cross-checked against 50-digit decimal
│       ├── algebra.py        sympy solve + substitution; unavailable without sympy
│       ├── units.py          dimensional analysis with a round-trip check
│       └── curriculum.py     the one qaz_academy retriever, with citations
│
├── harness/                  the diagnostics toolkit (V10.05)
│   ├── tags.py               six tags; a Diagnostic carries tag, line and subject
│   ├── log.py                JSONL logs in logs/, append-only and git-ignored
│   ├── stats.py              min · p25 · median · p75 · max, ratio, balance band
│   ├── redundancy.py         identical bytes and identical function shapes, reported
│   ├── redundancy_baseline.json  the seven accepted duplicate shapes
│   └── sectional.py          one slice of the suite, by name filter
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
│   ├── android_probe.py      the phone lane: path contract, live wire, APK signature
│   ├── router_eval.py        routing accuracy on the labelled set
│   ├── memory_probe.py       how often recall produces a cue, and moves her
│   ├── memory_demo.py        bytes, fidelity, rehearsal and force-recall numbers
│   ├── consolidation_probe.py  repetition, summary bytes, burns and the restored lesson
│   ├── goal_probe.py         a standing goal steering, closing, expiring, and surviving a restart
│   ├── goal_derivation_probe.py  a goal derived from consolidation, across restart and a lost write
│   ├── body_probe.py         the body across a restart, and both crash windows
│   ├── tick_commit_probe.py  the journal: a cut-short apply, recovery, byte-identical replay
│   ├── point_trust_probe.py  true → false → objection → restart → reverified
│   ├── ingest.py             a text folder into her codex, with caps and a dry run
│   ├── qaz_probe.py          the QAZ builtin, a resolved citation, and the refusals
│   ├── codex_probe.py        concept expansion A/B, claim graph, artifact policy
│   ├── mirror_check.py       is the split repo's copy still this package? check, or --apply
│   ├── corpus.py             is the academy corpus whole? check, or --rebuild it
│   ├── catalog_map.py        which recovered record does each lesson cite? check, or --rebuild
│   ├── wiring_probe.py       the three wired engines, the summary, and a restart
│   ├── extend_rig.py         adds jaw/eye/brow/lip/finger bones; proves the bind
│   ├── verify_godot_rig.py   scene + rig contract, checked without Godot
│   └── godot_live_check.py   runs the real scene headless and reads the bones back
│
├── vendor/veracodex/         Tom's Codex Möbius 0.3.0, MIT-licensed; reader kept local
└── tests/                    655 tests, 5 skipped
```

## One tick, in order

```
senses.perceive          five organs, four phases each, failures isolated
      ↓
attention.select         bounded; unselected percepts cannot cause action
      ↓
points.observe/check     where things are; a trusted point found empty flips and owes an objection
      ↓
circuit.verify           forward on now, return on the last tick → verified/provisional/conflicted
      ↓
appraise                 threat, social, novelty, pleasantness — distance-weighted, habituated
      ↓
personality.update       OCEAN-modulated Plutchik, valence/energy, relationship
      ↓
contradictions.observe   open a claim when the traversals disagree; close after two agreements
      ↓
executive.decide         ONE intent: survival, no conflict, social, warning, goals, explore
      ↓
avatar.execute           pose program → anatomy clamp → solved frame (bones + face)
      ↓
reinforcement.observe    prediction error → reliability for (action, verdict)
      ↓
adaptation.observe       harm lowers exploration; success raises it; one update per tick
      ↓
association.observe      a contact outcome becomes subject → outcome, used for warnings
      ↓
goals.advance            looked → done, arrived → done, lied-to point → abandoned, window → abandoned
      ↓
codex.remember           percepts, action, conflicts — verbatim, with provenance
      ↓
consolidate              every 12 ticks: repeated subjects become one semantic claim
      ↓
life.step                the processing trace advances
      ↓
journal.stage/apply      ten stores commit as one set; the rename is the tick
```

## Where each Drive asset belongs

This is the mapping the migration follows. Left column is where the file is
today; right column is where it goes under `STITCHREAPEROS/08_VERA_BISHOP`.

| Drive asset | Destination | Why |
|---|---|---|
| `Vera_Bishop_Codex_Mobius_0.3.0.zip` | `10_LIVING_TREE/vendor/veracodex/` | it is already the memory engine; keep it as a vendored package (0.1.0 is superseded) |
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
| 101 coordinator | imports and runs: 0.8 × 0.5 confidence × 0.1 rate → 0.04; reference only |
| 102 experience | runs; `exp-00000001`, priority 0.5, self-test 6/6; informs consolidation, not imported |
| 103 consolidation | **rewritten** as `branches/memory/consolidation.py`, tick clock, persisted |
| 104 reinforcement | tree's own `branches/learning/reinforcement.py` persists; recovered engine is reference |
| 105 adaptation | **rewritten** as `branches/learning/adaptation.py`, exploration only, persisted |
| 106 association | **rewritten** as `branches/cognition/association.py`, subject → outcome, persisted |
| 107 checkpoints | not imported: the loop already persists state; no observable effect to wire |
| 108 contradictions | **rewritten** as `branches/cognition/contradiction.py`, open/close, persisted |
| 109 entity identity | not imported: world labels are canonical, so alias resolution would do nothing |
| 068–079 cognition scaffold | **implemented and wired**: 069 `attention` was already real; 068/070–079 completed in `branches/cognition/`; `ScaffoldCognition` runs once per tick and publishes telemetry, plus one decaying causal demotion of a harmful contact, whose evidence is persisted in `causal.json` |

Module 102 is the one entry `PROVENANCE.json` marks `repaired`, and the repair is
a rule rather than an edit: the paste appended one closing `"""` after the last
line of code, and `text_modules.repair()` strips it only when stripping is what
proves it stray — the body must fail to compile, its last line must be exactly
that quote, and removing it must make the body compile. A module genuinely cut
open fails the third test and stays `truncated`. Both digests are kept
(`sha256_recovered` for the paste, `sha256` for what was written).

The eleven `core.cognition.*` modules (068–079) were recovered as 0–45 line
placeholders in `v5.2.0/vera_src` (re-confirmed byte-for-byte by the 2026-10-26
Drive drop); `attention.py` at 115 lines was the single real implementation
among them. They are now **built in the live tree**: 069 is re-exported
unchanged, 068 is a real package surface with `MODULE_EXPORTS`, and 070–079 are
completed in `vera_bishop/branches/cognition/`. `ScaffoldCognition` runs one
deterministic pass per tick, after the executive has chosen its action, and
publishes `TickReport.mobius["scaffold"]` plus `state()["scaffold"]`. The frame
is telemetry, not a choice, with one restricted exception: a harmful contact
leaves a causal link keyed by action and subject, which demotes that exact
candidate for up to 60 ticks (decaying, persisted in `causal.json` and
reopened by `build()`) and lets the ladder fall through to a rule it already
had. It cannot add a candidate or bypass Möbius,
and in the default run reinforcement's own estimate usually refuses the repeat
first. The archive copies are untouched, so `tools/recovery_smoke.py` still
reports the eleven archive placeholders while naming the live implementation in
its output. The full inventory and the module-by-module limits are in
`catalog/VERA_COGNITION_SCAFFOLD_INVENTORY.md`.

`deliverables/drive/VERA_CORE_PROVENANCE_2026-10-25.md` records where else the
originals were looked for and what was found: the archives (placeholders), Notion
(an intent register with empty page bodies and no rows at all for 071–079), and
GitHub (empty `Vera-Bishop` and `StitchReaperOS`, plus mirrors of this tree).

## The four rules the loop enforces

1. No percept without a phase trace.
2. No action without an accepted intent.
3. No verified claim from one traversal.
4. No memory write that rewrites the original record.

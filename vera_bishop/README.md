# Vera Bishop — the tree

One runnable system instead of ninety-one folders. Vera perceives through five
senses, keeps a memory she cannot silently rewrite, decides one thing per tick,
moves an avatar to do it, and answers you at a StitchRIP prompt.

**Project detail.** Work is sequenced from
[documentation/00_MASTER_PLAN.md](../documentation/00_MASTER_PLAN.md); Vera's volume is
[V03](../documentation/volumes/V03_VERA_BISHOP/V03.00_ROADMAP.md).

Working copy **5.2.54** (`VERSION`, `CHANGELOG.md`); `v5.2.0/vera_bishop/` is the
frozen release of 2026-10-24 and stays byte-identical for diffing.

```
python -m vera_bishop.leaves.headless --ticks 60       # prove the loop runs
python -m vera_bishop.leaves.terminal_demo --ticks 20  # watch her think
python -m vera_bishop.leaves.stitchrip                 # talk to her in StitchRIP
python -m vera_bishop.limbs.godot_server --ticks 300   # drive the Godot avatar
python -m vera_bishop.tools.godot_live_check           # prove the avatar moved
python -m unittest discover -s vera_bishop/tests -t .  # 718 tests, 5 skipped (2026-11-17)
python -m vera_bishop.tools.mirror_check               # is split_repos/vera-bishop still a copy?

The Godot project is `limbs/godot_project/` — open it in Godot 4.3+ and press
Play. Start `godot_server` first: the bridge connects once, in `_ready`.
```

`split_repos/vera-bishop` carries a copy of this package so the core can be
worked on in its own repository. That copy is compared file by file with
SHA-256 on every suite run (`tests/test_mirror.py`), comparing tracked source and
ignoring generated `__pycache__`, `*.pyc` and the one Godot `.godot` cache.
`python -m vera_bishop.tools.mirror_check` is read-only, exits 1, and names every
differing, missing or extra path; `--apply` copies tracked source over the mirror
and re-checks, so untracked work-in-progress is not copied. A standalone checkout
of the split repository has no workspace beside it, so the comparison skips
there and states why.

At the StitchRIP prompt: `vera status`, `vera tick 3`, `vera look`, `vera mood`,
`qaz status`, `qaz next`, `qaz say TEXT`, `qaz done LESSON` — QAZ teaches from
the ingested `qaz-academy` corpus in the same shell, with the same registry and
a different memory scope. `python -m vera_bishop.tools.qaz_probe` exercises the
builtin, the citation and the refusals and prints what it measured.
`vera recall kettle`, `vera why`, `vera note <text>`, `vera help`. Her codex is
the storage behind it, so `vera note` writes a real record and `vera recall`
reads it back. StitchReaperOS must be importable for the shell; the rest of the
tree runs without it.

Standard library only. No model download, no API key, no account, no network
except one loopback socket to the renderer.

## What the tree means

The tree is not decoration; it is the import graph, and `root/manifest.py`
verifies that every named part exists and imports.

| Layer | What it is | Why it exists |
|---|---|---|
| **root** | identity, register, laws, manifest | the only place allowed to say who she is, how she sounds, or what she refuses |
| **bark** | contracts, ports, errors | the boundary every branch must speak through |
| **trunk** | bus, kernel, loop, bridge | lifecycle, the one ordered tick, and the audited crossing to the shell |
| **branches** | perception, cognition, memory, affect, learning, expression, action | seven subsystems, each with one job |
| **limbs** | Godot bridge, terminal, StitchRIP builtin, Android probe | adapters to bodies and hosts |
| **leaves** | runnable entry points | the things you actually type |
| **sandbox** | world, map graph, life grid | the environment that makes it testable |

Read `TREE.md` for the full diagram and for where every Drive asset belongs.

## The five senses are one organ

`Sight`, `Hearing`, `Touch`, `Scent` and `Taste` are five files with the same
four phases — **transduce → normalize → attend → encode** — and different
numbers inside. That is exactly what you described: similar scripts, different
processing steps per modality.

* Sight keeps spatial coordinates, so it is what gives the avatar somewhere to
  look. Its salience weights contrast over brightness: a dim moving edge beats a
  bright flat wall.
* Hearing is the only temporal one; it separates a voice from a noise before
  encoding, because a voice routes to speech rather than to navigation.
* Touch repeats the normalize phase so sustained pressure can be told from a
  brief brush. Its phase trace is longer, deliberately.
* Scent drops spatial and spends attention on concentration and persistence: a
  smell that is weakening is *fading*, and the trend is in the percept.
* Taste must be invited. It transduces nothing unless something is in her mouth.

`big_five.py` fuses them and isolates failures: if one sense raises, its
percepts are dropped and the reason is recorded, and the other four carry on.

## Möbius logic

`branches/cognition/mobius.py` runs a claim round the strip twice.

A Boolean operator's dual is `F*(x) = ¬F(¬x)`. AND↔OR, NAND↔NOR — but XOR↔XNOR,
not XOR. Two traversals return the original gate (`DUALS[DUALS[op]] == op`), so
the circuit's shape is invariant and the only thing that can differ between
passes is the evidence she carries. So the return pass re-evaluates the same
circuit against the previous tick's evidence:

* both agree → **verified**
* no prior evidence → **provisional**
* they disagree → **conflicted**, which is written to the codex as an unresolved
  contradiction and is never allowed to drive an action

The dual is also computed every tick and reported in the verdict, as a
refutation view. It does not decide the status, and the code says why.

## The register

Her Irish voice was v1's weak point: nine fixed lines in `voice.py`, one per
mood, appended whatever she was saying. It is now `root/brogue.py`, four layers
of identity rather than a table in the expression branch:

* **heritage** — `identity.voice` decides whether the register is on at all;
* **lexicon** — Hiberno-English words with glosses and the moods they belong to
  (`grand` means *fine*, never *large*; `banjaxed` only when something is);
* **syntax** — tags, openers and intensifiers, e.g. `very` → `mighty`;
* **restraint** — one tag and one intensifier, never inside a quotation, never
  on a question, never on a sentence that reports a threat.

The v1 lines survive character for character as the seed-0 tag for each mood, so
what she used to say is still what she says at seed 0. The threat veto reads the
appraisal's `threat` value, not a keyword list — the first draft vetoed the word
`kettle` and made her sound wrong about an ordinary room.

## The lattice

`branches/cognition/lattice.py` is the archived ThoughtLattice, ported rather
than reimagined: a 24×24 torus where attended concepts are seeded by a hash of
their own name, decay 8% a tick and diffuse into weaker neighbours. It is
deterministic (no `random`), synchronous (no daemon thread) and bounded (size ≤
32, weight ≤ 10), because a background channel is attention and Law L5 applies.

The port fixed a real defect: the archived version conserved activation exactly
and never collected cells under the quiet threshold, so a seeded concept could
never fade. Half the loss now leaks out and quiet cells are emptied each tick.

Attention reads it, not just the report: at the start of every tick
`Attention.select` takes `totals()` and multiplies each percept's score by a gain
capped at 1.25×. Because the read happens before the tick seeds the field, the
influence only runs backwards — a tick cannot reward the attention it just
produced. Gains are scaled against the strongest concept and ignored entirely
below activation 0.5, so a faded thought stops pulling and a strong new percept
still wins. `vera status` prints the tilt; `vera hold kettle 10` seeds one.

## Magic codex

`branches/memory/codex_bridge.py` is a thin port onto the vendored
`veracodex` engine (Tom's own Codex Möbius **0.3.0**, all 43 of its own tests
passing against the vendored copy), with this tree's chunked, byte-capped file
reader kept on top because the release dropped it. Every percept and action is
written verbatim with provenance. Nothing is summarised, promoted, or
overwritten. Contradictions are stored as contradictions.

Retrieval is concept-expanded: a query is widened through a curated, visible
concept map before scoring, and the result says which aliases matched and which
original terms did. It is lexical expansion, not an embedding model — nothing is
downloaded and no network is used. `python -m vera_bishop.tools.codex_probe`
measures the difference (0 hits without expansion, 1 with it, on a record that
shares no word with the query). Two newer engine surfaces — an explicit
claim/evidence graph and a 37-form typed artifact library — are vendored and
tested but **not called by the tick yet**; see CHANGELOG 5.2.21.

That is deliberate: the codex already solved persistence, revisions, hashing,
provenance, budgets and conflict handling. Reimplementing it would be how the
project got lost the first time.

### Teaching her a folder

The same port can ingest a text tree. This is explicit, not automatic: she never
reads a directory on her own.

```bash
python -m vera_bishop.tools.ingest qaz_academy --scope qaz-academy
python -m vera_bishop.tools.ingest some/folder --dry-run --scope notes
```

Only the codex allow-list is read (Markdown, Python and other source, HTML, CSV,
JSON, YAML, plain text); content is stored verbatim with its SHA-256 and is never
executed. Symlinks, secret-like names, NUL bytes and non-UTF-8 files are refused.
Two caps apply: **256 KB per file** and **8 MB per run** by default. A file over
either cap appears in `skipped_by_reason` — it is not silently dropped. Add
`--chunk-over-cap` to stream an oversized text file in parts instead: each part
carries its part number, exact character offsets, its own SHA-256 and the parent
file's SHA-256. Defaults are 120,000 characters per part, 64 MB per file and 1,000
parts; beyond that it is reported, never truncated. Re-running the same tree is
idempotent; a changed file supersedes its old record. A changed *chunked* file
supersedes every prior part of that file, even when the part count changed and no
old label survives, and reads return only the current generation.

Measured on the full QAZ corpus in a fresh codex: **397 files, 10,132,172 bytes,
57 parts, 452 records, 0 failures**, then **397 files and 57 parts unchanged** on
the second run. The two generated files are now included rather than skipped:
`data/academy.json` in 29 parts and `site/index.html` in 28. Memory scopes are
real: a `qaz-academy` record is invisible to the `vera-bishop` scope.

Model weights are not text. `.gguf`, `.safetensors` and `.bin` are outside the
allow-list, and a real weight file exceeds the cap; ingest a model card, config or
tokeniser vocabulary, not the weights themselves.

### Where the corpus lives, and how it comes back

`/tmp` was a bad home for the thing every citation depends on. The corpus now
lives at `.corpus/qaz_codex` under the workspace — git-ignored, disposable,
survives a restart — and two commands replace remembering:

    python -m vera_bishop.tools.corpus --check     # read-only; exit 1 if short
    python -m vera_bishop.tools.corpus --rebuild   # ingest the declared sources

`--rebuild` reads `qaz_academy/` and `intake/random_finds_2026-10-28/qaz_education`,
declares what it expects (401 and 145 files), and refuses to call a half-built
corpus a success: a missing source exits 2. Three markers must resolve
afterwards — the syllabus's first lesson, the science compendium's 28 parts, and
the 905-page charter's 18 text parts. Last measured rebuild: 12 s, 902 records.

### Where a lesson's citation points

The syllabus used to cite each lesson's own pack. `tools/catalog_map.py` now
resolves every lesson to the recovered record that holds its subject, and writes
the result to `qaz_academy/data/lesson_resources.json` so it can be reviewed in a
diff:

    python -m vera_bishop.tools.catalog_map --check     # read-only; prints coverage, exits 1 on drift
    python -m vera_bishop.tools.catalog_map --rebuild   # regenerate the artefact

Measured on the current corpus (`--check`):

    mapping   /…/qaz_academy/data/lesson_resources.json
      coverage 360/360 lessons · 66 section-level · 294 family-level · 0 unmapped
      state   ok: every lesson resolves to the same recovered record

A *section* row is a document whose heading shares a subject word with the lesson
(`geometry`, `probability`, `proof`); a *family* row names the domain document for
the lesson's track (languages → Domain 5 *Language & Communication*). The words
that matched are stored per row, so a reviewer can see the evidence. Nothing is
guessed: a lesson with no document gets an unmapped row with a reason and keeps
its pack citation.

## Avatar — the wardrobe body, with a face

Her body is the Arcane Wardrobe sorceress: 514 meshes, four clips, twenty-two
bones. That rig can walk, turn, reach and sit, and it cannot open a jaw, move an
eye, lift a brow or curl a finger — the mouth and eyes are welded to `Head`, and
every finger is welded to `Hand_L`. So the asset was extended rather than
faked. `tools/extend_rig.py` adds seventeen bones, re-binds the thirty-three
parts that needed them, and proves the bind pose did not move: **4.98 × 10⁻⁷ m**
of error over 4,010 re-bound vertices, with a 20° jaw rotation moving the lower
lip 4.0 cm and the upper lip not at all.

That is possible because of how the model was generated: every mesh is 100%
weighted to exactly one bone. A new bone at pivot *p* with global rest `T(p)` and
inverse bind `T(-p)` is the identity at rest and a pure rotation about *p* when
it moves — which is what the tool checks, instead of assuming.

| layer | what it does |
|---|---|
| `branches/expression/anatomy.py` | 58 joints in six mechanical kinds (hinge, pivot, ball-socket, saddle, condyloid, plane), each with named axes and ranges; sprain, dislocation, fracture, healing in ticks |
| `branches/expression/face.py` | 17 FACS action units derived from Plutchik affect, valence, pain and her own words; deterministic blinking; jaw opening from the letters she is saying |
| `branches/expression/rig.py` | the dictionary: joint axis → bone axis, plus the seven face bones; Z-up, so flexion is x, spread is y and twist is z |
| `branches/expression/avatar.py` | pose program → anatomy clamp → solved frame: 39 bone rotations and seven face channels |
| `branches/expression/self_image.py` | the appearance spec she hands a renderer: mood palette + root identity, carried in the frame as `self_image` and applied by the Godot bridge as a light tint; a description, not artwork |
| `limbs/godot_project/vera_avatar.gd` | applies the frame to the `Skeleton3D`; owns physics, not policy |

Three rules hold the design together:

* **Her own muscles cannot dislocate her.** A motor command is clamped at the
  joint's limit and the excess is reported back as an excursion. Only
  `injure()` — a fall, an impact — can sprain, dislocate or break a bone.
* **Damage narrows the arc.** A grade-3 sprain keeps 30% of the range, a
  dislocation locks the joint until it is reduced, a fracture holds it at zero
  for 240 ticks. A swollen knee refuses to straighten, which is why a limp is
  not animated: it is what the clamp produces.
* **The renderer holds no motion.** There are no animation clips in the project
  and no `AnimationTree`: the frame carries the body already solved, bone by
  bone, so a clip cannot quietly overwrite what her anatomy just approved.

`tools/verify_godot_rig.py` is the check that can run without an engine: 39
bones match the contract, the bind is unchanged, the jaw is isolated, every
`res://` reference in the scene exists, and the bridge only calls methods the
avatar defines. `tests/test_godot_scene.py` checks the same wiring through the
scene file, and `tests/test_body.py` exercises all of it.

It has been **run**, not just read. Godot 4.3 was installed in the workspace and
the project driven headless against her real loop:

```bash
GODOT_BIN=/path/to/godot python -m vera_bishop.tools.godot_live_check --ticks 200
# frames 200 sent, 141 replies, 141 arrivals · moved 1.95 units
# poses look -> idle -> walk -> ... · subtitle from her own percepts
# bones chest swing 1.2 deg, jaw swing 7.1 deg
```

Two asset defects were found that way and fixed in the tool, not worked around:
the model had no normals and no UVs, so Godot's LOD and tangent generation
errored on every one of 514 primitives. `extend_rig` now writes area-weighted
normals and a planar UV set.

**What has now been seen** is a rendered frame. The 2026-11-07 StitchReaperOS
visual pass renders Vera upright in the shell at 1280×720 under Xvfb and Mesa
`llvmpipe`; it exposed the model's Z-up orientation and the fix is a −90° X
rotation in `vera_avatar.gd`. Materials, lighting and static composition are
verified at that framing. Two honest limits still follow from the asset: blinking
is an eye-and-lash squash, not a lid, because the model has no lid geometry; and
fingers have one bone each, so the three joints of a digit fold together —
`pip` and `dip` are recorded as intent-only rather than pretended.

Mapping note: the sandbox is 2-D (x, y), Godot is 3-D and Y-up, so her `y`
becomes Godot's `z`. The GLB itself is Z-up; the importer does not correct it,
so the renderer applies the correction explicitly.

## Memory that is used, not counted

Until this pass the loop recalled memory every tick and used one thing from the
result: `len(hits)`. The executive was told how many records matched and never
what they said. `branches/memory/recollection.py` closes that: recalled records
become typed cues, and a cue can move her.

A record becomes a cue only if it carries the tags the bridge writes —
`label:cat`, `at:3.10,2.00`. Prose is never parsed, so rewording a memory cannot
change behaviour. Sightings are counted, the newest point wins, and confidence
is capped at 0.8: frequency is evidence of frequency, not of truth.

The question matters as much as the answer. Searching for the thing in front of
her returns records of the thing in front of her — a mirror, not a memory. So
the loop asks about the residual thought first, then about what has just left
the room, and only then about what is visible. Spatial records only, because a
memory that cannot say where is not a place to walk back to.

A cue buys exactly one return trip, spent when it is used. Measured:

```bash
python -m vera_bishop.tools.memory_probe --ticks 200
# ticks 200 · records 789 · recall calls 200 · with any hit 8
# memory-guided moves 1   (tick 24, 'lamp', 4 sightings)
```

One return trip in two hundred ticks is the honest number, and the reason is
in the sandbox: things rarely leave. Where the mechanism is actually exercised
is `tests/test_recollection.py`, which removes an object from the world and
asserts she walks to where it was, with the sighting count in her reason.

## Memory has an age

The Codex keeps what happened, forever. It does not keep what she can still bring
back, because it never loses anything. `branches/memory/lifecycle.py` is the
second store: every experience is written whole, then decays with ticks through
`verbatim → gist → trace → residue`. Each level stores strictly fewer bytes than
the one above, compression is one-way, and the floor is a residue that still
names the event (`cat|t0`). Nothing is ever deleted.

```bash
python -m vera_bishop.tools.memory_demo
# verbatim   25 bytes  fidelity 1.000  'saw cat — at (3.1, 2.0)'
# gist       18 bytes  fidelity 0.912  'saw cat (3.1, 2.0)'
# trace      13 bytes  fidelity 0.826  'saw cat 3 1 2'
# residue     6 bytes  fidelity 0.213  'cat|t0'
```

Recalling is rehearsal: it moves the decay anchor and adds resistance, so the
same forty ticks cost effective age 21.6 after a first recall and 17.4 after a
second. Two identical records left for 120 ticks end at `trace` unrehearsed and at
`verbatim` after three recalls. Force-recall is the opposite kind of act: it
tries to reconstruct the best sentence the stored material still permits, charges
rising effort for it (2, 3, 4), and returns less each time — fidelity 0.455,
0.440, 0.213 — because the missing tokens are not stored anywhere. It never
writes the improvement back.

The loop writes from attention, not from every percept, and rehearses the
thinnest memory whose subject is in front of her. A memory that has lost detail
becomes an action: if she has not said this record at this level, executive rule
4b says it out loud, and voice carries what is left — `I remember it thin: saw
cat 3 1 2.` That is rehearsal doing something visible rather than being counted.

The store has no wall clock: same seed and tick sequence produce byte-identical
recall. It saves to `memory_lifecycle.json` through an atomic replace, and a
restored record keeps its level and anchor across a real process restart. Levels,
decay math, effort costs and the deliberate omissions are in
[docs/MEMORY.md](docs/MEMORY.md).

## Repetition becomes a claim, and the room can say no

Two things were still missing after memory got an age. The Codex held every
`saw lamp` record and could not say that the lamp keeps being there; and the
sandbox could not refuse anything, so no action had a consequence to learn from.

`branches/memory/consolidation.py` is the projection. When the same subject has
been experienced at least five times, across at least three ticks, with mean
salience at or above 0.35, one `semantic` record is written naming the subject,
the count, the tick window and up to eight evidence ids. Originals are never
edited or removed — this is an index over evidence, not a replacement for it.
The gate is a rewrite of recovered module 103 with the wall clock removed; the
recovered engine stays in `archive_extract/` as the reference and is exercised
by `tools/recovery_smoke.py`.

```bash
python -m vera_bishop.tools.consolidation_probe --ticks 60
# summaries 18 · sources cited 151 · summary bytes 1137 · source/summary 5.63
# sample 'repeatedly saw: lamp — 10 times between tick 46 and tick 57'
```

The room now answers back. Tea is hot enough to burn, the kettle is hot to the
touch, and the knife cuts: a burn costs energy and is a failed outcome, a cut
delivers 60 J to the wrist and the anatomy decides whether that is a sprain, a
dislocation or a fracture. Only the world can injure her; her own motor commands
are still clamped, never torn.

The lesson is about the thing, not the action kind: `consume@tea` falls from 0.5
to 0.35 after the first burn, she leaves the cup alone, and the estimate is saved
to `reinforcement.json` on every tick. Restarted from the same home, she still
refuses it — 0 consumes in 12 ticks. `touch@knife` falls to 0.3875 and the same
route produces a real sprained wrist.

```bash
python -m vera_bishop.tools.consolidation_probe --ticks 60
# hurt: consume tea 8 J (burn) · touch kettle 18 J · touch knife 60 J -> sprain wrist_r, heals tick 39
# lesson consume@tea 0.35 · after restart 0.35, 0 consumes in 12 ticks
```

## Three more recovered behaviours, and a summary that steers

Three of the five engines that were recovered but unwired are now part of the
tick. None is imported: each keeps `time.time()` out of the loop, so the same
seed and tick sequence still replay to the same output.

* **Adaptation (105)** learns one parameter, `exploration`. Harm lowers it by
  0.12 (another 0.06 at 30 J or more); success raises it by 0.002, a successful
  contact by 0.02. Values stay in [0.05, 0.95], the duplicate tick does nothing,
  and `adaptation.json` is replaced atomically.
* **Association (106)** counts subject → outcome links. `tea → burn` is why she
  warns before approaching; the executive says the warning, reinforcement
  separately learns to avoid, and both can be true at once. Links are bounded,
  duplicate ticks are ignored, and `association.json` is restored by `build()`.
* **Contradictions (108)** holds a claim open when the forward and reverse
  traversals disagree. Two verified traversals close it; until then she refuses
  to act on the claim and says so. `contradictions.json` makes the refusal
  survive a restart.

* **Body.** `body.json` is the tick's commit point: position, energy, pose, the
  injury list with absolute heal ticks, and the actuator clock that drives
  healing. `build()` restores it, so a restarted Vera wakes where she stopped
  and keeps her limp; a fresh home keeps the old defaults and writes nothing
  until its first tick. The save order in `tick()` is a crash contract — causal
  evidence, then the body, then lifecycle/reinforcement/goals — so a crash can
  lose a tick's memories but never its body or the evidence of what burned her.
  `python -m vera_bishop.tools.body_probe` prints the restart and both crash
  paths with their real numbers.

Checkpoints (107) and entity identity (109) remain unwired on purpose: the loop
already persists its state, and this world's labels are already canonical, so
they would add books and no behaviour. They are listed as unwired rather than
quietly counted as integrated.

A consolidated summary now changes a choice: `known_subjects()` makes a familiar
thing stop being a destination, so the same percept set can send her toward the
stranger instead. This is tested against a real tick-12 summary, not a synthetic
record.

```bash
python -m vera_bishop.tools.wiring_probe --ticks 40
# adaptation 0.55 -> 0.24 (40 updates)
# association links 5 {'tea': 'burn', 'kettle': 'burn', 'knife': 'cut'}
# warnings 4 · summaries / known 9 / ['cat', 'knife', 'lamp'] (first used tick 13)
# after restart: tick clock 48 · adaptation 0.24 -> 0.256 · 0 consumes in 8 ticks
# forced Möbius disagreement: speak contradiction (open 1), then consume tea (closed 1)
```

`leaves/headless.py` and `limbs/godot_server.py` now use `build(home)`, so what
you watch is the assembled agent rather than a bare loop. The Godot check is a
separate run because it needs a binary:

```bash
python -m vera_bishop.tools.godot_live_check --godot /path/to/godot
```

With Godot 4.3 installed, that check runs the scene headless and passes on the
current tree (220 frames, 166 arrivals, 5 poses, palette applied).

## She can be in the middle of something

Every rule above reacts to the current tick. A standing goal is the exception:
up to three intentions, each with a source, a precondition and a window,
consulted after survival and social obligations and before exploration (rule 4d
in the executive). A goal may only **look** or **move**. The ledger refuses any
other action, including when it reads a stored file, so an intention can never
reach past reinforcement's gate or the scaffold's causal demotion.

A goal is due only while it is actionable: her energy must be at least 0.25,
and a move goal needs a point it may trust — the subject in view and farther
than 0.6 away, or remembered at a point the point ledger flags `known:true`.
Looking at the subject completes it; a move goal completes on arrival, however
she got there. An intention that is neither is abandoned on the tick clock, and
the record says so instead of disappearing. The ledger is written to
`intentions.json` every tick and reopened by `build()`, with deadlines and
progress intact.

```bash
python -m vera_bishop.tools.goal_probe
# tick 1 look coin goal=look:coin:0 ... completed look:coin:0
# tick 2 move coin goal=move:coin:0
# tick 3 move coin goal=move:coin:0 ... completed move:coin:0
# tick 4 touch coin — her own choice again
# tick 6 abandoned look:ghost:3
# after restart {'open': 0, 'done': 2, 'abandoned': 1}
```

A host may seed up to three goals, and since 5.2.15 she also derives one from
her own consolidated memory: a summary with support 5 or more, seen in the last
60 ticks and **visible now or remembered at a point flagged true**, becomes
"check on <subject>" — `look` in reach, `move` outside it. One per tick at
most, the same three open slots, a 120-tick cooldown per subject, and never an
event or room label. Derivation runs after consolidation, so memory proposes on
one tick and the ladder acts on the next; it runs every tick, which is also how
a lost `intentions.json` write is healed from the summaries that survived.
`build(..., derive_goals=False)` restores the purely reactive run.

```bash
python -m vera_bishop.tools.goal_derivation_probe
# first derived goal  move:lamp:12 from 10 sightings
# first pursued       tick 13  move lamp
# restart at 12       goal open, restored, pursued at ticks 15 and 17
# lost goal write     re-derived at 13, pursued at 15 and 17
# derivation off      2 summaries, 0 derived
```

## One tick, one commit

Before 5.2.16 the tick's stores were written one file at a time. Each rename
was atomic; the set was not. A crash between `body.json` and
`memory_lifecycle.json` left a body at tick N and memory at N-1: the tick had
happened, and its memories were gone.

`trunk/commit.py` closes that with a write-ahead journal. Every store's next
content is rendered into `tick.json` and renamed once; that rename is the
commit point. The ten files are then written from the staged text and the
journal is unlinked. A crash before staging loses the tick cleanly; a crash
during the apply leaves the journal, and `vera_bishop.build()` replays it
*before* opening any store, so the whole set lands on the committed tick.
Replaying the same journal twice writes the same bytes, because an entry is a
snapshot, not a delta.

```bash
python -m vera_bishop.tools.tick_commit_probe
# steady   10 stores staged and applied, cleared=True
# crash    body=11 memory=10, journal left with 10 entries
# recover  replayed 10 stores, cleared; body=11 memory=11, tick 11 records restored
# replay   byte-identical=True
```

The Codex is deliberately outside the journal: it is a live SQLite database
with its own transactions. The ten JSON stores are the set this commit makes
atomic, and the boundary is stated rather than implied.

## A point is believed only while it is true

Memory can say where a thing was. It cannot say whether it is still there.
`branches/memory/points.py` records every point she observes with a **flag tag**:
`known:true` (it was there when she last looked) or `known:false` (she went back
and it was gone), plus `deceived` and `reverified` as history. Trust is exactly
the last flag being true. A false point is never trusted, and a point with no
record is not trusted either.

That gate reaches the behaviour in three places. Derivation can now propose a
`move` goal for something she cannot see, but only from a trusted point; a
move goal to a false point is refused, not merely demoted. The goal ledger
honours the same map in `due` and `advance`. And a recollection cue is followed
only when the cue's subject is still trusted — a cue for a place that lied is
dropped.

When a trusted point is found empty underfoot, the flag flips to false, any
move goal to it is abandoned on that tick, and she says so once:

```
python -m vera_bishop.tools.point_trust_probe
# goal while true   move:cat:26 (remembered)
# cat leaves        objection tick 27: "cat was there when I last looked, and it
#                   is not there now. Something moved it and did not say so."
# flag              known:false, deceived
# goal while false  none
# restart           flag=false persists
# cat returns       known:true, reverified
```

The absence test uses the world's raw transduction, not the tick's
`PerceptSet`. The organs cap and rank what reaches attention, so a sixth object
within arm's reach can be missing from the percepts while still in the room;
using the attended set would accuse the world of lying whenever something was
merely uninteresting.

The default sandbox does not remove things, so a default run never falsifies a
point. The probe chooses to take the cat out; the mechanism is real, but the
room is static and the docs say so instead of implying otherwise.

## The map and the life grid

`MapGraph` is the door graph: it is how she knows a room exists before she is in
it, and fleeing uses it rather than reversing into a wall. `LifeGrid` is Conway's
Game of Life seeded by what she attended to; churn is a visible measure of how
much new information is being absorbed. It is telemetry, labelled as telemetry —
not a claim that she thinks in cellular automata.

## The front — router, tools, one workspace

Before a question reaches a model, `branches/action/router.py` decides whether it
should reach one at all. Arithmetic, unit conversion, one-unknown algebra and
"which lesson covers this" all have deterministic answers, and a model doing them
is slow, costs energy, and is sometimes wrong in a fluent way.

```bash
python -m vera_bishop.leaves.ask "what is 7/8 + 3/8"      # arithmetic
python -m vera_bishop.leaves.ask "12 km/h to m/s"          # dimensional analysis
python -m vera_bishop.leaves.ask "solve 2x + 3 = 11"       # needs sympy
python -m vera_bishop.leaves.ask "which lesson teaches place value"
```

The rules are ordered, and the order is the design: units before arithmetic
(`12 km to m` contains digits but is not an expression), symbolic before
arithmetic (`3x = 12` contains numbers but is not one either), code before
curriculum, curriculum before the fallback. Every decision records which rule
fired, why, and at what confidence, and `Router.log()` prints them.

How good are the rules? Measured, not assumed:

```bash
python3 vera_bishop/tools/router_eval.py --show-known-hard
# core 20/20 (100%) · known-hard 0/4 (reported, not counted)
```

The failure is specific and worth knowing: the curriculum rule claims anything
phrased as a question, so every misroute lands there — number words ("seven plus
five"), percent-of phrasing, and off-topic questions like "what's the weather
like". Four such cases are kept in `tests/data/routing_gold.json` with the reason
each is expected to fail.

**Verification is the point, and it is specific.** Each tool states what was
checked, not merely that the answer looks right:

| Tool | What "verified" means there |
|---|---|
| arithmetic | exact `Fraction` arithmetic agrees with a 50-digit `Decimal` path, and the inverse operation returns the original operand |
| units | the two dimensions are identical, converting back returns the input exactly, and — for temperature — the affine formula reproduces six published fixed points |
| algebra | every solution, substituted back into the equation, leaves residue exactly 0 |
| curriculum | *nothing* — citations resolve to real lines, but relevance is a reader's judgement, so it is reported `unverified` |

`bark/workspace.py` holds the whole journey — request, decision, computation,
answer — and enforces two rules rather than trusting callers: no entry without
provenance, and no `verified` entry without a stated check. A refusal is written
as a note, never as an answer, so "no" cannot quietly become "0".

## Laws, and why they are in the code

`root/laws.py` lists seven invariants. Each has a check in `tests/test_laws.py`,
including an AST scan proving no branch imports a network client. A law that
cannot be checked is a wish.

## What is honestly not done

* **A live motion window exists, but not a cloth review.** The 2026-11-07 shell
  pass renders seven 1280×720 static frames and verifies the upright body,
  materials, lighting, shadows and login composition at that framing. The
  2026-11-17 live set adds a 6.6-second sample: 13 samples, 17 bridge frames,
  1.70 units of movement and four poses, with four captures. Two late captures
  are occluded by a room pillar. The set still has no cloth simulation to
  review and cannot judge GPU rendering quality on Mesa `llvmpipe`.
* **The face is approximate.** Blink is a scale on the eye bone; the brows and
  lip corners translate by millimetres. There is no eyelid mesh, no tongue and
  no jaw bone in the original asset — the jaw exists only because the extension
  added it.
* **No IK and no cloth.** Feet are placed by the skeleton, not planted on the
  floor, and the cape and skirts are rigid parts. A bridge crossing the room
  would pass through her sleeves.
* **No real sensors.** The camera, microphone, accelerometer and chemical
  sensors in the original skeleton are still stubs; the five organs read the
  sandbox world. `limbs/android.py` reports what a Termux host can actually do
  rather than pretending. A real sensor implements `SensePort` and nothing else
  changes.
* **No LLM, and no sandbox.** Language is template-driven from actual percepts
  and mood. That is intentional (it cannot hallucinate), but it is not
  conversation — so the router's `direct` route returns `unavailable` instead of
  inventing prose, and its `code` route refuses because nothing here can execute
  code safely. Both refusals are recorded in the workspace.
* **Symbolic algebra needs SymPy.** `limbs/tools/algebra.py` imports it when
  present and reports `unavailable` when absent; the other tools are standard
  library only. The dependency is optional and is not vendored.
* **Temperature is checked against the world, not just against itself.**
  Celsius and Fahrenheit are affine (`base = value·factor + offset`), so a
  round-trip proves only that the two formulas are inverses; a consistently
  wrong offset would pass it. The converter therefore also holds the formula
  against published fixed points (0 °C = 32 °F, 100 °C = 212 °F, −40 °C = −40 °F,
  0 °C = 273.15 K). `−40 °C = −40 °F` comes out with no residue at all.
* **The Godot body is the wardrobe character, with a static rendered proof.**
  `limbs/godot_project` carries `vera_sorceress.glb` with the jaw, eye, brow,
  lip and finger bones added by `tools/extend_rig.py`; the pose is solved from her
  anatomy and 39 bone rotations cross the bridge. Godot 4.3.stable   was run
  headless against her loop on 2026-10-28: 200 frames, four distinct poses, 2.06
  units moved, chest swing 1.2°, jaw swing 7.7°, 148 arrivals, subtitles set and
  a `self_image` light — measured by `python -m vera_bishop.tools.godot_live_check
  --ticks 200`, exit 0. The 2026-11-07 display pass adds seven 1280×720 static
  frames; the 2026-11-17 live pass adds a 6.6-second motion window (13 samples,
  17 frames, four poses). Neither verifies cloth intersections or cloth quality:
  the shipping 39-bone model has no cloth/skirt simulation, and the live motion
  captures ran on Mesa `llvmpipe` with two late frames occluded by a pillar.
* **The older archive is only partly merged.** Consolidation (103), adaptation
  (105), association (106) and contradictions (108) have been rewritten into the
  live loop; checkpoints (107) and entity identity (109) remain unwired, parked
  by the owner on 2026-10-26 until a concrete behaviour is defined for one. The
  eleven `core.cognition` modules (068–079) are now implemented and wired:
  069 `attention` was already real and is unchanged, 068 is a package surface
  with an explicit number registry, and 070–079 are completed in
  `branches/cognition/`. `ScaffoldCognition` runs them once per tick and
  publishes `TickReport.mobius["scaffold"]` and `state()["scaffold"]`. It does
  not choose an action, with one restricted exception: a harmful contact leaves
  causal evidence that lets it ask the executive to skip that exact action on
  that exact subject next time, decaying over 60 ticks and never adding a
  candidate. That lesson is written to `causal.json` every tick and restored by
  `build()`, so a restart resumes its decay instead of re-learning it by being
  burned again; a restart test proves the demotion still fires. Evidence is
  identified by channel, tick and direction, so replaying a tick after a reopen
  is a no-op rather than a second burn. The tick's JSON stores are now committed
  as one set by `trunk/commit.py`, so a crash cannot leave the body at one tick
  and memory at another; the Codex is outside that journal and commits its own
  records. Her
  live attention remains the native rewrite without the wall clock. The archive
  copies are still the original placeholders. See
  `catalog/VERA_COGNITION_SCAFFOLD_INVENTORY.md`.
* **No C++ side of the terminal bridge.** StitchRIP is Python; a C++ host would
  bind through the same one-command surface (`vera` builtin), but none exists in
  the tree yet.
* **The Android folder is a capability probe, not a phone.** `limbs/android.py`
  reports what a Termux host can do; the virtual-phone storage model is written
  down in the hierarchy map, not implemented as a mountable filesystem.

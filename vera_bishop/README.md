# Vera Bishop — the tree

One runnable system instead of ninety-one folders. Vera perceives through five
senses, keeps a memory she cannot silently rewrite, decides one thing per tick,
moves an avatar to do it, and answers you at a StitchRIP prompt.

Working copy **5.2.3** (`VERSION`, `CHANGELOG.md`); `v5.2.0/vera_bishop/` is the
frozen release of 2026-10-24 and stays byte-identical for diffing.

```
python -m vera_bishop.leaves.headless --ticks 60       # prove the loop runs
python -m vera_bishop.leaves.terminal_demo --ticks 20  # watch her think
python -m vera_bishop.leaves.stitchrip                 # talk to her in StitchRIP
python -m vera_bishop.limbs.godot_server --ticks 300   # drive the Godot avatar
python -m vera_bishop.tools.godot_live_check           # prove the avatar moved
python -m unittest discover -s vera_bishop/tests -t .  # 123 tests

The Godot project is `limbs/godot_project/` — open it in Godot 4.3+ and press
Play. Start `godot_server` first: the bridge connects once, in `_ready`.
```

At the StitchRIP prompt: `vera status`, `vera tick 3`, `vera look`, `vera mood`,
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
`veracodex` engine (Tom's own Codex Möbius 0.1.0, 12/12 of its tests still
passing). Every percept and action is written verbatim with provenance. Nothing
is summarised, promoted, or overwritten. Contradictions are stored as
contradictions.

That is deliberate: the codex already solved persistence, revisions, hashing,
provenance, budgets and conflict handling. Reimplementing it would be how the
project got lost the first time.

## Avatar

`branches/expression/avatar.py` turns an accepted MOVE intent into a kinematic
step and a protocol frame. `limbs/godot_bridge.py` puts frames on
`127.0.0.1:8765` as newline-delimited JSON. `limbs/godot_project/vera_bridge.gd`
runs inside Godot, reads them, and moves the character, replying with its
position so Vera can confirm arrival.

Yes: she can move it, and it has been observed. `limbs/godot_project/main.tscn`
holds a `CharacterBody3D` avatar, an `AnimationPlayer` with seven placeholder
animations named exactly `idle walk talk look reach drink rest`, an
`AnimationTree` state machine that declares those seven as advance conditions,
a `Label` in group `vera_subtitle`, and the bridge attached with
`character_path` resolving to the avatar. Two layers prove it:

* `tests/test_godot_scene.py` checks the wiring without an engine: every
  NodePath resolves, every condition the bridge sets is declared, every
  animation exists, and the receiver accepts all seven ops Python can emit.
* `tools/godot_live_check.py` runs the real project headless against the Python
  server. Its transcript asserts a moved body, changed pose conditions, a
  subtitle built from percepts, and arrivals returning to Python. It looks for
  the engine on `PATH`, in `GODOT_BIN`, or under `~/godot-tools`.

`tests/test_avatar.py` still walks her to the cat in the sandbox, and
`tests/test_godot_bridge.py` asserts the frames cross a real socket.

Mapping note: the sandbox is 2-D (x, y), Godot is 3-D, so her `y` becomes
Godot's `z`. `WORLD_SCALE` in the GDScript is the only place to change that.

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
* **The Godot side is a placeholder rig, not the RPG.** `limbs/godot_project`
  has been run under Godot 4.3 headless (`tools/godot_live_check.py`): the body
  moves, conditions switch, the subtitle updates and arrivals return. What it
  does not yet contain is the ArcaneWardrobeRPG character, its meshes and its
  seven real animations — those are asset work, and the condition names are
  already fixed by the bridge.
* **The old 210-script archive is not merged in.** Those modules (memory store,
  retrieval, contradictions, semantics, planning, prediction, metacognition) are
  large and real, and wiring them in is the next engineering pass — not a rename.
  The lattice is the first one ported; the subconscious loop and cognitive
  regions are next.
* **No C++ side of the terminal bridge.** StitchRIP is Python; a C++ host would
  bind through the same one-command surface (`vera` builtin), but none exists in
  the tree yet.
* **The Android folder is a capability probe, not a phone.** `limbs/android.py`
  reports what a Termux host can do; the virtual-phone storage model is written
  down in the hierarchy map, not implemented as a mountable filesystem.

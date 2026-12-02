# Memory has an age

`branches/memory/lifecycle.py` is the half of memory the Codex does not do. The
Codex keeps what happened, verbatim and permanently. This store keeps **how much
of it is left**: every experience is written whole, then decays through four
levels as ticks pass, is held back by rehearsal, and can be forced back towards
— but never to — its original form.

The two stores are deliberately separate.

| | Codex (`codex_bridge.py`) | Lifecycle (`lifecycle.py`) |
|---|---|---|
| keeps | the original record, revisions, provenance | one ageing copy per experience |
| changes a record | never (Law 4) | always: compression is one-way |
| purpose | audit, contradiction, recall by text | what she can actually bring back |
| persistence | vendored SQLite engine | `memory_lifecycle.json`, atomic replace |

A memory that could be restored perfectly from the Codex would not be a memory
with an age; it would be an index. So the lifecycle store does not keep the
original beside the compressed text. That asymmetry is the model. It also means
`fidelity()` cannot be computed by the store: by the time a record is a gist, the
sentence it came from is gone. Callers and tests keep the original when they want
to measure the loss.

## The four levels

Compression is destructive and irreversible.

| Level | Holds | Example | Bytes | Fidelity to the original |
|---|---|---|---:|---:|
| `verbatim` | the sentence as it happened | `saw cat — at (3.1, 2.0)` | 25 | 1.000 |
| `gist` | content words in order; grammar gone | `saw cat (3.1, 2.0)` | 18 | 0.912 |
| `trace` | five weighted keywords; order gone | `saw cat 3 1 2` | 13 | 0.826 |
| `residue` | the name and the tick — the floor | `cat\|t0` | 6 | 0.213 |

Reproduce the table:

```bash
python -m vera_bishop.tools.memory_demo
```

Each level must store **strictly fewer bytes** than the level above it. `_fit()`
enforces that against the *current* text, not against a cap, so a short memory
still shrinks. It also enforces a floor: a level may not shrink below the
residue's own length plus one, because a trace of one word cannot name a subject.
Shrinkage is never traded for namelessness.

`fidelity(original, recalled)` is two measures, because one is not enough:

* token F1 — lost words and invented words;
* character-trigram F1 — lost *shape*, which catches a trace that kept the gist's
  words but not their order or punctuation.

It returns `0.6 × token + 0.4 × grams`, and only exact identity returns `1.0`.
The trace/gist pair is the reason for the second term: both carry the same
tokens after the coordinate is split, and only shape separates them.

## Decay

There is no wall clock in the store. The caller supplies ticks, which is what
makes a run replayable and a test exact.

```
resistance    = 1 + 0.8 × salience + 0.45 × rehearsals
effective_age = (tick - anchor) / resistance
anchor        = last_recalled, or written_tick if never recalled
```

With the default thresholds, a level begins when effective age reaches:

| Level | Effective age |
|---|---:|
| `verbatim` | 0 |
| `gist` | 30 |
| `trace` | 75 |
| `residue` | 140 |

For a salience-0.5 record with no rehearsal, resistance is 1.4, so the levels
arrive at ticks **42, 105 and 196**. A more salient memory resists decay; one that
has been recalled resists it more.

`pass_tick(tick)` is the loop's entry point: the store's clock moves to the
caller's tick but never backwards, a little retrieval effort regenerates, and
everything past a threshold is compressed. `advance(n)` is the same thing on the
store's own clock, for tests and demos. If a record has aged past several
thresholds at once, it is compressed repeatedly in that tick — catch-up is
allowed, but each step still stores fewer bytes than the one before.

At the floor nothing is deleted. After 5,000 ticks the record still exists, still
carries its subject, and still returns non-empty text.

## Rehearsal (the spacing effect)

`recall(record_id)` is not a read-only operation: reading is rehearsal. It moves
the decay anchor to now and adds `0.45` to resistance, so the *next* interval
costs less than the first.

Two identical records, 120 ticks, one recalled at ticks 20/40/60:

| | Level at tick 120 | Bytes | Effective age | Rehearsals |
|---|---|---:|---:|---:|
| left alone | `trace` | 13 | 85.71 | 0 |
| recalled three times | `verbatim` | 25 | 21.82 | 3 |

The same 40 ticks after a first and a second recall:

```
after 1st recall: effective age 21.622
after 2nd recall: effective age 17.391   (ratio 0.804)
```

Rehearsal slows decay; it does not restore what compression already dropped.
A record at `trace` stays at `trace` no matter how often it is recalled.

## Force remember

`force_recall(record_id)` is effortful reconstruction, and it is supposed to be
disappointing.

* **Cost** is `2 + force_count`: 2, 3, 4, … effort.
* **Effort** starts at 4, regenerates 1 per tick, caps at 10. An attempt that
  cannot pay is refused, is not charged, and does not increment the count.
* **Result** is built only from what the record still has — verb, subject and
  written tick — never from the original, which is not stored.
* **Returns fall** with each attempt: the first names the tick, the second only
  what happened, the third only what it was about.
* **Nothing is written back.** The improvement exists in the return value only.
  The stored record stays at its current level.

From a record at `residue` (`cat|t0`, original `saw cat — at (3.1, 2.0)`):

| Attempt | Cost | Effort | Fidelity | Content |
|---:|---:|---|---:|---|
| 1 | 2 | 10 → 8 | 0.455 | `saw cat — tick 0 [r1]` |
| 2 | 3 | 10 → 7 | 0.440 | `saw cat [r2]` |
| 3 | 4 | 10 → 6 | 0.213 | `cat [r3]` |

No attempt reaches 1.0, and there is no fourth clause to find: those tokens are
not stored anywhere. That is the difference between reconstruction and
fabrication, and it is why the returned level is capped at `gist` and flagged
`reconstructed`.

A verbatim record has lost nothing, so force-recall returns it whole and marks it
not reconstructed. The refusal is about degraded memories, not about effort for
its own sake.

## Determinism and persistence

A record id is `sha256(seed | tick | kind | text | write_counter)[:12]`, and the
store never reads the clock. The same seed and tick sequence produce a
byte-identical `to_dict()`, identical recall text, and identical effective ages.

`save()` writes `memory_lifecycle.json` through a temporary file and
`os.replace`, so a killed process leaves either the old file or the new one.
Format version 1 stores seed, tick, effort, thresholds, the write counter, and
every record with its level, anchor, rehearsals, force count and effort spent.

`MemoryLifecycle.open(home)` loads that file if it exists. A restored record keeps
its compression level, its decay anchor and its text — proven by a two-process
test (`TestPersistence`), not by a claim. The running loop saves at the end of
every tick and starts its tick count from the store, so a restart continues at
tick *n+1* rather than making an old memory young again.

## How the loop uses it

Each tick, after the action is executed, the loop writes three kinds of
experience:

* up to two attended percepts — `saw cat at (3.1, 2.0)`, or `social` / `heard
  Tom` when the percept is a voice;
* the action result, when there is a detail;
* her own utterance, when she spoke;
* an `injury` record when energy actually fell during the tick.

Records are written from `focus`, not from every percept: a memory that records
everything equally is an index, not an impression.

Before deciding, the loop asks the store for the thinnest memory whose subject is
in front of her (`topic(present)`) and recalls it. That has three consequences:

1. it rehearses the memory, slowing its decay;
2. it is held in working memory as `rehearsed_memory`;
3. if it has lost detail and she has not said this record at this level before,
   the executive gets it as a `rehearsal` cue.

Executive rule 4b then makes it an action: **a thin memory is said out loud**,
subject to the existing speech cooldown (5 ticks). Once per `(record, level)`, so
the same half-remembered sentence is not a loop. Voice includes the clause only
for a degraded memory — ` I remember it thin: saw cat 3 1 2.` — and makes room
for it before applying the word cap.

Measured over 160–220 real ticks:

```bash
python -m vera_bishop.tools.godot_live_check
# subtitle  ... I remember it thin: saw cat 3 1 2. This.
# memory    686 records, levels {'verbatim': 154, 'gist': 342, 'trace': 186, 'residue': 4}
```

Telemetry is in three places:

* `TickReport.mobius["memory"]["lifecycle"]` — written, compressed, rehearsed,
  record count, level counts;
* `VeraLoop.state()["lifecycle"]` — records, levels, bytes, tick, effort,
  rehearsed, forced, seed;
* `python -m vera_bishop.leaves.headless --ticks 40` prints the aged levels.

The lifecycle is also a declared node in `root/manifest.py`, so `verify()` imports
it with everything else.

## Consolidation: repetition becomes one claim

The lifecycle store gives a memory an age; it does not reduce the number of
things the Codex holds. `branches/memory/consolidation.py` does that second job
without touching an original.

Every twelve ticks the loop offers the life store to the consolidator. Records
are grouped by their exact subject label, and a group becomes one `semantic`
record when all four hold:

* at least **5** experiences of that subject;
* across at least **3** different ticks, so a crowded moment is not a pattern;
* mean salience at or above **0.35**;
* `score = 0.6 × min(1, support / 10) + 0.4 × mean salience` at or above **0.5**.

The written record names the subject, the support count, the tick window and up
to eight evidence ids. Its `verification` is `inferred`, not
`direct_observation`: repetition supports a claim, it does not observe one. The
originals are not edited, and no record is deleted — this is an index over
evidence, not a replacement for it.

The evidence ids are consumed once and the set is saved in
`consolidation.json`, so running the same tick twice writes one summary, and a
restart does not repeat it. A subject that has already been summarised can
qualify again later from *new* records; the old ones are never counted twice.

Measured with `python -m vera_bishop.tools.consolidation_probe --ticks 60`:
189 life records produced 18 summaries covering 151 sources in 1,137 bytes
(5.63 source bytes per summary byte, mean support 8.39). That is a projection
ratio, not disk saved: the Codex still holds every original.

The design is a rewrite of recovered module 103's gate with the wall clock
removed. It deliberately does **not** do semantic clustering, summarisation by
meaning, or deletion; those are named as limits below.

## Memory's neighbours: association and contradiction

Two more recovered engines now read and write alongside memory. Neither changes
the four-level model above; both keep state that must survive a restart.

**Association (106)** is a bounded table of subject → outcome counts
(`association.json`, 256 links maximum). It is written only when an action
reached out of her body and the world answered, so it records what a thing did,
not what she intended. `tea → burn` then lets the executive warn before she
approaches, while reinforcement separately learns to avoid the act. The two
signals are deliberately allowed to disagree: one is about the thing, the other
about the action. A duplicate tick is ignored, so a replayed tick cannot inflate
a count.

**Contradiction (108)** is a journal of claims held open when the forward and
reverse traversals disagree (`contradictions.json`). A repeated tick does not
double-count; two verified traversals close it. While it is open, the executive
refuses to act on the claim and says why instead of silently looking. This is
not memory of the disagreement — the Codex already writes a `conflict` record —
it is the standing decision not to act on an unresolved claim.

Checkpoints (107) and entity identity (109) are not wired. The loop already
persists its state, and this world's labels are canonical, so neither would
change a decision. `wiring_probe.py` shows association carrying a warning across
a restart and runs a forced contradiction through the real tick; the restart of
an open conflict is covered by the build-restart test in `test_wiring.py`.

## Where a thing was: the point ledger

Lifecycle records what happened and consolidation counts what recurs, but
neither answers a spatial question: *is the thing still where I left it?*
`branches/memory/points.py` (`points.json`) keeps one entry per subject with the
last point she observed and the last flag she set on it.

The flag is the whole model. `known:true` means the subject was there when she
last looked; `known:false` means she stood at the point and it was not. **Trust
is exactly `known:true`** — false is not trusted, and a subject with no record
is not trusted either, so a stale Codex cue cannot become a destination on its
own. `deceived` records that the point was true and later lied; `reverified`
records that she saw the subject again, at the new point, after that. Seeing it
again does not erase the history, and the old point is not retroactively made
true.

Two details are load-bearing. The absence test uses the world's raw
transduction (`World.present_labels`), not the tick's `PerceptSet`: the organs
cap and rank what reaches attention, so a sixth object beside her is missing
from the percepts while still in the room. And absence counts only within 0.75
of the point — out of sight from across the room is not a lie.

When a trusted point fails, the flag flips, any `move` goal to that subject is
abandoned on the same tick, and an objection is queued. The executive's rule 4d
speaks it once (`speak`, target `deception`) after the speech cooldown has
passed; the sentence names the subject and says it was there when she last
looked. The objection is persisted with the flag, so a restart does not forget
that one is owed.

The ledger is bounded at 128 points (oldest contact evicted) and 8 objections.
It is journaled with the rest of the tick's stores, so a recovered tick cannot
land a memory record without its point. The default sandbox does not remove
things, so a default run never falsifies a point; the probe takes the cat out to
produce the transition, and says so.

## What is deliberately not modelled

* **No generative reconstruction.** Force-recall is a deterministic template over
  verb, subject and tick. A language model could produce a more fluent guess; it
  would also be able to invent the detail, which is the thing this model exists
  to refuse.
* **No false memories or source confusion.** Compression loses detail; it never
  substitutes a different detail. Confusing one event with another is a separate
  mechanism and is not built.
* **No similarity-based interference.** Recall finds records by exact subject
  label, not by meaning. Two similar events do not blur into each other.
* **No sleep or offline consolidation.** Decay is continuous with ticks. There is
  no phase that compresses faster or replays a day.
* **No affect-driven salience.** Salience comes from the percept, not from how
  frightened or happy she was. Emotion already reaches behaviour through
  `personality`, but it does not yet decide what is worth remembering.
* **No memory of inner states.** She remembers percepts, actions, utterances and
  injuries. A mood, an intention or a pain that never became a record is not
  remembered, even though `face.py` may have shown it.
* **The Codex still grows.** Consolidation projects repeated subjects into a
  summary, but the verbatim originals are append-only by Law 4 and the semantic
  records accumulate too. No record count is ever reduced.
* **No record-count bound.** Compression shrinks the text, not the table: every
  record keeps its id, timestamps and counters, so a very long run grows in
  record count even as each memory gets smaller. Pruning or archiving residues
  is not built, because the rule is that nothing is ever deleted.
* **No encryption or access control at rest.** `memory_lifecycle.json` is plain
  JSON in the Codex home, like the rest of the sandbox.
* **No clock, no real time.** Two runs of the same ticks are identical; a run
  left idle for a day does not age.
* **No belief revision beyond a point.** The point ledger flags one subject at
  one coordinate. It does not reconcile two memories of the same subject at two
  places, rank sources, or model who moved what. "Deception" is the observation
  that a trusted point is empty, not an attribution of intent.

## Verify it

```bash
python -m unittest vera_bishop.tests.test_memory_lifecycle -v   # 31 tests
python -m unittest vera_bishop.tests.test_consolidation -v       # 12 tests
python -m unittest vera_bishop.tests.test_point_trust -v         # 23 trust tests
python -m unittest vera_bishop.tests.test_tick_commit -v         # 13 commit tests
python -m vera_bishop.tools.memory_demo                          # the tables above
python -m vera_bishop.tools.consolidation_probe --ticks 60       # repetition and consequences
python -m vera_bishop.tools.point_trust_probe                    # true → false → objection → reverified
python -m vera_bishop.tools.tick_commit_probe                    # a cut-short apply and its recovery
python -m vera_bishop.tools.wiring_probe --ticks 40              # the three wired engines + restart
python -m unittest discover -s vera_bishop/tests -t .            # 718 tests, OK, 5 skipped (2026-11-17)
python -m vera_bishop.tools.godot_live_check                     # needs GODOT_BIN; not run this pass
```

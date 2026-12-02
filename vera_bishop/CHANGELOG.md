# Vera Bishop — version record

> **Historical version record; not a planning authority.** Current planning: [documentation/00_MASTER_PLAN.md](../documentation/00_MASTER_PLAN.md).

Every entry states what changed, what proves it, and what it supersedes. A
version that only says "improvements" is not a version.

## 5.2.54 — 2026-10-30 · One predecessor, stated as policy

Rebuilds leave the previous home beside the active one, and nothing said how many
copies should accumulate. `corpus --retention` now names the policy and measures
what is kept; `corpus --prune` removes only generations beyond it and never
touches the active home.

The policy is one generation: enough to recover from a bad rebuild, not enough to
accumulate copies of a corpus that is disposable by construction. Pruning refuses
while the active corpus fails its check — deleting the fallback while the thing it
backs up is broken would remove the only copy that still resolves.

Measured on the live home: 872 active records in 49,750,016 bytes, one kept
predecessor of 1022 records in 64,458,752 bytes, nothing prunable.

Three tests hold it: the kept and prunable generations are separated by age,
prune removes only the older one, and prune refuses when the active corpus is
broken.

## 5.2.53 — 2026-10-30 · The corpus is rebuilt without its own output

The exclusion policy was a promise until a corpus was built from it. Built into
an empty home, the academy corpus now stores 872 records in
49,750,016 bytes, against 1022 in 64,458,752 before —
22.8% smaller — with no superseded records at all, because a fresh ingest has
nothing to supersede.

The difference is more than the two excluded parents. They held 116 records;
the other 34 are superseded history, which a fresh ingest does not carry at all —
the rebuilt corpus has 0 superseded records against 91 before. Every declared
marker still resolves, and the previous corpus is kept at `.corpus/qaz_codex.prev`
rather than deleted.

The probe no longer assumes `academy.json` is ingested: it counts chunked parts
from any source and still shows a stored example with its character offsets.

## 5.2.52 — 2026-10-30 · A rebuild does not store its own output

A declared source can now name `exclude` paths. Discovery skips them, counts each
under `skipped_by_reason["excluded"]`, and the bridge carries the list through, so
nothing disappears silently.

The academy source excludes `data/academy.json` and `site/index.html`: both are
written by `qaz_academy build`, both are already in Git, and together they are the
largest avoidable share of the corpus. Measured from the live corpus, those two
parents are 116 records and 13,674,530 bytes — 22.0% of all content and 92% of
every superseded byte (57 records, 6,749,667 bytes).

The existing corpus is unchanged. Nothing is deleted and the old records stay
readable; the saving applies to the next corpus built from an empty home.

Three tests hold it: discovery counts exclusions without reading them, a rebuild
honours a source's declared exclusions, and the declared academy source names its
own build output.

## 5.2.51 — 2026-10-30 · The cost names the files that own it

`corpus --cost` now groups content by parent file, summing chunked parts, and
prints the ten largest with their record and superseded counts, so the total is
attributable instead of abstract.

Measured: the ten largest parents hold 48.6 MB of 62.1 MB (78%), and two of them
are this repository's own generated output — `qaz_academy/data/academy.json`
(6.99 MB) and `qaz_academy/site/index.html` (6.68 MB). Their previous generations
account for 6.75 MB of the 7.34 MB held as superseded history (92%), yet the file
has no free pages, so compaction reclaims nothing: the cost is the content.
Whether the corpus should keep ingesting build output is a separate decision,
now one that can be made from names rather than a total.

One test holds the attribution: two chunks of one file count as a single parent,
the largest parent sorts first, and history bytes are attributed to the file that
holds them.

## 5.2.50 — 2026-10-30 · The corpus reports what it costs

`corpus --cost` measures the file instead of guessing: bytes on disk, live
content, metadata, free pages, and the share held by superseded records.
`corpus --compact` vacuums a corpus that passes its check and reports the bytes
reclaimed. History is never dropped — a vacuum rewrites the file without free
pages and leaves every record, superseded ones included, in place.

Measured on the academy corpus: 64,479,232 bytes for 1022 records, 62.1 MB of
content, 7.0 MB of it superseded history (11.8%), and no free pages. Compaction
reclaimed 20,480 bytes — five partially filled pages — so the file is already
dense: the cost is the content, not fragmentation, and deleting history is the
only way to shrink it meaningfully.

Three tests hold it: cost separates live content from history, compaction keeps
every record, and compaction refuses a corpus that fails its own check.

## 5.2.49 — 2026-10-30 · The corpus refuses two current generations

The supersession fix is only proved after the fact. A later rebuild that failed
to link an old generation would leave a citation with two answers again, and
nothing would fail. `corpus --check` now groups the current chunk labels by
parent file and refuses more than one generation, naming the file, the counts
and the rebuild that clears it.

Three tests hold it: two generations are reported, superseding the older one
clears the report, and several parts of one generation are not mistaken for two.

## 5.2.48 — 2026-10-30 · One current generation per file

The academy corpus had grown a second generation of `academy.json` parts. The
cause was in the part label: `#part-0007-of-0029` names the total, so a file that
gained a part changed every label at once. Re-ingestion looked for the old record
by its exact label, found nothing, and left the previous generation readable — so
one citation had two answers, part 7 of 29 and part 7 of 30.

Chunked ingestion now finds the previous generation by source prefix and part
index, not by the full label, and links every older part to its replacement with
`supersedes` — including when the new part is itself unchanged. Parts beyond the
new count are superseded by the final part, so a file that shrinks cannot strand a
tail. Reads (`_load_records`, and therefore recall and QAZ's evidence walk) exclude
superseded records by default; `find_source_records` still returns history by
exact label, and `include_superseded=True` restores the old scan when a caller
wants history.

The durable corpus was reconciled by a normal rebuild, not by deleting it:
`python -m vera_bishop.tools.corpus --rebuild` reports 1022 records with 91
superseded, `academy.json` holds 59 stored parts and **30 current**, and `qaz next`
prints one record for part 7 instead of two. 931 records are current.

Proved by `test_a_changed_part_count_supersedes_the_older_generation`: a file is
ingested at two parts, changed to three, and the test asserts three current parts,
all from the new generation, with the old parts kept rather than deleted.

## 5.2.47 — 2026-10-29 · Eight archives pulled, three were already here

The pull list was acted on instead of trusted. Eight archives were fetched, and every file
was diffed by basename against this tree before anything was adopted.

The ranking was wrong in one direction: `VERA_BISHOP_BUILD_211_RUNTIME_KERNEL` (226 of 226
files present), `Vera_Bishop_Codex_Mobius_0.1.0` (30 of 30) and
`QAZ_v2_1_Computing_IT_Curriculum_Build` (48 of 51, the rest `.pyc`) are this repository
zipped, and `VERA_FULL_REVIEWED_SCRIPT_BUNDLE` is 212 `.pyc` beside sources already here.
Four archives are genuinely new: the `QAZ_v1_7` key-recovery package (75 of 77 absent), the
CI02 v2.3 lesson pack (30 of 33), VeraBridge `0_6_1` (93 of 338, four ADRs and 18 Kotlin
files) and a scored variant pack in `vera_remaining_66_files` (33 of 67).

231 files were extracted to `intake/drive_pull_2026-10-29/` with each source archive's md5 in
`PROVENANCE.json`; `catalog/INTAKE_2026-10-29_DRIVE_PULL.md` records the comparison. Nothing
extracted has been read or adopted.

## 5.2.46 — 2026-10-29 · Vera stuff.zip: identity pinned, contents sealed

The largest object in `Vera files` was described as never opened. It is now measured
instead: id `1BzpVx4WioOMkJCE12dVb0fZWc6TMr3YS`, 5,241,317,525 bytes, md5
`f7909d2bfe165d7ad14f27c66f4a2a31`, modified 2026-10-26.

Two routes to its contents were tried and both closed. The Drive download stage refused
it — 5.2 GiB against a smaller temporary store — and a Range request for the ZIP central
directory was redirected to `accounts.google.com`, which means the file is not shared for
anonymous access. Neither is a bug in this repo; both are limits of the environment, and
both are now written down where the pull list lives, next to the md5 that will verify
whatever copy is eventually pulled.

No claim is made about the contents. The archive remains unopened.

## 5.2.45 — 2026-10-29 · The folder, counted by group

With all 639 children named, the prose description could be counted: 75 upstream repository
mirrors, 26 `ArcaneWardrobeRPG-*` builds, 13 `grok-workspace` exports, 9
`BOOK_NOVEL` copies, 6 `Tripo3d_*` vendor bridges, and 510 items of authored work and
residue. The index prints the rule beside the counts and names where the rule misses
(`cocos2d-x-4.zip`, `Megatron-LM-multi-query-attention.zip`).

It also corrects a claim. "From `AI-master.zip` onward the folder is a mirror" was right
about the middle and wrong about the end: authored zips resume after the mirror span and
run to position 605. Authored work is not a prefix of this folder.

A pull list follows — fifteen archives that are not re-downloadable, headed by
`Vera stuff.zip` (4.88 GiB, never opened), with the 75 mirrors and 6 vendor drops marked
skip. No size is claimed that was not measured.

## 5.2.44 — 2026-10-29 · 639 of 639 named

The five-page walk was run again and every page diffed name for name against
`drive_organization/VERA_FILES_INDEX.md`. Pages 1, 3 and 4 matched exactly. Three
entries had been missing, not two:

- page 2: `Certainly! Here's a Python program … eBooks---.pdf`
- page 5: `personality_v5 (1).py`
- page 5: a **second child** named `CCCApplicationFinal-BerkeleyCityCollege.pdf`

The third is the one that mattered. The folder really does hold two files under that
name, and the previous pass read the repeat as a transcription error and removed it — so
the list was short by one *and* concealed a duplicate worth seeing. Names are not unique
in Drive; a list keyed on names cannot dedupe.

The folder is **639 children under 638 distinct names**: five pages of 100 + 150 + 150 +
150 + 89. The earlier 638 came from three ID-only pages (300 + 300 + 38), so a single
item separates the two readings and it is left unexplained rather than smoothed: the
walk enumerates what it counts, so 639 is what the list can defend.

The class table was re-derived from the new list against a rule now printed beside it
(`.py`/`.py.txt` = Python scripts and dumps, other `.txt` = text dumps): 204 zips,
177 PDFs, 80 markdown, 110 Python, 12 text. The 5.2.42 counts for PDFs, Python and text
dumps do not reproduce under any rule that can be written down, so they are superseded
rather than carried forward.

## 5.2.43 — 2026-10-29 · Where the two gaps are

Page 3 of the name walk was re-read and diffed against `VERA_FILES_INDEX.md`: 150 names,
no discrepancy. That is worth recording because it converts "two names missing" from an
unknown into a located gap.

With page 3 clean, page 2 was transcribed at 149 of its 150, and one further page is
short by one. The tokens from the walk have expired, so the two cannot be recovered
without a fresh pass of the same five pages. The index says exactly that, and no longer
implies the gap could be closed from the existing record.

Nothing else changed. 636 of 638 remains the honest count.

## 5.2.42 — 2026-10-29 · 636 of 638 named

`drive_organization/VERA_FILES_INDEX.md` carries every child of `Vera files` that could
be named: **636 of 638**, with the class table — 204 zips, 176 PDFs, 80 markdown
documents, 73 Python scripts and dumps, 48 text dumps, and the rest.

The names change the reading of the folder. Roughly the first 400 are authored work:
the script dump, the VERA document set, the PHASE2 and QAZ packs, the README family,
the workbooks, the life-science series. From `AI-master.zip` onward it becomes a
**third-party source mirror** — NumPy, Pandas, SciPy, scikit-learn, TensorFlow, Keras,
OpenCV, Airflow, Spark, Theano and about eighty more upstream repositories — followed
by nineteen `ArcaneWardrobeRPG-*` builds and eight `BOOK_NOVEL` copies.

Two names are still missing, and the index states that plainly rather than rounding to
638. One name had been transcribed twice; the subtraction is shown.

## 5.2.41 — 2026-10-29 · The folder is 638

`Vera files` is **638 items**, not 260. Three ID-only pages — 300, 300, 38 — walked
it to the end; the last carried no next token, so this is a total. The 260 recorded
an hour earlier was one six-page reading at a smaller page size, never a bound, and
the inventory now says so.

Nothing about the folder's *character* changes; the scale does. The PDF set alone
runs from the fifteen-volume life-science series through five `Ultimate_Learning_
Compendium` volumes, five `Volume_…_EXPANDED` volumes, twenty-odd workbooks
(`Vera_Script_Workbook`, `…_REBUILT`, `Vera_Long_Horizon_…`), four
`StitchReaper_Technical_Education_Manual` copies and four QAZ charter copies. The
script dump holds a full memory subsystem — compression, migration, indexing,
bridging — that no local snapshot contains.

The resume record now states `count_complete: true` and stores no token: the count
needs no further pass. Naming the remainder does, and that is written down rather
than implied.

## 5.2.40 — 2026-10-29 · Four gaps closed, the fifth counted to 260

The inventory's "not read" section is gone. `NOTION CONTENT` is complete: **61
items**, chunks `001`–`037` contiguous, `035` split nineteen ways and `037` six,
plus the probe file. `Ai models to eat` and the first `Random find` return **no
children at all** — recorded as no children, because the API cannot distinguish
empty from inaccessible. The second `Random find` **does not resolve**: its ID came
from the root listing this morning and now answers "folder not found". Recorded as
unresolved rather than quietly dropped.

`Vera files` is **260 items across six pages** and still going. It is the folder the
estate has been guessing about, and the guess was too small: the Vera master source
document `001-260` with nine variants, twenty-odd memory-subsystem modules, four
self-prompting engines, the `PHASE2_*` documents, four `MASTER_PLAN_ROADMAP-QAZ_CHARTER`
copies, a README family of the exact shape the duplicate registry has carried as
"not compared" since 2026-10-24, and 4.88 GiB in one zip.

The resume token is committed in `drive_organization/ENUMERATION_RESUME.json`, so
the next pass starts at item 261 instead of re-deriving the first 260. No Drive
write was made.

## 5.2.39 — 2026-10-29 · Five hops, five IDs

The `BOOK_NOVEL` path was recorded as a path of names. Every hop now carries its
Drive ID, each read on 2026-10-29: the hierarchy, `StitchReaperguildOS`,
`01_ANDROID_HOST`, `storage`, `BOOKS_AND_NOVELS`, `BOOK_NOVEL`. `storage` has
exactly one child, so the books sit in the Android host by structure rather than by
convention.

A path of names is a description; a path of IDs is something a reader can follow
without searching for each level first. The five layer IDs under `BOOK_NOVEL` were
already present, which is why the gap was survivable — but survivable and correct
are different things.

## 5.2.38 — 2026-10-29 · BOOK_NOVEL is where the books belong

The 2026-10-29 inventory said `BOOK_NOVEL` was no longer a root child but that the
capture had not established its parent, so it declined to name one. The parent is
known and the inventory now says it: `STITCHREAPER OS HIERARCHY / StitchReaperguildOS
/ 01_ANDROID_HOST / storage / BOOKS_AND_NOVELS / BOOK_NOVEL`
(`1fiWbhcOgyqeGcUYut1zN7mYjYi0qM8jw`). The five layers are unchanged.

An inventory that says "parent unknown" about a folder whose parent is recorded in
`catalog/00_MASTER_INDEX.md` is not being careful, it is being uninformed. The two
documents now agree, and the change table says where the folder sits instead of only
that it moved.

## 5.2.37 — 2026-10-29 · The map renamed, the log continued, the mirror refused

Two of the three reconciliation actions were applied to the Drive.
`MASTER_INDEX.md` in the hierarchy is now `PROJECT_MAP_AND_SESSION_LOG.md`
(`1MV3We6J…`, bytes unchanged), and `SESSION_LOG_2026-10-24_TO_2026-10-29.md` sits
beside it carrying the four missing entries. The third — replacing
`00_MASTER_CATALOG/00_MASTER_INDEX.md` with the repo copy — was refused with HTTP
403 on content replacement. That file is unchanged at 10,556 B and still lists
`BOOK_NOVEL` at root, so it is recorded as blocked rather than described as done.

The log is a continuation file, not an in-place append, because the content tool
overwrites whole bodies: adding four entries by retyping 10,792 B is how a document
quietly loses a paragraph. The new file's first line names what it continues.

A metadata write succeeding while a content write is refused is itself the useful
finding: the connection can rename a document but cannot replace one, so any plan
that depends on writing Drive content needs a scope change, not a retry.

## 5.2.36 — 2026-10-29 · Two files called MASTER_INDEX, and neither is a copy

The 236-byte gap between the hierarchy's `MASTER_INDEX.md` (10,792 B) and
`00_MASTER_CATALOG`'s (10,556 B) looked like one document at two revisions. Both
were downloaded and hashed instead of assumed: their section lists share nothing.
The hierarchy copy (`f37842f2…`, modified 2026-10-06) is a project map with a dated
session log. The catalog copy (`db34b9ef…`, modified 2026-10-25) is a record
inventory with IDs and a status vocabulary. Neither supersedes the other, so the
shared filename is the defect, not the content.

`drive_organization/MASTER_INDEX_RECONCILIATION.md` records the provenance, an
eight-row table of where the two contradict each other and the tree, an authority
split by question, and three owner actions with reversals. None was taken: this
pass made no Drive write.

The repo's own catalog still called the scaffold 20 layers and listed six root
entries. It now says 21 and lists the ten the 2026-10-29 reading found, and names
the Drive copy of itself as an earlier state rather than a peer.

## 5.2.35 — 2026-10-29 · S46: the inventory read from the Drive, not from itself

The 2026-10-24 inventory described a Drive that no longer exists. It has been
re-read against the live tree, and the differences are recorded as facts instead
of being folded quietly into new numbers.

Root went from 5 entries to 10, and `BOOK_NOVEL` is no longer one of them. The
hierarchy's `QAZ/` folder is gone; `StitchReaperguildOS/20_QAZ_ACADEMY` appeared
on 2026-10-24, so the scaffold is 21 numbered layers now. `BOOK_NOVEL` is five
folders — index, source, chapters, reconstruction, review. `Base` is 37 entries:
three folders left, two documents arrived. `MASTER_INDEX.md` is still 10,792
bytes and was last written 2026-10-06; the living map has not moved in 23 days. A
second master index sits in `00_MASTER_CATALOG`, 236 bytes smaller, and the two
are unreconciled. `Vera files` holds a 5.24 GB zip — larger than everything else
in the inventory combined.

S46's done-condition was "reflects current Drive tree". It does, and the document
now says which parts it did **not** read: `Ai models to eat`, both `Random find`
folders, most of `Vera files`, most of the Notion chunks. An inventory that hides
its own gaps is the defect this volume set exists to remove.

`drive_organization/PROVENANCE.json` re-records the digest of the one file that
changed, and this README with it; the other three are still byte-identical to
both snapshots, and the note
field names the divergence and the reason. No code changed — the suites are
unaffected, and `make drive` is what proves the record.

## 5.2.34 — 2026-10-29 · M-3: the last gap, and one verifier instead of three

`drive_organization/` sits at the root now: DRIVE_INVENTORY.md, MIGRATION_LOG.md,
MISSION_PASS_2.md, README.md and REVIEW_QUEUE.md, byte-identical to both
snapshots and recorded in `drive_organization/PROVENANCE.json`. MASTER_ROADMAP
S46 named `drive_organization/DRIVE_INVENTORY.md` while no such path existed; it
resolves now.

S46 is **not** marked done, and the difference is the point: the task is to
*refresh* the inventory against the current Drive tree, and promotion cannot make
a document newer than it is. The path is fixed; the refresh stays open.

Three folders were about to carry three near-identical verifiers — the exact
duplication `make dupes` exists to name. `scripts/check_provenance.py` is the one
verifier now: files, sizes, hashes, JSON parsing, and an `absent` list that turns
a decision ("the delivery screenshots stay in the snapshot") into a failing rule.
`dictionary_pack/check.py` and `deliverables/check.py` are two-line entry points
over it, so every documented command still works; `make drive` is the third. The
redundancy baseline was re-recorded afterwards, as an explicit act rather than an
automatic one.

Pack 8 files · deliverables 5 documents + 1 absent rule · drive_organization 5
files — 0 failed. Suite 670 tests (5 skipped).

## 5.2.33 — 2026-10-29 · M-2: the delivery record, and the images left behind

V06.04 said to promote the five terminal documents and leave the screenshots in
the snapshot. Both halves are now facts rather than intentions. The
`STITCHREAPEROS_RECONCILIATION_2026-10-24.md` record and the four
`…_TERMINAL_*` versions sit in `deliverables/drive/`, byte-identical to both
snapshots, with hashes in `deliverables/PROVENANCE.json`. `deliverables/check.py`
verifies them and is wired into `make check` as `make deliver`.

The second half is a rule, not a note: the same check **fails** if a
`stitchreaperos/` image tree appears at the root. Leaving the boot frames and
terminal screenshots in the snapshot was a decision about what the root is for;
a comment would let the next pass copy them "for convenience" and nobody would
notice. A failing check notices.

What remains unpromoted in `deliverables/` is named by the generated gap table
rather than implied: `SOURCE_INDEX.md`, the v1.0.0 tree source, the architecture
and gap register, and the images themselves.

Deliverables check: 5 documents, 0 failed. Suite 670 tests (5 skipped).

## 5.2.32 — 2026-10-29 · M-1: the dictionary pack comes home

V06.04 listed three groups of files that exist and were never carried forward.
The first is closed. `dictionary_pack/` — 8 files, 2.2 MB — now sits at the root,
byte-identical to both snapshots: `diff -rq v0.4.0/dictionary_pack
v5.2.0/dictionary_pack` printed nothing, so there was no version to choose
between and nothing to decide.

This is also roadmap S38 and S39, which had been asking for exactly these two
things: `dictionary_pack/check.py` verifies all eight files against the sha256
recorded in `PROVENANCE.json` and parses both JSON payloads, and
`dictionary_pack/README.md` says what the pack is, what it is not, and why it was
unreachable. `make check` now includes `make pack`.

What it is: an English-first multilingual visual dictionary, offline pilot — v1.7
(five A-headwords, with a Norwegian Bokmål sense/audio fix where `adresse` is the
postal noun and `tale` the formal-speech noun) and v1.8 built from it by
`build_v1_8.py`, with translation coverage and a validation report. What it is
not: complete, or reviewed. `qaz_academy/docs/catalog/SOURCES.md` records
native-speaker review as pending, and promotion does not change that.

Pack check: 8 files, 0 failed. Suite 670 tests (5 skipped).

## 5.2.31 — 2026-10-29 · Redundancy becomes a gate

5.2.30 removed the six `save` copies by hand. This release makes sure the next
one cannot arrive quietly: `harness/redundancy_baseline.json` records the seven
remaining shapes by the digest of their structure, and `make dupes` fails when a
shape appears that is not recorded. `make check` now includes it, so the gate
runs where the other gates run.

The two directions are deliberately not symmetric. A **new** shape is new
duplication and fails. A shape that has **disappeared** is reported as stale and
does not fail, because the baseline shrinking is the tool working; leaving the
entry would turn the file into a list of things that used to be true. Site counts
are not identity either — a fixture used by a fifth test is the same shape doing
its job, and failing on it would train people to rewrite the baseline without
reading it.

Proven to bite, not just to pass:

```
$ python -m vera_bishop.harness redundancy --root /tmp/dupe-demo --check --baseline /tmp/empty_baseline.json
  gate: 1 current, 0 accepted, 1 new, 0 stale
    NEW 3 statements × 2 sites — alpha / beta
exit 1
```

Against this tree the same check prints `gate: 7 current, 7 accepted, 0 new, 0
stale` and exits 0. Suite 670 tests (5 skipped).

## 5.2.30 — 2026-10-29 · One write policy, and the bytes it had to keep

5.2.29's redundancy pass found six copies of `save` across the persistence
modules. This release acts on that measurement instead of filing it.

`bark/persistence.py` now owns the one JSON write policy — `dumps(indent=1,
sort_keys=True, ensure_ascii=False)`, serialise *before* touching the file, write
`<name>.tmp`, `os.replace` — and the stores call it. Eight stores, not six:
`reinforcement.py` and `goals.py` carried the same policy with a different first
line, and leaving them inline would have been the same drift one commit later.

`tests/test_persistence.py` pins the format byte for byte
(`'{\n "a": "é",\n "b": 2\n}'`), proves that a payload which cannot be
serialised leaves the previous file intact with no temporary behind, and
round-trips two of the real stores. Every existing persistence test still passes
unchanged, which is the point: same bytes, one implementation.

Measured after: 184 files, 7 redundant function-shape groups (was 9), `save`
absent. The seven that remain are named in V10.05 §6 rather than merged blind —
the `open` loaders differ in what they return, and `hot_room` is a fixture meant
to be identical in four tests.

Suite 664 tests (5 skipped).

## 5.2.29 — 2026-10-29 · The diagnostics harness, built and measuring

V10.05 designed five pieces for "tell me the line and what went wrong" and said
plainly that nothing was built. All five exist now in `vera_bishop/harness/`,
each with tests: **tags** (six tags, not sixty; a `Diagnostic` carries its source
line and its subject), **log** (one JSON object per line in
`logs/<script>-<date>.jsonl`, append-only, git-ignored, messages clipped at 300
characters so a record can never become a document), **stats** (min · p25 ·
median · p75 · max, the max/median ratio, and a median × [0.5, 2.0] band),
**redundancy** (identical bytes by SHA-256, and identical function *shapes* with
identifiers blanked) and **sectional** (a name-filtered slice of the existing
unittest suite — no second test framework).

Measured on this tree rather than asserted:

```
stats       182 .py files · median 6,547 B · max 50,332 B · ratio 7.69
            77 files outside the band
redundancy  1 identical-byte group (15 empty __init__.py) and 9 identical
            function shapes — 6 copies of save, 5 of open/open_log,
            4 of the hot_room fixture
sectional   41 tests match "memory", 16 match "harness"; both slices pass
manifest    65 nodes, 0 broken
```

The redundancy report is the first evidence for something V10.03 only argued:
the persistence modules repeat one `save` body six times. Nothing was merged —
the tool reports, and a report never rewrites. Compression stays a measurement
rather than code, because V10.05's own rule is that per-script compression buys
nothing and git already zlib-compresses objects.

Suite 655 tests (5 skipped).

## 5.2.28 — 2026-10-29 · The APK's dex, checked; the device lane, written

5.2.27 ended with "nothing was installed on a phone". That is still true — but
the reason is now specific rather than general, and one class of failure that
used to be invisible is checked.

`android_probe` gains **apk dex**: it parses `classes.dex` from the header
(string, type and class tables, no tool dependency) and asserts that the
launcher class is defined, that every `Lvera/` type the dex names is defined in
it, and that every type it names but does not define resolves in
`platforms/android-34/android.jar` or `kotlin-stdlib.jar`. A miss there is a
`NoClassDefFoundError` the moment the phone first touches the class — the one
failure manifest inspection cannot see. Measured on the built APK: 1322 types,
1019 defined, 10 app, 303 external, **0 unresolved**.

Writing the parser found its own bugs, and both were fixed rather than waived.
`class_def_item.class_idx` indexes the *type* table, not the string table, so
the first version "defined" the strings `"\n"` and `"\nbase path: "` and
reported the app's own classes missing. d8's desugaring synthetics then showed a
second: a referenced type is only unresolved if the dex does not itself define
it, and `dalvik/annotation/*` are runtime system annotations `android.jar` does
not stub.

`android_probe` gains **device** too. It installs the APK on an attached phone,
reads the ephemeral port from `logcat -s VeraHost:I`, forwards it, and speaks the
wire — ping, caps, list, read, traversal refusal — then scans logcat for `FATAL
EXCEPTION` and saves a screencap. `MainActivity` announces `listening=<port>`
for exactly this. The lane is written and **not yet run**: there is no phone
here, and `/dev/kvm` is `root:kvm` with no sudo, so an emulator cannot boot
either. It prints `SKIP device install: no device attached (adb devices is
empty)` instead of a tick.

Probe on a host with the toolchain: five PASS lines, `RESULT failed=0
skipped=0`; without the toolchain, three SKIPs with reasons and exit 0.

## 5.2.27 — 2026-10-28 · The phone lane: a signed APK and a host contract

Volume 2 called Android a declared seam and named the block: *"a real APK build
needs JDK/SDK"*. That block is gone — JDK 17, Kotlin 2.0.21 and SDK 34 — and the
first artefact exists.

`android_host/` — a read-only host (`vera-host/1`) that serves one storage root
over loopback: `CAPS`, `PING`, `LIST`, `STAT`, `READ`, and honest `ERR` codes.
`..`, absolute paths, `.` segments, backslashes, over-long paths and symlinks
that leave the root are refused, and the rules are **data**
(`protocol/cases.tsv`) the Kotlin test drives: 19 cases, 5 allowed, 14 rejected.
The root is a constructor argument rather than a constant, because A02/A07 (one
root or two stores) is still the owner's decision and code that guessed would be
answering it for them.

`limbs/android_host.py` — the client, twelve tests against a fake host that
refuses traversal *itself*, so a client that stopped checking would not be
flattered by a permissive stub.

`tools/android_probe.py` — four layers, each skipped with a reason when its
toolchain is absent: path contract, live wire against a real JVM process, APK
signature, APK manifest. CI has no JDK; it prints `SKIP path contract: kotlinc
not found` rather than a tick that means "we did not look".

Measured on a host with the toolchain: `android_probe` exit 0, `CASES
expected=5 rejected=14 failures=0`, live wire ping/caps/list/stat/read plus
traversal and missing-file refusals, `vera-host.apk` 704,939 bytes signed,
package `vera.host` with `MainActivity`, min 21 / target 34, and **no storage
permission** — the mount is not decided, so the app reads only its private
directory. Suite 639 tests (5 skipped); mirror 206 files.

L7 was tightened rather than waived. The law's allowlist now names both loopback
bridges and asserts each names `127.0.0.1` and never `0.0.0.0`, so a socket
import cannot quietly become a network client.

Not proven: nothing was installed on a phone; sensors, Termux interop and the
mount remain unimplemented; no `/sdcard` access exists.

## 5.2.26 — 2026-10-28 · The archive's two real gaps, ported and declared

`V06.08` ruled ten of the eleven archive domains reference-only and named the two
things worth taking. Both are in the tree now.

`bark/validation.py` — seven boundary primitives (`require_type`,
`require_nonempty_string`, `validate_range`, `validate_unit_interval`,
`require_mapping`, `require_sequence`, `_describe`) ported from the archive's
`core/validation.py`. The archive mixed `TypeError` and `ValueError`; every refusal
here is the existing `DataContractError` carrying `context={"name", "expected",
"got"}`, so a caller catches one family instead of two. The tree had no validation
module at all before this — a grep for `def require_type|validate_unit_interval|
require_mapping` over the package returned **0**.

`trunk/bus.py` — the bus could add subscribers but never remove them, which is a
leak no type checker sees. It gains `unsubscribe`, `subscriber_count`,
`Event.to_dict`/`from_dict`, an `EventLog` that records every kind exactly once
through `"*"` and writes JSON lines by rename (a truncated final line costs one
event, not the log), and `replay`, which delivers recorded events **without**
appending history or consuming a sequence number — so a replay cannot make the
live history disagree with the tick that produced it. The manifest has described
this module as a "synchronous, replayable event bus" since 2026-10-25; until now
nothing could replay it.

`root/manifest.py` — 59 nodes, and `bark` now declares all five of its modules.
`bark.workspace` had been in the tree without a node since 2026-10-25; it was not
this pass's omission, it was a pre-existing one, fixed with the new module rather
than beside it.

`__version__` in `__init__.py` said **1.0.0** while `VERSION` said 5.2.26 — the
second time this pair has drifted, after 5.2.17 against 5.2.21. It now reads
`VERSION` rather than repeating it, and `tests/test_version.py` asserts the three
declarations agree: the file, the package attribute, and the newest dated
changelog entry. That drift was invisible for as long as nothing compared them.

`branches/affect/personality.py` — the first real call site for the port.
`Ocean.validate()` hand-rolled `0.0 <= value <= 1.0` and now calls
`validate_unit_interval`. That is a behaviour change rather than a refactor:
`isinstance(True, int)` is `True`, so the old check accepted `True` as a valid
trait. The `DataContractError` import it no longer needs is gone.
`branches/cognition/lattice.py` keeps its bare `ValueError` deliberately —
`tests/test_lattice.py` pins it twice, so retyping that error is an API decision,
not a tidy-up.

Measured: `verify()` nodes **59**, ok True, broken `[]`; `test_validation` **22
tests**, `test_bus` **16**, `test_version` **4**, `test_personality_contract`
**9**, full suite **626 tests OK (skipped=5)**; `qaz_academy` **110 OK**; mirror
**203 files identical**; `docs/build_volumes.py` exit 0. The
suite caught the drift the moment the first two files landed — `test_mirror`
failed and `--apply` restored the split copy, which is the check working as
intended rather than a repair made by hand.

## 5.2.25 — 2026-10-28 · Every lesson cites recovered material instead of itself

The syllabus cited each lesson's own pack — true, and useless. `tools/catalog_map.py`
now resolves all 360 lessons to the record in the `qaz-academy` corpus that holds
their subject: a section-level match when the lesson's subject words appear in a
recovered document's heading (66 lessons), and the corpus's own domain document
when only the subject family matches (294 lessons — `languages` → Domain 5
*Language & Communication*, `programming` → Domain 9 *Computing & IT*). Zero
lessons are unmapped; a row that cannot resolve is written with its reason
instead of a guess.

The map is a committed artefact (`qaz_academy/data/lesson_resources.json`, 16
distinct recovered documents), regenerable byte-identically, and checked:
`--check` recomputes it from the corpus and syllabus and exits 1 on drift, 2 when
the corpus is absent. `qaz_academy.lesson_resources` reads it, so
`python -m qaz_academy syllabus --unit …` prints the recovered record as the
citation and keeps the pack on its own `pack` line — nothing is dropped.

Measured: `--check` **360/360 lessons · 66 section-level · 294 family-level · 0
unmapped**; `qaz_probe` `mapped citation resolves: True`, `all checks passed`;
full suite **575 tests OK (skipped=5)**, `qaz_academy` **110 OK**.

## 5.2.24 — 2026-10-28 · The corpus has a home that survives the restart

The 901-record academy corpus lived in `/tmp/qaz_codex_full`, which a runner
restart deletes. `vera_bishop/tools/corpus.py` makes it a declared artefact:
`.corpus/qaz_codex` under the workspace (`--home` or `VERA_CODEX_HOME` override),
two declared ingest sources with the file counts they produced, and three
markers that must exist after a rebuild — the syllabus's first lesson, the 28
parts of the science compendium, and the 18 parts of the charter PDF's text. A
declared source that is missing exits 2 instead of building a smaller corpus.

Measured: `--rebuild` ingested 401 + 145 files in 12 s → **902 records**, then
`--check` in a fresh process exited 0 with `durable True` and every marker
present; `qaz_probe --home .corpus/qaz_codex` reported
`records readable: 902` and `all checks passed`. Twelve tests in
`tests/test_corpus.py` cover the durable default, the fail-closed rebuild,
idempotency (a second rebuild creates 0 and duplicates nothing), dry-run, the
exit-2 path and the real corpus (which skips with a reason until it is built).

## 5.2.23 — 2026-10-28 · QAZ's syllabus is data, and the corpus probe runs again

`qaz_academy` 5.3.0 adds `data/syllabus.json`: 120 units, 360 lessons, each with
an objective, one of ten importable package surfaces, and a citation of the form
`file:qaz_academy/lessons/…` — the string the Codex stores as a record source.
Sixteen new tests validate it against the catalog, including the negative cases
(a dropped lesson, a bad citation, an undeclared package).

The corpus the previous pass could not probe was rebuilt from this repository's
own `qaz_academy/` tree: **400 files → 455 records, 0 failed**, with
`academy.json` chunked into 29 parts. `python -m vera_bishop.tools.qaz_probe
--home /tmp/qaz_codex_full` exits 0, and its new syllabus check shows the first
lesson's citation resolving to a stored record. `vera status` still reports
**0** of those 455 records as her own, so the scope split from 5.2.20 holds under
a larger corpus.

## 5.2.22 — 2026-10-28 · the avatar was run, not just read

The Godot engine was never absent from this project's claims — it was absent
from its evidence. `GODOT_BIN` was unset on every runner, so `godot_live_check`
returned 2 and every status document said no in-engine check had happened.

Godot **4.3.stable.official.77dcf97d8** is installed at
`~/godot-tools/Godot_v4.3-stable_linux.x86_64`, and the check was run against
the real scene:

```
$ python -m vera_bishop.tools.godot_live_check --ticks 200      # exit 0
ops sent    consume, look, move, speak, touch
frames      200 sent, 148 replies, 148 arrivals
poses       look -> walk -> look -> walk -> idle -> look -> idle -> look -> talk -> idle -> talk -> look -> talk -> look
moved       2.06 units
subtitle    I can see the cat, I can see the lamp and I can see the window_frame. …
bones       chest swing 1.2 deg, jaw swing 7.7 deg
palette     moods content; primary 7fa87f; light b2c7c5
memory      625 records, levels {'verbatim': 155, 'gist': 362, 'trace': 108, 'residue': 0}
PASS PROBE_READY avatar=true bones=39 fallback=false bridge=true label=true
```

This is a behavioural proof, not a visual one. There is still no display, so
materials, lighting, shadows and cloth intersections remain unobserved. What it
settles is that all 39 bones load, the capsule fallback is not used, the body
moves 2.06 units through four poses, the jaw moves while she speaks, the
subtitle label receives text, 148 arrivals come back to Python, and a
`self_image` palette reaches the scene light with a colour drawn from the Python
table.

The binary prints a `libfontconfig.so.1` warning at start-up. It does not affect
the headless probe, which reads bones and label text rather than rasterising
anything.

**Also corrected in this pass:** `VERSION` said 5.2.17 while this changelog had
reached 5.2.21; both are now 5.2.22. `docs/MEMORY.md` advertised 480 tests; the
suite is 545 with 5 skips. The dated status review is
`catalog/VERA_STATUS_2026-10-28.md`, which also records the mass-test run of
every suite in the workspace.

## 5.2.21 — 2026-10-28 · the codex engine catches up to 0.3.0

The vendored memory engine was Codex Möbius 0.1.0. The 0.3.0 release of the same
package arrived in the Drive intake folder (`Random find`, 2026-10-28) with three
capabilities this tree did not have: concept-expanded retrieval, an explicit
claim/evidence graph, and a typed artifact library. It also drops the chunked,
byte-capped file reader that was added here, so the upgrade took the release and
kept that one local file.

Retrieval now expands a query through a curated concept map before scoring. The
A/B is measurable because the baseline ranker is still in the package:
`python -m vera_bishop.tools.codex_probe` searches the same two records for
`recall` and reports **0 hits** with `LexicalRetriever` and **1 hit** with
`ConceptExpandedRetriever`, matching on `archive`, `record`, `persistence` and
`restart` with no shared query term. The same query through `CodexBridge` — her
own port — returns the same hit, so this is the tick's path, not a class only
the probe uses.

The claim graph does not decide truth. A claim with one supporting and one
contradicting link stays `unresolved` and reports `mixed evidence`; an explicit
status change needs a written reason, keeps both stances visible, and records the
prior state as a revision. A papyrus artifact refuses in-place body revision
(`immutable_body`) while its lifecycle still moves `active → archived`.

**Kept from this tree:** `vendor/veracodex/ingestion.py` stays the local chunked,
capped reader (64 MB discovery cap over a 1 MB record cap). It is the file the
0.3.0 archive lacks, and `test_codex_03.py` fails if a future copy replaces it.

**What is wired and what is merely exported:** concept expansion is reached by
every recall, including the tick's, because `MemoryService` builds it by default.
`EvidenceGraph` and `CodexLibrary` are exported, tested and probed, but nothing
in the tick calls them yet, and `EvidenceGraph` does not enforce memory scopes
internally — it is deliberately not exposed to the QAZ persona until it does.

**Tests:** `test_codex_03.py` adds eight; the 0.3.0 package's own 43 tests run
green against the vendored copy; the full suite is 539 passed, 5 skipped;
`recovery_smoke --check` exits 0 and `codex_probe` exits 0. The intake record,
including what was read and what was skipped, is
`catalog/INTAKE_2026-10-28_RANDOM_FIND.md`.

## 5.2.20 — 2026-10-27 · QAZ teaches from the corpus, at the real prompt

The persona repository had behaviour but no way to reach a student: no terminal
builtin, no lesson citations from the ingested corpus, no prerequisite track,
and a scope contract that only existed inside itself. This entry is the wiring.

`vera_bishop/limbs/qaz.py` registers `qaz` in StitchRIP's own registry, beside
`vera`. A turn goes through `qaz_persona.session.QazSession` — not a copy of it —
and the printed turn carries the move, the citation and the `qaz-persona` scope
label. `vera_bishop/leaves/stitchrip.py` attaches her when the shell boots; an
absent persona checkout prints a note instead of stopping Vera's shell.

Citations are resolved, never assembled. `qaz cite PROG-L0-01-01` names the
stored pack record (`file:qaz_academy/lessons/programming/PROG-L0-01-01.md`,
8,306 chars) and the `data/academy.json#part-0007-of-0029` chunk that contains
the lesson id, with the part's stored character offsets (760386..760401). A
lesson that is not in the record set is reported as not ingested.

P05 ships as `qaz_persona/academy.py`: `Academy` walks the real 93-lesson
programming graph from `data/academy.json` (360 lessons across four tracks),
`personal_track` emits the order, and an unknown prerequisite or a cycle fails
closed with the id in the message. Completion is a written record in her own
`qaz-persona` scope — `qaz done PROG-L0-01-01` — and only that shortens the
track. An ingested pack is availability, not mastery; treating the two as one
emptied the track on the first test run, which is why they are separate.

P04 is now enforced from both sides. `vera_bishop.limbs.qaz.ScopedSearch`
holds an allow-list (`qaz-persona`, `qaz-academy`) and refuses `vera-bishop`
before any query, with or without an explicit scope argument. The persona
repository's `ScopedMemory` applies the same rule from its side.

**Bug found and fixed:** `CodexBridge.count()` returned the codex file's total,
so with the QAZ corpus in the same home `vera status` claimed 452 records as
Vera's own. Counts are now scope-scoped (`records` = this bridge's scope,
`records_in_codex` = the whole file). Vera reports 0 of 452 QAZ records; QAZ
reports the 452 she may read.

The lab stays off. Attaching an ROE no longer opens it (`lab_locked`), enabling
is a separate typed act, and an action is refused until both exist — three new
tests hold that line. The owner decision to have a lab at all is unchanged;
this only stops the terminal from assuming it.

**Measured:** `python -m vera_bishop.tools.qaz_probe --home /tmp/qaz_codex_full`
prints the opening, one tutor turn, the resolved two-part citation, the 452
readable records, a refused lab action (exit 2), refusal without an ROE after
enablement, the simulator's two fixtures once enabled, and the `vera-bishop`
refusal; exit 0. Full suite **531 tests, OK, 5 skipped** (22 new in
`tests/test_qaz_binding.py`); `recovery_smoke --check` exits 0; the persona
repository is **86 tests, OK**. Nothing was written into `qaz-academy`.

## 5.2.19 — 2026-10-27 · over-cap text is streamed in parts, not lost

The 256 KB per-file cap is correct for one codex record, but two generated QAZ
files are larger than a record: `data/academy.json` is 3.46 MB and
`site/index.html` is 3.31 MB. Skipping them was honest but incomplete, because
the owner asked for every file. `ingest_chunked_text_file` now reads such a file
in parts, and `--chunk-over-cap` is the explicit opt-in.

The first pass validates the whole body (strict UTF-8, no NULs, every part
below the codex's record cap) and hashes the parent; the second pass writes. A
NUL therefore fails the file before any part exists. Each part stores its
`part`/`parts`, exact `char_start`/`char_end`, its own SHA-256, the parent
SHA-256 and the source label with `#part-0001-of-0029`, so a citation can name
a part without pretending it is the whole file. Parts are independently
idempotent; a changed file supersedes the older parts. Defaults are 120,000
characters per part (at most 480 KB even for four-byte code points), 64 MB per
file and 1000 parts. A file beyond either guard is reported as
`too_large_to_chunk` or a failure, not silently truncated.

The ordinary path is untouched when the flag is absent: the same file is still
`over_size_limit`, not an implicit chunked read.

**Measured on the full QAZ corpus, fresh codex** (`--chunk-over-cap`, 500 files,
256 KB normal cap, 12 MB run budget): **397 files accepted, 10,132,172 bytes,
57 parts, 452 records, 0 failed**; second run **397 files unchanged, 57 parts
unchanged, 0 created, 452 records**. The two chunked files were 29 and 28 parts.
The only skips were one empty file and two ignored directories. This supersedes
the 5.2.18 figure of 395 files / 3,352,254 bytes, which skipped the generated
pair.

`tests/test_ingestion_bridge.py` grows to **19 tests** (five new: chunked read
and re-run, opt-in behaviour, size guard, NUL-before-write, dry-run). Full Vera
suite: **509 tests, OK, 5 skipped**. No binary, no weights, no PDF extraction,
no host access; chunking is for oversized *text* only.

## 5.2.18 — 2026-10-27 · she can be taught a folder, within two caps

The codex could already store one allow-listed text file safely, but only its
own command line could reach that reader. The port the loop holds,
`CodexBridge`, had no ingest method, so teaching Vera a folder meant reaching
around her memory branch into the vendor. `branches/memory/ingestion.py` is the
missing port: discovery first, then one bounded write per file, with a stable
report. `CodexBridge.ingest_folder` exposes it and
`python -m vera_bishop.tools.ingest` is the host command.

Two caps apply. `max_file_bytes` (default 256 KB) refuses one huge file;
`max_total_bytes` (default 8 MB) refuses a long tail of merely-large ones. A
file over either cap is counted under `skipped_by_reason`, never dropped
silently. Symlinks, secret-like names, NUL bytes, non-UTF-8 bodies and
extensions outside the codex allow-list are refused; content is stored and
never executed. There is no clock and no thread: files are visited in sorted
order, so the same tree produces the same report. Ingestion is an explicit host
act, not a tick act, so a run cannot quietly rewrite her memory.

**Measured on the QAZ Academy corpus** (`--scope qaz-academy`, max 500 files /
256 KB each / 12 MB total): **395 files created, 3,352,254 bytes stored, 0
failed**; second run **395 unchanged, 0 created**; records 395 → 395. Two
generated files were over the per-file cap and are named in the report rather
than lost: `qaz_academy/data/academy.json` (3.46 MB) and
`qaz_academy/site/index.html` (3.31 MB); the lesson packs and docs that generate
them were ingested. One empty file and two ignored directories were counted.

Recall from that scope returns the charter, assessment and lesson pages; the default `vera-bishop` scope sees **0** of them,
so the separation is real. The two QAZ Persona boundary documents were ingested
into a separate `qaz-persona` scope (2 records).

**The Drive folder named `Ai models to eat` was empty at read time.** Two
listing methods returned zero children, so there was nothing to eat and nothing
to skip there. Model weights are the wrong shape for this path in any case:
`.gguf`, `.safetensors` and `.bin` are not on the text allow-list, and a real
weight file would fail the size cap. Model cards, configs and vocabularies are
text and can be ingested; inference is a runtime decision, not a memory import.

The vendored reader had two real defects and one allow-list gap, all fixed:
annotations used `Any` without importing it (invisible at runtime under
postponed evaluation, but `typing.get_type_hints` raised `NameError`);
`max_files_limit` was counted once no matter how many candidates were dropped;
and the extensionless allow-list gained `VERSION`, without which a six-byte
plain-text version file was refused while `README` and `CHANGELOG` were
accepted. `MemoryPort.recall` now
documents the `kind` keyword the loop already passes. Fourteen tests in
`tests/test_ingestion_bridge.py` cover storage, re-ingestion, both caps, unsafe
files, invalid UTF-8, dry-run, scope isolation, ordering, the loop's own port,
the CLI's three exit codes and the annotation regression.

No claim of learning gains and no claim that QAZ has a persona implementation:
the persona repository says no code should be written until its tutor-versus-lab
scope question is answered, and this version does not answer it.

## 5.2.17 — 2026-10-27 · her own appearance spec, recovered from the 2023 self-image

The legacy bucket's one Vera module with no live equivalent was
`avatar_self_image.py`: a mood palette plus an appearance description, built on
a mock personality with the biography hardcoded. `branches/expression/self_image.py`
is the native rewrite. The biography comes from `root.identity` — the only layer
allowed to state it — and the mood from `branches.affect.personality`, so the
spec cannot drift from either. It is deterministic, has no clock, no state and
no third-party dependency.

The palette set keeps the seven recovered hex pairs and adds `content` and
`alarmed`, because the live mood model has states the 2023 mock did not. An
unknown mood falls back to neutral and says so (`fallback: true`) rather than
inventing a palette. The original's procedural SVG preview is deliberately not
ported: the renderer owns drawing, and a wrong preview is worse than an honest
spec.

It rides the tick, in three places that are asserted to agree:
`AvatarController.protocol_message()` carries `self_image` beside `bones` and
`face`; `TickReport.mobius["self_image"]` carries the mood, palette and
appearance; `VeraLoop.state()["self_image"]` carries the full spec. The manifest
names the module, and the package exports `MOOD_PALETTES` and `self_image_spec`.
Ten tests in `tests/test_self_image.py` cover palette completeness, hex validity,
root ownership, mood→palette difference, neutral fallback, determinism and a
loop-level test that the frame, report and state carry the same spec.

**The renderer now reads it.** `vera_bridge.gd` takes `self_image` off every
frame, applies the palette as a 45% tint on the room's existing moonlight
(`main.gd` puts the light in the `vera_palette_light` group) and publishes what
it applied through `describe()`. A frame without `self_image`, or one with a
malformed palette, falls back to the same neutral values as the Python side
(`neutral`, `#6C7A89`, `#BDC3C7`). Nothing new is drawn and the rig is not
touched.

Godot 4.3 was installed in the workspace and the real scene was run headless
against her loop: **exit 0**, 220 frames, 166 replies and arrivals, 5 poses,
2.11 units moved, chest swing 2.6°, jaw swing 7.7°, and the palette observed in
the scene as `content` / `#7FA87F` / light `#B2C7C5`. `tools/godot_live_check.py`
now fails if no palette reaches the light or if a primary colour is not one of
the Python palettes. No rendered frame was inspected: headless still means no
display, so materials and shadow appearance remain visually unverified.

Nothing in the tick's decisions changed.

**Recorded, not changed:** `Personality._label` tests `joy > 0.25 → content`
before the playful branch, so `playful` is unreachable. Its palette is kept; the
label ordering is a separate decision because changing it would relabel her
moods.

## 5.2.16 — 2026-10-26 · one tick, one commit; a point is trusted only while true

The remaining half of the crash story, plus the owner's trust rule for
remembered points.

**Atomic commit.** `trunk/commit.py` stages every store the tick writes into
`tick.json` and renames it once. That rename is the commit point: before it the
tick did not happen, after it the tick cannot be lost. The ten files are then
written from the staged text and the journal is cleared. A crash during the
apply leaves the journal, and `vera_bishop.build()` replays it before opening
any store. Applying the same journal twice is byte-identical, because each
entry is a snapshot rather than a delta.

The old lost-tick window is now measured instead of argued: the apply is cut
between `body.json` and `memory_lifecycle.json`, the body reads tick 11 while
memory reads 10 and none of tick 11's records are on disk. Reopening replays
ten stores, both clocks read 11, and tick 11's three life records are present.
That is the failure 5.2.14 documented and could not close.

The journaled set is `causal.json`, `body.json`, `memory_lifecycle.json`,
`reinforcement.json`, `adaptation.json`, `association.json`,
`contradictions.json`, `consolidation.json`, `intentions.json` and
`points.json`. Adaptation, association and contradictions stop autosaving when
a loop owns a journal; consolidation runs with `persist=False` so a summary
cannot outlive the records it cites. The render is the same
`json.dumps(indent=1, sort_keys=True, ensure_ascii=False)` each store uses, so
the existing `causal.json` byte-identity guarantee still means what it meant.
The Codex is deliberately **not** journaled: it is a live SQLite database with
its own transactions, and staging an open database would be a copy, not a
commit.

**Point ledger.** `branches/memory/points.py` records where a subject was and
the last flag she set on it: `known:true` or `known:false`, with `deceived` and
`reverified` as history tags. Trust is exactly the last flag being true; a
point flagged false is never trusted, and a point with no record is not trusted
either. `check()` falsifies a trusted point only when she is standing within
0.75 of it and the world's **raw transduction** does not deliver the subject —
absence from a capped `PerceptSet` is not absence from the room. The first
measurement found that bug: the kettle was flagged missing because five more
salient objects filled the sight organ while it stood within arm's reach.

Derivation may now propose a `move` goal for a summary whose subject is out of
sight when the point is trusted. `GoalLedger.due` and `advance` take the
trusted points; the executive follows a recollection cue only for a trusted
subject. When a trusted point is found empty the flag flips, any move goal to
it is abandoned immediately, and the objection is said once (executive rule 4d:
`speak`, target `deception`). Taste now carries the cup's point, so a substance
can be remembered where it was; that is what makes a true→false point possible
without inventing a moving world.

**Measured.** `python -m vera_bishop.tools.tick_commit_probe`:

```
steady                3 ticks, 10 stores staged and applied, cleared=True
  store clocks        body=3 memory=3 intentions=3
crash                 cut after body.json, before memory_lifecycle.json (crashed=True)
  journal             tick 11, 10 entries, left in place
  mixed on disk       body=11 memory=10 intentions=11
  memory at tick 11  0 records on disk (this is the old lost-tick window)
recover               build() replayed 10 stores, ok=True, cleared=True
  aligned             body=11 memory=11 intentions=11 resumed=11
  memory restored     tick 11: 3 records
  journal             present=False
replay again          byte-identical=True
```

`python -m vera_bishop.tools.point_trust_probe`:

```
observed              26 ticks, cat ['known:true'] at (3.1, 2.0)
  summary             {'support': 9, 'last_tick': 9}
goal while true       move:cat:26  remembered=True
cat leaves            she walks to the remembered point
  objection           tick 27 speak -> 'cat was there when I last looked, and it is not there now. Something moved it and did not say so. This is grand altogether.'
  flag                ['known:false', 'deceived'] (was tick 26, falsifications=1)
  pending             None (an objection is said once)
goal while false      none  remembered=False
restart               tick 28, flag=false ['known:false', 'deceived']
cat returns           ['known:true', 'deceived', 'reverified'] at (4.0, 1.0)
goal after reverify   move:cat:29  remembered=True
note                  the default sandbox does not remove things, so the probe takes the cat out
```

**Proof.** `tests/test_tick_commit.py` (13 tests): staging is one rename, a
cut-short apply is recovered, replay is byte-identical, a corrupt or
future-version journal is kept and refused, entry names cannot escape the home,
the loop's render matches every store's own `save`, a crash before staging
changes nothing, and the recovered tick is not replayed.
`tests/test_point_trust.py` (23 tests): the flag transitions, no falsification
from across the room, presence underfoot, re-verification keeping the lie in
the tags, one objection per falsification, restart persistence, trusted and
untrusted derivation, goal due/abandonment, and the executive's cue gate. Full
suite: **480 tests, OK, 5 skipped**. Two `test_body_persistence` tests were
rewritten to the new contract (their scenario — a save failing after the body
commit — no longer exists); their guarantees are stronger, not weaker: the
committed tick is recovered rather than replayed, and an uncommitted tick still
replays its burn exactly once.

## 5.2.15 — 2026-10-26 · intentions from her own history

Consolidation wrote summaries and the executive used them passively — a
familiar thing stopped being a destination — but nothing ever asked her to *do*
anything with what she had learned. The ledger existed and stayed empty unless a
host filled it, so a default run still reacted to the room instead of pursuing
anything.

**Derivation.** `GoalDerivation` in `branches/action/goals.py` turns a summary
into at most one intention per tick. The rule is total and small: support at
least 5 (the consolidator's own floor), last seen within 60 ticks, the subject
visible **now**, never a subject already open, never an event label
(`warning`, `memory`) or a namespaced one (`room:window`). Support wins ties,
then recency, then name. A used subject cools down for 120 ticks; the ledger's
three open slots are the hard bound. `look` when it is within reach, `move`
when it is not.

**On by default.** `build(..., derive_goals=True)` is the default; a host can
pass `derive_goals=False` to get the purely reactive run the previous
measurements were taken on. The derived goal is offered by rule 4d exactly like
a host's, so it cannot reach past reinforcement's gate or a causal demotion.

**Where it happens.** The loop derives after consolidation on the same tick,
so memory proposes on tick N and the ladder acts on tick N+1. Deriving every
tick from the persisted summaries is also the recovery path: goals are the last
store in the commit order, so a crash between the body commit and
`intentions.json` can lose the write — the next tick re-derives the intention
from the summaries that survived. Progress increments are guarded by the tick,
so a replay cannot double-count them.

**Measured.** `python -m vera_bishop.tools.goal_derivation_probe --ticks 20`:

```
derive                2 summaries after 20 ticks
  sample              [('cat', 9, 9), ('lamp', 10, 9)]
  first derived goal   move:lamp:12
                      action=move target=lamp
  first pursued        tick 13  move lamp
                      goal: check on lamp (known from 10 sightings) (source consolidation)
  derived clock        {'cat': 13, 'lamp': 12}
restart               resumed at 12  derived before 1 -> after 1
  clock               {'lamp': 12}
  restored             move:lamp:12       open      deadline 52
  pursued              tick 15  move lamp
  pursued              tick 17  move lamp
lost goal write       derive tick 12  on disk ['move:lamp:12']
  after restoring     0 derived goal(s) survive; re-derived at tick 13
  re-derived+pursued   tick 15  move lamp
  re-derived+pursued   tick 17  move lamp
derivation off        2 summaries, 0 derived, counts {'open': 0, 'done': 0, 'abandoned': 0}
```

The restart was taken on the derive tick itself, so the restored goal is still
open and the pursuit shown is genuinely after the reopen. The lost-write case
is simulated by restoring the pre-derive `intentions.json` while the summaries
and body stay on disk.

**Proof.** `tests/test_goal_derivation.py` (11 tests): the selection rule, the
one-per-tick bound, the ledger bound, stale/invisible/thin refusal, event and
namespaced labels, cooldown expiry, a default run that forms and pursues a
memory-sourced goal, the derivation-off control, restart persistence with the
derivation clock, lost-write re-derivation, and replay-safe progress. Full
suite: 444 tests, OK, 5 skipped. The reactive baseline test in
`test_goals.py` now builds with `derive_goals=False`; its assertion is
unchanged, only its scope.

**Limits.** Derivation can only propose a subject that is visible on the tick
it runs, because the ledger deliberately refuses coordinates it has not
perceived; a memory of something out of sight waits instead of sending her to a
remembered point. A derived goal occupies one of the three slots, so a host
that seeds intentions later may find the ledger full. And a goal that is
repeatedly derived and never completes still ends as `abandoned` at its
deadline rather than becoming a permanent intention.

## 5.2.14 — 2026-10-26 · a body that survives the process

Until now only her mind persisted. `build()` created `BodyState(x=1.0, y=1.0,
energy=0.85)` and a fresh `Anatomy` on every launch, so a burn survived as
evidence and as a lesson but not as a limp: a restarted Vera woke where she had
never been, with a full battery and no scars. This pass makes the body a
persisted fact and gives the tick a commit point.

**`body.json`.** `branches/expression/body_store.py` holds `BodyStore`: the
committed tick, the six body fields, the injury list with absolute heal ticks,
and the actuator clock. Healing is scheduled against that clock, so restoring
the injuries without it would leave a sprain waiting forever for a tick the new
process has already passed. The write is a temporary file and one `os.replace`;
format version 1 is refused rather than half-read.

**The save order is a crash contract.** `VeraLoop.tick` now writes: (1) causal
evidence, which is keyed by `(source, timestamp, polarity)` and de-duplicated;
(2) the body commit; (3) lifecycle, reinforcement and goals. Reinforcement is
deliberately *after* the commit, because it is a rate update rather than a fact
about one tick and a replay must not apply it twice. A crash before (2) leaves
the evidence on disk and re-runs the tick from the previous body; the replay may
choose differently — habituation, the lattice and "recently seen" are per-run by
design — but the record is neither lost nor doubled. A crash after (2) loses
that tick's memories, never its body: the next launch adopts the committed tick
instead of replaying it.

**Measured.** `python -m vera_bishop.tools.body_probe --ticks 10`:

```
restart               ticks 11 -> resumed at 11
  body before         {'x': 1.4727, 'y': 1.2629, 'energy': 0.81, 'pose': 'walk'}
  body after          {'x': 1.4727, 'y': 1.2629, 'energy': 0.81, 'pose': 'walk'}
  identical           True
  pain                0.288 -> 0.288
  sprain healed_at    tick 39  healed after restart: True
crash after commit    settled 10  body 11  memory 10
  resumed at          11  adopted commit=True  next tick 12
crash before commit   burn tick 2  evidence on disk 1
  replay              tick 2 speak  evidence 1
  causal.json         88e392c1d0289634  unchanged by replay: True
```

Note the third scenario: the uncommitted tick is replayed and chooses `speak`
rather than the `touch` that burned her in the first attempt. That is expected
and is why the claim is about the record, not about reproducing the decision.

**Proof.** `tests/test_body_persistence.py` (7 tests): position/energy/pose and
the tick counter across `build(home)`; a fracture and a sprain restored with
their schedules, the sprain healing on its original date after the restart; a
fresh home keeping the defaults and writing nothing until the first tick;
byte-identical repeat commits with no `.tmp` left; a newer format refused; and
both crash paths above. Full suite: 433 tests, OK, 5 skipped. Fresh homes are
unchanged apart from the file appearing after the first tick.

**Limits.** The stores are still separate files, so a crash between the commit
and the lifecycle write loses that tick's memory records; only the body, the
tick clock and the causal evidence are ordered against each other. A single
atomic multi-store commit is not implemented. `GODOT_BIN` is unset here, so no
in-engine check ran: the Godot body receives the same frames as before and
nothing in the bridge changed.

## 5.2.13 — 2026-10-26 · something to be doing

Until now every rule in the executive reacted to the current tick. The agent
could describe, learn and refuse, but it was never *in the middle of* anything.
This pass adds standing goals: up to three intentions, each with a source, a
precondition and a window, consulted after survival and social obligations and
before exploration.

**The ledger.** `branches/action/goals.py` holds `StandingGoal` and
`GoalLedger`. A goal names one subject, one of two actions, where it came from
and when it stops being worth pursuing. The identity is
`action:target:created_tick`, so adding the same goal on the same tick is one
intention and a replay cannot resurrect a finished one. A fourth open goal is
refused rather than queued; closed history is bounded at 64 and open goals are
never pruned.

**Only look and move.** The ledger rejects any other action outright, including
when reading a stored file. An intention can therefore never bypass
reinforcement's reliability gate or the scaffold's causal demotion: those gates
protect contact, and goals are not allowed to contact. This is a structural
limit, not a convention.

**Due means actionable.** A goal is offered to the executive only when energy is
at least 0.25 (below that it waits; rule 1 still rests her below 0.2), its
subject is visible, and — for a move goal — it is farther than 0.6 away. A
`look` goal completes when it is actually looked at; a `move` goal completes on
arrival, however she got there. A goal still open past its deadline is
abandoned on the tick clock, and the record says so; nothing is silently
dropped. Pursuit counts as progress for telemetry, but the window is fixed:
a cheap intention that expired is re-added, not extended forever.

**Where it sits.** Rule 4d in `executive.decide`, after exhaustion, conflict and
threat (1–3) and after voice, rehearsal and warning (4–4c), before novelty and
every exploration rule (5 onward). The loop advances the ledger after the body
has acted, passing `pursued` only when the intent reached `EXECUTED`, so a
rejected action is not progress. It is saved to `intentions.json` every tick
and reopened by `build()` with deadlines and progress intact. Per-tick telemetry
is `TickReport.mobius["goals"]`; state is `state()["goals"]`.

**The stock loop starts empty.** A host seeds up to three intentions; inventing
her purposes for her is the decision this pass was meant to make explicit, not
to smuggle in. A test runs 15 ticks on two default worlds and asserts the
action/utterance stream is unchanged with no goals.

**What proves it.** `tests/test_goals.py` — 17 tests. The loop-level difference
uses two identical homes and a room with one visible object out of reach: after
the novelty look is spent, the goal branch looks at the coin because of the
goal, while the control moves toward it — same tick, same world, the ledger the
only difference. Restart: a move goal is still open with the same deadline,
the next tick still cites it, and it closes on arrival. Abandonment: an
unreachable look goal is refused at the deadline and never pursued. The dump:

```
python -m vera_bishop.tools.goal_probe
 tick 1 look coin goal=look:coin:0 ... completed look:coin:0
 tick 2 move coin goal=move:coin:0
 tick 3 move coin goal=move:coin:0 ... completed move:coin:0
 tick 4 touch coin — her own choice again
 tick 6 abandoned look:ghost:3
 after restart {'open': 0, 'done': 2, 'abandoned': 1}
```

One test stub changed: `AlwaysSpeak` in `tests/test_memory_lifecycle.py` now
accepts the `goals` keyword the loop passes. It still always speaks; no
assertion was weakened.

**Limits.** Goals are subject-only: there is no room goal and no sub-goal, one
goal is pursued per tick, and a goal needs the subject in view rather than a
remembered coordinate. They start empty by default. Nothing here changes the
reliability gate, the causal demotion or the exploration rules; it only gives
the ladder something to do before curiosity speaks.

**Proof.** `python -m unittest discover -s vera_bishop/tests -t .` — 426 tests,
`OK (skipped=5)`, 17 of them new. `python -m
vera_bishop.tools.recovery_smoke --check` reports the archive audit current.
`GODOT_BIN` is unset, so no in-engine run was done; the change is inside the
Python tick.

## 5.2.12 — 2026-10-26 · one tick, one observation

5.2.11 recorded a replay hole in its own limits. Diagnosing it changed the
shape of the fix, so both the finding and the guard are recorded here.

**The diagnosis, corrected.** `VeraLoop.tick` saves in the order lifecycle →
reinforcement → scaffold (`trunk/loop.py:514`, `:516`, `:519`). A crash between
the first and last leaves `memory_lifecycle.json` at tick N while `causal.json`
still holds N−1. On restart `tick_count` is the lifecycle tick, so the next
tick is N+1: the burn at N is **lost**, not repeated. Reproduced on disk:
lifecycle tick 2, causal timestamps `[]`, restart resumes at 2, no burn link and
no demotion. So the shipped loop's window under-suppresses; it does not
double-count.

**Where the duplicate is real.** It needs the same observation presented to a
model that already holds it: a caller replaying a tick against a reopened
store, an in-process retry, or any future reordering of those three saves.
Measured before the guard: observing the same harm = 18 J tick twice raised the
link's support from 0.73 to 1.46, strength from 0.422 to 0.593, and the demotion
from 24 to 34 ticks — one burn, ten extra ticks of caution.

**The guard.** Evidence identity is `(source, timestamp, polarity)` — the
channel that saw it, the tick it happened on, and which way it pointed.
`CausalRelationship.add_evidence` returns `False` for an identity it already
holds; `CausalModel.observe` then leaves the relationship untouched. A store
written before the guard is repaired on open: `from_dict` keeps the first
occurrence, drops the double-count from `observations` and recomputes the
estimate. The on-disk schema is unchanged at version 1; no migration, and an
unknown version is still refused. Support and opposition at the same tick are
different observations and both survive.

**Proof.** `tests/test_causal_persistence.py` — 11 tests, 5 of them new: the
same tick twice equals one observation (same strength, same expiry at age 24,
byte-identical `to_dict`); burn → save → reopen → re-observe → save produces
byte-identical `causal.json` and no `.tmp`; a later burn at tick 40 is still
recorded and lengthens the window; a file containing duplicate evidence is
collapsed on open and stays stable on the next save; contrary evidence at the
same tick is not mistaken for a replay. The loop-level restart divergence test
from 5.2.11 passes unchanged.

**Limits.** The crash window still loses one tick of causal evidence; the guard
stops duplicates, it does not repair a missing observation. Evidence is capped
at 32 entries per link, so an observation older than the retained window can be
recorded again if replayed — the alternative is an unbounded ledger. The
channel's redundancy with reinforcement's 0.4 contact gate is unchanged.

**Proof totals.** `python -m unittest discover -s vera_bishop/tests -t .` —
409 tests, `OK (skipped=5)`, exit 0. `python -m
vera_bishop.tools.recovery_smoke --check` — archive audit current, exit 0.
`GODOT_BIN` is unset, so no in-engine run was done; the change is inside the
Python tick.

## 5.2.11 — 2026-10-26 · the lesson outlives the process

5.2.10's one steering channel forgot everything on exit: a restart re-learned
`touch:kettle -> harm` only by being burned again. This pass gives the causal
model a home, and proves the demotion still fires across a real restart.

**What persists.** `CausalModel.save()` writes the whole model — every
relationship and the dated evidence behind it — to `causal.json`, through a
temporary file and `os.replace`. `CausalModel.open(home)` restores it without
touching the timestamps, and `build()` hands the reopened model to
`ScaffoldCognition`. Only the causal model is persisted: the concept network,
cell field, working set, plan and hypotheses are a reading of the current run,
not a lesson, and restoring them would make a restart replay old attention
instead of looking at the room she is in now.

**The clock is not reset.** Evidence keeps the tick numbers it was observed
with, and the restored scaffold is queried at the loop's current tick
(`state()` now passes it). Measured from the committed arithmetic: a link saved
from a harm = 18 J observation at tick 10 is still demoting at tick 34 and has
expired by 35, exactly as it would have before the restart.

**What proves it.** `tests/test_causal_persistence.py` — 6 tests: the model
round-trips with its evidence and source notes; save/load/save is byte-identical
and leaves no `.tmp`; a future format version is refused rather than misread;
decay resumes at tick 34 and is gone at 35 after a reopen; `reset()` forgets
the lessons *and* keeps writing to the same address (dropping it would let a
restart resurrect what was deliberately dropped); and a loop test where two
copies of one home differ only by `causal.json`. In the measured run both look
at tick 3; at tick 4 the restored home demotes `touch:hearth_stone` and looks
while its twin touches the stone and takes 18 J again. The action streams are
asserted equal up to the divergence, so the file is the only difference.

**Limits.** Still one channel, still one pair at a time, still no suppression
of movement. A crash between the lifecycle save and the causal save can drop
one tick of causal evidence (the restart resumes past it), and a replayed
observation would count twice (both corrected and guarded in 5.2.12). The
channel remains redundant with reinforcement's own 0.4 contact gate in the
shipped default, as measured in 5.2.10; persistence does not change that.

**Proof.** `python -m unittest discover -s vera_bishop/tests -t .` — 404 tests,
`OK (skipped=5)`, 6 of them new. `python -m
vera_bishop.tools.recovery_smoke --check` reports the archive audit current.
`GODOT_BIN` is unset in this workspace, so no in-engine run was done; the change
is inside the Python tick.

## 5.2.10 — 2026-10-26 · one recovered signal is allowed to change a choice

5.2.9 ran the cognition scaffold as telemetry. It could describe a tick and
change nothing. This pass gives it exactly one way to alter behaviour, and
records where that way is redundant.

**The channel.** A harmful contact writes a second causal link, keyed by action
and subject — `touch:kettle -> harm`, `consume:tea -> harm` — alongside the
existing subject-to-outcome link. While that link is supported and young enough,
`ScaffoldCognition.suppressions()` returns a bounded `suppress` signal for that
exact pair, with strength, age and an expiry tick. The executive may skip that
candidate, and skipping is all it can do: the ladder falls through to the next
rule it already had, so no action is invented. Only `touch` and `consume` are
covered, because those are the only actions this world can answer with injury.

**It decays.** Strength multiplies by `1 - age / 60` and the signal stops
demoting below 0.25, so one bad touch is not a life sentence. Measured from the
committed arithmetic: a single 8 J burn is demoted for 21 ticks, 18 J for 24,
60 J for 29; a second harmful observation restarts and lengthens the window;
opposing evidence withdraws it. No wall clock, no randomness, no new
dependency.

**Measured redundancy, kept in the record.** A first burn also drives
reinforcement's estimate for that pair to 0.3875 (`touch`) or 0.35 (`consume`),
below the executive's 0.4 contact gate. In the shipped default she therefore
already refuses the repeat before the demotion is consulted: the frame reports
the signal as `offered` and `demoted` stays empty. The channel decides only
while that estimate is neutral, which is why the loop-level test holds it
neutral in both branches — otherwise the test would prove reinforcement works,
not that this channel does. That is stated in the test itself, not just here.

**What proves it.** `vera_bishop/tests/test_causal_suppression.py` runs the real
loop in a one-object room where touching the object burns her. Same scenario,
same ticks, causal evidence the only difference: with the link she looks, with
it cleared she touches and is burned again; the demoted branch's choice is
exactly the one she takes when the candidate was never available; a signal on a
subject no rule offers changes nothing; and with no repeated candidate a
25-tick default-world run is unchanged, with zero demotions fired. Expiry,
renewal and contrary evidence are tested on the clock directly.

The one interface change outside the new code is a test stub: `AlwaysSpeak` in
`tests/test_memory_lifecycle.py` now accepts the `suppressed` keyword the loop
passes. It still always speaks.

**Not done, deliberately.** No general influence framework, no new cognition
module, no persistence for the causal model at that time (a restart re-learned
by contact; superseded in 5.2.11), no suppression of movement, and no override
of a safety limit or a Möbius refusal. The Android route is untouched.

**Proof.** `python -m unittest discover -s vera_bishop/tests -t .` — 398 tests,
`OK (skipped=5)`, 5 of them new. `python -m
vera_bishop.tools.recovery_smoke --check` reports the archive audit current.
`GODOT_BIN` is unset in this workspace, so no in-engine run was done; the change
is inside the Python tick.

## 5.2.9 — 2026-10-26 · the cognition scaffold runs instead of sitting in a folder

Modules 068 and 070–079 were recovered as placeholders. Three of them were
true stubs (`causal.relate()` returned strength 0.0, `prediction.predict()`
returned `None`, `reasoning.infer()` concluded `None`); the rest stopped before
the thing their name says. All eleven now have real implementations in
`vera_bishop/branches/cognition/`, and one deterministic pass per tick uses
them. 069 `attention` was already real and is unchanged.

**What each module does now.** 070 is a bounded, evidence-counted causal model:
`relate()` proposes, `observe()` adds dated support or opposition, strength is
`(support − opposition) / (support + opposition + 1)`, confidence is bounded,
relationships can be `CONTESTED` or `REFUTED`, and `to_dict`/`from_dict`
round-trip. 071 is a seeded leaky local-interaction field with synchronous
neighbours. 072 links labels by co-occurrence and spreads one hop of activation.
073 keeps ranked hypotheses with diminishing support and explicit prune.
074 returns hold/verify/accept/reject with written reasons, and is explicitly
not a confidence guarantee. 075 is a bounded plan that advances, completes and
abandons. 076 is a damped level/trend forecast with an error EMA. 077 is
forward chaining over explicit `Rule` objects, with a fired-rule trace and
negation handling. 078 reads either lattice vocabulary. 079 is tick-clocked
working memory with visible eviction — no `time.time()` anywhere in the new
modules.

**One pass, advisory only.** `branches/cognition/scaffold.py` runs the set once
per tick after the executive has chosen its action and publishes a
`ScaffoldFrame` on `TickReport.mobius["scaffold"]` and `state()["scaffold"]`.
A real four-tick run reports `dominant='cat'`, six working labels, 256 field
cells, a next-tick energy forecast of 0.834 from four samples, the hypothesis
`cat is present` at 0.586, verdict `verify`, and `be_cautious` from four fired
rules. The pass does not select an action, rewrite a claim or bypass Möbius.
Giving it the wheel is a separate decision and is not claimed here.

**Proof.** `python -m unittest discover -s vera_bishop/tests -t .` — 393 tests,
`OK (skipped=5)`, including 26 new tests in `tests/test_cognition_scaffold.py`
for per-module behaviour, the 068 export registry, manifest agreement,
determinism, and four real loop ticks. `python -m
vera_bishop.tools.recovery_smoke --check` reports the archive audit current;
the archive still holds its placeholders because the tool measures
`archive_extract/vera_core_v1`, and its output now says that the live
implementation is elsewhere. One pre-existing count was corrected while doing
this: the tool recorded each placeholder one line longer than the file is, and
its 069 entry described a complete 115-line attention module as a 23-line
placeholder. The ten line counts now use `len(text.splitlines())`, the 069 entry
says the recovery is missing the file rather than the code, and the single
affected assertion in `tests/test_recovery_smoke.py` was corrected from 4 to 3
without loosening it.

**Still absent.** No learned semantics (concepts are labels and weights, not
embeddings), no persistence for 071, shallow plans without preconditions, and
079 is separate from the trunk's older `branches/memory/working.py`. The full
inventory and limits are in `catalog/VERA_COGNITION_SCAFFOLD_INVENTORY.md`.

## 5.2.8 — 2026-10-26 · three more recovered behaviours join the tick

5.2.7 wired consolidation and made the room able to hurt her, but five engines
were still "recovered but unwired", and a semantic summary sat in the Codex
steering nothing. This pass wires the three that can change a decision without a
wall clock — adaptation, association and contradiction — and makes one summary
change what she does.

**Adaptation (105) is a rewrite, not an import**

`branches/learning/adaptation.py` keeps one bounded parameter, `exploration`,
which the executive actually reads. Harm lowers it by 0.12, and by another 0.06
when the impact is 30 J or more; an ordinary success raises it by 0.002 and a
successful contact by 0.02; values stay inside [0.05, 0.95]. The recovered
module 105 timestamps with `time.time()`, so it is not imported — a behaviour
that moves with the wall clock cannot be replayed. The same tick is applied
once. `adaptation.json` is replaced atomically and `build()` restores it.

**Association (106) is a rewrite**

`branches/cognition/association.py` counts subject → outcome links from actions
that reached out of her body and got an answer. Duplicate ticks do nothing; at
most 256 links are kept, and the weakest is evicted first. Painful outcomes
(`burn`, `cut`, `bitter`) are what the executive is allowed to warn about, which
is why she can warn while reinforcement separately learns to avoid. Links are
saved to `association.json` and restored by `build()`.

**Contradictions (108) is a rewrite**

`branches/cognition/contradiction.py` holds a claim open after a forward and
reverse traversal disagree. A repeated tick does not double-count; two verified
traversals close it. The journal is written to `contradictions.json`. While a
claim is open the executive refuses to act on it and says why — `I have clear
two ways` — instead of silently looking at the room.

**Checkpoints (107) and entity identity (109) stay unwired, deliberately.**
The loop already persists its state and the checkpoint engine would only write a
second copy with no observable effect. Entity identity resolves aliases
("Tom", "Thomas", "the user"); this world's labels are already canonical, so
wiring it would add a table and no behaviour. Neither is pretended to be
integrated.

**A consolidated summary now changes a choice**

`known_subjects()` reads the subjects of consolidated semantic records. The
executive will not walk toward a thing it has already made familiar, so a
summary is a decision input, not a museum exhibit. The test builds a real loop,
waits for the tick-12 summary, and shows the same percept set choosing the
unfamiliar subject once `known` is supplied.

**Entry points that run her live use the full assembly.** `leaves/headless.py`
and `limbs/godot_server.py` now call `build(home)`, so the version watched on
screen has memory, adaptation, association and contradictions, rather than a
bare loop that happened to import.

Measured, with the command that reproduces every line:

```bash
python -m vera_bishop.tools.wiring_probe --ticks 40
```

```
normal run            40 ticks
adaptation            0.55 -> 0.24 (40 updates)
actions               {'consume': 1, 'look': 2, 'move': 28, 'speak': 5, 'touch': 4}
association links     5 {'tea': 'burn', 'kettle': 'burn', 'knife': 'cut'}
warnings              4
  tick   3  'tea has burned me before; I will keep my distance.'
  tick   6  'kettle has burned me before; I will keep my distance.'
  tick  10  'knife has cut me before; I will keep my distance.'
contradictions        open 0, closed 0 (none in this circuit)
summaries / known     9 / ['cat', 'knife', 'lamp'] (first used at tick 13)
lessons               {'consume@tea': 0.35, 'touch@knife': 0.3875}

after restart
tick clock            48
adaptation            {'exploration': 0.24} -> {'exploration': 0.256}
association           {'kettle': 'burn', 'knife': 'cut', 'tea': 'burn'} (5 -> 5 observations)
open conflicts        0
consume@tea           0.35 (0 attempts in 8 ticks)

forced Möbius disagreement
  tick 1  provisional speak    Tom           open 0 closed 0
  tick 2  conflicted  speak    contradiction open 1 closed 0
  tick 3  verified    speak    contradiction open 1 closed 0
  tick 4  verified    consume  tea           open 0 closed 1
```

The association count staying at 5 after restart is honest: the eight resumed
ticks contain no contact, so there is nothing new to link. The restored warning
fires at tick 42 from the link learned before the restart, which is the
behaviour that matters. The Godot headless check was **not run**: `GODOT_BIN` is
unset and no Godot binary is installed in this environment.

The suite went 343 → **367 tests** (24 new), and no existing test was weakened
or deleted.

## 5.2.7 — 2026-10-26 · repetition became a claim, and the room can say no

5.2.6 made every recovered module run. Running is not the same as being used:
the Codex still stored `saw lamp` sixteen times without noticing it was the same
lamp, nothing in the sandbox could refuse an action, and every lesson was
rebuilt from neutral at launch. This pass closes those three gaps.

**Consolidation is a projection, not a deletion**

`branches/memory/consolidation.py` reads the life store every twelve ticks. A
subject qualifies when it appears at least five times, across at least three
ticks, with mean salience at or above 0.35 and a score at or above 0.5. The score
is stated, not hidden: `0.6 × min(1, support / 10) + 0.4 × mean salience`. One
`semantic` record is then written with the subject, the count, the tick window,
and up to eight evidence ids. The originals stay byte-identical; evidence is
consumed once, and `consolidation.json` makes a restart idempotent.

The engine is a rewrite of recovered module 103, not a copy. The gate has the
same shape; the timestamps do not, because 103 uses `time.time()` and a memory
that moves with the wall clock cannot be replayed. The recovered module remains
the reference and is still exercised by `tools/recovery_smoke.py`.

Measured, 60 ticks, the command below:

| Measure | Value |
|---|---|
| consolidation passes | 5 |
| summaries | 11 |
| source records cited | 147 |
| summary bytes | 739 |
| source bytes / summary byte | 7.32 |
| mean support per summary | 13.36 |
| sample | `repeatedly saw: lamp — 8 times between tick 46 and tick 53` |

**The room can say no**

`Thing` gained `heat`; `World.apply` returns a typed `Outcome` with a sentence,
an energy delta, and at most one impact. The tea starts at 0.92 and burns on the
first sip (8 J, energy −0.02); a burned cup is set down rather than deleted, and
cools 0.005 per tick. The kettle is 0.92 hot to the touch. The knife is sharp:
60 J to `wrist_r`, and the existing anatomy decides the grade — the measured run
produced a **grade-1 sprain healing at tick 36**. Only the world calls
`avatar.injure()`; her own motor commands are still clamped and can only be
refused, never torn.

`ActionResult` gained additive `harm` and `injuries` fields. An action that
achieved its aim can now also have hurt, which is what makes the reinforcement
signal truthful.

**A lesson survives the process**

`Reinforcement` saves to `reinforcement.json` with an atomic replace on every
tick and is restored by `build()`. Consequences are learned about the *thing*,
not only the action kind: `consume@tea` falls from 0.5 to **0.35** after the
burn, and `touch@knife` to **0.3875**. The executive refuses an action whose
specific estimate is below 0.4, so the cup is left alone even after it cools.
From the same home, a new process starts at 0.35 and performs **0 consumes in 12
ticks**.

**Proof**

```bash
python -m vera_bishop.tools.consolidation_probe --ticks 60
python -m unittest discover -s vera_bishop/tests -t .      # 343 tests, OK, 5 skipped
GODOT_BIN=... python -m vera_bishop.tools.godot_live_check --ticks 120
# PASS · 120 sent, 80 arrivals, 5 poses, moved 2.08, chest 2.6°, jaw 7.7°
```

**Bugs this pass found, and fixed**

* `TOUCH` was unreachable: the executive never chose it, so a hot kettle and a
  sharp knife could never be met. Rule 6a now reaches out once per subject.
* The first burn carried `harm=0`, so it counted as a success and taught nothing.
  A burn now carries 8 J of soft-tissue harm; it still names no joint, so the
  anatomy records no sprain for a burned mouth.
* The test double `AlwaysSpeak` did not accept the new `reliability` argument.
  Its signature was extended; no assertion was changed.

**Still not true**

* The Codex still keeps every original. A summary is an index over evidence,
  not a deletion, and the record count still grows with ticks.
* Subjects are grouped by exact label, not by meaning. Two words for one thing
  do not merge.
* Adaptation, association, entity identity, checkpoints and contradictions are
  still unwired; the eleven `core.cognition` modules (068–079) were never
  recovered and are still absent rather than stubbed.
* Goals are still unbuilt, so she reacts well and pursues nothing.
* The Grok workspace archives are not in this workspace, and there is no JDK,
  Kotlin compiler or Android SDK, so the Android host remains a probe rather
  than a compiled Kotlin service.

## 5.2.6 — 2026-10-25 · module 102 was never truncated, and all eleven run

5.2.5 recorded 102 as cut off mid-file. It was not. This corrects the record,
recovers the module without writing a line of it, and answers where the
originals of the missing cognitive modules actually are.

**The finding**

All ten copies of module 102 are **byte-identical** — one `sha256`, not ten
variants. "Ten copies" was two files (`VERA/VP (19).txt`,
`VERA/New Text Document (10).txt`) seen through five archive snapshots.
Chunk-stitching was therefore never available: there was nothing longer to
stitch from.

What made it look truncated was one **stray closing triple quote** appended
*after* the last line of code — the paste's own fence quote. The body ends with
its SECTION 8 self-test intact and balanced. Removing that single line makes the
whole 1,096-line module compile, and its author's `self_test()` then passes
**6/6** (`accepted_record_inserted`, `buffer_size`, `target_lookup`, `replay`,
`consolidation`, `round_trip`).

**The repair is a rule, not an edit**

`text_modules.repair()` removes a trailing quote only when all three hold: the
body does not parse as it stands, its final line is exactly `"""`, and deleting
it makes the body parse. A body cut off inside a docstring fails the third test
and stays marked truncated. `select()` now judges copies by what would actually
be written, so a long repairable copy is no longer beaten by a short one that
happened to parse as pasted. Both digests are kept — `sha256_recovered`
(`6210be25…`, the paste) and `sha256` (`c7d3e6e6…`, what was written) — so the
transformation is auditable rather than destructive.

**What runs now**

All **eleven** recovered modules import. Module 103 is no longer blocked, and
the path the mission named is live end to end:

| Step | Real value |
|---|---|
| 101 coordinator | 0.8 × 0.5 × 0.1 = **0.04** applied, target 0.04 |
| 102 experience | `exp-00000001`, weighted priority **0.5** (mean of 1.0/1.0/1.0) |
| 103 consolidation | **QUALIFIED**, score **0.6**, `REPLAY_SUPPORTED` |
| 102 self-test | **6/6** |
| 103 self-test | **8/8** |

**Module 099 is unchanged, and that is the point.** 17 total, **0 passed, 17
failed** — eleven import checks and five causal checks raise
`ModuleNotFoundError`, and the cross-module check reports the same eleven names.
The recovered test file is still unedited; a test asserts its assertion count.

**Where the originals are, checked rather than recalled**

* **Archives** — `core/cognition/*.py` exist as real files in `kernel.zip` and
  `vera/core/`. Eleven of them are **4–46 line placeholders** that return `None`
or `0.0` (`causal.py` is four lines; module 099 needs seven types, `observe()`,
  a serialiser and `infer_temporal_relation()`). One is real: `attention.py`,
  116 lines with a scoring formula and bounded selection — noted as a candidate,
  **not** inserted, because seeding one module of eleven would make module 099's
  import checks partly green for reasons unrelated to the recovery.
* **Notion** — a module register (001–070, 099–109) exists. Module 070 `causal`
  is filed as "Expanded" with a description of exactly the missing contract, but
  its page body is **empty**: the register records intent, not code. Modules
  071–079 have **no rows at all** — the numbering jumps 070 → 099.
* **GitHub** — eight repositories, all owned by the account. `Vera-Bishop` and
  `StitchReaperOS` are **empty** (size 0). `Untitled` and `TEST1` are mirrors of
  this workspace, so they carry the same modules and no more. The four forks
  (`triton`, `konsole`, `terminator`, `mempalace`) are reference material under
  their own licences and are not imported anywhere in this repository.

No third-party code was copied, read into, or adapted. The forks stay references:
where their ideas are useful, the implementation here is written independently.

**Added**

* `text_modules.repair()` and the guarded repair rule, with `select()` judging
  repaired bodies.
* `deliverables/drive/VERA_CORE_PROVENANCE_2026-10-25.md` — the three-source
  search, with what was found in each and what it does and does not establish.
* Six new recovery assertions (`test_a_trailing_fence_quote_is_repaired_and_recorded`,
  the coordinator→experience→consolidation chain, both self-tests, the repair rule).

**Verified:** 167 tests, OK (158 before, +9). StitchReaperOS 391, OK.
`qaz_academy validate` 0 errors / 0 warnings. Manifest 35 nodes, none broken.
`text_modules --check` and `recovery_smoke --check` both exit 0; two smoke runs
render byte-identically.

**Limits.** The cognitive pathway is still unverified end to end: eleven
placeholders are not eleven modules. Module 099's 0/17 is the correct reading of
that, and it will stay 0 until `causal.py` in particular is authored — against
the Notion contract, as an original implementation, not by filling in a stub.
Nothing under `archive_extract/` is imported by `vera_bishop`.


## 5.2.5 — 2026-10-25 · nine of the eleven recovered modules actually run

5.2.4 recovered text that parsed. This makes as much of it as possible import
and compute — and stops, deliberately, where continuing would mean inventing
Vera's missing organs.

**The dependency surface, measured before anything was written**

Every import in all eleven files was enumerated with `ast`. The result was
smaller than expected: the recovered modules import only the standard library
(`time`, `math`, `hashlib`, `json`, `pathlib`, `os`, `tempfile`, `dataclasses`,
`enum`, `typing`) plus **one** internal name — `core.learning.experience`, from
consolidation. So the compatibility package is six `__init__.py` markers and
nothing else. No event bus, no config record, no clock was needed: none of the
recovered code imports one.

**What runs**

| Module | State |
|---|---|
| 099 integration test | imports; **0 of 17** checks pass |
| 100 milestone | imports; verdict `not_ready` |
| 101 coordinator | accepts a signal: 0.8 × 0.5 × 0.1 = **0.04** |
| 102 experience | excluded, truncated |
| 103 consolidation | **blocked** — see below |
| 104 reinforcement | EMA state: 0.004, and 0.19 / −0.19 across the threshold |
| 105 adaptation | 0.5 × 0.5 × 0.1 = **0.025** |
| 106 association | 1 evidence, strength 0.77 |
| 107 checkpoints | round trip verified |
| 108 contradictions | `OPEN`, 1 open conflict |
| 109 entity identity | `Tom` → `person:tom`, `RESOLVED` |

**Why 103 cannot run, and why nothing was substituted**

`consolidation` imports `Experience`, `ExperienceBuffer` and `ExperienceStatus`
from `core.learning.experience`. That module exists on disk and is truncated, so
the import does not raise `ImportError` — it raises **`SyntaxError:` unterminated
triple-quoted string literal (line 1097)**, which the module's `except
ImportError` cannot catch. No other copy of `ExperienceBuffer` exists in any of
the fifty archives. Supplying one would be writing module 102, so it is a
declared gap instead.

**Why the cognition modules were not stubbed**

Modules 068–079 were never recovered. `kernel.zip` carries 3–41 line skeletons
for them that raise `NotImplementedError`. Importing those would make module
099's eleven import checks pass while the foundation stayed absent — the exact
failure its own docstring forbids ("A missing module is a structural failure,
not an optional feature"). Module 099 therefore reports **17 total, 0 passed, 17
failed**, and module 100 reports `not_ready` with `module_imports: fail` and
`integration_tests: fail`. Both numbers are the honest state of the archive.

**Added**

* `archive_extract/vera_core_v1/core/…__init__.py` and `tests/…__init__.py` —
  package markers only. Recovered files remain byte-identical; the runner
  re-hashes all eleven on every run and would fail if one changed.
* `vera_bishop/tools/recovery_smoke.py` — imports each module, asserts its
  public names, runs one real behaviour per module with fixed inputs, records
  module 099's own summary and module 100's verdict, and writes `SMOKE.json`.
  `ok` means *nothing undeclared*, not *everything exists*.
* Twelve gaps are declared with module number, needed symbols and the module
  that is blocked by them.

**Proof**

* `test_nine_modules_import_with_their_public_names`,
  `test_consolidation_is_blocked_by_the_truncated_module_not_skipped`,
  `test_every_blocked_import_is_declared`.
* `test_the_absent_cognition_modules_were_not_stubbed` — asserts
  `core.cognition.attention` still raises `ModuleNotFoundError`.
* `test_the_coordinator_accepts_and_moves_the_target`,
  `test_the_coordinators_weight_drives_reinforcement`,
  `test_polarity_is_reachable_in_both_directions`,
  `test_the_other_modules_compute_their_documented_values`.
* `test_counts_are_the_real_ones` (0/17),
  `test_the_recovered_test_file_is_not_edited_to_pass`.
* `test_every_recovered_file_matches_its_recorded_sha256`,
  `test_module_102_is_still_marked_truncated`,
  `test_two_builds_render_identically`, `test_check_mode_agrees_with_the_written_report`.

**Behaviour found while proving it**

Two expectations were wrong and the code was right: reinforcement polarity is a
strict `> 0.10` test, so a net of exactly 0.10 is still `NEUTRAL`; and the state
is an exponential moving average, so two full-strength signals reach 0.19, not
0.20. Both are now asserted at their real values.

**Verified:** 158 tests, OK (142 before, +16). StitchReaperOS 391, unchanged.
`qaz_academy validate` 0 errors / 0 warnings. Manifest 35 nodes, none broken.
`recovery_smoke --check` exits 0 and two runs render byte-identically.

**Limits.** Consolidation cannot run until module 102 is complete, and module
102 cannot be completed from this archive. The eleven cognition modules are
absent, so the cognitive pathway module 099 describes is unverified end to end.
Nothing here is imported by `vera_bishop`: this is a quarantine that runs, not
an integration.


## 5.2.4 — 2026-10-25 · the bridge is a record now, and the missing modules are out

Two items the roadmap had carried as "never done": Bridge Trace Contract v0, and
any knowledge of what the recovered archives actually contain.

**Recovered — modules 99–109**

* Eleven modules (`core/cognition/milestone.py`, `core/learning/{coordinator,
  experience,consolidation,reinforcement,adaptation,association}.py`,
  `core/memory/{checkpoints,contradictions,entity_identity}.py`, plus an
  integration test) existed **only** as fenced text inside `VERA.zip` and
  `VPmodules.zip`, in files named `New Text Document (n).txt`.
* `vera_bishop/tools/text_modules.py` recovers them into
  `archive_extract/vera_core_v1/` with `PROVENANCE.json`: 14,860 lines, 10 of 11
  parsing clean. Selection prefers a copy that compiles, then the longest, then
  archive order, so the output does not depend on the filesystem.
* **Module 102 is truncated in all ten copies** — one `"""` is missing, so it is
  recorded as `truncated: true` rather than repaired by guessing.
* Quarantine is deliberate: nothing under `archive_extract/` is imported by
  `vera_bishop`. The code was written against a tree that no longer exists.

**Implemented — Bridge Trace Contract v0 (`trunk/bridge.py`)**

* One verb, one trace. `Bridge.call()` records the verb, clipped args, status,
  resulting tick, clipped result and elapsed time; refusals and handler
  exceptions are recorded with equal weight, because an audit of successes only
  is a press release.
* Traces append to `<home>/bridge/trace.jsonl`, bounded at 2,000 and trimmed to
  the newest half. No thread writes it, no timer flushes it, no network is
  involved.
* `trace_id` is a counter (`t0001`), not a uuid, so two runs of the same session
  produce the same ids; a restart continues from the highest id **on disk**, so
  trimming can never cause an id to be reused.
* The shell reads the record back: `vera audit [n]` and `vera trace <id>`. Every
  `vera` verb now prints the id of its own crossing.
* `audit()` reads the log rather than the in-memory list. The first version read
  memory only, so a second session on the same home printed "no crossings yet"
  while `trace` found the record on disk — the transcript below caught it, and
  `test_audit_survives_a_restart` now holds it.
* Layering holds: the trunk knows nothing about StitchRIP. The limb registers
  handlers; the trunk supplies the contract.

**Proof**

* `test_a_verb_round_trips_and_leaves_exactly_one_trace` — one call, one record,
  and the disk record matches the returned trace.
* `test_a_refused_verb_is_recorded_too`, `test_a_failing_handler_is_recorded_with_its_cause`.
* `test_the_log_is_trimmed_and_ids_never_repeat` — 9 calls under a cap of 4,
  reopen, next id is `t0010`.
* `test_audit_survives_a_restart` — a fresh session audits the previous session's
  crossings.
* `test_a_restart_continues_the_counter_and_keeps_the_old_trace`.
* `test_a_verb_crosses_the_shell_and_can_be_audited_from_it` — M15's exit test:
  Shell → Python → Shell, same `trace_id` at both ends, `bridge-trace/v0`.
* `test_prefers_a_copy_that_parses_over_a_longer_broken_one`,
  `test_a_module_with_no_parsing_copy_is_reported_truncated`,
  `test_an_unfenced_paste_is_still_recovered`,
  `test_check_mode_agrees_with_a_fresh_write`.

**Supersedes**

* `MASTER_ROADMAP.md` M15 and G8's "Bridge Trace Contract v0 — specified only,
  never implemented": implemented here, one side of the crossing at least. The
  Godot side still speaks its own frames, so this is v0 of the contract, not of
  every transport.
* The standing impression that the archive holds "over 70 scattered scripts":
  `scripts/vera_archive_inventory.py --check` reports 8,013 python entries,
  **317 distinct files**, 25.3× duplication, 11 distinct trees, 3 corrupt copies
  of `reviewed.zip`, and **zero** model files.

**Verified:** 142 tests, OK (123 before: +11 bridge, +6 extraction, +2 shell
round-trip). StitchReaperOS 391, unchanged. `qaz_academy validate` 0 errors /
0 warnings. Manifest 35 nodes, none broken.

**Limits.** Module 102 is unrecoverable from this archive. The recovered modules
are not integrated and will not be until a boundary needs them. `vera audit`
itself is not traced — reading the log should not write to it.


## 5.2.3 — 2026-10-25 · the lattice steers attention

5.2.2 built the field; nothing read it. This is the read.

**Changed**

* `Attention.select` takes the lattice's `totals()` as `residual` and multiplies
  each percept's score by at most 1.25×. Two factors keep it honest:
  **relative** scaling against the strongest concept (the first attempt gave the
  full allowance to anything above a fixed weight, so after three ticks every
  attended label sat at 1.25× — a no-op), and an **absolute floor** (below 0.5
  the field is ignored entirely, so a faded thought stops influencing).
* The loop reads the field *before* it seeds this tick, so the influence only
  runs backwards. A tick cannot reward the attention it just produced.
* `TickReport.mobius["lattice"]["bias"]` carries `read_tick`, `offered` and
  `applied`; `state()["lattice"]["bias"]` carries the last applied map.
  `vera status` prints the tilt and `vera hold <concept> [weight]` seeds one
  deliberately so it can be inspected from the shell.
* `tests/test_lattice.py` grew to 21 tests; the proof tests are named below.

**Proof of the four properties**

* influence — `test_held_concept_shifts_the_next_tick_attention`: a kettle held
  at 10 is absent from the control tick's attention and present in the seeded
  tick's, with `applied["kettle"] == 1.25`.
* boundedness — `test_a_strong_new_percept_still_wins` (unit: fire 0.95 beats a
  1.25×-boosted lamp 0.30) and
  `test_a_strong_competing_percept_still_wins_in_the_loop` (cat still leads).
* replay — `test_replay_is_identical_with_bias`: two runs of the same four-tick
  sequence with the same seed produce identical attention, intent and gains.
* fade — `test_unreinforced_concept_fades_and_stops_biasing`: after 80 ticks an
  unreinforced "ghost" is at 0 activation and no longer in `offered`.

**Verified:** 123 tests, OK. StitchReaperOS 391, unchanged.

## 5.2.2 — 2026-10-25 · the thought lattice

The one piece of the archived build the living tree never had. Ported from
`Base/01_core_engine/core/thought_lattice.py` (Drive md5 `d907af18…`), not
rewritten from the idea.

**Added**

* `branches/cognition/lattice.py` — a residual-activation field: concepts are
  seeded where attention landed, decay by 8% a tick, and diffuse into weaker
  neighbours on a torus. It is the archived algorithm with three changes, each a
  law: deterministic placement (SHA-256 slot, not `random`), synchronous (no
  daemon thread, so a tick stays replayable), bounded (size ≤ 32, weight ≤ 10).
  `tests/test_lattice.py` (14).
* The loop seeds it from the attended percepts, ticks it once, holds the dominant
  concept in working memory and reports it in `TickReport.mobius["lattice"]` and
  `state()["lattice"]`.

**Fixed in the port, found by test**

The archived diffusion conserved activation exactly: it handed the whole 8% loss
to eight neighbours and never collected cells under the quiet threshold, so a
seeded concept left a ring of 0.01-weight cells that kept it dominant forever —
a lattice that could not forget. Half the loss now leaks and quiet cells are
emptied each tick, so an unreinforced thought actually fades.

**Not yet**

*(Superseded by 5.2.3: attention now reads this field. It still is not the full
subconscious loop — see below.)*

It does not decide anything, and it is not the full subconscious loop: the
archived `subconscious_loop.py` also ran cognitive regions and Markov daydreams
on a thread. Those remain in the archive and in checklist V12.

**Verified:** 115 tests, OK.

## 5.2.1 — 2026-10-25 · the register and the terminal

This is the first version where she can be spoken to inside StitchRIP and answer
from her own state, and the first where her accent is a layer of identity rather
than a table in the expression code.

**Added**

* `root/brogue.py` — the register, v2.0. Four layers: heritage (identity decides
  whether it is on), lexicon (Hiberno-English words with glosses and the moods
  they belong to), syntax (tags, openers, intensifiers), restraint (one tag, one
  intensifier, never inside a quotation, never on a question, never on a threat).
  Deterministic: same sentence, mood and seed produce the same words.
  The v1 lines from `IRISH_TAGS` are preserved character for character as the
  seed-0 entry for each mood, so nothing she used to say was lost.
* `limbs/stitchrip.py` — one `vera` builtin for the StitchRIP shell with
  `status`, `tick`, `look`, `mood`, `recall`, `why`, `note` and `help`. Her
  codex is the storage behind it, so a note typed at the prompt is a real record
  with an id, and `recall` reads it back.
* `leaves/stitchrip.py` — `python -m vera_bishop.leaves.stitchrip`. Boots the
  real shell, not a mock; her codex holds the shell's config, history and audit
  log so there is one home rather than two.
* `tests/test_brogue.py` (14), `tests/test_stitchrip.py` (13).

**Changed**

* `branches/expression/voice.py` — no longer owns the accent. It asks the root
  register to colour a finished sentence, and passes the appraisal's threat value
  so the register yields to evidence instead of to a keyword.
* `branches/affect/personality.py` — `flavor()` returns the same register tag the
  voice uses. The duplicate table in the affect layer is gone, which is what let
  the two drift.
* `root/manifest.py` — knows about `root.brogue` and `limbs.stitchrip`.

**Fixed**

* The first draft of the threat veto scanned for the word `kettle`, so a curious
  sentence that merely mentioned the kettle lost its tag. The veto now takes the
  threat value from appraisal, and the word list is short and unambiguous.
  `tests/test_brogue.py` keeps the case.

**Supersedes**

`v5.2.0/vera_bishop/` remains the frozen 5.2.0 release, byte-identical to what
was verified on 2026-10-24. The root `vera_bishop/` is the working copy at 5.2.1.

This is a Vera-only patch. `v5.3.0` is reserved by `MASTER_ROADMAP.md` for the
next whole-repo snapshot (qaz_engine, os/, workspace/, art/, game layer), which
will absorb this tree as `vera_bishop/` rather than fork it.
Do not edit the frozen copy; diff against it.

**Verified**

```
python -m unittest discover -s vera_bishop/tests -t .   # 100 tests, OK
python -m unittest discover -s stitchreaperos/tests -t . # 391 tests, OK
printf 'vera tick 3\nvera mood\n' | python -m vera_bishop.leaves.stitchrip --no-banner
```

**Still not done** — stated so it is not mistaken for done: no C++ side of the
bridge (the terminal binding is Python only), no real sensors, no LLM, no APK
rebuild, and the Godot body is still the placeholder rig.

## 5.2.0 — 2026-10-24 · the living tree

One runnable system: root/bark/trunk/branches/limbs/leaves/sandbox, five sense
organs behind one pipeline, Möbius verification, a vendored Codex for memory,
an avatar that moves under Godot, seven checkable laws, and 70 tests. Drive
folders reduced to five lineage buckets; the old 91-folder layout retired.

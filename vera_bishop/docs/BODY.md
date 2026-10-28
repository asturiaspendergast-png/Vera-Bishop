# The body

Her body is a contract, not a costume. This file states the contract, the
numbers behind it, and the parts that are honestly missing.

## Two skeletons

| | anatomical | rendered |
|---|---|---|
| where | `branches/expression/anatomy.py` | `limbs/godot_project/assets/characters/vera_sorceress.glb` |
| size | 58 joints | 39 bones |
| naming | clinical (`elbow_l.flexion`) | the model's (`Elbow_L`) |
| moves | degrees and millimetres | `Quaternion`, `Vector3`, scale |
| knows about damage | yes | no |

`rig.py` is the only place that knows both. Every channel is written down as
(joint, axis) → (bone, index), so a channel pointing at a bone that does not
exist is `Rig.check()` failing rather than a limb that quietly never moves.

Two joints share a bone — a wrist and a forearm both drive `Hand_L`, a toe and
an ankle both drive `Foot_L` — which is why a channel names the joint as well as
the bone. Summing by bone alone silently drops one of them; the first draft of
this table did exactly that.

## Joint kinds

| kind | what it can do | examples |
|---|---|---|
| hinge | one axis, one direction of bend | elbow, knee, jaw, toe, PIP, DIP |
| pivot | one axial spin | forearm pronation |
| ball socket | three axes | shoulder, hip, eye, lumbar, neck |
| saddle | two axes at right angles | thumb base |
| condyloid | two axes, no spin | wrist, knuckle, head |
| plane | gliding translation | brow, lip corner, clavicle, subtalar |

Asking a hinge for abduction is a `DataContractError`, not a wide stretch: the
axis does not exist, so the command is malformed rather than dangerous.

## Ranges, and why they are approximate

All ranges are adult approximate range of motion in degrees, in one table, so
they can be argued with in one place. They are not clinical measurements. The
design requirement is narrower: an impossible pose should look impossible, and
nothing the pose programs ask for should sit outside the table. That second part
is a test (`test_pose_programs_stay_inside_the_body`), and it caught a run cycle
that put the trailing hip 2.8° past extension.

## Damage

| severity | how it happens | effect |
|---|---|---|
| strain | a command up to `tolerance` past the limit | reported, no injury |
| sprain (1–3) | a command past `tolerance`, or an impact above 20% of bone strength | arc narrowed to 75/50/30%, heals in 30/60/90 ticks |
| dislocation | an impact above 55% of bone strength | joint locked, pain 0.38; reduced after 8 ticks, then a grade-3 sprain |
| fracture | an impact at or above bone strength | joint held at zero for 240 ticks, pain 0.55 |

Her own motor commands **cannot** cause a dislocation. They clamp, and the
excursion is reported to the executive. Only `AvatarController.injure()` — what
the world calls when she falls — can tear or break anything. A fall distributes
energy across the wrists, knees and ankles, in that order, because that is what
hands and knees are for.

Pain does three things and no more: it slows her walk (up to 55%), it changes
which pose program runs (`limp` above 0.3, `hurt` above 0.45), and it recruits
its own facial action units.

## The face

`face.py` implements 17 FACS action units. They are derived, never selected:

* Plutchik emotions supply prototypes (joy → AU12 + AU6, anger → AU4 + AU23);
* valence adds a quiet smile or frown baseline;
* pain adds AU7 + AU4 + AU23 and outranks mood;
* gaze follows attention, and drifts slightly down at rest;
* blinking is deterministic — an LCG seeded at construction, so a replay blinks
  in the same places;
* while speaking, the jaw opens on vowels and closes on plosives, driven by the
  letters of her actual sentence at a phase that advances per frame.

The renderer receives the result as seven bones: `Jaw`, `Mouth_L`, `Mouth_R`,
`Eye_L`, `Eye_R`, `Brow_L`, `Brow_R`.

## The extended rig

The wardrobe GLB ships 22 bones, and every mesh is 100% weighted to exactly one
of them. That makes surgery precise:

1. choose a pivot from the geometry (eyeball centre; lower lip plus a quarter of
   head height for the jaw; the digit vertex nearest the palm for a finger);
2. add a bone whose global rest is `T(pivot)` and whose inverse bind is
   `T(-pivot)` — identity at rest, a pure rotation about the pivot in motion;
3. re-point the part's single joint index and set its weight to 1.

Then the tool proves it:

```bash
python -m vera_bishop.tools.extend_rig --source <source.glb> --check <extended.glb>
# bind error 4.98e-07 m over 4010 vertices, 39 bones
# jaw isolation -0.0404 m (negative = upper lip still, lower lip moving)
```

The model had no normals and no UVs, which Godot only reveals at import: LOD
generation warned about non-finite normals and tangent generation failed on all
514 primitives. The tool now writes area-weighted normals and a planar UV set,
which brought the import to zero errors. A planar unwrap is enough here —
nothing is textured — and it is stated in the tool rather than hidden.

The check recomputes every re-bound vertex through
`jointGlobal × inverseBind × v` and compares it with the original; a mistake in
the parent chain or the matrix order shows up immediately as centimetres.

## What the frame carries

Protocol v2, one JSON object per line on `127.0.0.1:8765`:

```json
{
  "v": 2, "op": "move", "pose": "walk",
  "x": 1.4, "y": 1.3, "facing": 32.1, "pain": 0.0,
  "bones": {"Spine": [3.1, 3.4, 0.0], "Knee_L": [0.0, 0.0, 11.2]},
  "face": {"Jaw": {"r": [2.1, 0.0, 0.0], "t": [0, 0, 0], "s": [1, 1, 1]}}
}
```

Degrees, bone-local, XYZ order. The Godot script applies it with
`set_bone_pose_rotation`, `set_bone_pose_position` and `set_bone_pose_scale` and
does nothing else. There is no animation clip in the project.

## What is missing

* **No rendered frame.** The scene *has* been run headless under Godot 4.3 and
  driven by her real loop (`tools/godot_live_check.py`: 200 frames, 141
  arrivals, 1.95 units walked, jaw 7.1°). What has not happened is a frame with
  pixels: there is no display here, so the dummy renderer ran and materials,
  lighting and shading are unverified. First thing to do on a machine with a
  screen — and the first time to check that the clothes do not intersect.
* **No eyelids.** Blink is a scale on the eye bone; lashes squash with it.
* **One bone per finger**, so MCP, PIP and DIP fold together. The anatomy report
  lists `pip_*` and `dip_*` as intent-only.
* **No IK.** Feet follow the skeleton, not the floor; slopes and stairs will
  slide.
* **No cloth.** Cape and skirt parts are rigid to the hips.
* **No tongue, no teeth, no eye convergence.** The jaw opens, and that is all.

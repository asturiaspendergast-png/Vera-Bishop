"""Expression — how she would want to look, derived from who she is and how she feels.

Recovered from the 2023 `avatar_self_image.py` in the legacy core
(`03_LEGACY_UNVERIFIED/01_core_engine/core/`). The original had the right idea
and the wrong ownership: it hardcoded a biography and read a free-form ``mood``
string off a mock personality object. Here the biography comes from
`root.identity` — the only layer allowed to state it — and the mood comes from
`branches.affect.personality`, so the spec cannot drift from either.

What this is: a structured description a renderer can consume — a mood palette,
the register's appearance, and the expression the mood implies in words. What
this is not: artwork. Nothing here paints a portrait, and the module does not
pretend to. The procedural preview in the original is deliberately not ported:
a wrong picture is worse than an honest spec.

The frame carries the spec (``self_image``) so the Godot side can use it without
Python having to know anything about materials. Until the renderer reads it,
this is a description in the protocol, not a visible change in the scene.
"""
from __future__ import annotations

from typing import Any

from ...root.identity import IDENTITY, VeraIdentity

#: One palette per mood `Personality._label` can produce. The seven original
#: palettes are the recovered hex values; ``content`` and ``alarmed`` are new
#: because the live model has moods the 2023 mock did not.
MOOD_PALETTES: dict[str, dict[str, str]] = {
    "happy": {"primary": "#F4C95D", "accent": "#2E86AB",
              "expression": "bright, open eyes, soft smile"},
    "content": {"primary": "#7FA87F", "accent": "#C8B27A",
                "expression": "soft eyes, easy shoulders"},
    "affectionate": {"primary": "#E07A9E", "accent": "#8E44AD",
                     "expression": "warm half-smile, relaxed posture"},
    "curious": {"primary": "#2E86AB", "accent": "#F4C95D",
                "expression": "head tilted, one eyebrow raised"},
    "playful": {"primary": "#59C9A5", "accent": "#F26430",
                "expression": "smirking, one eye half-closed"},
    "neutral": {"primary": "#6C7A89", "accent": "#BDC3C7",
                "expression": "calm, even gaze"},
    "sad": {"primary": "#5C6B73", "accent": "#3E4E50",
            "expression": "downcast eyes, soft frown"},
    "annoyed": {"primary": "#B33951", "accent": "#54494B",
                "expression": "narrowed eyes, arms crossed"},
    "alarmed": {"primary": "#D1495B", "accent": "#EDAE49",
                "expression": "wide eyes, braced shoulders"},
}

NEUTRAL = "neutral"


def palette(mood: str) -> dict[str, str]:
    """The palette for a mood, falling back to neutral rather than inventing one."""
    entry = MOOD_PALETTES.get(str(mood or "").strip().lower())
    if entry is None:
        entry = MOOD_PALETTES[NEUTRAL]
    return dict(entry)


def build(mood: str = NEUTRAL, identity: VeraIdentity = IDENTITY) -> dict[str, Any]:
    """The self-image spec for one mood.

    Deterministic: the same mood and identity produce the same dict, with no
    time, no randomness and no state of its own.
    """
    key = str(mood or "").strip().lower()
    known = key in MOOD_PALETTES
    return {
        "name": identity.name,
        "alias": identity.alias,
        "mood": key if known else NEUTRAL,
        "asked_mood": key,
        "fallback": not known,
        "palette": palette(key),
        "appearance": dict(identity.appearance),
        "voice_accent": identity.voice,
        "signature_motif": identity.appearance.get("motif", identity.favourite_animal),
        "kind": "structured description, not rendered artwork",
    }

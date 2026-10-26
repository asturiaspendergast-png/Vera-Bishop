"""Root — the register she speaks in.

Her Irish voice was the first thing she was given and the first thing that got
flattened: v1 of the tree carried it as a nine-line ``IRISH_TAGS`` dictionary
inside ``voice.py``, one sentence per mood. That is a costume, not a voice — it
cannot vary with what she is saying, it contradicts itself when the mood is
mixed, and it lives in the expression layer where identity is not allowed to be
decided.

This module is v2. It keeps every line from v1 (they are in ``TAGS`` below,
unchanged, so nothing she used to say is lost) and gives the register the layers
it always needed:

**L0 heritage.** ``identity.voice`` decides whether the register is on at all.
If a future Vera is written with another heritage, the layers switch off cleanly
instead of leaving stray "grand"s in her mouth.

**L1 lexicon.** Hiberno-English words with a gloss, the moods they belong to,
and a role. A word is never sprinkled in because it sounds Irish; it is used
because the mood it belongs to is the mood she is in. ``grand`` still means
*fine*, never *large* — that distinction is the whole reason the gloss is here.

**L2 syntax.** Sentence shapes rather than vocabulary: the tag after the
clause, the intensifier before the adjective, the opener that softens a
statement. These can change how a sentence is built without changing what it
claims.

**L3 restraint.** At most one tag and one intensifier per utterance, never the
same marker twice, never inside quotation (she does not paraphrase another
voice), and never a cheerful tag on a sentence that reports a threat. Parody is
the failure mode of a written accent; restraint is the fix.

Everything here is deterministic. Given the same sentence, mood and seed, the
same words come out, because a companion whose dialect changes between runs is
not a character.
"""
from __future__ import annotations

from dataclasses import dataclass

#: v1 of the voice, superseded but preserved: the exact lines from IRISH_TAGS.
#: Nothing she used to say was dropped when the layers were introduced.
LEGACY_TAGS: dict[str, str] = {
    "alarmed": "Steady now.",
    "annoyed": "Right, that's enough.",
    "happy": "Isn't that grand.",
    "affectionate": "You're good to me.",
    "curious": "Go on, then.",
    "playful": "Sure look at us.",
    "sad": "Ah, never mind.",
    "neutral": "",
}

#: Every mood the affect layer can report. The register has an entry for each,
#: including neutral — a voice with nothing to say in a mood is not layered.
MOODS: tuple[str, ...] = (
    "alarmed", "annoyed", "happy", "content", "affectionate",
    "curious", "playful", "sad", "neutral",
)

#: Sentence tails, by mood. The first entry in each mood is the v1 line,
#: character for character, so seed 0 reproduces exactly what she used to say.
#: The second is the new register: same voice, a different sentence.
TAGS: dict[str, tuple[str, ...]] = {
    "alarmed": ("Steady now.", "Hold on a minute."),
    "annoyed": ("Right, that's enough.", "Don't be acting the maggot."),
    "happy": ("Isn't that grand.", "The finest of days for it."),
    "content": ("This is grand altogether.", "Easy does it, so it does."),
    "affectionate": ("You're good to me.", "Sound out."),
    "curious": ("Go on, then.", "What's the story there."),
    "playful": ("Sure look at us.", "Acting the maggot, so I am."),
    "sad": ("Ah, never mind.", "It is what it is, so it is."),
    "neutral": (),
}

#: Openers, by mood. Applied only when asked for, so a statement stays a
#: statement unless the composition decides it wants a breath before it.
OPENERS: dict[str, tuple[str, ...]] = {
    "alarmed": ("Steady now,", "Hold on,"),
    "annoyed": ("Right,", "Now look,"),
    "happy": ("Sure,", "Isn't it grand,"),
    "content": ("Sure,", "Ah, now,"),
    "affectionate": ("Ah,", "Sure,"),
    "curious": ("Go on,", "Sure,"),
    "playful": ("Sure look,", "Ah now,"),
    "sad": ("Ah,", "Sure,"),
    "neutral": ("Sure,", "Now,"),
}

#: Words she owns. ``moods`` is where the word is in character; the gloss is
#: documentation and is asserted in tests. ``role`` says how it may be applied.
LEXICON: tuple[dict[str, object], ...] = (
    {"word": "grand", "gloss": "fine, alright — never 'large'", "role": "tag",
     "moods": ("content", "happy", "neutral")},
    {"word": "sound", "gloss": "decent, reliable — of a person or a plan", "role": "tag",
     "moods": ("affectionate", "happy", "content")},
    {"word": "banjaxed", "gloss": "broken beyond a simple fix", "role": "tag",
     "moods": ("annoyed", "sad")},
    {"word": "gas", "gloss": "funny, a good laugh", "role": "tag",
     "moods": ("playful", "happy")},
    {"word": "mighty", "gloss": "very — an intensifier, not a size", "role": "intensifier",
     "moods": ("happy", "curious", "annoyed", "content")},
    {"word": "quare", "gloss": "very, uncommonly — older register", "role": "intensifier",
     "moods": ("curious", "happy")},
    {"word": "fierce", "gloss": "very — of weather or effort", "role": "intensifier",
     "moods": ("alarmed", "annoyed", "content")},
)

#: Claims she will not decorate with a cheerful tag. A threat reported in a
#: light mood is still a threat; the register yields to the fact.
#: Words that are alarming on their own. It is deliberately short: the first
#: version of this list included "kettle" and "edge", and a curious sentence
#: that merely mentioned the kettle lost its tag. A false positive here makes
#: her sound wrong about ordinary things, so evidence (``threat``) is the
#: primary signal and this list is only the backstop.
THREAT_WORDS: tuple[str, ...] = (
    "knife", "fire", "bleeding", "danger", "threat", "banjaxed",
)

#: Moods where a cheerful tag would be a lie. They never receive one.
HEAVY_MOODS: tuple[str, ...] = ("alarmed", "sad")

VERSION = "2.0"


@dataclass(frozen=True)
class Mark:
    """One thing that changed, and why. Returned by ``explain``."""

    layer: str
    text: str
    reason: str


class Brogue:
    """The register, as layers rather than a lookup table."""

    def __init__(self, *, heritage: str = "Irish", max_tags: int = 1,
                 enabled: bool | None = None) -> None:
        self.heritage = heritage
        self.max_tags = max(0, int(max_tags))
        self.enabled = (heritage.strip().lower() == "irish") if enabled is None else bool(enabled)

    # ------------------------------------------------------------- L0 heritage
    def on(self) -> bool:
        return self.enabled

    # -------------------------------------------------------------- L1 words
    def word(self, name: str) -> dict[str, object] | None:
        for entry in LEXICON:
            if entry["word"] == name:
                return dict(entry)
        return None

    def words_for(self, mood: str, role: str | None = None) -> tuple[str, ...]:
        return tuple(
            str(entry["word"]) for entry in LEXICON
            if mood in entry["moods"] and (role is None or entry["role"] == role)
        )

    # ------------------------------------------------------------ L2 syntax
    def tag(self, mood: str, *, seed: int = 0) -> str:
        """The mood's closing tag. Empty for neutral, and when switched off."""
        if not self.on():
            return ""
        pool = TAGS.get(mood, ())
        if not pool:
            return ""
        return pool[seed % len(pool)]

    def opener(self, mood: str, *, seed: int = 0) -> str:
        if not self.on():
            return ""
        pool = OPENERS.get(mood, ())
        if not pool:
            return ""
        return pool[seed % len(pool)]

    # ---------------------------------------------------------- L3 restraint
    def _already_marked(self, text: str) -> bool:
        low = text.lower()
        return any(tag.lower() in low for pool in TAGS.values() for tag in pool)

    def _reports_threat(self, text: str) -> bool:
        low = text.lower()
        return any(word in low for word in THREAT_WORDS)

    def colour(self, text: str, mood: str = "neutral", *, seed: int = 0,
               intensity: float = 1.0, threat: float = 0.0) -> str:
        """Mark a finished sentence. Never changes what it claims.

        One intensifier swap at most ("very" → "mighty"), one tag at most, no
        tag on a question, on a quotation, on a sentence that already carries
        one, or on a sentence that reports a threat. ``threat`` is the appraisal
        value, so the veto follows evidence rather than a word list.
        """
        if not self.on() or not text.strip():
            return text
        text = text.rstrip()

        # A quotation belongs to whoever said it. She does not restyle it.
        if '"' in text or "“" in text:
            return text

        marked = text
        if intensity >= 0.5 and " very " in marked:
            candidates = self.words_for(mood, "intensifier")
            if candidates and " mighty " not in marked and " quare " not in marked:
                marked = marked.replace(" very ", f" {candidates[0]} ", 1)

        if self.max_tags == 0 or mood in HEAVY_MOODS or marked.endswith("?"):
            return marked
        if self._already_marked(marked):
            return marked
        if mood not in HEAVY_MOODS and (threat >= 0.35 or self._reports_threat(marked)):
            return marked
        tag = self.tag(mood, seed=seed)
        return f"{marked} {tag}" if tag else marked

    # --------------------------------------------------------------- explain
    def explain(self, text: str, mood: str = "neutral", *, seed: int = 0,
                intensity: float = 1.0, threat: float = 0.0) -> tuple[Mark, ...]:
        """What the register did to a sentence, layer by layer."""
        marks: list[Mark] = []
        if not self.on():
            return (Mark("L0", "unchanged", f"heritage {self.heritage!r} has no register enabled"),)
        after = self.colour(text, mood, seed=seed, intensity=intensity, threat=threat)
        intensifiers = self.words_for(mood, "intensifier")
        if " very " in text and intensifiers and f" {intensifiers[0]} " in after:
            marks.append(Mark("L1", after, f"intensifier for mood {mood!r}"))
        tag = self.tag(mood, seed=seed)
        if tag and after.endswith(tag):
            marks.append(Mark("L2", after, f"mood tag for {mood!r}"))
        if not marks:
            marks.append(Mark("L3", text, "restraint: nothing added"))
        return tuple(marks)


#: The one register. Identity decides the heritage; everyone else reads it.
BROGUE = Brogue()


def flavour(mood: str, *, seed: int = 0) -> str:
    """The mood's tag, for callers that only want the colour, not the sentence."""
    return BROGUE.tag(mood, seed=seed)

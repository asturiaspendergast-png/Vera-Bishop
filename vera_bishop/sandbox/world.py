"""Sandbox — the playground environment.

Three things live here:

* **World** — rooms on a 2-D map with objects, sounds, scents and substances.
  It satisfies ``WorldPort``, so the Big Five can sense it and the avatar can
  move through it. This is what makes the loop testable without hardware.
* **MapGraph** — the room graph. A "map-like design" is not decoration: it is
  how she knows which door leads where before she walks through it.
* **LifeGrid** — Conway's Game of Life, used as a visible trace of processing.
  Each percept seeds cells; the grid steps every tick; churn is the measure of
  how much new information is being absorbed. It is telemetry, not cognition,
  and it is labelled as such.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field
from typing import Any

from ..bark.contracts import ActionType, BodyState, Intent, SenseName


@dataclass
class Thing:
    label: str
    x: float
    y: float
    brightness: float = 0.5
    contrast: float = 0.5
    saturation: float = 0.5
    solid: bool = False
    sharp: bool = False
    edible: bool = False
    #: Surface heat, 0..1. Above 0.6 contact burns; this is what makes the
    #: kettle a consequence rather than scenery.
    heat: float = 0.0


@dataclass
class Noise:
    label: str
    loudness: float = 0.4
    onset: float = 0.5
    voice: bool = False
    speaker: str | None = None
    x: float | None = None
    y: float | None = None
    text: str = ""


@dataclass
class Substance:
    label: str
    sweet: float = 0.0
    sour: float = 0.0
    salty: float = 0.0
    bitter: float = 0.0
    umami: float = 0.0
    temperature: float = 0.5
    x: float | None = None
    y: float | None = None


@dataclass(frozen=True)
class Outcome:
    """What the world did back.

    The avatar owns movement and injury; the world owns causes. This is the
    small value that crosses between them: a sentence, an energy change, and
    at most one impact the body should feel. ``joint`` names the part that
    took it, so a burn or a cut is not silently spread over a random fall.
    """

    detail: str = ""
    energy_delta: float = 0.0
    harm: float = 0.0
    joint: str | None = None
    kind: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "detail": self.detail,
            "energy_delta": round(self.energy_delta, 4),
            "harm": round(self.harm, 3),
            "joint": self.joint,
            "kind": self.kind,
        }


@dataclass
class MapGraph:
    rooms: dict[str, tuple[float, float]] = field(default_factory=dict)
    doors: dict[str, list[str]] = field(default_factory=dict)

    def add(self, name: str, x: float, y: float, connects: list[str] | None = None) -> None:
        self.rooms[name] = (x, y)
        self.doors.setdefault(name, [])
        for other in connects or []:
            self.doors[name].append(other)
            self.doors.setdefault(other, []).append(name)

    def route(self, start: str, goal: str) -> list[str]:
        """Breadth-first route over the door graph. Empty if unreachable."""
        if start == goal:
            return [start]
        seen = {start}
        queue: list[list[str]] = [[start]]
        while queue:
            path = queue.pop(0)
            for nxt in self.doors.get(path[-1], []):
                if nxt in seen:
                    continue
                if nxt == goal:
                    return path + [nxt]
                seen.add(nxt)
                queue.append(path + [nxt])
        return []


class World:
    """A small, deterministic room. Satisfies WorldPort."""

    def __init__(self, *, ambient_light: float = 0.55, humidity: float = 0.5,
                 temperature: float = 0.55) -> None:
        self.ambient_light = ambient_light
        self.humidity = humidity
        self.temperature = temperature
        self.things: list[Thing] = []
        self.noises: list[Noise] = []
        self.substances: list[Substance] = []
        self.scents: dict[str, float] = {}
        self.map = MapGraph()
        self.body: BodyState | None = None
        self.tick = 0
        self.log: list[str] = []

    # ------------------------------------------------------------- building
    def add_thing(self, thing: Thing) -> None:
        self.things.append(thing)

    def add_noise(self, noise: Noise) -> None:
        self.noises.append(noise)

    def add_substance(self, substance: Substance) -> None:
        self.substances.append(substance)

    def bind(self, body: BodyState) -> None:
        self.body = body

    # -------------------------------------------------------------- sensing
    def _near(self, x: float | None, y: float | None, radius: float = 3.6) -> bool:
        if x is None or y is None or self.body is None:
            return True
        return ((x - self.body.x) ** 2 + (y - self.body.y) ** 2) ** 0.5 <= radius

    def sample(self, sense: SenseName) -> dict[str, Any]:
        if sense is SenseName.SIGHT:
            return {
                "ambient_light": self.ambient_light,
                "objects": [
                    {
                        "label": t.label, "x": t.x, "y": t.y,
                        "brightness": t.brightness, "contrast": t.contrast,
                        "saturation": t.saturation,
                    }
                    for t in self.things if self._near(t.x, t.y)
                ],
            }
        if sense is SenseName.HEARING:
            return {
                "sounds": [
                    {
                        "label": n.label, "loudness": n.loudness, "onset": n.onset,
                        "voice": n.voice, "speaker": n.speaker,
                        "x": n.x, "y": n.y, "text": n.text,
                    }
                    for n in self.noises if self._near(n.x, n.y, 5.0)
                ]
            }
        if sense is SenseName.TOUCH:
            contacts = []
            if self.body is not None:
                for t in self.things:
                    if not t.solid:
                        continue
                    dist = ((t.x - self.body.x) ** 2 + (t.y - self.body.y) ** 2) ** 0.5
                    if dist <= 0.7:
                        contacts.append({
                            "label": t.label, "pressure": max(0.15, 1.0 - dist),
                            "x": t.x, "y": t.y, "sharp": t.sharp,
                        })
            return {"contacts": contacts, "temperature": self.temperature}
        if sense is SenseName.SCENT:
            return {"scents": dict(self.scents), "humidity": self.humidity}
        if sense is SenseName.TASTE:
            return {
                "substances": [
                    {
                        "label": s.label, "sweet": s.sweet, "sour": s.sour,
                        "salty": s.salty, "bitter": s.bitter, "umami": s.umami,
                        "temperature": s.temperature,
                        # Taste knows where the cup is. Without this a substance
                        # could be drunk but never remembered at a point, and
                        # the point ledger could not notice it was gone.
                        "x": s.x, "y": s.y,
                    }
                    for s in self.substances if self._near(s.x, s.y, 1.0)
                ]
            }
        return {}

    def sense_source(self, sense: SenseName):
        world = self

        class _Port:
            def __init__(self, s: SenseName) -> None:
                self.sense = s

            def sample(self) -> dict[str, Any]:
                return world.sample(self.sense)

        return _Port(sense)

    # --------------------------------------------------------------- acting
    def locate(self, label: str) -> tuple[float, float] | None:
        for thing in self.things:
            if thing.label == label:
                return (thing.x, thing.y)
        return None

    def present_labels(self) -> set[str]:
        """Every label within range right now, before attention filters it.

        A ``PerceptSet`` is capped and ranked by each organ, so absence from it
        is not absence from the room: a sixth object within arm's reach can be
        dropped for being less salient than five others. The point ledger needs
        the transduction answer, not the attended one, or it would accuse the
        world of lying whenever something was merely uninteresting.

        Only positional senses count. Scents are ambient — the tea still smells
        of tea after the cup is empty — so they are deliberately not evidence
        that a point still holds.
        """
        labels: set[str] = set()
        for thing in self.things:
            if self._near(thing.x, thing.y):
                labels.add(thing.label)
        for noise in self.noises:
            if self._near(noise.x, noise.y, 5.0):
                labels.add(noise.label)
        for substance in self.substances:
            if self._near(substance.x, substance.y, 1.0):
                labels.add(substance.label)
        return labels

    def apply(self, intent: Intent, body: BodyState) -> Outcome | None:
        """World-side consequences of an accepted intent.

        Only the two actions that reach out of her body can be refused by the
        world. A cup that is too hot is sipped and set down rather than
        deleted, because a consequence she can only meet once cannot teach
        anything; it cools in ``advance`` like a real cup.
        """
        if intent.action is ActionType.CONSUME:
            for substance in list(self.substances):
                if substance.label.split(":")[-1] == intent.target or substance.label == intent.target:
                    if substance.temperature >= 0.8:
                        self.log.append(f"burned on {substance.label}")
                        # A burn is soft tissue: it hurts and it teaches, but it
                        # does not name a joint, so the anatomy records no
                        # sprain. The harm value is what makes it a failure.
                        return Outcome(
                            detail=f"sipped {substance.label} while it was too hot; it burned",
                            energy_delta=-0.02, harm=8.0, kind="burn",
                        )
                    self.substances.remove(substance)
                    self.log.append(f"consumed {substance.label}")
                    if substance.bitter >= 0.6:
                        return Outcome(detail=f"drank {substance.label}; it was bitter",
                                       energy_delta=-0.01, kind="bitter")
                    return Outcome(detail=f"drank {substance.label}", energy_delta=0.05,
                                   kind="nourished")
            return Outcome(detail="nothing to consume")
        if intent.action is ActionType.TOUCH:
            for thing in self.things:
                if thing.solid and thing.label == intent.target:
                    self.log.append(f"touched {thing.label}")
                    if thing.heat >= 0.6:
                        return Outcome(
                            detail=f"touched {thing.label} and recoiled; it was hot",
                            energy_delta=-0.01, harm=18.0, joint="wrist_r", kind="burn",
                        )
                    if thing.sharp:
                        return Outcome(
                            detail=f"gripped {thing.label} and cut herself",
                            energy_delta=-0.02, harm=60.0, joint="wrist_r", kind="cut",
                        )
                    return Outcome(detail=f"contact with {thing.label}", kind="contact")
            return Outcome(detail="nothing within reach")
        return None

    #: New things drift in on this cadence so the world is not frozen.
    DRIFTERS = ("moth", "draft", "sparrow", "steam", "leaf", "raindrop")

    def advance(self) -> None:
        self.tick += 1
        # Sounds end. A voice is gone in a few ticks; ambience lasts longer.
        for noise in list(self.noises):
            noise.loudness *= 0.72 if noise.voice else 0.90
            if noise.loudness < 0.1:
                self.noises.remove(noise)
        # Hot things cool. Slowly enough that the first sip is a mistake and
        # the tenth is not, but fast enough that the mistake is recoverable.
        for substance in self.substances:
            if substance.temperature > 0.5:
                substance.temperature = max(0.5, substance.temperature - 0.005)
        # Something new every twelfth tick, capped, so novelty never runs out
        # and never floods the scene.
        if self.tick % 12 == 0:
            label = self.DRIFTERS[(self.tick // 12 - 1) % len(self.DRIFTERS)]
            if len(self.things) < 12 and not any(t.label == label for t in self.things):
                angle = self.tick * 0.7
                self.add_thing(Thing(
                    label,
                    x=round(2.0 + 2.2 * math.cos(angle), 2),
                    y=round(2.0 + 2.2 * math.sin(angle), 2),
                    brightness=0.55, contrast=0.65, saturation=0.55,
                ))
                self.log.append(f"drifted in: {label}")
        if len(self.log) > 200:
            self.log = self.log[-200:]


class LifeGrid:
    """Conway's Game of Life as a processing trace.

    Percepts are absorbed into the grid; the grid steps; churn measures how
    much the system is currently working through. This is telemetry of
    information load, not a model of thought.
    """

    def __init__(self, width: int = 24, height: int = 24) -> None:
        self.width = width
        self.height = height
        self.cells: set[tuple[int, int]] = set()
        self.generation = 0
        self.last_births = 0
        self.last_deaths = 0

    def _stamp(self, label: str) -> list[tuple[int, int]]:
        seed = zlib.crc32(label.encode("utf-8"))
        cx = seed % self.width
        cy = (seed >> 8) % self.height
        return [
            ((cx + dx) % self.width, (cy + dy) % self.height)
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1))
        ]

    def absorb(self, labels: list[str]) -> int:
        added = 0
        for label in labels:
            for cell in self._stamp(label):
                if cell not in self.cells:
                    self.cells.add(cell)
                    added += 1
        return added

    def _alive_neighbours(self, cell: tuple[int, int]) -> int:
        x, y = cell
        count = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                if ((x + dx) % self.width, (y + dy) % self.height) in self.cells:
                    count += 1
        return count

    def step(self) -> dict[str, int]:
        candidates = set(self.cells)
        for x, y in self.cells:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    candidates.add(((x + dx) % self.width, (y + dy) % self.height))
        new_cells: set[tuple[int, int]] = set()
        for cell in candidates:
            n = self._alive_neighbours(cell)
            if cell in self.cells and n in (2, 3):
                new_cells.add(cell)
            elif cell not in self.cells and n == 3:
                new_cells.add(cell)
        births = len(new_cells - self.cells)
        deaths = len(self.cells - new_cells)
        self.cells = new_cells
        self.generation += 1
        self.last_births, self.last_deaths = births, deaths
        return {"generation": self.generation, "alive": len(self.cells), "births": births, "deaths": deaths}

    @property
    def activity(self) -> float:
        return min(1.0, (self.last_births + self.last_deaths) / max(1.0, len(self.cells) or 1))

    def render(self) -> str:
        return "\n".join(
            "".join("█" if (x, y) in self.cells else "·" for x in range(self.width))
            for y in range(self.height)
        )


def default_world() -> World:
    """The starting room: warm, a little dark, one cat, one kettle."""
    world = World(ambient_light=0.45, humidity=0.55, temperature=0.6)
    world.map.add("hearth", 0, 0, connects=["window", "desk"])
    world.map.add("window", 3, 0, connects=["garden"])
    world.map.add("desk", 0, 3, connects=["shelf"])
    world.map.add("garden", 6, 1)
    world.map.add("shelf", 2, 5)

    world.add_thing(Thing("lamp", 0.5, 0.4, brightness=0.9, contrast=0.6, saturation=0.7))
    world.add_thing(Thing("kettle", 1.2, 0.2, brightness=0.5, contrast=0.4, saturation=0.3,
                          solid=True, heat=0.92))
    world.add_thing(Thing("knife", 2.4, 1.1, brightness=0.7, contrast=0.8, saturation=0.2, sharp=True, solid=True))
    world.add_thing(Thing("cat", 3.1, 2.0, brightness=0.6, contrast=0.75, saturation=0.5))
    world.add_thing(Thing("window_frame", 3.0, 0.0, brightness=0.8, contrast=0.9, saturation=0.1, solid=True))
    world.add_thing(Thing("bread", 0.9, 1.4, brightness=0.6, contrast=0.3, saturation=0.4, edible=True))
    world.add_thing(Thing("shelf_edge", 2.0, 5.0, brightness=0.4, contrast=0.7, saturation=0.2, solid=True, sharp=True))

    world.add_noise(Noise("kettle_hiss", loudness=0.35, onset=0.2, x=1.2, y=0.2))
    world.add_noise(Noise("rain", loudness=0.2, onset=0.05, x=3.0, y=0.0))
    world.noises.append(Noise("voice:Tom", loudness=0.5, onset=0.8, voice=True, speaker="Tom",
                              x=0.0, y=0.0, text="Are you awake in there?"))

    world.scents = {"tea": 0.45, "rain": 0.3, "paper": 0.15}
    # The tea is hot on purpose. It is the first thing in the sandbox that can
    # say no, and the only one she meets by doing what she already does.
    world.add_substance(Substance("tea", sweet=0.3, bitter=0.4, umami=0.1, temperature=0.92,
                                  x=0.5, y=0.4))
    return world

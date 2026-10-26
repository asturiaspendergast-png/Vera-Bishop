"""Action — the router, in front of the model.

Vera's executive decides what to *do* in a world. This decides where a
*question* goes, which is a different job: a request that has an exact answer
should not be handed to a language model at all. A model doing arithmetic is
slow, costs energy, and is sometimes wrong in a fluent way; unit conversion and
"which lesson covers this" are the same argument.

So the router is rules, not a model. Rules are debuggable, free, and — the point
— they can be *read*. Every decision records the rule that fired and the reason
it fired, and the order below is the design:

1. **empty** — nothing to route.
2. **unit-conversion** — a number with a unit and a target unit. Before
   arithmetic, because ``12 km to m`` contains digits but is not arithmetic;
   routing it as arithmetic would produce a syntax error instead of a
   conversion.
3. **symbolic-algebra** — solve/factor/expand/simplify/integrate, or an
   equation with a letter in it. Before arithmetic, because ``3x = 12`` contains
   numbers and an ``=`` but is not a bare expression.
4. **arithmetic-expression** — the whole request is numbers and operators. It has
   an exact answer, so it must not go to a model.
5. **code** — asks to run code. Before curriculum, because such requests are
   phrased as questions ("can you run this") and would otherwise look like a
   lookup.
6. **curriculum** — asks what the authored lessons say. Broadest deterministic
   route, so it sits closest to the fallback.
7. **direct** — nothing deterministic claims it; the base model answers, and this
   build has no model loaded, which it says plainly.

The honest limitation: these are surface-form rules. They will misroute
paraphrase — "what's left when you take seven from twelve" is arithmetic and no
keyword will catch it. That is why every decision is logged: a misroute should be
visible after the fact rather than invisible at the time.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ...bark.contracts import Route, RouteDecision
from ...limbs.tools import parse_conversion, validate_arithmetic

_LEAD_INS = (
    "what is",
    "what's",
    "whats",
    "how much is",
    "calculate",
    "compute",
    "evaluate",
    "work out",
    "the value of",
    "please",
)

_ALGEBRA_VERBS = ("solve", "factor", "expand", "simplify", "differentiate", "integrate", "derivative")
_CODE_HINTS = ("```", "run this", "run the code", "execute", "python:", ">>>", "bash ")
_QUESTION_WORDS = ("what", "why", "how", "which", "when", "where", "who", "explain", "teach")
_CURRICULUM_WORDS = ("lesson", "curriculum", "module", "track", "syllabus", "qaz", "level l")


def strip_lead_in(text: str) -> str:
    """Remove conversational padding so the expression itself can be tested."""
    body = text.strip().rstrip("?.=").strip()
    changed = True
    while changed:
        changed = False
        lowered = body.lower()
        for lead in _LEAD_INS:
            if lowered.startswith(lead):
                body = body[len(lead):].lstrip(" :,")
                changed = True
                break
    return body.strip()


def _match_empty(text: str) -> str | None:
    return "the request is empty" if not text.strip() else None


def _match_units(text: str) -> str | None:
    parsed = parse_conversion(text)
    if parsed is None:
        return None
    value, source, target = parsed
    return f"{value} {source} -> {target}: a conversion, which has an exact factor or offset"


def _match_algebra(text: str) -> str | None:
    lowered = text.lower()
    for verb in _ALGEBRA_VERBS:
        if verb in lowered:
            return f"asks to {verb}; symbolic work belongs to a solver, not a model"
    if "=" in text:
        body = strip_lead_in(text)
        if any(char.isalpha() for char in body):
            return "an equation with a letter in it: one unknown, solved and substituted back"
    return None


def _match_arithmetic(text: str) -> str | None:
    body = strip_lead_in(text)
    ok, reason = validate_arithmetic(body)
    if ok:
        return f"{body!r} is pure arithmetic, so it has an exact answer"
    return None


def _match_code(text: str) -> str | None:
    lowered = text.lower()
    for hint in _CODE_HINTS:
        if hint in lowered:
            return f"asks to execute code ({hint.strip()!r}); no sandbox is configured"
    return None


def _match_curriculum(text: str) -> str | None:
    lowered = text.lower()
    if any(word in lowered for word in _CURRICULUM_WORDS):
        return "names the curriculum; the authored lessons can be cited"
    if "?" in text or lowered.startswith(_QUESTION_WORDS):
        return "a question about subject matter; the lesson corpus may answer it"
    return None


@dataclass(frozen=True)
class Rule:
    """One ordered rule. ``match`` returns a reason, or None to pass."""

    name: str
    route: Route
    confidence: float
    match: Callable[[str], str | None]


DEFAULT_RULES: tuple[Rule, ...] = (
    Rule("empty", Route.DIRECT, 0.9, _match_empty),
    Rule("unit-conversion", Route.UNITS, 0.9, _match_units),
    Rule("symbolic-algebra", Route.SYMBOLIC, 0.8, _match_algebra),
    Rule("arithmetic-expression", Route.ARITHMETIC, 0.9, _match_arithmetic),
    Rule("code", Route.CODE, 0.7, _match_code),
    Rule("curriculum", Route.CURRICULUM, 0.6, _match_curriculum),
    Rule("direct", Route.DIRECT, 0.3, lambda text: "nothing deterministic claims it; the base model answers"),
)


class Router:
    """Chooses one route per request, and keeps the reasons."""

    def __init__(self, rules: tuple[Rule, ...] | None = None, history: int = 200) -> None:
        self.rules = rules or DEFAULT_RULES
        self.history = history
        self.decisions: list[RouteDecision] = []

    def decide(self, request: str) -> RouteDecision:
        for rule in self.rules:
            reason = rule.match(request)
            if reason is not None:
                decision = RouteDecision(
                    route=rule.route,
                    rule=rule.name,
                    reason=reason,
                    confidence=rule.confidence,
                    request=request,
                )
                self.decisions.append(decision)
                if len(self.decisions) > self.history:
                    self.decisions = self.decisions[-self.history:]
                return decision
        # DEFAULT_RULES always ends in an unconditional rule; reaching here means
        # a caller supplied rules with no fallback, which is a bug worth naming.
        raise RuntimeError("no rule matched and no fallback rule was supplied")

    def route(self, request: str) -> Route:
        return self.decide(request).route

    def log(self) -> str:
        """Every decision so far, newest last, in the form a reader can audit."""
        if not self.decisions:
            return "(no routing decisions yet)"
        width = max(len(d.request) for d in self.decisions)
        lines = [f"{len(self.decisions)} decision(s):", ""]
        for number, decision in enumerate(self.decisions, start=1):
            request = decision.request if len(decision.request) <= width else decision.request[:width - 1] + "…"
            lines.append(f"{number:02d} {request:<{width}} {decision}")
        return "\n".join(lines)

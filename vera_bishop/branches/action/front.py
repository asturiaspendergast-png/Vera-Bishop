"""Action — the front: one request, one route, one workspace.

The router decides, the tools compute, and the workspace records all of it in
order. This class is the only place that does those three things together, so
there is exactly one way a request becomes an answer.

Two behaviours are deliberate and worth reading:

* **A refusal is written down as a note, not as an answer.** If arithmetic
  refuses (division by zero, a variable, a result too large to be worth
  computing), ``workspace.answer()`` stays ``None``. Pretending a refusal is an
  answer is how "no" quietly becomes "0".
* **Nothing is answered by a model here.** ``Route.DIRECT`` and ``Route.CODE``
  return an honest ``UNAVAILABLE`` outcome: this build has no model loaded and no
  sandbox configured. The front does not fill that gap with prose it invented.
"""
from __future__ import annotations

from ...bark.contracts import (
    Provenance,
    Route,
    RouteDecision,
    ToolOutcome,
    ToolStatus,
    Verification,
)
from ...bark.workspace import Workspace
from ...limbs.tools import (
    convert_units,
    evaluate_arithmetic,
    lookup_curriculum,
    solve_equation,
)
from .router import Router, strip_lead_in

_COMPUTATION_ROUTES = frozenset({Route.ARITHMETIC, Route.SYMBOLIC})


class Front:
    """Routes a request, runs the deterministic tool, records the journey."""

    def __init__(self, router: Router | None = None, workspace: Workspace | None = None) -> None:
        self.router = router or Router()
        self.workspace = workspace or Workspace()

    # ------------------------------------------------------------------ run
    def handle(self, request: str) -> ToolOutcome:
        self.workspace.add(
            "request",
            request,
            provenance=Provenance(source="user", method="utterance"),
        )

        decision = self.router.decide(request)
        self.workspace.add(
            "decision",
            str(decision),
            value=decision.to_dict(),
            provenance=Provenance(
                source="router",
                method=f"rule:{decision.rule}",
                detail=decision.reason,
            ),
        )

        outcome = self._dispatch(decision)
        self._record(decision, outcome)
        return outcome

    # ------------------------------------------------------------ dispatch
    def _dispatch(self, decision: RouteDecision) -> ToolOutcome:
        request = decision.request
        if decision.route is Route.ARITHMETIC:
            return evaluate_arithmetic(strip_lead_in(request))
        if decision.route is Route.SYMBOLIC:
            return solve_equation(request)
        if decision.route is Route.UNITS:
            return convert_units(request)
        if decision.route is Route.CURRICULUM:
            return lookup_curriculum(request)
        return self._unavailable(decision)

    @staticmethod
    def _unavailable(decision: RouteDecision) -> ToolOutcome:
        if decision.route is Route.CODE:
            detail = (
                "no sandbox is configured in this build, so code is not executed; "
                "the request was not simulated or guessed"
            )
            source = "front:code"
        else:
            detail = (
                "routed to the base model, which is not loaded in this build; "
                "no answer was invented to fill the gap"
            )
            source = "front:direct"
        return ToolOutcome(
            status=ToolStatus.UNAVAILABLE,
            value=None,
            detail=detail,
            provenance=Provenance(
                source=source,
                method="routing only",
                verification=Verification.UNAVAILABLE,
                detail=detail,
            ),
        )

    # -------------------------------------------------------------- record
    def _record(self, decision: RouteDecision, outcome: ToolOutcome) -> None:
        if not outcome.ok:
            self.workspace.add(
                "note",
                f"{outcome.status.value}: {outcome.detail}",
                value=outcome.value,
                provenance=outcome.provenance,
            )
            return

        if decision.route is Route.CURRICULUM:
            passages = outcome.value or []
            if not passages:
                # An empty result is recorded, not dropped: "we looked and found
                # nothing" is information, and a gap in the workspace would read
                # as "we never looked".
                self.workspace.add(
                    "note",
                    f"no passage matched: {outcome.detail}",
                    provenance=outcome.provenance,
                )
                return
            for passage in passages:
                self.workspace.add(
                    "citation",
                    f"{passage['lesson_id']} §{passage['section']} — {passage['lesson_title']}",
                    value=passage,
                    provenance=Provenance(
                        source="tool:curriculum",
                        method=outcome.provenance.method,
                        verification=outcome.provenance.verification,
                        detail=outcome.provenance.detail,
                        citations=(passage["citation"],),
                        elapsed_ms=outcome.provenance.elapsed_ms,
                    ),
                )
            self.workspace.add(
                "answer",
                f"{len(passages)} passage(s); first {passages[0]['lesson_id']} "
                f"§{passages[0]['section']}",
                value=passages,
                provenance=outcome.provenance,
            )
            return

        kind = "conversion" if decision.route is Route.UNITS else "computation"
        if decision.route in _COMPUTATION_ROUTES:
            content = f"{strip_lead_in(decision.request)} = {outcome.value}"
        else:
            content = str(outcome.value)
        self.workspace.add(kind, content, value=outcome.value, provenance=outcome.provenance)
        self.workspace.add(
            "answer",
            outcome.detail or content,
            value=outcome.value,
            provenance=outcome.provenance,
        )

    # --------------------------------------------------------------- state
    def state(self) -> dict:
        return {
            "decisions": [decision.to_dict() for decision in self.router.decisions],
            "workspace": self.workspace.to_dict(),
        }

"""Cognition — metacognitive review (module 074).

The recovered 074 returned a dictionary and stopped: it could say a conclusion
was below 0.6 and therefore needed verification, but it could not say what to
do next, why, or what evidence it had counted. This completes the review as a
small, auditable policy.

It is **not** a confidence guarantee. It does not make a lexical or neural
score trustworthy; it only classifies what the caller already believes so the
loop can choose to hold, verify, accept, or reject a claim.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

VERSION = 1
VERIFICATION_THRESHOLD = 0.60
ACCEPT_THRESHOLD = 0.75
REJECT_THRESHOLD = 0.20


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class MetaReview:
    conclusion: str
    confidence: float
    evidence_count: int
    needs_verification: bool
    verdict: str
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "conclusion", str(self.conclusion))
        object.__setattr__(self, "confidence", _clamp(self.confidence))
        object.__setattr__(self, "evidence_count", max(0, int(self.evidence_count)))
        object.__setattr__(self, "reasons", tuple(str(r) for r in self.reasons))

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "confidence": self.confidence,
            "evidence_count": self.evidence_count,
            "needs_verification": self.needs_verification,
            "verdict": self.verdict,
            "reasons": list(self.reasons),
        }


class MetaCognition:
    """Classify a conclusion, and state the reason in inspectable terms."""

    def __init__(
        self,
        *,
        verification_threshold: float = VERIFICATION_THRESHOLD,
        accept_threshold: float = ACCEPT_THRESHOLD,
        reject_threshold: float = REJECT_THRESHOLD,
    ) -> None:
        if not (0.0 <= reject_threshold <= verification_threshold <= accept_threshold <= 1.0):
            raise ValueError("thresholds must satisfy 0 <= reject <= verify <= accept <= 1")
        self.verification_threshold = float(verification_threshold)
        self.accept_threshold = float(accept_threshold)
        self.reject_threshold = float(reject_threshold)

    def review(
        self,
        conclusion: str,
        confidence: float,
        evidence: Iterable[str] | int | None = None,
    ) -> MetaReview:
        if evidence is None:
            evidence_count = 0
        elif isinstance(evidence, int):
            evidence_count = max(0, evidence)
        else:
            evidence_count = sum(1 for _ in evidence)
        confidence = _clamp(confidence)
        reasons: list[str] = []
        if confidence < self.verification_threshold:
            reasons.append(
                f"confidence {confidence:.2f} below verification threshold "
                f"{self.verification_threshold:.2f}"
            )
        if evidence_count == 0:
            reasons.append("no independent evidence supplied")
        if confidence >= self.accept_threshold and evidence_count >= 2:
            reasons.append("confidence and independent evidence meet acceptance")
        elif confidence >= self.verification_threshold:
            reasons.append("confidence is adequate; evidence is still limited")

        needs_verification = (
            confidence < self.verification_threshold or evidence_count == 0
        )
        if confidence < self.reject_threshold:
            verdict = "reject"
            if not reasons:
                reasons.append("confidence below rejection threshold")
        elif needs_verification:
            verdict = "verify"
        elif confidence >= self.accept_threshold and evidence_count >= 2:
            verdict = "accept"
        else:
            verdict = "hold"
        return MetaReview(
            conclusion=conclusion,
            confidence=confidence,
            evidence_count=evidence_count,
            needs_verification=needs_verification,
            verdict=verdict,
            reasons=tuple(reasons),
        )


def _selftest() -> None:  # pragma: no cover
    review = MetaCognition().review("the kettle is hot", 0.9, ["touch", "steam"])
    assert review.verdict == "accept"


if __name__ == "__main__":  # pragma: no cover
    _selftest()
    print("metacognition: ok")

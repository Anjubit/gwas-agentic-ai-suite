from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Evidence:
    source: str
    field: str
    value: str
    normalized_build: str | None
    strength: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class BuildDetectionResult:
    status: str
    genome_build: str
    confidence: str
    method: str
    evidence: list[Evidence] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    requires_review: bool = False
    review_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "genome_build": self.genome_build,
            "confidence": self.confidence,
            "method": self.method,
            "evidence": [asdict(e) for e in self.evidence],
            "warnings": list(self.warnings),
            "diagnostics": self.diagnostics,
            "requires_review": self.requires_review,
            "review_reasons": list(self.review_reasons),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "BuildDetectionResult":
        return cls(
            status=payload["status"],
            genome_build=payload["genome_build"],
            confidence=payload["confidence"],
            method=payload["method"],
            evidence=[Evidence(**item) for item in payload.get("evidence", [])],
            warnings=list(payload.get("warnings", [])),
            diagnostics=dict(payload.get("diagnostics", {})),
            requires_review=bool(payload.get("requires_review", False)),
            review_reasons=list(payload.get("review_reasons", [])),
        )

"""Full pipeline report contract (post-run, from SHA256-verified run artifacts)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from .base import ContractModel
from .supervisor import SupervisorReportV1


class PipelineReportV1(ContractModel):
    """Deterministic post-run report of one finalised Supervisor run.

    Every value is copied or counted from run files whose SHA256 matched the run's SHA256SUMS, or from
    explicitly supplied external artifacts verified by SHA256 and bound to the run (gene reference, LD recheck).
    `generated_at` is the only field that differs between two builds of the same run.
    """

    schema_version: Literal["pipeline_report.v1"] = "pipeline_report.v1"
    run_id: str = Field(min_length=1)
    generated_at: datetime
    supervisor_report: SupervisorReportV1
    summary: dict[str, Any]
    build: dict[str, Any]
    harmonisation: dict[str, Any]
    qc: dict[str, Any]
    postgwas: dict[str, Any]
    literature: dict[str, Any]
    decisions: list[dict[str, Any]]
    provenance: dict[str, Any]
    limitations: list[dict[str, str]]
    ai_interpretation: dict[str, Any]

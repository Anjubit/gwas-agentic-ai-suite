"""Protocols for validated deterministic execution backends."""

from __future__ import annotations

from typing import Protocol

from gwas_agentic_ai.contracts.execution import JobSpecV1, JobStatusV1, ResultManifestV1


class ExecutionBackend(Protocol):
    def submit(self, spec: JobSpecV1) -> JobStatusV1: ...

    def status(self, job_spec_id: str) -> JobStatusV1: ...

    def collect(self, job_spec_id: str) -> ResultManifestV1: ...

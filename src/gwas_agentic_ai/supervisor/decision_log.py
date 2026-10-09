"""Append-only, hash-chained JSONL log of SupervisorDecisionRecordV1 (tamper-evident)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from gwas_agentic_ai.contracts.supervisor import SupervisorDecisionRecordV1

from .errors import SupervisorIntegrityError
from .hashing import canonical_json, text_sha256


def read_records(path: Path) -> list[SupervisorDecisionRecordV1]:
    return verify_decision_log(path)


def verify_decision_log(path: Path, *, run_id: str | None = None) -> list[SupervisorDecisionRecordV1]:
    """Return the records after proving canonical form, contiguous sequence, and the hash chain."""
    if not path.exists():
        return []
    records: list[SupervisorDecisionRecordV1] = []
    previous: str | None = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            record = SupervisorDecisionRecordV1.model_validate(json.loads(line))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise SupervisorIntegrityError(f"decision log line {number} is invalid: {exc}") from exc
        if canonical_json(record) != line:
            raise SupervisorIntegrityError(f"decision log line {number} is not in canonical form")
        if record.sequence != number:
            raise SupervisorIntegrityError(f"decision log sequence break at line {number}")
        if record.previous_record_sha256 != previous:
            raise SupervisorIntegrityError(f"decision log hash chain broken at line {number}")
        if run_id is not None and record.run_id != run_id:
            raise SupervisorIntegrityError(f"decision log line {number} belongs to another run")
        records.append(record)
        previous = text_sha256(line)
    return records


class DecisionLog:
    def __init__(self, path: Path, *, run_id: str) -> None:
        self.path = path
        self.run_id = run_id
        records = verify_decision_log(path, run_id=run_id)
        self._count = len(records)
        self._head = text_sha256(canonical_json(records[-1])) if records else None

    @property
    def next_sequence(self) -> int:
        return self._count + 1

    @property
    def head_sha256(self) -> str | None:
        return self._head

    @property
    def last_state_after_sha256(self) -> str | None:
        records = verify_decision_log(self.path, run_id=self.run_id)
        return records[-1].state_after_sha256 if records else None

    def append(self, record: SupervisorDecisionRecordV1) -> str:
        if record.sequence != self.next_sequence or record.previous_record_sha256 != self._head:
            raise SupervisorIntegrityError("record does not extend the decision log head")
        line = canonical_json(record)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        self._count += 1
        self._head = text_sha256(line)
        return self._head

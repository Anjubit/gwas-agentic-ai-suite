from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(slots=True)
class StageMetric:
    stage: str
    status: str
    details: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class MetricsBundle:
    run_id: str
    started_at_utc: str
    stages: list[StageMetric] = field(default_factory=list)

    def add_stage(self, stage: str, status: str, details: dict[str, object] | None = None) -> None:
        self.stages.append(StageMetric(stage=stage, status=status, details=details or {}))

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "started_at_utc": self.started_at_utc,
            "stages": [asdict(stage) for stage in self.stages],
        }

    def write_json(self, path: str | Path) -> None:
        with Path(path).open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2, sort_keys=True)


from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ArtifactPaths:
    harmonized_tsv_gz: str
    filtered_tsv_gz: str
    qc_metrics_json: str
    qc_steps_tsv: str
    run_log: str
    qc_report_html: str


@dataclass(slots=True)
class RunConfigPaths:
    mapping: str
    study_config: str
    qc_profile: str


@dataclass(slots=True)
class RunContext:
    run_id: str
    started_at_utc: str
    package_version: str
    input_path: str
    output_prefix: str
    output_dir: str
    artifacts: ArtifactPaths
    configs: RunConfigPaths
    input_exists: bool
    input_size_bytes: int | None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def build_artifact_paths(output_dir: Path, output_prefix: str) -> ArtifactPaths:
    # Append suffixes; with_suffix() would truncate prefixes that contain a dot (e.g. "v1.2").
    def named(suffix: str) -> str:
        return str(output_dir / f"{output_prefix}{suffix}")

    return ArtifactPaths(
        harmonized_tsv_gz=named(".harmonized.tsv.gz"),
        filtered_tsv_gz=named(".filtered.tsv.gz"),
        qc_metrics_json=named(".qc_metrics.json"),
        qc_steps_tsv=named(".qc_steps.tsv"),
        run_log=named(".run.log"),
        qc_report_html=named(".qc_report.html"),
    )


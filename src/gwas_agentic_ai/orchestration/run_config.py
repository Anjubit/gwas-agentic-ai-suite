"""Run configuration for governed pipeline runs (``scripts/run_pipeline.py``)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import BuildGatePolicyV1

_ENV = re.compile(r"\$\{([A-Z0-9_]+)\}")
_ROLE_PATHS = {
    "grch37_fasta": "grch37/fasta/human_g1k_v37.fasta",
    "grch37_fasta_index": "grch37/fasta/human_g1k_v37.fasta.fai",
    "grch37_dbsnp": "grch37/dbsnp/GCF_000001405.25.gz",
    "grch37_dbsnp_index": "grch37/dbsnp/GCF_000001405.25.gz.tbi",
    "grch37_to_grch38_chain": "chains/hg19ToHg38.over.chain.gz",
    "grch37_af": "grch37/af/ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz",
    "grch37_af_index": "grch37/af/ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz.tbi",
}
_AF_ROLES = {"grch37_af", "grch37_af_index"}


@dataclass(frozen=True)
class RunConfig:
    run_id: str
    summary_path: Path
    mapping_path: Path
    study_config_path: Path
    qc_profile_path: Path
    reference_bundle_path: Path
    gate_policy: BuildGatePolicyV1
    metadata_path: Path | None = None
    palindrome_eaf_rule: bool = False
    source: Path | None = None


def _expand(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in os.environ:
            raise ValueError(f"run config references unset environment variable ${{{name}}}")
        return os.environ[name]

    return _ENV.sub(replace, value)


def _path(base: Path, value: str | None) -> Path | None:
    if value is None:
        return None
    path = Path(_expand(str(value))).expanduser()
    return path if path.is_absolute() else base / path


def load_run_config(path: str | Path) -> RunConfig:
    """Load a run_config.v1 YAML; relative paths resolve against the config file's directory."""
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != "run_config.v1":
        raise ValueError(f"{path} is not a run_config.v1 document")
    base = path.parent
    policy = data.get("gate_policy") or {"policy_id": "high-only", "proceed_confidences": ["HIGH"]}
    return RunConfig(
        run_id=str(data["run_id"]),
        summary_path=_path(base, data["summary_path"]),
        mapping_path=_path(base, data.get("mapping_path")),
        study_config_path=_path(base, data.get("study_config_path")),
        qc_profile_path=_path(base, data.get("qc_profile_path")),
        reference_bundle_path=_path(base, data.get("reference_bundle_path")),
        metadata_path=_path(base, data.get("metadata_path")),
        gate_policy=BuildGatePolicyV1(
            policy_id=policy["policy_id"],
            proceed_confidences=frozenset(BuildConfidence(value) for value in policy["proceed_confidences"]),
            supported_builds=frozenset(GenomeBuild(value) for value in policy.get("supported_builds", ["GRCh37", "GRCh38"])),
        ),
        palindrome_eaf_rule=bool(data.get("palindrome_eaf_rule", False)),
        source=path,
    )


def harmonisation_reference_identity(registry_path: Path, reference_root: Path, *, include_af: bool) -> ReferenceIdentityV1:
    """Checksummed GRCh37 harmonisation assets from the registry (AF VCF only when the EAF rule is on)."""
    registry = yaml.safe_load(Path(registry_path).read_text(encoding="utf-8"))
    artifacts = [
        ArtifactRefV1(
            artifact_id=asset["role"],
            role=asset["role"],
            uri=(Path(reference_root) / _ROLE_PATHS[asset["role"]]).resolve().as_uri(),
            sha256=asset["sha256"],
            size_bytes=asset["size_bytes"],
        )
        for asset in registry["assets"]
        if include_af or asset["role"] not in _AF_ROLES
    ]
    return ReferenceIdentityV1(
        reference_id=str(registry["registry_id"]),
        name="GRCh37 harmonisation reference assets",
        version=str(registry["registry_id"]),
        genome_build="GRCh37",
        artifacts=artifacts,
        metadata={"review_status": registry.get("review_status")},
    )

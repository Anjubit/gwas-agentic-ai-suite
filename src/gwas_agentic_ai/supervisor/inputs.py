"""Operator-supplied run inputs and policy loading. Nothing here is provider-writable."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, model_validator

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ContractModel, ReferenceIdentityV1
from gwas_agentic_ai.contracts.supervisor import SupervisorPolicyV1
from gwas_agentic_ai.tools.build_resolver.interface import (
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
)

from .artifacts import file_uri_path


class HarmonisationInputsV1(ContractModel):
    schema_version: str = "supervisor_harmonisation_inputs.v1"
    mapping_path: Path
    study_config_path: Path
    qc_profile_path: Path
    reference_bundle_path: Path
    references: list[ReferenceIdentityV1] = Field(min_length=1)
    palindrome_eaf_rule: bool = False


class PostGWASInputsV1(ContractModel):
    schema_version: str = "supervisor_postgwas_inputs.v1"
    configuration: dict[str, Any]
    references: list[ReferenceIdentityV1] = Field(min_length=1)


class SupervisorRunInputsV1(ContractModel):
    """Every scientific input and parameter of a Supervisor run, fixed before the first decision."""

    schema_version: str = "supervisor_run_inputs.v1"
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
    summary_statistics: ArtifactRefV1
    build_metadata: ArtifactRefV1 | None = None
    build_gate_policy: BuildGatePolicyV1
    build_resolver_options: BuildResolverOptionsV1 = Field(default_factory=BuildResolverOptionsV1)
    grch37_reference: BuildReferenceInputV1 | None = None
    grch38_reference: BuildReferenceInputV1 | None = None
    harmonisation: HarmonisationInputsV1
    postgwas: PostGWASInputsV1
    evidence_phenotype: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def inputs_are_local_files(self) -> "SupervisorRunInputsV1":
        for ref in (self.summary_statistics, self.build_metadata):
            if ref is not None:
                file_uri_path(ref.uri)
        return self


def load_policy(path: str | Path) -> SupervisorPolicyV1:
    """Load the versioned Supervisor policy YAML (fail closed on any schema violation)."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SupervisorPolicyV1.model_validate(data)

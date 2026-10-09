import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.execution import (
    ComputeWorkflow,
    ExecutionBackend,
    ExpectedOutputV1,
    JobSpecV1,
)


def test_job_spec_rejects_arbitrary_command_field(artifact, provenance, now):
    with pytest.raises(ValidationError):
        JobSpecV1(
            job_spec_id="job-1",
            run_id="run-1",
            workflow=ComputeWorkflow.HARMONISATION,
            workflow_version="1.0.0",
            backend=ExecutionBackend.PBS_NEXTFLOW,
            inputs=[artifact],
            parameters_schema="harmonisation_parameters.v1",
            expected_outputs=[
                ExpectedOutputV1(
                    output_id="canonical",
                    role="canonical_sumstats",
                    contract="CanonicalSumstatsV1",
                    relative_path="canonical.tsv.gz",
                )
            ],
            environment_id="container@sha256:controlled",
            created_at=now,
            created_by="deterministic-job-builder",
            provenance=provenance,
            command=["bash", "anything.sh"],
        )


def test_job_spec_rejects_command_smuggled_in_parameters(artifact, provenance, now):
    with pytest.raises(ValidationError):
        JobSpecV1(
            job_spec_id="job-2",
            run_id="run-1",
            workflow=ComputeWorkflow.POST_GWAS,
            workflow_version="1.0.0",
            backend=ExecutionBackend.LOCAL,
            inputs=[artifact],
            parameters_schema="post_gwas_parameters.v1",
            parameters={"nested": {"shell": "unsafe"}},
            expected_outputs=[
                ExpectedOutputV1(
                    output_id="result",
                    role="post_gwas_result",
                    contract="PostGWASResultV1",
                    relative_path="result.json",
                )
            ],
            environment_id="locked-environment-1",
            created_at=now,
            created_by="deterministic-job-builder",
            provenance=provenance,
        )

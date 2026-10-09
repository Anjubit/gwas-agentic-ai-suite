from __future__ import annotations

from types import SimpleNamespace
import hashlib

import pytest

from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    InputMutationError,
    ResolverMappingError,
)


class StaticAgent:
    def __init__(self, result):
        self.result = result

    def detect(self, *_args, **_kwargs):
        return self.result


def request(path):
    return BuildResolverRequestV1(
        run_id="run:test",
        resolution_id="resolution:test",
        summary_path=path,
        options=BuildResolverOptionsV1(validate_coordinates=False, infer_coordinates=False),
        gate_policy=BuildGatePolicyV1(
            policy_id="test-high-only",
            proceed_confidences=frozenset({BuildConfidence.HIGH}),
        ),
    )


def raw_result(**updates):
    values = dict(
        status="BUILD_DETECTED",
        genome_build="GRCh37",
        confidence="HIGH",
        method="metadata",
        evidence=[],
        warnings=[],
        diagnostics={},
        requires_review=False,
        review_reasons=[],
    )
    values.update(updates)
    return SimpleNamespace(**values)


@pytest.mark.parametrize(
    "updates",
    [
        {"status": "NEW_UNREVIEWED_STATUS"},
        {"genome_build": "T2T-CHM13"},
        {"confidence": "VERY_HIGH"},
        {"status": "BUILD_DETECTED", "genome_build": "UNKNOWN"},
    ],
)
def test_unexpected_resolver_states_fail_closed(tmp_path, updates):
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    adapter = GenomeBuildResolverAdapter(agent_factory=lambda: StaticAgent(raw_result(**updates)))
    with pytest.raises(ResolverMappingError):
        adapter.resolve(request(summary))


def test_input_mutation_is_detected(tmp_path):
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")

    class MutatingAgent:
        def detect(self, *_args, **_kwargs):
            summary.write_text("changed\n", encoding="utf-8")
            return raw_result()

    with pytest.raises(InputMutationError):
        GenomeBuildResolverAdapter(agent_factory=MutatingAgent).resolve(request(summary))


def test_raw_warning_and_evidence_payloads_are_preserved(tmp_path):
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    evidence = SimpleNamespace(
        source="yaml",
        field="genome_assembly",
        value="GRCh37",
        normalized_build="GRCh37",
        strength="strong",
        details={"raw": "kept"},
    )
    raw = raw_result(evidence=[evidence], warnings=["preserve this warning"])
    result = GenomeBuildResolverAdapter(agent_factory=lambda: StaticAgent(raw)).resolve(request(summary))
    assert result.warnings == ["preserve this warning"]
    assert result.evidence[0].details == {"raw": "kept"}
    assert result.evidence[0].observed_value == "GRCh37"


def test_implicit_sidecar_fails_closed_until_explicitly_provenanced(tmp_path, resolver_root):
    summary = tmp_path / "study.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    (tmp_path / "study.tsv-meta.yaml").write_text(
        "genome_assembly: GRCh37\n", encoding="utf-8"
    )
    with pytest.raises(ResolverMappingError, match="auto-discovered metadata"):
        GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(request(summary))


def test_reference_identity_and_checksum_are_recorded(tmp_path):
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    reference = tmp_path / "ref.tsv"
    reference.write_text("variant_id\tchromosome\tposition\nrs1\t1\t1\n", encoding="utf-8")
    checksum = hashlib.sha256(reference.read_bytes()).hexdigest()
    identity = ReferenceIdentityV1(
        reference_id="ref37-test",
        name="contract-only reference",
        version="1",
        genome_build="GRCh37",
        artifacts=[
            ArtifactRefV1(
                artifact_id="ref37-test:file",
                role="build_coordinate_reference",
                uri=reference.resolve().as_uri(),
                sha256=checksum,
                size_bytes=reference.stat().st_size,
            )
        ],
    )
    base = request(summary)
    with_reference = base.model_copy(
        update={
            "grch37_reference": BuildReferenceInputV1(
                genome_build=GenomeBuild.GRCH37,
                path=reference,
                identity=identity,
                verify_checksum=True,
            )
        }
    )
    result = GenomeBuildResolverAdapter(
        agent_factory=lambda: StaticAgent(raw_result())
    ).resolve(with_reference)
    assert result.references == [identity]
    assert result.provenance.reference_ids == ["ref37-test"]

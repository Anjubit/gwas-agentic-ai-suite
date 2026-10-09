"""Hub build-confidence policy (audit C1/C2, decision DL-001)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.enums import GateDecision
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildResolverOptionsV1,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    ResolverMappingError,
    evaluate_build_gate,
)


def _raw(**updates):
    values = dict(
        status="BUILD_DETECTED",
        genome_build="GRCh37",
        confidence="HIGH",
        method="metadata+coordinate_validation",
        evidence=[],
        warnings=[],
        diagnostics={},
        requires_review=False,
        review_reasons=[],
    )
    values.update(updates)
    return SimpleNamespace(**values)


class _Static:
    def __init__(self, result):
        self._result = result

    def detect(self, *_args, **_kwargs):
        return self._result


def _policy(*confidences: BuildConfidence) -> BuildGatePolicyV1:
    return BuildGatePolicyV1(policy_id="test", proceed_confidences=frozenset(confidences))


def _label_only_request(path, policy: BuildGatePolicyV1) -> BuildResolverRequestV1:
    return BuildResolverRequestV1(
        run_id="run:policy",
        resolution_id="resolution:policy",
        summary_path=path,
        options=BuildResolverOptionsV1(validate_coordinates=False, infer_coordinates=False),
        gate_policy=policy,
    )


def _resolve(tmp_path, raw, policy):
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    adapter = GenomeBuildResolverAdapter(agent_factory=lambda: _Static(raw))
    return adapter.resolve(_label_only_request(summary, policy))


def test_reference_coordinate_validation_is_on_by_default():
    options = BuildResolverOptionsV1()
    assert options.validate_coordinates is True
    assert options.infer_coordinates is True


def test_default_request_without_references_is_rejected(tmp_path):
    with pytest.raises(ValidationError, match="GRCh37 and GRCh38 references"):
        BuildResolverRequestV1(
            run_id="run:x",
            resolution_id="resolution:x",
            summary_path=tmp_path / "input.tsv",
            gate_policy=_policy(BuildConfidence.HIGH),
        )


def test_label_only_request_is_an_explicit_opt_out(tmp_path):
    request = _label_only_request(tmp_path / "input.tsv", _policy(BuildConfidence.HIGH))
    assert request.options.validate_coordinates is False


def test_gate_policy_can_never_authorise_low_confidence():
    with pytest.raises(ValidationError, match="LOW"):
        _policy(BuildConfidence.HIGH, BuildConfidence.LOW)


def test_low_confidence_maps_to_human_review_even_under_a_permissive_policy(tmp_path):
    raw = _raw(confidence="LOW", method="metadata", requires_review=True, review_reasons=["label_only_unvalidated"])
    result = _resolve(tmp_path, raw, _policy(BuildConfidence.HIGH, BuildConfidence.MEDIUM))
    assert result.confidence == BuildConfidence.LOW
    assert result.gate_decision == GateDecision.HUMAN_REVIEW
    assert evaluate_build_gate(result).outcome == BuildGateOutcome.HUMAN_REVIEW_REQUIRED


def test_resolver_review_flag_blocks_proceed_and_reasons_are_recorded(tmp_path):
    raw = _raw(requires_review=True, review_reasons=["coordinate_validation_unknown"])
    result = _resolve(tmp_path, raw, _policy(BuildConfidence.HIGH))
    assert result.gate_decision == GateDecision.HUMAN_REVIEW
    assert result.diagnostics["adapter"]["review_reasons"] == ["coordinate_validation_unknown"]
    gate = evaluate_build_gate(result)
    assert gate.review_request is not None
    assert "coordinate_validation_unknown" in gate.review_request.summary


def test_validated_high_confidence_still_proceeds(tmp_path):
    result = _resolve(tmp_path, _raw(), _policy(BuildConfidence.HIGH))
    assert result.gate_decision == GateDecision.PROCEED
    assert result.diagnostics["adapter"]["review_reasons"] == []


@pytest.mark.parametrize(
    "updates",
    [
        {"requires_review": "yes"},
        {"review_reasons": "label_only_unvalidated"},
        {"requires_review": True, "review_reasons": []},
    ],
)
def test_malformed_review_fields_fail_closed(tmp_path, updates):
    with pytest.raises(ResolverMappingError):
        _resolve(tmp_path, _raw(**updates), _policy(BuildConfidence.HIGH))


def test_resolver_without_review_fields_fails_closed(tmp_path):
    raw = _raw()
    del raw.requires_review
    with pytest.raises(ResolverMappingError, match="requires_review"):
        _resolve(tmp_path, raw, _policy(BuildConfidence.HIGH))


def test_sampling_seed_and_cache_dir_are_passed_to_the_resolver(tmp_path):
    # Audit M4: seeded random sampling is reproducible and recorded; the seed is a contract option.
    captured = {}

    class Capturing(_Static):
        def detect(self, *args, **kwargs):
            captured.update(kwargs)
            return super().detect(*args, **kwargs)

    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    request = _label_only_request(summary, _policy(BuildConfidence.HIGH)).model_copy(
        update={"options": BuildResolverOptionsV1(
            validate_coordinates=False, infer_coordinates=False, sample_seed=7, cache_dir=tmp_path / "cache"
        )}
    )
    result = GenomeBuildResolverAdapter(agent_factory=lambda: Capturing(_raw())).resolve(request)
    assert captured["sample_seed"] == 7
    assert captured["cache_dir"] == tmp_path / "cache"
    assert result.diagnostics["adapter"]["resolver_configuration"]["sample_seed"] == 7
    assert BuildResolverOptionsV1().sample_seed == 42

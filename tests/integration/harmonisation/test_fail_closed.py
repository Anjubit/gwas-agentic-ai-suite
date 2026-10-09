from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import pytest

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.tools.harmonisation import (
    AuthoritativeHarmonisationAdapter,
    HarmonisationEscalationError,
    HarmonisationGateError,
    HarmonisationInputError,
    HarmonisationRequestV1,
)


def _artifact(path):
    return ArtifactRefV1(
        artifact_id="build-input",
        role="summary_statistics",
        uri=path.resolve().as_uri(),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        size_bytes=path.stat().st_size,
    )


def _resolution(path, *, build=GenomeBuild.GRCH37):
    return BuildResolutionV1(
        resolution_id="resolution-1",
        input_artifact=_artifact(path),
        status=BuildResolutionStatus.RESOLVED,
        genome_build=build,
        confidence=BuildConfidence.HIGH,
        method="test-contract",
        gate_decision=GateDecision.PROCEED,
        provenance=ProvenanceLinkV1(run_id="run-1", recorded_at=datetime.now(UTC)),
    )


def _request(tmp_path, resolution):
    input_path = tmp_path / "input.tsv"
    if not input_path.exists():
        input_path.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text("value: test\n", encoding="utf-8")
    return HarmonisationRequestV1(
        run_id="run-1",
        harmonisation_id="harm-1",
        input_path=input_path,
        build_resolution=resolution,
        mapping_path=config,
        study_config_path=config,
        qc_profile_path=config,
        reference_bundle_path=config,
        references=[
            ReferenceIdentityV1(
                reference_id="test-reference",
                name="test-only reference identity",
                version="1",
                genome_build="GRCh37",
            )
        ],
        output_dir=tmp_path / "output",
        output_prefix="harm-1",
    )


def test_grch38_fails_before_execution(tmp_path):
    input_path = tmp_path / "input.tsv"
    input_path.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    resolution = _resolution(input_path, build=GenomeBuild.GRCH38)
    request = _request(tmp_path, resolution)
    adapter = AuthoritativeHarmonisationAdapter(
        implementation_root=tmp_path / "not-used",
        python_executable=tmp_path / "not-used-python",
    )

    with pytest.raises(HarmonisationGateError, match="only.*GRCh37"):
        adapter.harmonise(request)


def test_build_resolution_must_match_exact_input_hash(tmp_path):
    resolved_input = tmp_path / "resolved.tsv"
    resolved_input.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    actual_input = tmp_path / "input.tsv"
    actual_input.write_text("SNP\tCHR\tBP\nrs2\t2\t2\n", encoding="utf-8")
    resolution = _resolution(resolved_input)
    request = _request(tmp_path, resolution).model_copy(update={"input_path": actual_input})
    adapter = AuthoritativeHarmonisationAdapter(
        implementation_root=tmp_path / "not-used",
        python_executable=tmp_path / "not-used-python",
    )

    with pytest.raises(HarmonisationGateError, match="different input"):
        adapter.harmonise(request)


def test_virtualenv_interpreter_symlink_is_not_resolved_to_base_python(tmp_path):
    # Audit M5: resolving a venv's bin/python symlink escapes the venv and loses its packages.
    import sys

    venv_python = tmp_path / "venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.symlink_to(sys.executable)
    adapter = AuthoritativeHarmonisationAdapter(implementation_root=tmp_path, python_executable=venv_python)
    assert adapter._python == venv_python.absolute()


def _grch37_request(tmp_path, mapping_text):
    input_path = tmp_path / "input.tsv"
    input_path.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    request = _request(tmp_path, _resolution(input_path))
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text(mapping_text, encoding="utf-8")
    return request.model_copy(update={"mapping_path": mapping})


@pytest.mark.parametrize("scale_line", ["", "pvalue_scale: log\n"])
def test_mapping_without_declared_pvalue_scale_fails_before_execution(tmp_path, scale_line):
    # Audit C3: the p-value scale is declared, never inferred from a column name.
    request = _grch37_request(tmp_path, "pvalue: P\n" + scale_line)
    adapter = AuthoritativeHarmonisationAdapter(implementation_root=tmp_path / "not-used", python_executable="python")
    with pytest.raises(HarmonisationInputError, match="pvalue_scale"):
        adapter.harmonise(request)
    assert not (tmp_path / "output").exists()


def test_scale_escalation_from_harmoniser_is_a_typed_review_error(tmp_path, monkeypatch):
    import json
    import sys

    from gwas_agentic_ai.tools.harmonisation import adapter as adapter_module

    root = tmp_path / "harmoniser"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "run_canonical_grch37.py").write_text(
        "import json, sys\n"
        "args = sys.argv\n"
        "outdir = args[args.index('--outdir') + 1]\n"
        "prefix = args[args.index('--output-prefix') + 1]\n"
        "payload = {'code': 'PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE', 'offending_count': 2, 'requires_human_review': True}\n"
        "open(f'{outdir}/{prefix}.escalation.json', 'w').write(json.dumps(payload))\n"
        "sys.exit(3)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(adapter_module, "verify_reference_registry", lambda *_args, **_kwargs: None)
    request = _grch37_request(tmp_path, "pvalue: P\npvalue_scale: raw\n")
    adapter = AuthoritativeHarmonisationAdapter(implementation_root=root, python_executable=sys.executable)
    with pytest.raises(HarmonisationEscalationError) as info:
        adapter.harmonise(request)
    assert info.value.escalation["code"] == "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"
    assert info.value.escalation["requires_human_review"] is True
    json.dumps(info.value.escalation)


def _metrics(tmp_path, stages):
    import json

    path = tmp_path / "harm-1.qc_metrics.json"
    path.write_text(json.dumps({"run_id": "r", "started_at_utc": "t", "stages": stages}), encoding="utf-8")
    return path


def test_drop_gate_is_read_from_the_qc_report(tmp_path):
    # Audit M3 / DL-003: the harmoniser's drop gate must reach the integration manifest.
    from gwas_agentic_ai.tools.harmonisation.validation import read_drop_gate

    gate = {"requires_review": True, "excluded_fraction": 0.5, "excluded_by_reason": {"invalid_pvalue": 1},
            "palindromic_quarantined_rows": 0, "max_excluded_fraction": 0.05}
    path = _metrics(tmp_path, [{"stage": "qc_filtering", "status": "completed", "details": {}},
                               {"stage": "drop_gate", "status": "requires_review", "details": gate}])
    assert read_drop_gate(path) == gate


def test_missing_drop_gate_fails_closed(tmp_path):
    from gwas_agentic_ai.tools.harmonisation import HarmonisationArtifactError
    from gwas_agentic_ai.tools.harmonisation.validation import read_drop_gate

    with pytest.raises(HarmonisationArtifactError, match="drop_gate"):
        read_drop_gate(_metrics(tmp_path, [{"stage": "qc_filtering", "status": "completed", "details": {}}]))


def _bundle_with_af(tmp_path):
    files = {}
    for name in ("fa", "fai", "dbsnp", "tbi", "chain", "af", "af_tbi"):
        path = tmp_path / f"ref.{name}"
        path.write_bytes(name.encode())
        files[name] = path
    bundle = tmp_path / "bundle.yaml"
    bundle.write_text(
        "grch37:\n"
        f"  fasta: {{path: '{files['fa']}', index_path: '{files['fai']}'}}\n"
        f"  dbsnp: {{path: '{files['dbsnp']}', index_path: '{files['tbi']}'}}\n"
        f"  af: {{path: '{files['af']}', index_path: '{files['af_tbi']}'}}\n"
        "chains:\n"
        f"  grch37_to_grch38: {{path: '{files['chain']}'}}\n",
        encoding="utf-8",
    )
    return bundle, files


def _identity(paths):
    return ReferenceIdentityV1(
        reference_id="test", name="test", version="1", genome_build="GRCh37",
        artifacts=[
            ArtifactRefV1(artifact_id=f"a{i}", role="r", uri=p.resolve().as_uri(),
                          sha256=hashlib.sha256(p.read_bytes()).hexdigest(), size_bytes=p.stat().st_size)
            for i, p in enumerate(paths)
        ],
    )


def test_af_reference_is_required_only_when_the_eaf_rule_is_on(tmp_path):
    # Audit M2: the 1000G AF VCF used by the palindrome EAF rule must be checksummed before use.
    from gwas_agentic_ai.tools.harmonisation.validation import required_reference_paths, verify_reference_registry

    bundle, files = _bundle_with_af(tmp_path)
    assert files["af"].resolve() not in required_reference_paths(bundle)
    assert {files["af"].resolve(), files["af_tbi"].resolve()} <= required_reference_paths(bundle, include_af=True)
    base = [files[name] for name in ("fa", "fai", "dbsnp", "tbi", "chain")]
    verify_reference_registry(bundle, [_identity(base)])
    with pytest.raises(HarmonisationInputError, match="ref.af"):
        verify_reference_registry(bundle, [_identity(base)], include_af=True)
    verify_reference_registry(bundle, [_identity(base + [files["af"], files["af_tbi"]])], include_af=True)


def test_eaf_rule_is_an_explicit_request_flag_passed_to_the_runner(tmp_path, monkeypatch):
    import json
    import sys

    from gwas_agentic_ai.tools.harmonisation import adapter as adapter_module

    root = tmp_path / "harmoniser"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts" / "run_canonical_grch37.py").write_text(
        "import json, sys\n"
        "args = sys.argv\n"
        "outdir = args[args.index('--outdir') + 1]\n"
        "prefix = args[args.index('--output-prefix') + 1]\n"
        "open(f'{outdir}/{prefix}.escalation.json', 'w').write(json.dumps({'code': 'X', 'argv': args}))\n"
        "sys.exit(3)\n",
        encoding="utf-8",
    )
    seen = {}
    monkeypatch.setattr(adapter_module, "verify_reference_registry",
                        lambda *_args, **kwargs: seen.update(kwargs))
    request = _grch37_request(tmp_path, "pvalue: P\npvalue_scale: raw\n")
    assert request.palindrome_eaf_rule is False
    for flag, expected in ((False, "off"), (True, "on")):
        request = request.model_copy(update={"palindrome_eaf_rule": flag, "output_dir": tmp_path / f"out-{expected}"})
        with pytest.raises(HarmonisationEscalationError) as info:
            AuthoritativeHarmonisationAdapter(implementation_root=root, python_executable=sys.executable).harmonise(request)
        argv = info.value.escalation["argv"]
        assert argv[argv.index("--palindrome-eaf-rule") + 1] == expected
        assert seen["include_af"] is flag


def test_only_mismatches_leaking_into_analysis_ready_rows_block_the_handoff():
    # DL-005: zero REFERENCE_MISMATCH rows may pass the filter; excluded ones do not block.
    from gwas_agentic_ai.tools.harmonisation.validation import leaked_reference_mismatches

    rows = [
        {"source_row_id": "r1", "reference_alignment_status": "REFERENCE_MISMATCH", "qc_passes_filter": "false"},
        {"source_row_id": "r2", "reference_alignment_status": "INDEL_ID_CODING", "qc_passes_filter": "false"},
        {"source_row_id": "r3", "reference_alignment_status": "REFERENCE_ALIGNED", "qc_passes_filter": "true"},
    ]
    assert leaked_reference_mismatches(rows) == []
    rows.append({"source_row_id": "r4", "reference_alignment_status": "REFERENCE_MISMATCH", "qc_passes_filter": "true"})
    assert leaked_reference_mismatches(rows) == ["r4"]


def test_reference_mismatch_gate_is_read_from_the_qc_report(tmp_path):
    from gwas_agentic_ai.tools.harmonisation import HarmonisationArtifactError
    from gwas_agentic_ai.tools.harmonisation.validation import read_qc_gate

    gate = {"requires_review": True, "snv_reference_mismatch_rows": 3}
    path = _metrics(tmp_path, [{"stage": "reference_mismatch_gate", "status": "requires_review", "details": gate}])
    assert read_qc_gate(path, "reference_mismatch_gate") == gate
    with pytest.raises(HarmonisationArtifactError, match="drop_gate"):
        read_qc_gate(path, "drop_gate")

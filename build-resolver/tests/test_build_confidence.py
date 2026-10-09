"""Build-confidence policy (gwas-agentic-ai audit C1/C2).

HIGH requires reference-backed coordinate evidence with a match rate >= 0.95 on one build
and a clearly lower rate (margin >= 0.20) on the other. A label alone, or a label whose
requested validation is inconclusive, is LOW confidence and requires review.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gwas_build_agent.agent import GenomeBuildAgent

N = 200


def _references(tmp_path: Path, *, shared_positions: int = 0) -> tuple[Path, Path]:
    """rs1..rsN at 100000+i on GRCh37 and 200000+i on GRCh38; the first
    ``shared_positions`` IDs sit at the same coordinate on both builds."""
    ref37 = tmp_path / "ref37.tsv"
    ref38 = tmp_path / "ref38.tsv"
    rows37 = ["variant_id\tchromosome\tposition"]
    rows38 = ["variant_id\tchromosome\tposition"]
    for i in range(1, N + 1):
        rows37.append(f"rs{i}\t1\t{100000 + i}")
        rows38.append(f"rs{i}\t1\t{100000 + i if i <= shared_positions else 200000 + i}")
    ref37.write_text("\n".join(rows37) + "\n")
    ref38.write_text("\n".join(rows38) + "\n")
    return ref37, ref38


def _summary(tmp_path: Path, positions: list[int], *, name: str = "study.tsv") -> Path:
    path = tmp_path / name
    rows = ["SNP\tCHR\tBP\tA1\tA2"]
    rows += [f"rs{i}\t1\t{pos}\tA\tG" for i, pos in enumerate(positions, start=1)]
    path.write_text("\n".join(rows) + "\n")
    return path


def _positions(build: str) -> list[int]:
    offset = 100000 if build == "37" else 200000
    return [offset + i for i in range(1, N + 1)]


def _metadata(tmp_path: Path, summary: Path, build: str) -> Path:
    meta = tmp_path / f"{summary.name}-meta.yaml"
    meta.write_text(f"genome_assembly: {build}\n")
    return meta


def _detect(summary: Path, refs: tuple[Path, Path] | None, **kwargs):
    options = {"min_evaluable": 50, **kwargs}
    if refs is not None:
        options.update(grch37_reference=refs[0], grch38_reference=refs[1])
    return GenomeBuildAgent().detect(summary, **options)


def test_metadata_label_only_is_low_and_requires_review(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    result = _detect(summary, None, metadata_path=_metadata(tmp_path, summary, "GRCh37"))
    assert (result.genome_build, result.confidence) == ("GRCh37", "LOW")
    assert result.requires_review is True
    assert "label_only_unvalidated" in result.review_reasons


def test_header_label_only_is_low_and_requires_review(tmp_path):
    summary = tmp_path / "study.tsv"
    summary.write_text("## genome_build=hg19\nSNP\tCHR\tBP\nrs1\t1\t1\n")
    result = _detect(summary, None)
    assert (result.genome_build, result.confidence, result.method) == ("GRCh37", "LOW", "header")
    assert result.requires_review is True


def test_validation_requested_without_references_is_low_with_reason(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    result = _detect(summary, None, metadata_path=_metadata(tmp_path, summary, "GRCh37"), validate_coordinates=True)
    assert result.confidence == "LOW"
    assert "coordinate_validation_missing_references" in result.review_reasons


def test_label_confirmed_by_coordinates_is_high(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    result = _detect(
        summary, _references(tmp_path),
        metadata_path=_metadata(tmp_path, summary, "GRCh37"), validate_coordinates=True,
    )
    assert (result.status, result.genome_build, result.confidence) == ("BUILD_DETECTED", "GRCh37", "HIGH")
    assert result.method == "metadata+coordinate_validation"
    assert result.requires_review is False
    assert result.review_reasons == []
    assert result.diagnostics["coordinate_validation"]["grch37_match_rate"] == 1.0


def test_label_disagreeing_with_coordinates_requires_review(tmp_path):
    summary = _summary(tmp_path, _positions("38"))
    result = _detect(
        summary, _references(tmp_path),
        metadata_path=_metadata(tmp_path, summary, "GRCh37"), validate_coordinates=True,
    )
    assert (result.status, result.confidence) == ("AMBIGUOUS", "LOW")
    assert result.requires_review is True
    assert "label_coordinate_conflict" in result.review_reasons


def test_validation_unknown_downgrades_label_to_low(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    result = _detect(
        summary, _references(tmp_path),
        metadata_path=_metadata(tmp_path, summary, "GRCh37"),
        validate_coordinates=True, min_evaluable=N + 1,
    )
    assert (result.genome_build, result.confidence) == ("GRCh37", "LOW")
    assert result.requires_review is True
    assert "coordinate_validation_unknown" in result.review_reasons
    assert any("evaluable" in warning for warning in result.warnings)
    assert result.diagnostics["coordinate_validation"]["variants_evaluable"] == N


def test_validation_error_downgrades_label_to_low(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    missing = (tmp_path / "missing37.tsv", tmp_path / "missing38.tsv")
    result = _detect(
        summary, missing,
        metadata_path=_metadata(tmp_path, summary, "GRCh37"), validate_coordinates=True,
    )
    assert result.confidence == "LOW"
    assert result.requires_review is True
    assert "coordinate_validation_error" in result.review_reasons
    assert result.warnings, "the reference-loading failure must be reported"


def test_validation_ambiguous_match_rates_downgrade_label_to_low(tmp_path):
    half = N // 2
    positions = _positions("37")[:half] + _positions("38")[half:]
    summary = _summary(tmp_path, positions)
    result = _detect(
        summary, _references(tmp_path),
        metadata_path=_metadata(tmp_path, summary, "GRCh37"), validate_coordinates=True,
    )
    assert result.confidence == "LOW"
    assert "coordinate_validation_ambiguous" in result.review_reasons


@pytest.mark.parametrize(("correct", "expected"), [(190, "HIGH"), (186, "MEDIUM")])
def test_high_requires_at_least_095_match_rate(tmp_path, correct, expected):
    # rate37 = correct/N (0.95 or 0.93); remaining rows match neither build.
    positions = _positions("37")[:correct] + [900000 + i for i in range(N - correct)]
    summary = _summary(tmp_path, positions)
    result = _detect(summary, _references(tmp_path), infer_coordinates=True)
    assert (result.status, result.genome_build) == ("BUILD_INFERRED", "GRCh37")
    assert result.confidence == expected


def test_high_requires_other_build_clearly_lower(tmp_path):
    # rate37 = 1.0 but rate38 = 0.85 (shared coordinates): margin 0.15 is not "clearly lower".
    summary = _summary(tmp_path, _positions("37"))
    result = _detect(summary, _references(tmp_path, shared_positions=170), infer_coordinates=True)
    assert result.genome_build == "GRCh37"
    assert result.confidence != "HIGH"


def test_review_fields_are_serialised(tmp_path):
    summary = _summary(tmp_path, _positions("37"))
    payload = _detect(summary, None, metadata_path=_metadata(tmp_path, summary, "GRCh37")).to_dict()
    assert payload["requires_review"] is True
    assert payload["review_reasons"] == ["label_only_unvalidated"]

"""Seeded random sampling and result caching for coordinate inference (audit M4)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.tools.coordinate_inference import DEFAULT_SAMPLE_SEED

N_PER_CHROM = 50


def _references(tmp_path: Path) -> tuple[Path, Path]:
    rows37 = ["variant_id\tchromosome\tposition"]
    rows38 = ["variant_id\tchromosome\tposition"]
    for chrom in range(1, 23):
        for i in range(N_PER_CHROM):
            vid = f"rs{chrom}{i:04d}"
            rows37.append(f"{vid}\t{chrom}\t{100000 + i}")
            rows38.append(f"{vid}\t{chrom}\t{200000 + i}")
    ref37, ref38 = tmp_path / "ref37.tsv", tmp_path / "ref38.tsv"
    ref37.write_text("\n".join(rows37) + "\n")
    ref38.write_text("\n".join(rows38) + "\n")
    return ref37, ref38


def _sorted_summary(tmp_path: Path) -> Path:
    """Position-sorted GRCh37 file: chr1 first, as in most GWAS outputs."""
    rows = ["SNP\tCHR\tBP\tA1\tA2"]
    for chrom in range(1, 23):
        rows += [f"rs{chrom}{i:04d}\t{chrom}\t{100000 + i}\tA\tG" for i in range(N_PER_CHROM)]
    path = tmp_path / "sorted.tsv"
    path.write_text("\n".join(rows) + "\n")
    return path


def _infer(summary, refs, **kwargs):
    options = dict(infer_coordinates=True, grch37_reference=refs[0], grch38_reference=refs[1], min_evaluable=10)
    options.update(kwargs)
    return GenomeBuildAgent().detect(summary, **options)


def test_sample_is_drawn_from_the_whole_file_not_the_first_rows(tmp_path):
    result = _infer(_sorted_summary(tmp_path), _references(tmp_path), sample_size=100)
    sampling = result.diagnostics["sampling"]
    assert sampling["method"] == "seeded_reservoir"
    assert sampling["seed"] == DEFAULT_SAMPLE_SEED
    assert sampling["sample_size"] == 100
    assert sampling["variants_usable"] == 22 * N_PER_CHROM
    assert result.diagnostics["variants_sampled"] == 100
    # First-N sampling would only see chr1 and chr2.
    assert len(sampling["chromosomes_sampled"]) >= 15


def test_sampling_is_reproducible_for_a_seed_and_recorded(tmp_path):
    refs, summary = _references(tmp_path), _sorted_summary(tmp_path)
    first = _infer(summary, refs, sample_size=100, sample_seed=7)
    second = _infer(summary, refs, sample_size=100, sample_seed=7)
    other = _infer(summary, refs, sample_size=100, sample_seed=8)
    assert first.diagnostics["sampling"] == second.diagnostics["sampling"]
    assert first.diagnostics["sampling"]["seed"] == 7
    assert first.diagnostics["sampling"]["chromosomes_sampled"] != other.diagnostics["sampling"]["chromosomes_sampled"] or (
        first.diagnostics["sampling"]["sample_digest"] != other.diagnostics["sampling"]["sample_digest"]
    )
    assert first.diagnostics["grch37_matches"] == 100
    assert first.diagnostics["grch38_matches"] == 0


def test_sample_larger_than_file_uses_every_usable_row(tmp_path):
    result = _infer(_sorted_summary(tmp_path), _references(tmp_path), sample_size=10_000)
    assert result.diagnostics["variants_sampled"] == 22 * N_PER_CHROM
    assert result.diagnostics["sampling"]["complete"] is True


def test_result_is_cached_by_input_and_reference_checksums(tmp_path):
    refs, summary = _references(tmp_path), _sorted_summary(tmp_path)
    cache = tmp_path / "cache"
    first = _infer(summary, refs, sample_size=100, cache_dir=cache)
    second = _infer(summary, refs, sample_size=100, cache_dir=cache)
    assert first.diagnostics["cache"]["hit"] is False
    assert second.diagnostics["cache"]["hit"] is True
    assert second.diagnostics["cache"]["key"] == first.diagnostics["cache"]["key"]
    assert (second.genome_build, second.confidence) == (first.genome_build, first.confidence)
    for key in ("grch37_match_rate", "grch38_match_rate", "grch37_matches", "variants_evaluable", "sampling"):
        assert second.diagnostics[key] == first.diagnostics[key]
    checksums = second.diagnostics["cache"]["checksums"]
    assert set(checksums) == {"summary_sha256", "grch37_reference_sha256", "grch38_reference_sha256"}


def test_cache_misses_when_reference_bytes_or_seed_change(tmp_path):
    refs, summary = _references(tmp_path), _sorted_summary(tmp_path)
    cache = tmp_path / "cache"
    base = _infer(summary, refs, sample_size=100, cache_dir=cache)
    reseeded = _infer(summary, refs, sample_size=100, cache_dir=cache, sample_seed=99)
    assert reseeded.diagnostics["cache"]["hit"] is False
    with refs[0].open("a") as handle:
        handle.write("rsExtra\t1\t999\n")
    changed = _infer(summary, refs, sample_size=100, cache_dir=cache)
    assert changed.diagnostics["cache"]["hit"] is False
    assert changed.diagnostics["cache"]["key"] != base.diagnostics["cache"]["key"]


def test_cache_is_disabled_unless_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("GWAS_BUILD_AGENT_CACHE_DIR", raising=False)
    result = _infer(_sorted_summary(tmp_path), _references(tmp_path), sample_size=100)
    assert result.diagnostics["cache"] == {"enabled": False}


@pytest.mark.skipif(
    not all(os.environ.get(name) for name in ("GWAS_BUILD_HOWARD_INPUT", "GWAS_BUILD_REF37", "GWAS_BUILD_REF38")),
    reason="Howard 2019 input and paired 1kG/dbSNP151 references are not configured",
)
def test_howard_sampled_match_rate_agrees_with_full_file(tmp_path, capsys):
    summary = Path(os.environ["GWAS_BUILD_HOWARD_INPUT"])
    refs = (Path(os.environ["GWAS_BUILD_REF37"]), Path(os.environ["GWAS_BUILD_REF38"]))
    cache = tmp_path / "cache"
    timings = {}
    started = time.perf_counter()
    full = _infer(summary, refs, sample_size=1_000_000, min_evaluable=1000, cache_dir=cache)
    timings["full"] = time.perf_counter() - started
    started = time.perf_counter()
    sampled = _infer(summary, refs, sample_size=2_000, min_evaluable=1000, cache_dir=cache)
    timings["sampled_2000"] = time.perf_counter() - started
    started = time.perf_counter()
    cached = _infer(summary, refs, sample_size=2_000, min_evaluable=1000, cache_dir=cache)
    timings["sampled_2000_cached"] = time.perf_counter() - started
    with capsys.disabled():
        print(
            "\nHoward 2019:",
            {"full": {k: full.diagnostics[k] for k in ("variants_sampled", "variants_evaluable", "grch37_match_rate", "grch38_match_rate")},
             "sampled": {k: sampled.diagnostics[k] for k in ("variants_sampled", "variants_evaluable", "grch37_match_rate", "grch38_match_rate")},
             "seconds": {k: round(v, 1) for k, v in timings.items()}},
        )
    assert full.diagnostics["sampling"]["complete"] is True
    assert (full.genome_build, sampled.genome_build) == ("GRCh37", "GRCh37")
    for key in ("grch37_match_rate", "grch38_match_rate"):
        assert abs(full.diagnostics[key] - sampled.diagnostics[key]) <= 0.02
    assert cached.diagnostics["cache"]["hit"] is True

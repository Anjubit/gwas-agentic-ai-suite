from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ReferenceIdentityV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import EffectMeasure, GateDecision, GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.sumstats import (
    AnalysisReadyLineageV1,
    CanonicalArtifactRole,
    CanonicalSumstatsV1,
)
from gwas_agentic_ai.tools.harmonisation.analysis_ready import (
    FILTERING_POLICY_ID,
    FILTERING_POLICY_VERSION,
    write_analysis_ready_artifact,
)
from gwas_agentic_ai.tools.harmonisation.validation import sha256_file
from gwas_agentic_ai.tools.postgwas.interface import PostGWASRequestV1


HEADER = [
    "source_row_id", "original_identifier", "snp_id", "canonical_rsid",
    "identifier_source", "rsid_backfilled", "chr", "pos", "effect_allele",
    "other_allele", "reference_allele", "alternate_allele", "pvalue",
    "genome_build", "qc_passes_filter", "review_buckets",
]


def artifact(path: Path, artifact_id: str, role: str) -> ArtifactRefV1:
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=path.resolve().as_uri(),
        sha256=sha256_file(path),
        size_bytes=path.stat().st_size,
    )


def reference(path: Path, reference_id: str, role: str, *, metadata=None) -> ReferenceIdentityV1:
    return ReferenceIdentityV1(
        reference_id=reference_id,
        name=reference_id,
        version="fixture-v1",
        genome_build="GRCh37",
        artifacts=[artifact(path, f"{reference_id}:{path.name}", role)],
        metadata=metadata or {},
    )


def fake_plink(path: Path, *, fail: bool = False) -> Path:
    body = (
        "#!/usr/bin/env python3\n"
        "import csv, pathlib, sys\n"
        "if '--version' in sys.argv:\n"
        " print('PLINK v1.90b6.26 64-bit'); raise SystemExit(0)\n"
    )
    if fail:
        body += "print('fixture failure', file=sys.stderr); raise SystemExit(9)\n"
    else:
        body += (
            "inp=pathlib.Path(sys.argv[sys.argv.index('--clump')+1])\n"
            "rows=list(csv.DictReader(inp.open(), delimiter='\\t'))\n"
            "lead=rows[0]; members=','.join(r['SNP']+'(1)' for r in rows[1:]) or 'NONE'\n"
            "out=pathlib.Path(sys.argv[sys.argv.index('--out')+1]).with_suffix('.clumped')\n"
            "out.write_text('CHR F SNP BP P TOTAL NSIG S05 S01 S001 S0001 SP2\\n'"
            "+f\"{lead['CHR']} 1 {lead['SNP']} {lead['BP']} {lead['P']} {len(rows)} 1 0 0 0 0 {members}\\n\")\n"
        )
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


def make_request(
    tmp_path: Path,
    *,
    rows: list[list[str]] | None = None,
    build: GenomeBuild = GenomeBuild.GRCH37,
    config_build: str = "GRCh37",
    status: ResultStatus = ResultStatus.SUCCEEDED,
    review_rows: int = 0,
    excluded_rows: int = 0,
    local_vep: bool = False,
    positional_only: bool = False,
    failing_plink: bool = False,
) -> PostGWASRequestV1:
    rows = rows or [[
        "row-1", "rs1", "rs1", "rs1", "input", "false", "1", "100",
        "G", "A", "A", "G", "1e-9", "GRCh37", "true", "NA",
    ], [
        "row-2", "NA", "rs2", "rs2", "dbSNP_GRCh37_backfill", "true", "1", "150",
        "T", "C", "C", "T", "1e-6", "GRCh37", "true", "NA",
    ]]
    rows = list(rows)
    for index in range(excluded_rows):
        rows.append([
            f"excluded-{index}", f"excluded-{index}", f"excluded-{index}", "NA",
            "input_non_rs", "false", "1", str(1000 + index), "A", "G", "A", "G",
            "0.5", "GRCh37", "false", "NA",
        ])
    for index in range(review_rows):
        rows.append([
            f"review-{index}", f"review-{index}", f"review-{index}", "NA",
            "input_non_rs", "false", "1", str(2000 + index), "A", "C", "A", "C",
            "0.5", "GRCh37", "true", "PALINDROMIC",
        ])
    full_path = tmp_path / "canonical.full.tsv.gz"
    with gzip.open(full_path, "wt", encoding="utf-8", newline="") as handle:
        handle.write("\t".join(HEADER) + "\n")
        for row in rows:
            handle.write("\t".join(row) + "\n")
    full_dicts = [dict(zip(HEADER, row)) for row in rows]
    analysis_ready_path = tmp_path / "canonical.analysis_ready.tsv.gz"
    ready_count, derived_excluded, derived_review = write_analysis_ready_artifact(
        output_path=analysis_ready_path,
        columns=HEADER,
        full_rows=full_dicts,
    )
    raw = tmp_path / "raw.tsv"
    raw.write_text("raw\n", encoding="utf-8")
    provenance = ProvenanceLinkV1(run_id="run-1", recorded_at=datetime.now(UTC))
    raw_ref = artifact(raw, "raw", "source_summary_statistics")
    resolution = BuildResolutionV1(
        resolution_id="build-1",
        input_artifact=raw_ref,
        status=BuildResolutionStatus.RESOLVED,
        genome_build=build,
        confidence=BuildConfidence.HIGH,
        method="fixture",
        gate_decision=GateDecision.PROCEED,
        provenance=provenance,
    )
    full_ref = artifact(full_path, "canonical-full", "full_canonical_summary_statistics")
    canonical = CanonicalSumstatsV1(
        dataset_id="harm-1",
        artifact_role=CanonicalArtifactRole.FULL_HARMONISATION,
        data_artifact=full_ref,
        format="tsv.gz",
        row_count=len(rows),
        columns=HEADER,
        genome_build=build,
        effect_measure=EffectMeasure.BETA,
        source_artifacts=[raw_ref],
        included_rows=ready_count,
        excluded_rows=derived_excluded,
        review_rows=derived_review,
        provenance=provenance,
    )
    ready_ref = artifact(
        analysis_ready_path, "canonical-analysis-ready", "analysis_ready_canonical_sumstats"
    )
    analysis_ready = CanonicalSumstatsV1(
        dataset_id="harm-1:analysis-ready",
        artifact_role=CanonicalArtifactRole.ANALYSIS_READY,
        data_artifact=ready_ref,
        format="tsv.gz",
        row_count=ready_count,
        columns=HEADER,
        genome_build=build,
        effect_measure=EffectMeasure.BETA,
        source_artifacts=[full_ref],
        included_rows=ready_count,
        excluded_rows=0,
        review_rows=0,
        analysis_ready_lineage=AnalysisReadyLineageV1(
            parent_full_artifact=full_ref,
            filtering_policy_id=FILTERING_POLICY_ID,
            filtering_policy_version=FILTERING_POLICY_VERSION,
            input_row_count=len(rows),
            analysis_ready_row_count=ready_count,
            excluded_row_count=derived_excluded,
            review_row_count=derived_review,
        ),
        provenance=provenance,
    )
    manifest = HarmonisationManifestV1(
        harmonisation_id="harm-1",
        status=status,
        input_artifact=raw_ref,
        build_resolution=resolution,
        input_build=build,
        output_build=build,
        canonical_output=canonical,
        analysis_ready_output=analysis_ready,
        tool=ToolIdentityV1(name="harmoniser", version="fixture"),
        provenance=provenance,
    )
    build_path = tmp_path / "build.json"
    build_path.write_text(resolution.model_dump_json(indent=2), encoding="utf-8")
    manifest_path = tmp_path / "harmonisation.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    prefix = tmp_path / "ld"
    references = []
    panel_artifacts = []
    for suffix in (".bed", ".bim", ".fam"):
        path = Path(f"{prefix}{suffix}")
        path.write_bytes(f"fixture{suffix}".encode())
        panel_artifacts.append(artifact(path, f"panel:{suffix}", f"ld_reference{suffix}"))
    references.append(ReferenceIdentityV1(
        reference_id="panel-grch37-eur", name="Synthetic test panel", version="fixture-v1",
        genome_build="GRCh37", artifacts=panel_artifacts, metadata={"ancestry": "EUR"},
    ))
    vep = tmp_path / "vep.json"
    vep.write_text(json.dumps([{
        "id": rows[0][2], "assembly_name": "GRCh37", "seq_region_name": rows[0][6],
        "start": int(rows[0][7]), "end": int(rows[0][7]), "allele_string": "A/G",
        "most_severe_consequence": "missense_variant",
        "transcript_consequences": [{
            "gene_id": "ENSG1", "gene_symbol": "GENE1",
            "consequence_terms": ["missense_variant"], "impact": "MODERATE",
        }],
    }]), encoding="utf-8")
    genes = tmp_path / "genes.tsv"
    genes.write_text(
        "gene_id\tgene_symbol\tchromosome\tstart\tend\nENSG1\tGENE1\t1\t90\t110\n",
        encoding="utf-8",
    )
    references.append(reference(genes, "genes-grch37", "gene_reference"))
    plink = fake_plink(tmp_path / "plink", fail=failing_plink)
    annotation: dict[str, object]
    if positional_only:
        annotation = {
            "mode": "positional_only", "genome_build": "GRCh37",
            "gene_reference": str(genes), "gene_reference_build": "GRCh37",
            "proximity_window": 250000, "vep_not_run_reason": "fixture: no VEP cache",
        }
    elif local_vep:
        fasta = tmp_path / "grch37.fa"
        fasta.write_text(">1\nA\n", encoding="utf-8")
        (tmp_path / "cache").mkdir()
        references.append(reference(
            fasta, "vep-grch37", "reference_fasta",
            metadata={"cache_version": "fixture", "cache_dir": str(tmp_path / "cache")},
        ))
        annotation = {
            "genome_build": "GRCh37", "reference_id": "vep-grch37",
            "executable": "vep", "cache_dir": str(tmp_path / "cache"),
            "cache_version": "fixture", "fasta": str(fasta),
            "gene_reference": str(genes), "gene_reference_build": "GRCh37",
        }
    else:
        references.append(reference(vep, "vep-precomputed-grch37", "vep_json"))
        annotation = {
            "genome_build": "GRCh37", "precomputed_json": str(vep),
            "reference_id": "vep-precomputed-grch37", "version": "fixture",
            "gene_reference": str(genes), "gene_reference_build": "GRCh37",
            "proximity_window": 250000,
        }
    config = {
        "genome_build": config_build,
        "plink_executable": str(plink),
        "reference_panel": {
            "path": str(prefix), "genome_build": "GRCh37", "ancestry": "EUR",
            "source": "synthetic fixture", "reference_identifier": "panel-grch37-eur",
        },
        "clumping": {"p1": 5e-8, "p2": 1e-5, "r2": 0.1, "kb": 250},
        "annotation": annotation,
    }
    return PostGWASRequestV1(
        run_id="run-1", analysis_id="postgwas-1",
        analysis_ready_artifact_path=analysis_ready_path,
        harmonisation_manifest=manifest,
        harmonisation_manifest_artifact=artifact(manifest_path, "harm-manifest", "harmonisation_manifest"),
        build_resolution=resolution,
        build_resolution_artifact=artifact(build_path, "build-resolution", "build_resolution"),
        configuration=config, references=references, output_dir=tmp_path / "postgwas-output",
    )

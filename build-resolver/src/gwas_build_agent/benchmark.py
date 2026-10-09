from __future__ import annotations

from pathlib import Path

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.tools.metadata_reader import read_metadata_evidence


def benchmark_catalog_folder(
    root: str | Path,
    *,
    force_inference: bool = False,
    grch37_reference: str | Path | None = None,
    grch38_reference: str | Path | None = None,
    sample_size: int = 10000,
    min_evaluable: int = 1000,
    min_match_rate: float = 0.70,
    min_match_rate_difference: float = 0.10,
) -> tuple[list[dict], dict]:
    root = Path(root)
    agent = GenomeBuildAgent()
    rows: list[dict] = []
    for meta in sorted(root.rglob("*-meta.yaml")):
        summary = Path(str(meta)[: -len("-meta.yaml")])
        meta_ev, meta_warnings = read_metadata_evidence(meta)
        expected_set = {e.normalized_build for e in meta_ev if e.normalized_build in {"GRCh37", "GRCh38"}}
        expected = next(iter(expected_set)) if len(expected_set) == 1 else None
        if not summary.exists():
            rows.append({
                "file": str(summary), "metadata": str(meta), "expected_build": expected,
                "detected_build": "UNKNOWN", "result": "NOT_EVALUABLE", "status": "MISSING_SUMMARY",
                "confidence": "NONE", "method": "none", "warnings": meta_warnings + ["Matching summary file not found."],
            })
            continue
        result = agent.detect(
            summary,
            metadata_path=None if force_inference else meta,
            infer_coordinates=force_inference,
            grch37_reference=grch37_reference,
            grch38_reference=grch38_reference,
            sample_size=sample_size,
            min_evaluable=min_evaluable,
            min_match_rate=min_match_rate,
            min_match_rate_difference=min_match_rate_difference,
        )
        if expected is None:
            verdict = "NOT_EVALUABLE"
        elif result.genome_build == expected:
            verdict = "PASS"
        elif result.genome_build in {"UNKNOWN", "AMBIGUOUS"}:
            verdict = "UNRESOLVED"
        else:
            verdict = "FAIL"
        rows.append({
            "file": str(summary), "metadata": str(meta), "expected_build": expected,
            "detected_build": result.genome_build, "result": verdict,
            "status": result.status, "confidence": result.confidence, "method": result.method,
            "warnings": result.warnings, "diagnostics": result.diagnostics,
        })
    evaluable = [r for r in rows if r["expected_build"] in {"GRCh37", "GRCh38"} and r["status"] != "MISSING_SUMMARY"]
    passed = sum(r["result"] == "PASS" for r in evaluable)
    failed = sum(r["result"] == "FAIL" for r in evaluable)
    unresolved = sum(r["result"] == "UNRESOLVED" for r in evaluable)
    summary_stats = {
        "metadata_files_seen": len(rows),
        "evaluable": len(evaluable),
        "passed": passed,
        "failed": failed,
        "unresolved": unresolved,
        "accuracy_among_evaluable": round(passed / len(evaluable), 6) if evaluable else None,
        "force_inference": force_inference,
    }
    return rows, summary_stats

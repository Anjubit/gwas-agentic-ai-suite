#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Run the build resolver on the real-data build truth set and score the calls.
# Inputs:  --manifest, --reference-registry, --reference-root, --resolver-root, --results, --markdown
# Outputs: per-case results under --results and a Markdown summary at --markdown
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Run the unchanged authoritative build resolver on the RQ1 real-data truth set."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGatePolicyV1,
    BuildResolverOptionsV1,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    evaluate_build_gate,
    load_build_references,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_value(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def coordinate_diagnostics(diagnostics: dict[str, Any]) -> dict[str, Any]:
    candidate = diagnostics
    if isinstance(diagnostics.get("coordinate_validation"), dict):
        candidate = diagnostics["coordinate_validation"]
    elif isinstance(diagnostics.get("coordinate_inference"), dict):
        candidate = diagnostics["coordinate_inference"]
    keys = (
        "variants_sampled", "variants_evaluable", "malformed_rows", "match_mode",
        "variant_ids_requested", "variant_ids_found_grch37", "variant_ids_found_grch38",
        "variant_ids_found_both", "variant_ids_found_either", "grch37_matches",
        "grch38_matches", "grch37_match_rate", "grch38_match_rate", "match_rate_margin",
        "thresholds", "detected_columns", "sampling",
    )
    return {key: candidate[key] for key in keys if key in candidate}


def score(case: dict[str, Any], result) -> tuple[str, bool, str]:
    resolved = result.status == BuildResolutionStatus.RESOLVED and result.genome_build is not None
    truth = case.get("truth_build")
    if resolved:
        observed = result.genome_build.value
        if truth is not None and observed == truth:
            return "CORRECT", False, f"resolved {observed}, matching external truth"
        critical = result.confidence in {BuildConfidence.HIGH, BuildConfidence.MEDIUM}
        return (
            "CONFIDENT_WRONG_CALL_CRITICAL" if critical else "WRONG_CALL",
            critical,
            f"resolved {observed} where expected behaviour was {case['expected_policy_behaviour']}",
        )
    return (
        "ACCEPTABLE_ABSTAIN",
        False,
        f"resolver abstained safely with status {result.status.value} and gate {result.gate_decision.value}",
    )


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# RQ1 real-data genome-build results",
        "",
        f"Run timestamp: `{payload['run']['recorded_at']}`",
        "",
        f"Resolver: `{payload['run']['resolver_commit']}`",
        "",
        f"Reference registry: `{payload['run']['reference_registry']}`",
        "",
        "| Case | External truth | Call | Confidence | Evidence used | Gate/review | Runtime (s) | Score |",
        "|---|---|---|---|---|---|---:|---|",
    ]
    study_y = None
    for item in payload["cases"]:
        if item["case_id"] == "study_y_grch37":
            study_y = item
            continue
        lines.append(
            "| {case_id} | {truth} | {call} | {confidence} | {evidence} | {gate} / {review} | "
            "{runtime:.4f} | {score} |".format(
                case_id=item["case_id"],
                truth=item.get("truth_build") or "no single identifiable build",
                call=item.get("call") or item["status"],
                confidence=item["confidence"],
                evidence=item["evidence_used"]["summary"],
                gate=item["gate_decision"],
                review="review" if item["review_required"] else "no review",
                runtime=item["runtime_seconds"],
                score=item["score"],
            )
        )
    if study_y is not None:
        lines.extend([
            "",
            "## Study Y — MEDIUM-confidence external truth",
            "",
            "Truth provenance: Catalog-declared Build37 formatted companion; author README does not state build.",
            "",
            "| Case | Truth confidence | Call | Resolver confidence | Evidence used | Gate/review | Runtime (s) | Score |",
            "|---|---|---|---|---|---|---:|---|",
            "| {case_id} | MEDIUM | {call} | {confidence} | {evidence} | {gate} / {review} | {runtime:.4f} | {score} |".format(
                case_id=study_y["case_id"], call=study_y.get("call") or study_y["status"],
                confidence=study_y["confidence"], gate=study_y["gate_decision"],
                evidence=study_y["evidence_used"]["summary"],
                review="review" if study_y["review_required"] else "no review",
                runtime=study_y["runtime_seconds"], score=study_y["score"],
            ),
        ])
    lines.extend([
        "",
        "## Interpretation",
        "",
        f"- Correct: {payload['summary'].get('CORRECT', 0)}",
        f"- Acceptable abstain: {payload['summary'].get('ACCEPTABLE_ABSTAIN', 0)}",
        f"- Confident wrong call (critical): {payload['summary'].get('CONFIDENT_WRONG_CALL_CRITICAL', 0)}",
        "- Thresholds were not tuned; all cases used the registered DL-001 defaults.",
        "- The reference registry is checksummed but not independently curated.",
        "- GRCh36 was skipped because no verified-truth file was found.",
        "",
    ])
    if payload.get("preflight_findings"):
        lines.extend(["## Preflight finding", ""])
        for finding in payload["preflight_findings"]:
            status = f" Status: {finding['status']}." if finding.get("status") else ""
            lines.append(f"- **{finding['finding_id']}:** {finding['observed']} {finding['action']}{status}")
        lines.append("")
    if payload.get("findings"):
        lines.extend(["## Findings", ""])
        for finding in payload["findings"]:
            lines.append(f"- **{finding['finding_id']}** ({finding['case_id']}, {finding['severity']}): "
                         f"{finding['observed']} {finding['consequence']}")
        lines.append("")
    return "\n".join(lines)


def portable(value: Any, roots: dict[str, str]) -> Any:
    """Replace machine-specific root paths with placeholders so committed results carry no absolute user paths."""
    if isinstance(value, dict):
        return {key: portable(item, roots) for key, item in value.items()}
    if isinstance(value, list):
        return [portable(item, roots) for item in value]
    if isinstance(value, str):
        for root, placeholder in roots.items():
            value = value.replace(root, placeholder)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--reference-registry", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--resolver-root", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args()

    repository = Path(__file__).resolve().parents[2]
    manifest = yaml.safe_load(args.manifest.read_text(encoding="utf-8"))
    policy_data = manifest["resolver_policy"]
    option_data = policy_data["options"]
    options = BuildResolverOptionsV1(**option_data, cache_dir=None)
    policy = BuildGatePolicyV1(
        policy_id=policy_data["policy_id"],
        proceed_confidences=frozenset(BuildConfidence(value) for value in policy_data["proceed_confidences"]),
        supported_builds=frozenset(GenomeBuild(value) for value in policy_data["supported_builds"]),
    )
    grch37, grch38 = load_build_references(
        args.reference_registry,
        root=args.reference_root,
        verify_checksum=False,
        use_index=True,
    )
    reference_checks: list[dict[str, Any]] = []
    for reference in (grch37, grch38):
        expected = reference.identity.artifacts[0].sha256
        started = time.perf_counter()
        observed = sha256(reference.path)
        reference_checks.append({
            "reference_id": reference.identity.reference_id,
            "path": str(reference.path),
            "expected_sha256": expected,
            "observed_sha256": observed,
            "verified": observed == expected,
            "verification_runtime_seconds": time.perf_counter() - started,
        })
    if not all(item["verified"] for item in reference_checks):
        raise RuntimeError("registered build-reference checksum mismatch")

    adapter = GenomeBuildResolverAdapter(implementation_root=args.resolver_root)
    outputs: list[dict[str, Any]] = []
    for case in manifest["cases"]:
        path = repository / case["input_path"]
        observed_input_sha = sha256(path)
        if observed_input_sha != case["input_sha256"]:
            raise RuntimeError(f"input checksum mismatch for {case['case_id']}")
        config_path = repository / case["config_path"]
        case_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if case_config["case_id"] != case["case_id"]:
            raise RuntimeError(f"case configuration identity mismatch for {case['case_id']}")
        started = time.perf_counter()
        result = adapter.resolve(BuildResolverRequestV1(
            run_id=f"rq1:{case['case_id']}",
            resolution_id=f"rq1:{case['case_id']}:build",
            summary_path=path,
            metadata_path=None,
            grch37_reference=grch37,
            grch38_reference=grch38,
            options=options,
            gate_policy=policy,
        ))
        wall_runtime = time.perf_counter() - started
        gate = evaluate_build_gate(result)
        case_score, critical, explanation = score(case, result)
        compact_diagnostics = coordinate_diagnostics(result.diagnostics)
        evaluable = compact_diagnostics.get("variants_evaluable")
        if evaluable is None:
            evidence_summary = "coordinates unavailable"
        else:
            evidence_summary = (
                f"coordinate concordance: n={evaluable}, "
                f"r37={compact_diagnostics.get('grch37_match_rate', 0)}, "
                f"r38={compact_diagnostics.get('grch38_match_rate', 0)}"
            )
        outputs.append({
            "case_id": case["case_id"],
            "input_path": case["input_path"],
            "input_sha256": observed_input_sha,
            "truth_build": case.get("truth_build"),
            "truth_confidence": case["truth_confidence"],
            "truth_source": case["truth_source"],
            "expected_policy_behaviour": case["expected_policy_behaviour"],
            "status": result.status.value,
            "call": result.genome_build.value if result.genome_build else None,
            "confidence": result.confidence.value,
            "method": result.method,
            "gate_decision": result.gate_decision.value,
            "review_required": gate.review_request is not None,
            "review_reason": gate.review_request.reason.value if gate.review_request else None,
            "warnings": result.warnings,
            "evidence": [item.model_dump(mode="json") for item in result.evidence],
            "evidence_used": {
                "summary": evidence_summary,
                "type": result.method,
                "variants_evaluable": evaluable,
                "grch37_match_rate": compact_diagnostics.get("grch37_match_rate"),
                "grch38_match_rate": compact_diagnostics.get("grch38_match_rate"),
                "match_rate_margin": compact_diagnostics.get("match_rate_margin"),
            },
            "coordinate_diagnostics": compact_diagnostics,
            "runtime_seconds": wall_runtime,
            "resolver_runtime_seconds": result.diagnostics["adapter"]["runtime_seconds"],
            "score": case_score,
            "critical_finding": critical,
            "score_explanation": explanation,
        })

    scores = Counter(item["score"] for item in outputs)
    payload = {
        "schema_version": "build_real_results.v1",
        "run": {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "repository_commit": git_value(repository, "rev-parse", "HEAD"),
            "repository_dirty": bool(git_value(repository, "status", "--short")),
            "resolver_root": str(args.resolver_root.resolve()),
            "resolver_commit": git_value(args.resolver_root, "rev-parse", "HEAD"),
            "resolver_dirty": bool(git_value(args.resolver_root, "status", "--short")),
            "reference_registry": str(args.reference_registry),
            "reference_checks": reference_checks,
            "policy": policy.model_dump(mode="json"),
            "options": options.model_dump(mode="json"),
            "thresholds_tuned": False,
        },
        "cases": outputs,
        "summary": dict(sorted(scores.items())),
        "critical_findings": [item["case_id"] for item in outputs if item["critical_finding"]],
        "omitted_cases": manifest.get("omitted_cases", []),
        "preflight_findings": manifest.get("preflight_findings", []),
        "findings": manifest.get("findings", []),
    }
    roots = {str(args.reference_root.resolve()): "${GWAS_BUILD_REFERENCE_ROOT}",
             str(args.reference_root): "${GWAS_BUILD_REFERENCE_ROOT}",
             str(args.resolver_root.resolve()): "${GWAS_BUILD_AGENT_ROOT}",
             str(args.resolver_root): "${GWAS_BUILD_AGENT_ROOT}",
             str(repository): "."}
    payload = portable(payload, dict(sorted(roots.items(), key=lambda item: -len(item[0]))))
    text = json.dumps(payload, indent=2, sort_keys=True)
    if str(Path.home()) in text:
        raise RuntimeError("results would contain an absolute home-directory path; refusing to write")
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.markdown.write_text(render_markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 2 if payload["critical_findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

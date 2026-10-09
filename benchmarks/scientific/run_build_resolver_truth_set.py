#!/usr/bin/env python3
"""Run enabled build truth-set cases; disabled scientific cases remain explicit skips."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("manifest", type=Path)
    result.add_argument("--output", type=Path, required=True)
    result.add_argument("--resolver-source", type=Path)
    result.add_argument("--resolver-root", type=Path)
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.resolver_source:
        sys.path.insert(0, str(args.resolver_source.resolve()))

    from gwas_agentic_ai.benchmarks.build_resolver import (
        BenchmarkExecutionStatus,
        BuildBenchmarkCaseV1,
        BuildBenchmarkRecordV1,
        run_build_resolver_cases,
        truth_fixture_request,
        write_jsonl,
    )
    from gwas_agentic_ai.contracts.build import BuildConfidence
    from gwas_agentic_ai.contracts.enums import GenomeBuild
    from gwas_agentic_ai.tools.build_resolver import (
        BuildGateOutcome,
        BuildGatePolicyV1,
        BuildResolverRequestV1,
        GenomeBuildResolverAdapter,
    )

    manifest_path = args.manifest.resolve()
    truth_root = manifest_path.parent
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    policy_data = manifest["evaluation_policy"]
    policy = BuildGatePolicyV1(
        policy_id=policy_data["policy_id"],
        proceed_confidences=frozenset(
            BuildConfidence(value) for value in policy_data["proceed_confidences"]
        ),
        supported_builds=frozenset(
            GenomeBuild(value) for value in policy_data["supported_builds"]
        ),
    )
    enabled = [item for item in manifest["fixtures"] if item["execution_enabled"]]
    disabled = [item for item in manifest["fixtures"] if not item["execution_enabled"]]
    by_id = {item["fixture_id"]: item for item in enabled}
    cases = [
        BuildBenchmarkCaseV1(
            fixture_id=item["fixture_id"],
            expected_build=GenomeBuild(item["expected_build"]) if item["expected_build"] else None,
            expected_decision=BuildGateOutcome(item["expected_decision"]),
            reference_provider=None,
        )
        for item in enabled
    ]

    def request_factory(case: BuildBenchmarkCaseV1) -> BuildResolverRequestV1:
        return truth_fixture_request(manifest, truth_root, by_id[case.fixture_id], policy)

    records = run_build_resolver_cases(
        GenomeBuildResolverAdapter(implementation_root=args.resolver_root),
        cases,
        request_factory,
    )
    records.extend(
        BuildBenchmarkRecordV1(
            fixture_id=item["fixture_id"],
            expected_build=GenomeBuild(item["expected_build"]) if item["expected_build"] else None,
            expected_decision=BuildGateOutcome(item["expected_decision"]),
            runtime_seconds=0,
            reference_provider=item["reference_requirement"],
            execution_status=BenchmarkExecutionStatus.SKIPPED,
            correct=None,
            review_required=None,
            error=f"SKIPPED: {item['review_status']}",
        )
        for item in disabled
    )
    write_jsonl(records, args.output)
    for record in records:
        print(json.dumps(record.model_dump(mode="json"), sort_keys=True))
    return 1 if any(
        record.execution_status in {BenchmarkExecutionStatus.ERROR, BenchmarkExecutionStatus.FAILED}
        for record in records
    ) else 0


if __name__ == "__main__":
    raise SystemExit(main())

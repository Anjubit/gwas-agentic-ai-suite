#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Run one governed Supervisor session (baseline or Ollama provider) with the real tools.
# Inputs:  run_config YAML; --provider, --run-id, --results, optional --model/--policy/--postgwas-config; GWAS_* tool and reference variables
# Outputs: run directory under --results (supervisor/final_report.html/.json, run_manifest.json, decisions.jsonl); JSON summary on stdout
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Run one governed Supervisor session with REAL tools from a run_config.v1 YAML (thin wrapper, no new logic).

Usage:
  .venv/bin/python scripts/run_agent.py <run_config.yaml> --provider baseline|ollama [--model <tag>]
      --run-id <id> --results <dir> [--allow-cloud --approval-ref <ref>] [--policy <policy.yaml>]
      [--postgwas-config <postgwas_run_config.yaml>]

- Tools: the authoritative build resolver, harmoniser, post-GWAS and evidence adapters (execution mode REAL).
- Policy: configs/supervisor_policy.yaml by default; e.g. scripts/benchmark/supervisor_policy_benchmark_bhvr.yaml
  (build -> harmonise -> validate -> report) via --policy.
- Provider: `baseline` (deterministic, non-AI) or `ollama` with --model; the tag's digest is pinned from /api/tags
  at start and re-verified at finalisation. A CLOUD-classified model is stopped by G14 unless --allow-cloud and
  --approval-ref are given.
- Post-GWAS uses the registered LD panel. Annotation is configured only by an explicit --postgwas-config
  (postgwas_run_config.v1, e.g. configs/postgwas/positional_only_grch37.yaml: clumping thresholds plus the
  positional_only mode with VEP NOT_RUN). Without it no annotation is configured and, under the production
  policy, RUN_POST_GWAS fails closed in the adapter.
- Refuses (exit 2) and names the item when a required environment variable, input or reference is missing.

Environment: GWAS_BUILD_AGENT_ROOT, GWAS_HARMONISER_ROOT, GWAS_HARMONISER_PYTHON,
GWAS_HARMONISATION_REFERENCE_ROOT, GWAS_POSTGWAS_ROOT, GWAS_POSTGWAS_PYTHON, GWAS_POSTGWAS_REFERENCE_ROOT,
GWAS_PLINK, GWAS_LITERATURE_ROOT, GWAS_LITERATURE_PYTHON (plus any ${VAR} the run config uses).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gwas_agentic_ai.contracts.llm import ProviderConfigV1  # noqa: E402
from gwas_agentic_ai.contracts.supervisor import ExecutionMode, ToolExecutionModesV1  # noqa: E402
from gwas_agentic_ai.llm.ollama import OllamaProvider, ProviderConfigurationError, ProviderIdentityError  # noqa: E402
from gwas_agentic_ai.llm.scripted import DeterministicBaselineProvider  # noqa: E402
from gwas_agentic_ai.orchestration.run_config import harmonisation_reference_identity, load_run_config  # noqa: E402
from gwas_agentic_ai.provenance.run_store import RunStore  # noqa: E402
from gwas_agentic_ai.supervisor import (  # noqa: E402
    HarmonisationInputsV1,
    PostGWASInputsV1,
    Supervisor,
    SupervisorRunInputsV1,
    SupervisorTools,
    load_policy,
)
from gwas_agentic_ai.supervisor.artifacts import artifact_ref, file_uri_path  # noqa: E402
from gwas_agentic_ai.tools.build_resolver import GenomeBuildResolverAdapter, load_build_references  # noqa: E402
from gwas_agentic_ai.tools.build_resolver.errors import BuildReferenceRegistryError  # noqa: E402
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter  # noqa: E402
from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter  # noqa: E402
from gwas_agentic_ai.tools.postgwas.adapter import AuthoritativePostGWASAdapter  # noqa: E402
from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError  # noqa: E402
from gwas_agentic_ai.tools.postgwas.references import load_ld_panel  # noqa: E402
from gwas_agentic_ai.tools.postgwas.run_config import load_postgwas_run_config  # noqa: E402

PRODUCTION_POLICY = ROOT / "configs" / "supervisor_policy.yaml"
HARMONISATION_REGISTRY = ROOT / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml"
LD_PANEL = "ld_panel_eur_grch37_chr1"
OLLAMA = "http://127.0.0.1:11434"
REAL = ToolExecutionModesV1(build_resolver=ExecutionMode.REAL, harmonisation=ExecutionMode.REAL,
                            postgwas=ExecutionMode.REAL, evidence=ExecutionMode.REAL)
REQUIRED_ENV = ("GWAS_BUILD_AGENT_ROOT", "GWAS_HARMONISER_ROOT", "GWAS_HARMONISER_PYTHON",
                "GWAS_HARMONISATION_REFERENCE_ROOT", "GWAS_POSTGWAS_ROOT", "GWAS_POSTGWAS_PYTHON",
                "GWAS_POSTGWAS_REFERENCE_ROOT", "GWAS_PLINK", "GWAS_LITERATURE_ROOT", "GWAS_LITERATURE_PYTHON")


class MissingReferenceError(RuntimeError):
    """A required environment variable, input or reference is absent; the run is refused before it starts."""


def _env() -> dict[str, Path]:
    paths = {}
    for name in REQUIRED_ENV:
        value = os.environ.get(name)
        if not value:
            raise MissingReferenceError(f"environment variable {name} is not set")
        if not Path(value).exists():
            raise MissingReferenceError(f"{name} points to a missing path: {value}")
        paths[name] = Path(value)
    return paths


def _ollama_digest(model: str) -> str:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=10) as response:
            models = json.loads(response.read().decode("utf-8")).get("models", [])
    except OSError as exc:
        raise MissingReferenceError(f"Ollama server not reachable at {OLLAMA}: {exc}") from exc
    entries = [m for m in models if model in (m.get("name"), m.get("model"))]
    if len(entries) != 1:
        raise MissingReferenceError(f"Ollama model {model!r} is not uniquely listed by /api/tags")
    return entries[0]["digest"]


def build_session(args: argparse.Namespace, *, transport=None) -> tuple[SupervisorRunInputsV1, Any, Any, SupervisorTools]:
    """Resolve and verify everything a REAL session needs; raise MissingReferenceError naming what is absent."""
    env = _env()
    try:
        config = load_run_config(args.run_config)
    except ValueError as exc:
        raise MissingReferenceError(f"run config {args.run_config}: {exc}") from exc
    for label, path in (("summary statistics", config.summary_path), ("mapping config", config.mapping_path),
                        ("study config", config.study_config_path), ("QC profile", config.qc_profile_path),
                        ("reference bundle", config.reference_bundle_path)):
        if path is None or not path.is_file():
            raise MissingReferenceError(f"{label} is missing: {path}")
    try:
        grch37, grch38 = load_build_references()
    except BuildReferenceRegistryError as exc:
        raise MissingReferenceError(f"build reference: {exc}") from exc
    harmonisation = harmonisation_reference_identity(HARMONISATION_REGISTRY, env["GWAS_HARMONISATION_REFERENCE_ROOT"],
                                                     include_af=config.palindrome_eaf_rule)
    for artifact in harmonisation.artifacts:
        if not file_uri_path(artifact.uri).is_file():
            raise MissingReferenceError(f"harmonisation reference {artifact.role} is missing: {file_uri_path(artifact.uri)}")
    try:
        panel_prefix, panel = load_ld_panel(LD_PANEL)
    except PostGWASInputError as exc:
        raise MissingReferenceError(f"post-GWAS reference {LD_PANEL}: {exc}") from exc
    postgwas_config: dict[str, Any] = {"genome_build": "GRCh37"}
    postgwas_references = [panel]
    if args.postgwas_config is not None:
        try:
            postgwas_config, annotation_references = load_postgwas_run_config(args.postgwas_config)
        except PostGWASInputError as exc:
            raise MissingReferenceError(f"post-GWAS config {args.postgwas_config}: {exc}") from exc
        postgwas_references += annotation_references
    study = yaml.safe_load(config.study_config_path.read_text(encoding="utf-8")) or {}
    policy = load_policy(args.policy)
    if args.allow_cloud:
        policy = type(policy).model_validate({**policy.model_dump(mode="python"), "allow_cloud": True,
                                              "cloud_approval_reference": args.approval_ref})
    inputs = SupervisorRunInputsV1(
        run_id=args.run_id,
        summary_statistics=artifact_ref(config.summary_path, artifact_id=config.run_id, role="summary_statistics"),
        build_metadata=(artifact_ref(config.metadata_path, artifact_id=f"{config.run_id}-metadata", role="build_metadata")
                        if config.metadata_path else None),
        build_gate_policy=config.gate_policy,
        grch37_reference=grch37, grch38_reference=grch38,
        harmonisation=HarmonisationInputsV1(
            mapping_path=config.mapping_path, study_config_path=config.study_config_path,
            qc_profile_path=config.qc_profile_path, reference_bundle_path=config.reference_bundle_path,
            references=[harmonisation], palindrome_eaf_rule=config.palindrome_eaf_rule),
        postgwas=PostGWASInputsV1(
            configuration={**postgwas_config, "plink_executable": str(env["GWAS_PLINK"]),
                           "reference_panel": {"path": str(panel_prefix), "genome_build": panel.genome_build,
                                               "ancestry": panel.metadata["ancestry"], "source": panel.metadata["source"],
                                               "reference_identifier": panel.reference_id}},
            references=postgwas_references),
        evidence_phenotype=str(study.get("phenotype_name") or config.run_id),
    )
    if args.provider == "baseline":
        provider = DeterministicBaselineProvider()
    else:
        digest = _ollama_digest(args.model) if transport is None else args.digest
        config_v1 = ProviderConfigV1.model_validate({"provider": "OLLAMA", "model": args.model, "expected_digest": digest})
        try:
            provider = OllamaProvider.connect(config_v1, **({"transport": transport} if transport else {}))
        except (ProviderConfigurationError, ProviderIdentityError) as exc:
            raise MissingReferenceError(f"Ollama model {args.model!r}: {exc}") from exc
    tools = SupervisorTools(
        build_resolver=GenomeBuildResolverAdapter(implementation_root=env["GWAS_BUILD_AGENT_ROOT"]),
        harmonisation=AuthoritativeHarmonisationAdapter(implementation_root=env["GWAS_HARMONISER_ROOT"],
                                                        python_executable=env["GWAS_HARMONISER_PYTHON"]),
        postgwas=AuthoritativePostGWASAdapter(implementation_root=env["GWAS_POSTGWAS_ROOT"],
                                              python_executable=env["GWAS_POSTGWAS_PYTHON"]),
        evidence=AuthoritativeEvidenceAdapter(implementation_root=env["GWAS_LITERATURE_ROOT"],
                                              python_executable=env["GWAS_LITERATURE_PYTHON"]),
        execution_modes=REAL,
    )
    return inputs, policy, provider, tools


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_config", type=Path)
    parser.add_argument("--provider", choices=["baseline", "ollama"], required=True)
    parser.add_argument("--model", help="Ollama model tag (required with --provider ollama)")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--results", type=Path, required=True, help="run store root")
    parser.add_argument("--allow-cloud", action="store_true")
    parser.add_argument("--approval-ref", help="recorded G14 approval reference (required with --allow-cloud)")
    parser.add_argument("--policy", type=Path, default=PRODUCTION_POLICY)
    parser.add_argument("--postgwas-config", type=Path, help="postgwas_run_config.v1 YAML (explicit annotation mode)")
    args = parser.parse_args(argv)
    if args.provider == "ollama" and not args.model:
        parser.error("--provider ollama requires --model")
    if args.provider == "baseline" and args.model:
        parser.error("--model is only valid with --provider ollama")
    if args.allow_cloud != bool(args.approval_ref):
        parser.error("--allow-cloud and --approval-ref must be given together")
    args.digest = None
    return args


def main(argv: list[str] | None = None, *, transport=None, digest: str | None = None) -> int:
    args = parse_args(argv)
    args.digest = digest
    try:
        inputs, policy, provider, tools = build_session(args, transport=transport)
    except MissingReferenceError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    supervisor = Supervisor.start(store=RunStore(args.results), inputs=inputs, policy=policy, provider=provider,
                                  tools=tools)
    result = supervisor.run()
    directory = supervisor.supervisor_dir
    finalized = (result.run_dir / ".finalized").exists()
    print(json.dumps({
        "run_id": result.run_id,
        "status": result.stage.value,
        "terminal_reason": result.terminal_reason.value if result.terminal_reason else None,
        "paused_for_review": result.pending_review.review_id if result.pending_review else None,
        "provider": provider.name, "model": provider.model, "endpoint": provider.endpoint.value,
        "policy": f"{policy.policy_id}@{policy.policy_version}",
        "final_report": str(directory / "final_report.html") if finalized else None,
        "final_report_json": str(directory / "final_report.json") if finalized else None,
        "run_manifest": str(directory / "run_manifest.json") if finalized else None,
        "decision_log": str(directory / "decisions.jsonl"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# ----------------------------------------------------------------------------
# What:    Synthetic end-to-end validation: prepare planted data, run the real tools with the baseline Supervisor, evaluate.
# Inputs:  stage (prepare | run | evaluate); optional --out, --run-id, --no-exclusion-cases; GWAS_* variables
# Outputs: run directory (default results/synthetic_validation/) with truth set, run outputs, evaluation report and SHA256SUMS
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""SYNTHETIC end-to-end validation: real deterministic tools + Phase 3 Supervisor (deterministic baseline).

SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA. This is orchestration and software validation
against a planted truth set; it is not biological validation.

Stages (each writes under --out, default results/synthetic_validation/):

  prepare   select real GRCh37 reference sites (harmoniser env, read-only), generate the synthetic input,
            write + hash the evaluation-only truth set BEFORE any tool runs, write synthetic post-GWAS
            references (LD panel, genes, precomputed VEP-format JSON).
  run       Supervisor with the REAL BuildResolverPort, HarmonisationPort, PostGWASPort and EvidencePort
            (live PubMed + Europe PMC) and the DeterministicBaselineProvider. The truth set is never an
            input to any tool or to the Supervisor.
  evaluate  compare harmoniser outputs with the truth set, draw deterministic plots, write the synthetic
            validation report (final_report.json/.md/.html) and the top-level SHA256SUMS.

Environment: GWAS_BUILD_AGENT_ROOT, GWAS_HARMONISER_ROOT, GWAS_HARMONISER_PYTHON,
GWAS_HARMONISATION_REFERENCE_ROOT, GWAS_POSTGWAS_ROOT, GWAS_POSTGWAS_PYTHON, GWAS_LITERATURE_ROOT,
GWAS_LITERATURE_PYTHON, GWAS_PLINK (and optionally GWAS_BUILD_REFERENCE_ROOT).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from gwas_agentic_ai.contracts.base import ReferenceIdentityV1  # noqa: E402
from gwas_agentic_ai.contracts.build import BuildConfidence  # noqa: E402
from gwas_agentic_ai.contracts.supervisor import ExecutionMode, ToolExecutionModesV1  # noqa: E402
from gwas_agentic_ai.llm.scripted import DeterministicBaselineProvider  # noqa: E402
from gwas_agentic_ai.orchestration.run_config import harmonisation_reference_identity  # noqa: E402
from gwas_agentic_ai.provenance.run_store import RunStore  # noqa: E402
from gwas_agentic_ai.supervisor import (  # noqa: E402
    HarmonisationInputsV1,
    PostGWASInputsV1,
    Supervisor,
    SupervisorRunInputsV1,
    SupervisorTools,
    load_policy,
)
from gwas_agentic_ai.supervisor.artifacts import artifact_ref  # noqa: E402
from gwas_agentic_ai.supervisor.hashing import file_sha256  # noqa: E402
from gwas_agentic_ai.synthetic import generator, references  # noqa: E402
from gwas_agentic_ai.tools.build_resolver import BuildGatePolicyV1, GenomeBuildResolverAdapter, load_build_references  # noqa: E402
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter  # noqa: E402
from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter  # noqa: E402
from gwas_agentic_ai.tools.postgwas.adapter import AuthoritativePostGWASAdapter  # noqa: E402

RUN_ID = "synthetic-validation-001"
PLANT_EXCLUSION_CASES = True
REAL = ToolExecutionModesV1(build_resolver=ExecutionMode.REAL, harmonisation=ExecutionMode.REAL,
                            postgwas=ExecutionMode.REAL, evidence=ExecutionMode.REAL)


def env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"environment variable {name} is required")
    return value


def build_reference_tables() -> tuple[Path, dict[str, str]]:
    """Resolve build-reference tables exactly like load_build_references: $GWAS_BUILD_REFERENCE_ROOT, then the
    registry's default_root (configs/build_references.yaml, or $GWAS_BUILD_REFERENCE_REGISTRY)."""
    registry_path = Path(os.environ.get("GWAS_BUILD_REFERENCE_REGISTRY") or ROOT / "configs" / "build_references.yaml")
    registry = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
    root = os.environ.get("GWAS_BUILD_REFERENCE_ROOT") or registry.get("default_root")
    if not root:
        raise SystemExit("no build-reference root: set GWAS_BUILD_REFERENCE_ROOT or the registry default_root")
    return Path(root), {build: entry["filename"] for build, entry in registry["references"].items()}


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prepare(out: Path) -> None:
    if out.exists():
        raise SystemExit(f"{out} already exists; synthetic validation directories are never overwritten")
    refs = out / "references"
    refs.mkdir(parents=True)
    (out / "README.txt").write_text(
        f"{generator.SYNTHETIC_LABEL}\nSynthetic GWAS validation run. truth/ is evaluation-only and is never "
        "given to any tool or to the Supervisor.\n", encoding="utf-8")
    build_root, tables = build_reference_tables()
    harm_refs = Path(env("GWAS_HARMONISATION_REFERENCE_ROOT"))
    subprocess.run(
        [env("GWAS_HARMONISER_PYTHON"), str(ROOT / "scripts/synthetic_validation/select_reference_sites.py"),
         "--grch37-table", str(build_root / tables["GRCh37"]),
         "--grch38-table", str(build_root / tables["GRCh38"]),
         "--fasta", str(harm_refs / "grch37/fasta/human_g1k_v37.fasta"),
         "--dbsnp", str(harm_refs / "grch37/dbsnp/GCF_000001405.25.gz"),
         "--out", str(refs / "sites.tsv")],
        check=True, timeout=3600,
    )
    sites = generator.load_sites(refs / "sites.tsv")
    config = generator.SyntheticConfig(plant_exclusion_cases=PLANT_EXCLUSION_CASES)
    dataset = generator.generate(sites, config)

    # Truth first: written and hashed before any scientific tool runs; evaluation-only location.
    truth_path = out / "truth" / "truth_set.tsv"
    generator.write_tsv(truth_path, dataset.truth, generator.TRUTH_COLUMNS)
    write_json(out / "truth" / "truth_manifest.json", {
        "label": generator.SYNTHETIC_LABEL, "purpose": "evaluation-only; never an input to any tool or the Supervisor",
        "truth_sha256": file_sha256(truth_path), "rows": len(dataset.truth),
        "written_at": datetime.now(UTC).isoformat(), "generator_version": generator.GENERATOR_VERSION,
        "seed": config.seed,
    })

    inputs = out / "input"
    generator.write_tsv(inputs / "synthetic_sumstats.tsv", dataset.rows, generator.INPUT_COLUMNS)
    (inputs / "mapping.yaml").write_text(generator.harmoniser_mapping_yaml(), encoding="utf-8")
    (inputs / "study.yaml").write_text(generator.study_yaml(config), encoding="utf-8")
    write_json(inputs / "generation_manifest.json", {
        **dataset.summary, "input_sha256": file_sha256(inputs / "synthetic_sumstats.tsv"),
        "sites_sha256": file_sha256(refs / "sites.tsv"),
        "truth_withheld": "truth/ is not referenced from this directory or from any tool input",
        **({} if PLANT_EXCLUSION_CASES else {"exclusion_cases_omitted": (
            "missing_se and invalid_pvalue rows were not planted: in synthetic run 001 "
            "(results/synthetic_validation/) GWASLab basic_check removed such rows and the authoritative "
            "harmoniser aborted with GWASLabStateError (row identity mismatch) instead of excluding them row "
            "by row; that run is retained, paused at REPEATED_TOOL_FAILURE review")}),
    })

    genes = references.synthetic_genes(sites)
    references.write_gene_reference(refs / "synthetic_genes_grch37.tsv", genes)
    references.write_vep_json(refs / "synthetic_vep_grch37.json", references.synthetic_vep(sites, genes))
    references.write_plink_panel(refs / "synthetic_ld_panel", sites, seed=config.seed + 1)
    write_json(refs / "synthetic_references_manifest.json", {
        "label": generator.SYNTHETIC_LABEL,
        "warning": "Synthetic LD panel, synthetic genes and VEP-format synthetic annotation; VEP was not executed.",
        "files": {name: file_sha256(refs / name) for name in (
            "synthetic_genes_grch37.tsv", "synthetic_vep_grch37.json", "synthetic_ld_panel.bed",
            "synthetic_ld_panel.bim", "synthetic_ld_panel.fam")},
        "panel_individuals": references.PANEL_INDIVIDUALS, "genes": len(genes),
    })
    print(json.dumps(dataset.summary, indent=2))


def _reference(path: Path, reference_id: str, role: str, metadata: dict) -> ReferenceIdentityV1:
    return ReferenceIdentityV1(reference_id=reference_id, name=f"SYNTHETIC {role}", version="synthetic-v1",
                               genome_build="GRCh37", artifacts=[artifact_ref(path, artifact_id=f"{reference_id}:{path.name}", role=role)],
                               metadata={"synthetic": True, **metadata})


def run(out: Path) -> None:
    refs = out / "references"
    panel = refs / "synthetic_ld_panel"
    panel_identity = ReferenceIdentityV1(
        reference_id="synthetic-ld-panel-grch37", name="SYNTHETIC LD panel (not real genotypes)",
        version="synthetic-v1", genome_build="GRCh37",
        artifacts=[artifact_ref(Path(f"{panel}{suffix}"), artifact_id=f"synthetic-ld-panel:{suffix}",
                                role=f"ld_reference{suffix}") for suffix in (".bed", ".bim", ".fam")],
        metadata={"ancestry": "SYNTHETIC", "synthetic": True},
    )
    genes = _reference(refs / "synthetic_genes_grch37.tsv", "synthetic-genes-grch37", "gene_reference", {})
    vep = _reference(refs / "synthetic_vep_grch37.json", "synthetic-vep-grch37", "vep_json", {"vep_executed": False})
    postgwas_config = {
        "genome_build": "GRCh37",
        "plink_executable": env("GWAS_PLINK"),
        "reference_panel": {"path": str(panel), "genome_build": "GRCh37", "ancestry": "SYNTHETIC",
                            "source": "SYNTHETIC validation panel (not real genotypes)",
                            "reference_identifier": panel_identity.reference_id},
        "clumping": {"p1": 5e-8, "p2": 1e-5, "r2": 0.1, "kb": 250},
        "annotation": {"genome_build": "GRCh37", "precomputed_json": str(refs / "synthetic_vep_grch37.json"),
                       "reference_id": vep.reference_id, "version": "synthetic-v1",
                       "gene_reference": str(refs / "synthetic_genes_grch37.tsv"),
                       "gene_reference_build": "GRCh37", "proximity_window": 250000},
    }
    harmoniser_root = Path(env("GWAS_HARMONISER_ROOT"))
    grch37, grch38 = load_build_references()
    inputs = SupervisorRunInputsV1(
        run_id=RUN_ID,
        summary_statistics=artifact_ref(out / "input" / "synthetic_sumstats.tsv", artifact_id="synthetic-sumstats",
                                        role="summary_statistics"),
        build_gate_policy=BuildGatePolicyV1(policy_id="dl-001-high-only", proceed_confidences=frozenset({BuildConfidence.HIGH})),
        grch37_reference=grch37, grch38_reference=grch38,
        harmonisation=HarmonisationInputsV1(
            mapping_path=out / "input" / "mapping.yaml", study_config_path=out / "input" / "study.yaml",
            qc_profile_path=harmoniser_root / "configs" / "default_qc_profile.yaml",
            reference_bundle_path=harmoniser_root / "reference_bundles" / "reference-bundle.anju.yaml",
            references=[harmonisation_reference_identity(
                ROOT / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml",
                Path(env("GWAS_HARMONISATION_REFERENCE_ROOT")), include_af=False)],
        ),
        postgwas=PostGWASInputsV1(configuration=postgwas_config, references=[panel_identity, genes, vep]),
        evidence_phenotype=generator.SyntheticConfig().phenotype,
    )
    tools = SupervisorTools(
        build_resolver=GenomeBuildResolverAdapter(implementation_root=env("GWAS_BUILD_AGENT_ROOT")),
        harmonisation=AuthoritativeHarmonisationAdapter(implementation_root=harmoniser_root,
                                                        python_executable=env("GWAS_HARMONISER_PYTHON")),
        postgwas=AuthoritativePostGWASAdapter(implementation_root=env("GWAS_POSTGWAS_ROOT"),
                                              python_executable=env("GWAS_POSTGWAS_PYTHON")),
        evidence=AuthoritativeEvidenceAdapter(implementation_root=env("GWAS_LITERATURE_ROOT"),
                                              python_executable=env("GWAS_LITERATURE_PYTHON")),
        execution_modes=REAL,
    )
    supervisor = Supervisor.start(store=RunStore(out / "store"), inputs=inputs, policy=load_policy(ROOT / "configs" / "supervisor_policy.yaml"),
                                  provider=DeterministicBaselineProvider(), tools=tools)
    result = supervisor.run()
    print(json.dumps({"stage": result.stage.value, "terminal_reason": result.terminal_reason.value if result.terminal_reason else None,
                      "run_dir": str(result.run_dir), "paused": result.paused}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=["prepare", "run", "evaluate"])
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "synthetic_validation")
    parser.add_argument("--run-id", default=RUN_ID)
    parser.add_argument("--no-exclusion-cases", action="store_true",
                        help="do not plant missing-SE / invalid-p rows (see generator.SyntheticConfig)")
    args = parser.parse_args()
    args.out = args.out.resolve()  # tools run with their own working directories: paths must be absolute
    globals()["RUN_ID"] = args.run_id
    globals()["PLANT_EXCLUSION_CASES"] = not args.no_exclusion_cases
    if args.stage == "prepare":
        prepare(args.out)
    elif args.stage == "run":
        run(args.out)
    else:
        from gwas_agentic_ai.synthetic.pipeline import evaluate_and_report

        evaluate_and_report(args.out, run_id=RUN_ID)


if __name__ == "__main__":
    main()

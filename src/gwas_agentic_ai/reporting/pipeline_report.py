"""Full pipeline report: built after a run, only from SHA256-verified artifacts.

`build_pipeline_report(run_dir, generated_at=..., ld_recheck=None)` reads a finalised run directory. Every run file
it opens must be listed in the run's SHA256SUMS and match it (`_RunFiles`); a file that is missing, unlisted or
changed raises PipelineReportError. Two external inputs are accepted, each verified by SHA256 and bound to the run:
the gene reference recorded in the post-GWAS result (biotypes) and an optional post-run LD recheck JSON
(`scripts/validation/validate_postgwas_positional.py`, bound by run_id and the analysis-ready SHA256).

Values are copied or counted from those artifacts. The derived values are: row counts by the hub's governed
`row_disposition` rule (cross-checked against the contracts, mismatch raises), λGC (median 1-df χ² from the H2
p-values divided by the χ² median), and merged loci, recomputed with the versioned locus_merge_policy and required to
equal the recheck's own. Figures are deterministic SVG from `reporting.plots`. No absolute path is copied into the
report; tool repositories are reduced to their names.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import re
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import NormalDist
from typing import Any

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionV1
from gwas_agentic_ai.contracts.evidence import EvidenceBundleV2
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.pipeline_report import PipelineReportV1
from gwas_agentic_ai.contracts.postgwas import PostGWASOperation, PostGWASResultV1
from gwas_agentic_ai.contracts.supervisor import SupervisorReportV1, SupervisorStateV1
from gwas_agentic_ai.supervisor.artifacts import file_uri_path, verify_artifact
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.hashing import file_sha256
from gwas_agentic_ai.supervisor.report import LITERATURE_STATEMENT, _proposed_by, _result_label, build_report
from gwas_agentic_ai.tools.harmonisation.analysis_ready import row_disposition

from . import plots
from .locus_merging import Lead, LeadPairLD, load_locus_merge_policy, merge_leads_by_ld

LD_RECHECK_SCHEMA = "postgwas_positional_validation.v1"
AI_INTERPRETATION = {
    "status": "NOT_IMPLEMENTED",
    "text": "AI interpretation — not implemented. No model-generated interpretation of these results is produced "
            "or shown. This section is reserved; any future content must cite only identifiers retrieved in this run "
            "and must not state genomic facts.",
}
_PMID = re.compile(r"^\d{1,9}$")
_PMCID = re.compile(r"^PMC\d{1,10}$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_KEY_VALUE_WARNING = re.compile(r"^[a-z0-9_]+=")
_NULL_CHI2_MEDIAN = NormalDist().inv_cdf(0.75) ** 2  # median of the 1-df χ² distribution


class PipelineReportError(RuntimeError):
    """A run file or external input is missing, unlisted, changed, unbound or inconsistent; no report is built."""


class _RunFiles:
    """Access to run files only after their SHA256 matches the run's SHA256SUMS."""

    def __init__(self, run_dir: Path) -> None:
        self.root = run_dir.resolve()
        sums = self.root / "SHA256SUMS"
        if not sums.is_file():
            raise PipelineReportError(f"run is not finalised (no SHA256SUMS): {self.root.name}")
        self.sums_sha256 = file_sha256(sums)
        self.expected: dict[str, str] = {}
        for line in sums.read_text(encoding="utf-8").splitlines():
            if line.strip():
                digest, relative = line.split("  ", 1)
                self.expected[relative] = digest
        self.consumed: dict[str, str] = {}

    def relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError as exc:
            raise PipelineReportError(f"{path.name} is outside the run directory") from exc

    def listed(self, relative: str) -> bool:
        return relative in self.expected

    def path(self, relative: str) -> Path:
        if relative not in self.expected:
            raise PipelineReportError(f"{relative} is not listed in SHA256SUMS")
        target = self.root / relative
        if relative not in self.consumed:
            if not target.is_file() or file_sha256(target) != self.expected[relative]:
                raise PipelineReportError(f"{relative} does not match SHA256SUMS")
            self.consumed[relative] = self.expected[relative]
        return target

    def artifact(self, ref: ArtifactRefV1) -> Path:
        relative = self.relative(file_uri_path(ref.uri))
        if self.expected.get(relative) != ref.sha256:
            raise PipelineReportError(f"artifact {ref.artifact_id} SHA256 differs from SHA256SUMS")
        return self.path(relative)

    def json(self, relative: str) -> Any:
        return json.loads(self.path(relative).read_text(encoding="utf-8"))


def _tsv(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    text = gzip.decompress(raw).decode("utf-8") if raw[:2] == b"\x1f\x8b" else raw.decode("utf-8")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def _role(state: SupervisorStateV1, role: str) -> ArtifactRefV1 | None:
    artifact_id = state.current_roles.get(role)
    return state.artifacts[artifact_id] if artifact_id else None


def _counts(values: list[str]) -> dict[str, int]:
    counter = Counter(values)
    return {key: counter[key] for key in sorted(counter, key=lambda k: (-counter[k], k))}


def _tokens(rows: list[dict[str, str]], column: str) -> dict[str, int]:
    return _counts([token for row in rows for token in (row.get(column) or "").split(";")
                    if token.strip() and token.strip() != "NA"])


def _label_width(labels: list[str]) -> int:
    return max(150, 7 * max((len(label) for label in labels), default=0) + 16)


def _headroom(values: list[int]) -> float:
    return max(values + [1]) * 1.15


def _finite(value: str, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise PipelineReportError(f"{label} is not numeric: {value!r}") from exc
    if not math.isfinite(number):
        raise PipelineReportError(f"{label} is not finite: {value!r}")
    return number


def _reference(identity: ReferenceIdentityV1) -> dict[str, Any]:
    return {"reference_id": identity.reference_id, "name": identity.name, "version": identity.version,
            "genome_build": identity.genome_build,
            "artifacts": [{"role": a.role, "sha256": a.sha256} for a in identity.artifacts]}


# -- sections -----------------------------------------------------------------------------------------------------

def _build(files: _RunFiles, state: SupervisorStateV1, figures: dict[str, str]) -> dict[str, Any]:
    ref = _role(state, "build_resolution")
    if ref is None:
        return {"available": False}
    resolution = BuildResolutionV1.model_validate_json(files.artifact(ref).read_text(encoding="utf-8"))
    diagnostics = resolution.diagnostics or {}
    for key in ("coordinate_validation", "coordinate_inference"):
        if isinstance(diagnostics.get(key), dict):
            diagnostics = diagnostics[key]
    keys = ("variants_sampled", "variants_evaluable", "match_mode", "grch37_matches", "grch38_matches",
            "grch37_match_rate", "grch38_match_rate", "match_rate_margin", "thresholds")
    coordinate = {key: diagnostics[key] for key in keys if key in diagnostics}
    sampling = diagnostics.get("sampling") or {}
    section = {
        "available": True, "status": resolution.status.value,
        "genome_build": resolution.genome_build.value if resolution.genome_build else None,
        "confidence": resolution.confidence.value, "gate_decision": resolution.gate_decision.value,
        "method": resolution.method,
        "evidence": [item.model_dump(mode="json", include={"source", "field", "observed_value", "normalized_build",
                                                           "strength"}) for item in resolution.evidence],
        "coordinate": coordinate,
        "sampling": {k: sampling[k] for k in ("method", "seed", "sample_size", "complete") if k in sampling},
        "warnings": list(resolution.warnings), "references": [_reference(r) for r in resolution.references],
    }
    if "grch37_match_rate" in coordinate and "grch38_match_rate" in coordinate:
        figures["build_rates"] = plots.horizontal_bars(
            ["GRCh37", "GRCh38"], [coordinate["grch37_match_rate"], coordinate["grch38_match_rate"]],
            title="Coordinate match rate by reference build", xlabel="match rate (matches / evaluable variants)",
            desc="grch37_match_rate and grch38_match_rate copied from the build-resolution contract", scale_max=1.15)
    return section


def _harmonisation(files: _RunFiles, state: SupervisorStateV1, figures: dict[str, str]
                   ) -> tuple[dict[str, Any], list[dict[str, str]], HarmonisationManifestV1 | None]:
    ref = _role(state, "harmonisation_manifest")
    if ref is None:
        return {"available": False}, [], None
    manifest = HarmonisationManifestV1.model_validate_json(files.artifact(ref).read_text(encoding="utf-8"))
    full, ready = manifest.canonical_output, manifest.analysis_ready_output
    h1_ref, h2_ref = _role(state, "full_harmonisation"), _role(state, "analysis_ready")
    if full is None or ready is None or h1_ref is None or h2_ref is None:
        return {"available": False, "status": manifest.status.value}, [], manifest
    h1 = _tsv(files.artifact(h1_ref))
    h2 = _tsv(files.artifact(h2_ref))
    disposition = Counter(row_disposition(row) for row in h1)
    expected = {"H1 rows": (len(h1), full.row_count), "H2 rows": (len(h2), ready.row_count),
                "PASS rows": (disposition.get("PASS", 0), ready.row_count),
                "REVIEW rows": (disposition.get("REVIEW", 0), full.review_rows),
                "EXCLUDED rows": (disposition.get("EXCLUDED", 0), full.excluded_rows)}
    for label, (counted, recorded) in expected.items():
        if counted != recorded:
            raise PipelineReportError(f"{label}: counted {counted} in the artifact, contract records {recorded}")
    transformations = [{"transformation": t.transformation.value, "rows_considered": t.rows_considered,
                        "rows_changed": t.rows_changed, "rows_failed": t.rows_failed} for t in manifest.transformations]
    columns = set(h1[0]) if h1 else set()
    section: dict[str, Any] = {
        "available": True, "status": manifest.status.value, "output_build": manifest.output_build.value,
        "h1_rows": len(h1), "h2_rows": len(h2),
        "dispositions": {key: disposition.get(key, 0) for key in ("PASS", "REVIEW", "EXCLUDED")},
        "transformations": transformations,
        "allele_transformation": _counts([r["allele_transformation"] for r in h1]) if "allele_transformation" in columns else None,
        "reference_alignment_status": _counts([r["reference_alignment_status"] for r in h1])
        if "reference_alignment_status" in columns else None,
        "review_buckets": _tokens(h1, "review_buckets") if "review_buckets" in columns else None,
        "qc_dropped_reasons": _tokens([r for r in h1 if row_disposition(r) != "PASS"], "qc_dropped_reason")
        if "qc_dropped_reason" in columns else None,
        "warnings": list(manifest.warnings),
    }
    swap = next((t["rows_changed"] for t in transformations if t["transformation"] == "ALLELE_SWAP"), None)
    if section["allele_transformation"] is not None and swap is not None:
        counted = section["allele_transformation"].get("ALLELE_SWAP", 0)
        if counted != swap:
            raise PipelineReportError(f"ALLELE_SWAP: manifest records {swap}, H1 allele_transformation has {counted}")
        section["allele_swap_cross_check"] = {"manifest": swap, "h1_column": counted, "equal": True}
    figures["disposition"] = plots.bar_chart(
        ["PASS", "REVIEW", "EXCLUDED"], [section["dispositions"][k] for k in ("PASS", "REVIEW", "EXCLUDED")],
        title="H1 row disposition (governed H1→H2 rule)", xlabel="Disposition",
        desc="all H1 rows; disposition by gwas_agentic_ai row_disposition", highlight=("REVIEW",))
    if transformations:
        figures["transformations"] = plots.horizontal_bars(
            [t["transformation"] for t in transformations], [t["rows_changed"] for t in transformations],
            title="Rows changed per transformation", xlabel="rows changed", desc="harmonisation manifest transformations",
            label_width=_label_width([t["transformation"] for t in transformations]),
            scale_max=_headroom([t["rows_changed"] for t in transformations]))
    for key, title in (("reference_alignment_status", "H1 reference-alignment status"),
                       ("qc_dropped_reasons", "Review/exclusion reasons (non-PASS H1 rows, qc_dropped_reason tokens)")):
        if section[key]:
            figures[key] = plots.horizontal_bars(list(section[key]), list(section[key].values()), title=title,
                                                 xlabel="rows", desc=f"counts of {key} in the H1 artifact",
                                                 label_width=_label_width(list(section[key])),
                                                 scale_max=_headroom(list(section[key].values())))
    return section, h2, manifest


def _qc(h2: list[dict[str, str]], figures: dict[str, str]) -> dict[str, Any]:
    if not h2:
        return {"available": False}
    pvalues, points, not_plotted = [], [], Counter()
    for row in h2:
        p = _finite(row["pvalue"], "H2 pvalue")
        if not 0 < p <= 1:
            raise PipelineReportError(f"H2 pvalue outside (0, 1]: {row['pvalue']!r}")
        pvalues.append(p)
        chromosome = row.get("chr", "")
        if chromosome.isdigit() and 1 <= int(chromosome) <= 22:
            points.append((int(chromosome), int(row["pos"]), p))
        else:
            not_plotted[chromosome] += 1
    chi2 = [NormalDist().inv_cdf(p / 2) ** 2 for p in pvalues]
    lambda_gc = statistics.median(chi2) / _NULL_CHI2_MEDIAN
    chromosomes = sorted({c for c, _, _ in points})
    rule = "all H2 analysis-ready rows; no further filtering"
    section: dict[str, Any] = {
        "available": True, "rows": len(h2), "chromosomes": [str(c) for c in chromosomes],
        "not_plotted_chromosomes": dict(sorted(not_plotted.items())),
        "lambda_gc": lambda_gc, "lambda_gc_method": "median(χ²₁ from p) / median of χ²₁ (0.4549); all H2 rows",
        "genome_wide_significant": sum(p < 5e-8 for p in pvalues), "min_p": min(pvalues),
    }
    manhattan = plots.regional_manhattan if len(chromosomes) == 1 else plots.manhattan
    figures["manhattan"] = manhattan(points, title="Manhattan plot (H2 analysis-ready rows)",
                                     desc=rule + "; lines at 5e-8 and 1e-5")
    figures["qq"] = plots.qq(pvalues, title=f"QQ plot (H2), λGC = {lambda_gc:.4f}", desc=rule)
    figures["pvalue_hist"] = plots.histogram(pvalues, bins=20, value_range=(0.0, 1.0),
                                             title="P-value distribution (H2)", xlabel="p-value", desc=rule + "; 20 bins")
    for column, key, label in (("beta", "beta", "BETA (harmonised orientation)"),
                               ("effect_allele_frequency", "eaf", "EAF (harmonised effect allele)")):
        if column not in h2[0]:
            section[key] = {"available": False, "reason": f"column {column} absent from H2"}
            continue
        values = [_finite(r[column], f"H2 {column}") for r in h2 if r[column] not in {"", "NA"}]
        section[key] = {"available": bool(values), "values": len(values), "missing": len(h2) - len(values)}
        if not values:
            continue
        if key == "beta":
            span = max(abs(v) for v in values) or 1.0
            value_range, bins = (-span, span), 40
        else:
            value_range, bins = (0.0, 1.0), 20
        figures[f"{key}_hist"] = plots.histogram(values, bins=bins, value_range=value_range,
                                                 title=f"{label} distribution (H2)", xlabel=column,
                                                 desc=f"{rule}; NA excluded ({len(h2) - len(values)}); {bins} bins")
    return section


def _gene_biotypes(result: PostGWASResultV1, external: list[dict[str, Any]]) -> dict[str, str] | None:
    refs = [(identity, a) for identity in result.annotation_references for a in identity.artifacts
            if a.role == "gene_reference"]
    if len(refs) != 1:
        return None
    identity, artifact = refs[0]
    try:
        path = verify_artifact(artifact)
    except SupervisorIntegrityError as exc:
        raise PipelineReportError(f"gene reference failed verification: {exc}") from exc
    external.append({"kind": "gene_reference", "reference_id": identity.reference_id, "sha256": artifact.sha256})
    rows = _tsv(path)
    if not rows or "biotype" not in rows[0]:
        return None
    return {row["gene_id"]: row["biotype"] for row in rows}


def _ld_recheck(path: Path, run_id: str, h2_sha256: str, leads: list[dict[str, Any]],
                external: list[dict[str, Any]]) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    sha = file_sha256(path)
    if data.get("schema_version") != LD_RECHECK_SCHEMA or data.get("run_id") != run_id:
        raise PipelineReportError("LD recheck is not a postgwas_positional_validation.v1 record for this run")
    if data.get("analysis_ready_sha256") != h2_sha256:
        raise PipelineReportError("LD recheck is bound to a different analysis-ready artifact")
    if {l["rsid"] for l in data["leads"]} != {l["rsid"] for l in leads}:
        raise PipelineReportError("LD recheck leads differ from the run's clump leads")
    check = data["checks"]["V2_leads_independent"]
    policy = load_locus_merge_policy()
    merged = merge_leads_by_ld(
        [Lead(l["locus_id"], l["rsid"], l["chromosome"], l["position"], float(l["h2_p"])) for l in leads],
        [LeadPairLD(p["snp_a"], p["snp_b"], p["r2"]) for p in check["pairs"]], policy)
    if json.loads(json.dumps(merged)) != data["merged_loci"]["loci"]:
        raise PipelineReportError("merged loci recomputed from the LD recheck differ from the recheck's own")
    r2 = {frozenset((p["snp_a"], p["snp_b"])): p["r2"] for p in check["pairs"]}
    order = [l["rsid"] for l in sorted(leads, key=lambda l: (l["chromosome"], l["position"]))]
    external.append({"kind": "ld_recheck", "reference_id": f"{LD_RECHECK_SCHEMA}:{run_id}", "sha256": sha})
    sensitivity = data.get("sensitivity")
    return {
        "available": True, "sha256": sha, "command": check["command"], "threshold_r2": check["threshold_r2"],
        "clump_kb": check.get("clump_kb"), "passed": check["passed"], "max_r2": check["max_r2"],
        "pairs_above": [{"rsid_a": p["snp_a"], "rsid_b": p["snp_b"], "r2": p["r2"], "distance_bp": p["distance_bp"],
                         "within_clump_kb": p["within_clump_kb"]} for p in check["pairs"] if p["r2"] >= check["threshold_r2"]],
        "matrix": {"order": order, "rows": [[1.0 if a == b else r2.get(frozenset((a, b))) for b in order] for a in order]},
        "merge_policy": f"{policy.policy_id}@{policy.policy_version}", "merge_threshold": policy.r2_threshold,
        "merged_loci": merged,
        "sensitivity": None if not sensitivity else {
            "label": sensitivity["label"], "clumping": sensitivity["clumping"],
            "postgwas_commit": sensitivity["postgwas_commit"],
            "leads": [{k: l[k] for k in ("rsid", "chromosome", "position", "p_value", "clump_size")}
                      for l in sensitivity["leads"]],
            "independence_passed": sensitivity["independence"]["passed"],
            "max_r2": sensitivity["independence"]["max_r2"],
            "merged_loci": len(sensitivity["merged_loci"]["loci"]),
        },
    }


def _postgwas(files: _RunFiles, state: SupervisorStateV1, h2: list[dict[str, str]], run_id: str,
              ld_recheck: Path | None, external: list[dict[str, Any]]) -> tuple[dict[str, Any], PostGWASResultV1 | None]:
    ref = _role(state, "postgwas_result")
    if ref is None:
        return {"available": False}, None
    result_path = files.artifact(ref)
    result = PostGWASResultV1.model_validate_json(result_path.read_text(encoding="utf-8"))
    base = result_path.parent / "postgwas"
    integration_rel = files.relative(base / "integration_manifest.json")
    integration = files.json(integration_rel) if files.listed(integration_rel) else {}
    clump_rel = files.relative(base / "scientific" / "clumping" / "clump_manifest.json")
    clump_manifest = files.json(clump_rel) if files.listed(clump_rel) else {}
    plink, plink_source = integration.get("plink_version"), "integration_manifest.json"
    if not plink and (clump_manifest.get("tool_versions") or {}).get("plink"):
        plink, plink_source = clump_manifest["tool_versions"]["plink"], "scientific/clumping/clump_manifest.json"
    if PostGWASOperation.VEP_ANNOTATION in result.operations_completed:
        vep = {"status": "RUN", "reason": None}
    else:
        vep = integration.get("vep") or {"status": "NOT RECORDED", "reason": "no VEP record in the post-GWAS manifest"}
    by_snp = {row["snp_id"]: row for row in h2}
    leads = []
    loci_ref = _role(state, "postgwas_loci")
    for row in _tsv(files.artifact(loci_ref)) if loci_ref else []:
        lead = by_snp.get(row["lead_variant"])
        if lead is None:
            raise PipelineReportError(f"lead {row['lead_variant']} is absent from the analysis-ready artifact")
        leads.append({"locus_id": row["locus_id"], "rsid": row["lead_variant"], "chromosome": row["chromosome"],
                      "position": int(row["position"]), "lead_p": row["lead_p"], "h2_p": lead["pvalue"],
                      "beta": lead.get("beta"), "se": lead.get("se"), "effect_allele": lead.get("effect_allele"),
                      "other_allele": lead.get("other_allele"), "clump_size": int(row["number_of_members"])})
    biotypes = _gene_biotypes(result, external)
    genes: dict[str, dict[str, dict[str, Any]]] = {}
    evidence_ref = _role(state, "gene_evidence")
    for row in _tsv(files.artifact(evidence_ref)) if evidence_ref else []:
        entry = genes.setdefault(row["locus_id"], {}).setdefault(row["gene_id"], {
            "gene_id": row["gene_id"], "gene_symbol": row["gene_symbol"],
            "biotype": (biotypes or {}).get(row["gene_id"], "not recorded"),
            "distance_bp": int(row["distance_bp"]), "methods": set()})
        entry["distance_bp"] = min(entry["distance_bp"], int(row["distance_bp"]))
        entry["methods"].add(row["mapping_method"])
    genes_per_locus = {
        locus: [{**g, "methods": sorted(g["methods"])} for g in
                sorted(entries.values(), key=lambda g: (g["biotype"] != "protein_coding", g["distance_bp"], g["gene_symbol"]))]
        for locus, entries in sorted(genes.items())}
    ranking_ref = _role(state, "gene_ranking")
    ranking = [{"rank": int(r["rank"]), "gene_symbol": r["gene_symbol"], "gene_id": r["gene_id"],
                "evidence_tier": r.get("evidence_tier"), "biotype": (biotypes or {}).get(r["gene_id"], "not recorded")}
               for r in (_tsv(files.artifact(ranking_ref)) if ranking_ref else [])]
    h2_ref = _role(state, "analysis_ready")
    ld = (_ld_recheck(ld_recheck, run_id, h2_ref.sha256, leads, external) if ld_recheck and leads and h2_ref
          else {"available": False, "reason": "no LD recheck artifact supplied" if not ld_recheck else "no loci"})
    return {
        "available": True, "status": result.status.value, "genome_build": result.genome_build.value,
        "ancestry": result.ancestry,
        "ld_reference_panel": result.ld_reference_panel.reference_id if result.ld_reference_panel else None,
        "operations_completed": [op.value for op in result.operations_completed],
        "clumping": integration.get("plink_parameters"), "plink_version": plink, "plink_version_source": plink_source,
        "gene_mapping": {k: v for k, v in (integration.get("gene_mapping") or {}).items() if k != "gene_reference"},
        "vep": vep, "leads": leads, "genes_per_locus": genes_per_locus, "gene_ranking": ranking,
        "biotypes_available": biotypes is not None, "ld": ld,
        "warnings": list(result.warnings), "limitations": list(result.limitations),
    }, result


def _literature(files: _RunFiles, state: SupervisorStateV1, supervisor: SupervisorReportV1, postgwas: dict[str, Any]
                ) -> tuple[dict[str, Any], EvidenceBundleV2 | None]:
    lit = supervisor.literature_retrieval
    ranked_biotype = {r["gene_symbol"]: r["biotype"] for r in postgwas.get("gene_ranking") or []}
    preference = lit.get("biotype_preference")
    reason = (f"{preference['basis']}: {preference['reason']}" if preference else
              f"policy {lit.get('selection_policy')}: top {lit.get('top_n')} genes by post-GWAS tool rank; "
              "no biotype preference recorded" if lit.get("selection_policy") else None)
    section: dict[str, Any] = {"selection_policy": lit.get("selection_policy"), "top_n": lit.get("top_n"),
                               "selection_reason": reason,
                               "selected_targets": [
                                   {**t, "biotype": t.get("biotype") or ranked_biotype.get(t.get("gene"), "not recorded"),
                                    "biotype_source": "selection record" if t.get("biotype") else "gene reference join"}
                                   for t in lit.get("selected_targets") or []],
                               "statement": LITERATURE_STATEMENT, "retrieved": False, "papers": [], "queries": []}
    ref = _role(state, "evidence_bundle")
    if ref is None:
        return section, None
    bundle = EvidenceBundleV2.model_validate_json(files.artifact(ref).read_text(encoding="utf-8"))
    targets_of: dict[str, set[str]] = {}
    for query in bundle.query_records:
        for identifier in query.result_identifiers:
            targets_of.setdefault(identifier, set()).add(query.target_id.removeprefix("gene-"))
    papers = []
    for item in sorted(bundle.evidence_items, key=lambda i: i.evidence_id):
        keys = {item.evidence_id, item.source_identifier, item.pmid, f"pmid:{item.pmid}" if item.pmid else None}
        pmid = item.pmid if item.pmid and _PMID.fullmatch(item.pmid) else None
        pmcid = item.pmcid if item.pmcid and _PMCID.fullmatch(item.pmcid) else None
        doi = item.doi if item.doi and _DOI.fullmatch(item.doi) else None
        papers.append({
            "evidence_id": item.evidence_id, "pmid": pmid, "pmcid": pmcid, "doi": doi, "title": item.title,
            "year": item.publication_year, "sources": sorted(s.value for s in item.sources),
            "targets": sorted(set().union(*(targets_of.get(k, set()) for k in keys if k))),
            "links": {k: v for k, v in (("PubMed", f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None),
                                        ("Europe PMC", f"https://europepmc.org/article/MED/{pmid}" if pmid else None),
                                        ("DOI", f"https://doi.org/{doi}" if doi else None)) if v},
        })
    section.update(
        retrieved=True, papers=papers, unique_items=len(papers),
        queries=[{"target": q.target_id.removeprefix("gene-"), "source": q.source.value, "query": q.original_query,
                  "results": len(q.result_identifiers), "error": q.error} for q in bundle.query_records],
        warnings=list(bundle.warnings))
    return section, bundle


def _decisions(files: _RunFiles, run_id: str) -> list[dict[str, Any]]:
    records = verify_decision_log(files.path("supervisor/decisions.jsonl"), run_id=run_id)
    rows = []
    for r in records:
        call = r.provider_call
        attempts = call.attempts if call else []
        tokens_in = [a.input_tokens for a in attempts]
        tokens_out = [a.output_tokens for a in attempts]
        observation = r.observation
        rows.append({
            "sequence": r.sequence, "step": r.step, "decision_kind": r.decision_kind.value,
            "proposed_by": _proposed_by(r), "action": r.action.action.value if r.action else None,
            "guardrail": r.guardrail.verdict.value if r.guardrail else None,
            "rule_id": r.guardrail.rule_id if r.guardrail else None, "result": _result_label(r),
            "attempts": len(attempts),
            "llm_latency_ms": sum(a.latency_ms for a in attempts) if attempts else None,
            "input_tokens": sum(tokens_in) if attempts and None not in tokens_in else None,
            "output_tokens": sum(tokens_out) if attempts and None not in tokens_out else None,
            "model": call.model if call else None,
            "model_digests": sorted({str(a.provider_metadata["digest"]) for a in attempts
                                     if a.provider_metadata.get("digest")}),
            "tool": observation.tool.name if observation and observation.tool else None,
            "tool_seconds": (observation.finished_at - observation.started_at).total_seconds() if observation else None,
        })
    return rows


def _provenance(files: _RunFiles, state: SupervisorStateV1, build: dict[str, Any],
                manifest: HarmonisationManifestV1 | None, result: PostGWASResultV1 | None,
                decisions: list[dict[str, Any]], external: list[dict[str, Any]]) -> dict[str, Any]:
    run_manifest = files.json("supervisor/run_manifest.json") if files.listed("supervisor/run_manifest.json") else {}
    references: dict[str, dict[str, Any]] = {}
    for item in build.get("references") or []:
        references.setdefault(item["reference_id"], item)
    for identity in [*(manifest.references if manifest else []),
                     *([result.ld_reference_panel] if result and result.ld_reference_panel else []),
                     *(result.annotation_references if result else [])]:
        references.setdefault(identity.reference_id, _reference(identity))
    summary = _role(state, "summary_statistics")
    return {
        "run_manifest_schema": run_manifest.get("schema_version"),
        "input": {"artifact_id": summary.artifact_id, "sha256": summary.sha256, "size_bytes": summary.size_bytes,
                  "filename": file_uri_path(summary.uri).name} if summary else None,
        "tools": [{"name": t["name"], "version": t.get("version"), "git_commit": t.get("git_commit"),
                   "repository": Path(t["repository"]).name if t.get("repository") else None}
                  for t in run_manifest.get("tools") or []],
        "models": [{**{k: m.get(k) for k in ("provider", "model", "endpoint_classification", "prompt_version", "parameters")},
                    "digests": sorted({d for row in decisions if row["model"] == m.get("model") for d in row["model_digests"]})}
                   for m in run_manifest.get("models") or []],
        "git_repositories": [{k: g.get(k) for k in ("repository", "commit", "dirty")}
                             for g in run_manifest.get("git_repositories") or []],
        "machine": run_manifest.get("machine"),
        "created_at": run_manifest.get("created_at"), "completed_at": run_manifest.get("completed_at"),
        "references": [references[key] for key in sorted(references)],
        "checksums": {"sha256sums_sha256": files.sums_sha256, "files_listed": len(files.expected),
                      "files_consumed": [{"path": p, "sha256": files.consumed[p]} for p in sorted(files.consumed)]},
        "external_inputs": sorted(external, key=lambda x: (x["kind"], x["reference_id"])),
    }


def _limitations(supervisor: SupervisorReportV1, manifest: HarmonisationManifestV1 | None,
                 postgwas: dict[str, Any], qc: dict[str, Any], literature: dict[str, Any]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []

    def add(source: str, text: str) -> None:
        if text and all(item["text"] != text for item in items):
            items.append({"source": source, "text": text})

    for text in supervisor.limitations:
        add("Supervisor", text)
    for text in (manifest.warnings if manifest else []):
        if not _KEY_VALUE_WARNING.match(text):
            add("Harmonisation", text)
    for text in [*postgwas.get("limitations", []), *postgwas.get("warnings", [])]:
        add("Post-GWAS", text)
    vep = postgwas.get("vep") or {}
    if postgwas.get("available") and vep.get("status") != "RUN":
        add("Post-GWAS", f"VEP {vep.get('status')}: {vep.get('reason')}. Genes are positional candidates only.")
    ld = postgwas.get("ld") or {}
    if ld.get("available"):
        add("Post-GWAS", "Lead r2 values come from a post-run plink --r2 recheck in the registered LD panel; they are "
                         "ancestry- and panel-dependent. Merged loci are a reporting step; primary clumping is unchanged.")
        if ld.get("sensitivity"):
            add("Post-GWAS", "The wider-window clumping is a post-hoc sensitivity analysis, not the primary result.")
    elif postgwas.get("leads"):
        add("Post-GWAS", "No LD recheck artifact was supplied; lead independence beyond the clump window is not assessed.")
    if qc.get("available") and len(qc["chromosomes"]) < 22:
        add("QC", f"λGC is computed on the {qc['rows']} H2 rows of this input (chromosomes "
                  f"{', '.join(qc['chromosomes'])}); for a regional extract it is not a genome-wide inflation estimate.")
    add("Literature", literature["statement"])
    for text in literature.get("warnings", []):
        add("Literature", text)
    return items


def build_pipeline_report(run_dir: str | Path, *, generated_at: datetime, ld_recheck: str | Path | None = None
                          ) -> tuple[PipelineReportV1, dict[str, str]]:
    """Return (report, figures: name -> SVG) for a finalised run; raise PipelineReportError on any integrity issue."""
    files = _RunFiles(Path(run_dir))
    state = SupervisorStateV1.model_validate_json(files.path("supervisor/state.json").read_text(encoding="utf-8"))
    for ref in state.artifacts.values():  # every in-run artifact must match SHA256SUMS before anything is read
        if file_uri_path(ref.uri).resolve().is_relative_to(files.root):
            files.artifact(ref)
    try:
        supervisor = build_report(state, kind="FINAL", generated_at=generated_at, run_dir=files.root)
    except SupervisorIntegrityError as exc:
        raise PipelineReportError(f"Supervisor report could not be built: {exc}") from exc
    if supervisor.artifact_verification["failed"]:
        raise PipelineReportError(f"state artifacts failed verification: {supervisor.artifact_verification['failed']}")
    figures: dict[str, str] = {}
    external: list[dict[str, Any]] = []
    build = _build(files, state, figures)
    harmonisation, h2, manifest = _harmonisation(files, state, figures)
    qc = _qc(h2, figures)
    postgwas, result = _postgwas(files, state, h2, state.run_id, Path(ld_recheck) if ld_recheck else None, external)
    literature, _ = _literature(files, state, supervisor, postgwas)
    decisions = _decisions(files, state.run_id)
    provenance = _provenance(files, state, build, manifest, result, decisions, external)
    ld = postgwas.get("ld") or {}
    summary = {
        "rows_in": harmonisation.get("h1_rows"), "rows_out": harmonisation.get("h2_rows"),
        "allele_swaps": next((t["rows_changed"] for t in harmonisation.get("transformations", [])
                              if t["transformation"] == "ALLELE_SWAP"), None),
        "review_rows": (harmonisation.get("dispositions") or {}).get("REVIEW"),
        "excluded_rows": (harmonisation.get("dispositions") or {}).get("EXCLUDED"),
        "loci": len(postgwas.get("leads") or []) if postgwas.get("available") else None,
        "merged_loci": len(ld["merged_loci"]) if ld.get("available") else None,
        "genes": len(postgwas.get("gene_ranking") or []) if postgwas.get("available") else None,
        "papers": literature.get("unique_items") if literature["retrieved"] else None,
        "human_reviews": supervisor.human_review["events"],
    }
    report = PipelineReportV1(
        run_id=state.run_id, generated_at=generated_at, supervisor_report=supervisor, summary=summary, build=build,
        harmonisation=harmonisation, qc=qc, postgwas=postgwas, literature=literature, decisions=decisions,
        provenance=provenance, limitations=_limitations(supervisor, manifest, postgwas, qc, literature),
        ai_interpretation=dict(AI_INTERPRETATION))
    return report, figures

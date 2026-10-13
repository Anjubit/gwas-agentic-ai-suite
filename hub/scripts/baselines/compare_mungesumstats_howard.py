#!/usr/bin/env python3
# ----------------------------------------------------------------------------
# What:    Compare the MungeSumstats Howard outputs with the harmoniser H2 (descriptive).
# Inputs:  --input (or GWAS_BUILD_HOWARD_INPUT), --ours-dir (or GWAS_MSS_OURS_DIR), --baseline-dir; checks input and H2 SHA256
# Outputs: comparison_summary.json, row accounting and per-run cross-tab/disagreement TSVs in --baseline-dir
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Compare Howard 2019 MungeSumstats outputs with the existing harmoniser H2."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path


EXPECTED_INPUT_SHA256 = "ae0e96fa7fc0791b59e1f2dc46463ab56702b793ec11ff74f572d3ee6d386ad2"
EXPECTED_H2_SHA256 = "423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d"
COMPLEMENT = {"A": "T", "T": "A", "C": "G", "G": "C"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_text(path: Path):
    return gzip.open(path, "rt", newline="") if path.suffix == ".gz" else path.open("r", newline="")


def read_tsv(path: Path) -> list[dict[str, str]]:
    with open_text(path) as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_tsv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def clean(value: str | None) -> str:
    if value is None or value in {"", "NA", "NaN", "nan", "."}:
        return ""
    return value


def number(value: str | None) -> float | None:
    value = clean(value)
    return None if not value else float(value)


def same_sign(left: float | None, right: float | None) -> bool | None:
    if left is None or right is None:
        return None
    return (left > 0) - (left < 0) == (right > 0) - (right < 0)


def allele_relation(ours_ea: str, ours_oa: str, mss_ea: str, mss_oa: str) -> tuple[str, int | None]:
    if (ours_ea, ours_oa) == (mss_ea, mss_oa):
        return "exact", 1
    if (ours_ea, ours_oa) == (mss_oa, mss_ea):
        return "swapped", -1
    if mss_ea in COMPLEMENT and mss_oa in COMPLEMENT:
        complemented = (COMPLEMENT[mss_ea], COMPLEMENT[mss_oa])
        if (ours_ea, ours_oa) == complemented:
            return "strand_complement", 1
        if (ours_ea, ours_oa) == tuple(reversed(complemented)):
            return "strand_complement_swapped", -1
    return "discordant", None


def log_keys(rows: list[dict[str, str]], by_position: dict[tuple[str, str], str]) -> set[str]:
    keys: set[str] = set()
    input_ids = set(by_position.values())
    for row in rows:
        snp = clean(row.get("SNP"))
        if not snp or snp not in input_ids:
            snp = by_position[(row["CHR"], row["BP"])]
        keys.add(snp)
    return keys


def mss_dispositions(
    input_ids: set[str],
    by_position: dict[tuple[str, str], str],
    output_path: Path,
    log_dir: Path,
    strand_filter: bool,
) -> tuple[dict[str, str], dict[str, set[str]], list[dict[str, str]]]:
    output = read_tsv(output_path)
    input_ids_by_value = set(by_position.values())
    for row in output:
        row["_input_snp"] = (
            row["SNP"] if row["SNP"] in input_ids_by_value else by_position[(row["CHR"], row["BP"])]
        )
    groups: dict[str, set[str]] = {
        "unresolved_or_malformed_rsid": log_keys(read_tsv(log_dir / "snp_not_found_from_chr_bp.tsv"), by_position),
        "alleles_do_not_match_reference": log_keys(read_tsv(log_dir / "alleles_dont_match_ref_gen.tsv"), by_position),
        "non_biallelic_in_dbsnp155": log_keys(read_tsv(log_dir / "snp_bi_allelic.tsv"), by_position),
        "PASS": {row["_input_snp"] for row in output},
    }
    if strand_filter:
        groups["strand_ambiguous"] = log_keys(read_tsv(log_dir / "snp_strand_ambiguous.tsv"), by_position)

    all_seen: set[str] = set()
    disposition: dict[str, str] = {}
    for reason, ids in groups.items():
        overlap = all_seen & ids
        if overlap:
            raise AssertionError(f"MSS disposition overlap for {reason}: {sorted(overlap)[:5]}")
        unknown = ids - input_ids
        if unknown:
            raise AssertionError(f"MSS disposition has IDs absent from input for {reason}: {sorted(unknown)[:5]}")
        for snp in ids:
            disposition[snp] = reason
        all_seen |= ids
    missing = input_ids - all_seen
    extra = all_seen - input_ids
    if missing or extra or len(disposition) != 10_000:
        raise AssertionError(f"MSS conservation failed: missing={len(missing)} extra={len(extra)} total={len(disposition)}")
    return disposition, groups, output


def reason_label(row: dict[str, str], in_h2: bool) -> str:
    if in_h2:
        return "PASS"
    buckets = clean(row.get("review_buckets"))
    if buckets:
        parts = sorted(part.strip() for part in buckets.replace(";", ",").split(",") if part.strip())
        return "+".join(parts)
    dropped = clean(row.get("qc_dropped_reason"))
    return dropped or clean(row.get("qc_status")) or "REVIEW_unspecified"


def shared_metrics(ours_rows: dict[str, dict[str, str]], mss_output: list[dict[str, str]]) -> tuple[dict[str, object], list[dict[str, object]]]:
    relations: Counter[str] = Counter()
    sign_agree = 0
    sign_compared = 0
    beta_abs_diffs: list[float] = []
    eaf_diffs: list[float] = []
    p_diffs: list[float] = []
    opposite_effect_eaf_diffs: list[float] = []
    opposite_effect_beta_sign_agree = 0
    opposite_effect_beta_sign_compared = 0
    beta_value_relations: Counter[str] = Counter()
    eaf_value_relations: Counter[str] = Counter()
    n_cases_agree = 0
    n_controls_agree = 0
    total_n_sum_agree = 0
    neff_formula_agree = 0
    sample_pairs: set[tuple[str, str]] = set()
    discrepancies: list[dict[str, object]] = []

    for mss in mss_output:
        snp = mss["_input_snp"]
        ours = ours_rows.get(snp)
        if ours is None:
            continue
        relation, orientation = allele_relation(
            ours["effect_allele"].upper(), ours["other_allele"].upper(), mss["A2"].upper(), mss["A1"].upper()
        )
        relations[relation] += 1
        ours_beta = number(ours.get("beta"))
        mss_beta = number(mss.get("BETA"))
        oriented_beta = None if mss_beta is None or orientation is None else orientation * mss_beta
        sign_match = same_sign(ours_beta, oriented_beta)
        if sign_match is not None:
            sign_compared += 1
            sign_agree += int(sign_match)
        opposite_sign_match = same_sign(ours_beta, None if mss_beta is None else -mss_beta)
        if opposite_sign_match is not None:
            opposite_effect_beta_sign_compared += 1
            opposite_effect_beta_sign_agree += int(opposite_sign_match)
        beta_abs_diff = None if ours_beta is None or mss_beta is None else abs(abs(ours_beta) - abs(mss_beta))
        if beta_abs_diff is not None:
            beta_abs_diffs.append(beta_abs_diff)
        if ours_beta is None or mss_beta is None:
            beta_value_relations["missing"] += 1
        elif abs(ours_beta - mss_beta) <= 1e-12 and abs(ours_beta + mss_beta) <= 1e-12:
            beta_value_relations["both_zero"] += 1
        elif abs(ours_beta - mss_beta) <= 1e-12:
            beta_value_relations["same"] += 1
        elif abs(ours_beta + mss_beta) <= 1e-12:
            beta_value_relations["negated"] += 1
        else:
            beta_value_relations["other"] += 1

        ours_eaf = number(ours.get("effect_allele_frequency"))
        mss_eaf = number(mss.get("FRQ"))
        oriented_eaf = None if mss_eaf is None or orientation is None else (mss_eaf if orientation == 1 else 1.0 - mss_eaf)
        eaf_diff = None if ours_eaf is None or oriented_eaf is None else abs(ours_eaf - oriented_eaf)
        if eaf_diff is not None:
            eaf_diffs.append(eaf_diff)
        if ours_eaf is not None and mss_eaf is not None:
            opposite_effect_eaf_diffs.append(abs(ours_eaf - (1.0 - mss_eaf)))
        if ours_eaf is None or mss_eaf is None:
            eaf_value_relations["missing"] += 1
        else:
            same = abs(ours_eaf - mss_eaf) <= 1e-6
            complement = abs(ours_eaf - (1.0 - mss_eaf)) <= 1e-6
            if same and complement:
                eaf_value_relations["same_and_complement_at_0.5"] += 1
            elif same:
                eaf_value_relations["same"] += 1
            elif complement:
                eaf_value_relations["complement"] += 1
            else:
                eaf_value_relations["other"] += 1

        ours_p = number(ours.get("pvalue"))
        mss_p = number(mss.get("P"))
        p_diff = None if ours_p is None or mss_p is None else abs(ours_p - mss_p)
        if p_diff is not None:
            p_diffs.append(p_diff)

        cases_match = clean(ours.get("n_cases")) == clean(mss.get("N_CAS"))
        controls_match = clean(ours.get("n_controls")) == clean(mss.get("N_CON"))
        n_cases_agree += int(cases_match)
        n_controls_agree += int(controls_match)
        sample_pairs.add((clean(mss.get("N_CAS")), clean(mss.get("N_CON"))))
        n_cases = number(ours.get("n_cases"))
        n_controls = number(ours.get("n_controls"))
        total_n = number(ours.get("total_n"))
        neff = number(ours.get("neff"))
        if n_cases is not None and n_controls is not None:
            total_n_sum_agree += int(total_n is not None and abs(total_n - (n_cases + n_controls)) <= 1e-6)
            expected_neff = 4.0 * n_cases * n_controls / (n_cases + n_controls)
            neff_formula_agree += int(neff is not None and abs(neff - expected_neff) <= 1e-6)

        if (
            relation == "discordant"
            or sign_match is False
            or (beta_abs_diff is not None and beta_abs_diff > 1e-12)
            or (eaf_diff is not None and eaf_diff > 1e-6)
            or (p_diff is not None and p_diff > 1e-12)
            or not cases_match
            or not controls_match
        ):
            discrepancies.append({
                "SNP": snp,
                "mss_snp": mss.get("SNP", ""),
                "allele_relation": relation,
                "ours_effect_allele": ours.get("effect_allele", ""),
                "ours_other_allele": ours.get("other_allele", ""),
                "mss_effect_allele_A2": mss.get("A2", ""),
                "mss_other_allele_A1": mss.get("A1", ""),
                "ours_beta": ours.get("beta", ""),
                "mss_beta": mss.get("BETA", ""),
                "oriented_mss_beta": "" if oriented_beta is None else format(oriented_beta, ".17g"),
                "abs_beta_magnitude_diff": "" if beta_abs_diff is None else format(beta_abs_diff, ".17g"),
                "ours_eaf": ours.get("effect_allele_frequency", ""),
                "oriented_mss_eaf": "" if oriented_eaf is None else format(oriented_eaf, ".17g"),
                "eaf_abs_diff": "" if eaf_diff is None else format(eaf_diff, ".17g"),
                "ours_p": ours.get("pvalue", ""),
                "mss_p": mss.get("P", ""),
                "p_abs_diff": "" if p_diff is None else format(p_diff, ".17g"),
                "n_cases_match": cases_match,
                "n_controls_match": controls_match,
            })

    shared = sum(relations.values())
    metrics: dict[str, object] = {
        "shared": shared,
        "allele_relation_counts": dict(sorted(relations.items())),
        "effect_allele_equivalent_count": shared - relations["discordant"],
        "oriented_beta_sign_compared": sign_compared,
        "oriented_beta_sign_agree": sign_agree,
        "opposite_effect_reorientation_beta_sign_compared": opposite_effect_beta_sign_compared,
        "opposite_effect_reorientation_beta_sign_agree": opposite_effect_beta_sign_agree,
        "beta_value_relation_counts": dict(sorted(beta_value_relations.items())),
        "abs_beta_magnitude_diff_gt_1e-12": sum(value > 1e-12 for value in beta_abs_diffs),
        "abs_beta_magnitude_diff_max": max(beta_abs_diffs, default=None),
        "abs_beta_magnitude_diff_mean": (sum(beta_abs_diffs) / len(beta_abs_diffs)) if beta_abs_diffs else None,
        "eaf_compared": len(eaf_diffs),
        "eaf_diff_gt_1e-6": sum(value > 1e-6 for value in eaf_diffs),
        "eaf_diff_max": max(eaf_diffs, default=None),
        "eaf_value_relation_counts": dict(sorted(eaf_value_relations.items())),
        "opposite_effect_reorientation_eaf_diff_gt_1e-6": sum(value > 1e-6 for value in opposite_effect_eaf_diffs),
        "opposite_effect_reorientation_eaf_diff_max": max(opposite_effect_eaf_diffs, default=None),
        "p_compared": len(p_diffs),
        "p_diff_gt_1e-12": sum(value > 1e-12 for value in p_diffs),
        "p_diff_max": max(p_diffs, default=None),
        "n_cases_agree": n_cases_agree,
        "n_controls_agree": n_controls_agree,
        "distinct_case_control_pairs": len(sample_pairs),
        "mss_columns_include_total_n": bool(mss_output and "N" in mss_output[0]),
        "mss_columns_include_neff": bool(mss_output and "NEFF" in mss_output[0]),
        "ours_total_n_equals_cases_plus_controls": total_n_sum_agree,
        "ours_neff_matches_case_control_formula": neff_formula_agree,
        "discrepancy_rows": len(discrepancies),
    }
    return metrics, discrepancies


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value) if value else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=_env_path("GWAS_BUILD_HOWARD_INPUT"))
    parser.add_argument("--ours-dir", type=Path, default=_env_path("GWAS_MSS_OURS_DIR"))
    parser.add_argument("--baseline-dir", type=Path, default=Path("results/baselines"))
    args = parser.parse_args()
    if args.input is None:
        parser.error("--input not given and GWAS_BUILD_HOWARD_INPUT is not set")
    if args.ours_dir is None:
        parser.error("--ours-dir not given and GWAS_MSS_OURS_DIR is not set")

    prefix = "howard2019-10k-2026-10-07-postgwas-positional-canonical-grch37-a1"
    h1_path = args.ours_dir / f"{prefix}.harmonized.tsv.gz"
    h2_path = args.ours_dir / f"{prefix}.analysis_ready.tsv.gz"
    if sha256(args.input) != EXPECTED_INPUT_SHA256:
        raise AssertionError("Input SHA256 mismatch")
    if sha256(h2_path) != EXPECTED_H2_SHA256:
        raise AssertionError("H2 SHA256 mismatch")

    inputs = read_tsv(args.input)
    if len(inputs) != 10_000 or len({row["SNP"] for row in inputs}) != 10_000:
        raise AssertionError("Expected 10,000 input rows with unique SNP identifiers")
    input_ids = {row["SNP"] for row in inputs}
    by_position = {(row["CHR"], row["BP"]): row["SNP"] for row in inputs}
    if len(by_position) != 10_000:
        raise AssertionError("Input chromosome/position keys are not unique")

    h1 = read_tsv(h1_path)
    h2 = read_tsv(h2_path)
    h1_by_input = {row["original_identifier"]: row for row in h1}
    h2_ids = {row["original_identifier"] for row in h2}
    if len(h1) != 10_000 or set(h1_by_input) != input_ids or len(h2_ids) != 8_378:
        raise AssertionError("Harmoniser H1/H2 conservation failed")
    ours_h2_by_input = {row["original_identifier"]: row for row in h2}
    review_sets: dict[str, set[str]] = {}
    for review_path in sorted(args.ours_dir.glob(f"{prefix}.review.*.tsv.gz")):
        reason = review_path.name.split(".review.", 1)[1].removesuffix(".tsv.gz")
        review_sets[reason] = {row["original_identifier"] for row in read_tsv(review_path)}
    review_union = set().union(*review_sets.values()) if review_sets else set()
    if review_union != input_ids - h2_ids:
        raise AssertionError("Harmoniser review artifacts do not conserve the H1 minus H2 set")
    review_combinations = Counter(
        "+".join(sorted(reason for reason, ids in review_sets.items() if snp in ids))
        for snp in review_union
    )
    ours_reason = {
        snp: (
            "PASS"
            if snp in h2_ids
            else "+".join(sorted(reason for reason, ids in review_sets.items() if snp in ids))
        )
        for snp in input_ids
    }

    configurations = {
        "a": (False, args.baseline_dir / "howard_mss_strand_ambig_false.tsv", args.baseline_dir / "howard_mss_strand_ambig_false_logs"),
        "b": (True, args.baseline_dir / "howard_mss_strand_ambig_true.tsv", args.baseline_dir / "howard_mss_strand_ambig_true_logs"),
    }
    summary: dict[str, object] = {
        "input_rows": len(inputs),
        "input_sha256": EXPECTED_INPUT_SHA256,
        "h1_rows": len(h1),
        "h2_pass_rows": len(h2),
        "h2_review_rows": len(h1) - len(h2),
        "h2_sha256": EXPECTED_H2_SHA256,
        "ours_reason_counts": dict(sorted(Counter(ours_reason.values()).items())),
        "ours_review_artifact_counts_nonexclusive": {reason: len(ids) for reason, ids in sorted(review_sets.items())},
        "ours_review_reason_combinations": dict(sorted(review_combinations.items())),
        "runs": {},
    }
    accounting_rows: list[dict[str, object]] = []
    run_data: dict[str, tuple[dict[str, str], dict[str, set[str]], list[dict[str, str]]]] = {}

    for run, (strand_filter, output_path, log_dir) in configurations.items():
        disposition, groups, output = mss_dispositions(input_ids, by_position, output_path, log_dir, strand_filter)
        run_data[run] = (disposition, groups, output)
        set_counts = {
            "shared": sum(snp in h2_ids and disposition[snp] == "PASS" for snp in input_ids),
            "ours_only": sum(snp in h2_ids and disposition[snp] != "PASS" for snp in input_ids),
            "mss_only": sum(snp not in h2_ids and disposition[snp] == "PASS" for snp in input_ids),
            "neither": sum(snp not in h2_ids and disposition[snp] != "PASS" for snp in input_ids),
        }
        if sum(set_counts.values()) != 10_000:
            raise AssertionError("Cross-tool set conservation failed")
        cross = Counter((ours_reason[snp], disposition[snp]) for snp in input_ids)
        cross_rows = [
            {"ours_reason": ours, "mss_disposition": mss, "count": count}
            for (ours, mss), count in sorted(cross.items())
        ]
        write_tsv(args.baseline_dir / f"comparison_run_{run}_reason_crosstab.tsv", cross_rows, ["ours_reason", "mss_disposition", "count"])
        metrics, discrepancies = shared_metrics(ours_h2_by_input, output)
        discrepancy_fields = [
            "SNP", "mss_snp", "allele_relation", "ours_effect_allele", "ours_other_allele", "mss_effect_allele_A2",
            "mss_other_allele_A1", "ours_beta", "mss_beta", "oriented_mss_beta",
            "abs_beta_magnitude_diff", "ours_eaf", "oriented_mss_eaf", "eaf_abs_diff", "ours_p",
            "mss_p", "p_abs_diff", "n_cases_match", "n_controls_match",
        ]
        write_tsv(args.baseline_dir / f"comparison_run_{run}_shared_disagreements.tsv", discrepancies, discrepancy_fields)
        summary["runs"][run] = {
            "strand_ambig_filter": strand_filter,
            "mss_disposition_counts": {reason: len(ids) for reason, ids in sorted(groups.items())},
            "set_counts": set_counts,
            "cross_tab": cross_rows,
            "shared_metrics": metrics,
            "mss_output_identifier_corrections": sum(row["SNP"] != row["_input_snp"] for row in output),
        }

    a_disp, a_groups, _ = run_data["a"]
    _, b_groups, _ = run_data["b"]
    ambiguous = b_groups["strand_ambiguous"]
    summary["strand_filter_explanation"] = {
        "logged_strand_ambiguous": len(ambiguous),
        "passed_run_a_then_removed_run_b": len(ambiguous & a_groups["PASS"]),
        "already_removed_as_non_biallelic_in_run_a": len(ambiguous & a_groups["non_biallelic_in_dbsnp155"]),
        "other_run_a_dispositions": dict(sorted(Counter(a_disp[snp] for snp in ambiguous if a_disp[snp] not in {"PASS", "non_biallelic_in_dbsnp155"}).items())),
    }

    for row in inputs:
        snp = row["SNP"]
        accounting_rows.append({
            "input_snp": snp,
            "chr": row["CHR"],
            "bp": row["BP"],
            "ours_disposition": "PASS" if snp in h2_ids else "REVIEW",
            "ours_reason": ours_reason[snp],
            "mss_a_disposition": run_data["a"][0][snp],
            "mss_b_disposition": run_data["b"][0][snp],
        })
    write_tsv(
        args.baseline_dir / "comparison_row_accounting.tsv",
        accounting_rows,
        ["input_snp", "chr", "bp", "ours_disposition", "ours_reason", "mss_a_disposition", "mss_b_disposition"],
    )
    with (args.baseline_dir / "comparison_summary.json").open("w") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()

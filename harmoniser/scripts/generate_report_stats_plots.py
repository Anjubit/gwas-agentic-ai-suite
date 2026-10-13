# ----------------------------------------------------------------------------
# What:    Compute report statistics and draw QC plots from a harmonised (filtered) output.
# Inputs:  --filtered-tsv, --metadata-yaml, optional --outdir and --output-prefix
# Outputs: <prefix>.report_stats.json and Q-Q, Manhattan, beta, EAF and p-value plots
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import json
import os
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2
import yaml


CHROMOSOME_ORDER = [str(chrom) for chrom in range(1, 23)] + ["X", "Y", "MT"]
CHROMOSOME_RANK = {chrom: idx for idx, chrom in enumerate(CHROMOSOME_ORDER)}
PVALUE_CLIP_FLOOR = float(np.finfo(np.float64).tiny)
PVALUE_CLIP_CEILING = 1.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate static GWAS report statistics and plots from canonical filtered artifacts.")
    parser.add_argument("--filtered-tsv", required=True)
    parser.add_argument("--metadata-yaml", required=True)
    parser.add_argument("--outdir", default=None)
    parser.add_argument("--output-prefix", default=None)
    return parser


def _load_metadata(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _package_versions(distributions: list[str]) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in distributions:
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _report_stats_runtime_environment() -> dict:
    return {
        "component": "report_statistics_and_plots",
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
        },
        "python_packages": _package_versions(
            [
                "numpy",
                "pandas",
                "scipy",
                "matplotlib",
                "PyYAML",
            ]
        ),
        "active_cli_tools": {},
        "notes": [
            "Only packages directly used by the report-statistics and plotting helper are captured here.",
            "Matplotlib is forced to the non-interactive Agg backend for local deterministic plot generation.",
        ],
    }


def _base_prefix(metadata_path: Path) -> str:
    suffix = ".metadata.yaml"
    if metadata_path.name.endswith(suffix):
        return metadata_path.name[: -len(suffix)]
    return metadata_path.stem


def _numeric_series(frame: pd.DataFrame, column: str) -> pd.Series:
    return pd.to_numeric(frame[column], errors="coerce")


def _quantile_summary(series: pd.Series) -> dict[str, float | None]:
    clean = series.dropna()
    if clean.empty:
        return {
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "sd": None,
            "p01": None,
            "p05": None,
            "p25": None,
            "p75": None,
            "p95": None,
            "p99": None,
        }
    quantiles = clean.quantile([0.01, 0.05, 0.25, 0.75, 0.95, 0.99])
    return {
        "min": float(clean.min()),
        "max": float(clean.max()),
        "mean": float(clean.mean()),
        "median": float(clean.median()),
        "sd": float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
        "p01": float(quantiles.loc[0.01]),
        "p05": float(quantiles.loc[0.05]),
        "p25": float(quantiles.loc[0.25]),
        "p75": float(quantiles.loc[0.75]),
        "p95": float(quantiles.loc[0.95]),
        "p99": float(quantiles.loc[0.99]),
    }


def _clean_report_frame(frame: pd.DataFrame) -> pd.DataFrame:
    working = frame.copy()
    working["pvalue_numeric"] = _numeric_series(working, "pvalue")
    working["beta_numeric"] = _numeric_series(working, "beta")
    working["eaf_numeric"] = _numeric_series(working, "effect_allele_frequency")
    working["pos_numeric"] = _numeric_series(working, "pos")
    working["zscore_numeric"] = _numeric_series(working, "zscore")
    working["report_chr"] = working["report_chr"].astype("string").fillna("NA")
    return working


def _valid_pvalues(frame: pd.DataFrame) -> pd.Series:
    return frame.loc[
        frame["pvalue_numeric"].notna()
        & np.isfinite(frame["pvalue_numeric"])
        & frame["pvalue_numeric"].gt(0)
        & frame["pvalue_numeric"].le(1.0),
        "pvalue_numeric",
    ].astype("float64")


def _clipped_pvalues(pvalues: pd.Series) -> pd.Series:
    return pvalues.clip(lower=PVALUE_CLIP_FLOOR, upper=PVALUE_CLIP_CEILING)


def _qq_arrays(pvalues: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    n = len(pvalues)
    observed = -np.log10(np.sort(pvalues.to_numpy(dtype=np.float64))[::-1])
    expected = -np.log10(np.arange(n, 0, -1, dtype=np.float64) / (n + 1.0))
    return expected, observed


def _lambda_gc_from_pvalues(pvalues: pd.Series) -> dict[str, float | None]:
    if pvalues.empty:
        return {
            "lambda_gc": None,
            "median_observed_chisq": None,
            "median_expected_chisq_df1": None,
            "row_count": 0,
        }
    chisq_observed = chi2.isf(pvalues.to_numpy(dtype=np.float64), df=1)
    median_observed = float(np.median(chisq_observed))
    median_expected = float(chi2.ppf(0.5, df=1))
    return {
        "lambda_gc": float(median_observed / median_expected),
        "median_observed_chisq": median_observed,
        "median_expected_chisq_df1": median_expected,
        "row_count": int(len(pvalues)),
    }


def _lambda_gc_zscore_crosscheck(frame: pd.DataFrame, median_expected: float | None) -> dict[str, float | None]:
    valid = frame.loc[frame["zscore_numeric"].notna() & np.isfinite(frame["zscore_numeric"]), "zscore_numeric"].astype("float64")
    if valid.empty or median_expected in (None, 0):
        return {"lambda_gc_from_zscore": None, "row_count": int(len(valid))}
    chisq_from_z = np.square(valid.to_numpy(dtype=np.float64))
    return {
        "lambda_gc_from_zscore": float(np.median(chisq_from_z) / float(median_expected)),
        "row_count": int(len(valid)),
    }


def _manhattan_frame(frame: pd.DataFrame) -> pd.DataFrame:
    plot_frame = frame.loc[
        frame["report_chr"].isin(CHROMOSOME_ORDER)
        & frame["pos_numeric"].notna()
        & frame["pos_numeric"].gt(0)
        & frame["pvalue_numeric"].notna()
        & np.isfinite(frame["pvalue_numeric"])
        & frame["pvalue_numeric"].gt(0)
        & frame["pvalue_numeric"].le(1.0),
        ["report_chr", "pos_numeric", "pvalue_numeric"],
    ].copy()
    if plot_frame.empty:
        return plot_frame
    plot_frame["report_chr"] = plot_frame["report_chr"].astype("string")
    plot_frame["chr_rank"] = plot_frame["report_chr"].map(CHROMOSOME_RANK)
    plot_frame["pvalue_clipped"] = _clipped_pvalues(plot_frame["pvalue_numeric"])
    plot_frame["neg_log10_pvalue"] = -np.log10(plot_frame["pvalue_clipped"])
    plot_frame = plot_frame.sort_values(["chr_rank", "pos_numeric"]).reset_index(drop=True)

    offsets: dict[str, float] = {}
    centers: list[dict[str, float | str]] = []
    running_offset = 0.0
    for chrom in CHROMOSOME_ORDER:
        chrom_rows = plot_frame.loc[plot_frame["report_chr"] == chrom]
        if chrom_rows.empty:
            continue
        chrom_max = float(chrom_rows["pos_numeric"].max())
        offsets[chrom] = running_offset
        centers.append(
            {
                "chromosome": chrom,
                "center": running_offset + chrom_max / 2.0,
            }
        )
        running_offset += chrom_max

    plot_frame["cumulative_pos"] = plot_frame["pos_numeric"] + plot_frame["report_chr"].map(offsets)
    plot_frame["color_group"] = plot_frame["chr_rank"] % 2
    plot_frame.attrs["chromosome_centers"] = centers
    return plot_frame


def _plot_qq(expected: np.ndarray, observed: np.ndarray, path: Path):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(expected, observed, s=8, alpha=0.6, linewidths=0, color="#1f4e79")
    diagonal_max = max(float(expected.max(initial=0.0)), float(observed.max(initial=0.0)))
    ax.plot([0, diagonal_max], [0, diagonal_max], color="#c44e52", linewidth=1.2)
    ax.set_xlabel("Expected -log10(p)")
    ax.set_ylabel("Observed -log10(p)")
    ax.set_title("QQ Plot")
    ax.grid(alpha=0.2, linewidth=0.5)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _plot_manhattan(plot_frame: pd.DataFrame, path: Path):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(16, 5.6))
    palette = {0: "#4c78a8", 1: "#9ecae9"}
    for color_group, subset in plot_frame.groupby("color_group"):
        ax.scatter(
            subset["cumulative_pos"],
            subset["neg_log10_pvalue"],
            s=6,
            alpha=0.75,
            linewidths=0,
            color=palette[int(color_group)],
        )
    ax.axhline(-np.log10(5e-8), color="#c44e52", linewidth=1.0, linestyle="--")
    ax.axhline(-np.log10(1e-5), color="#888888", linewidth=0.9, linestyle=":")
    centers = plot_frame.attrs.get("chromosome_centers", [])
    ax.set_xticks([entry["center"] for entry in centers])
    ax.set_xticklabels([entry["chromosome"] for entry in centers], fontsize=8)
    ax.set_xlabel("Chromosome")
    ax.set_ylabel("-log10(p)")
    ax.set_title("Manhattan Plot")
    ax.grid(axis="y", alpha=0.2, linewidth=0.5)
    fig.tight_layout()
    save_dpi = 300 if path.suffix.lower() == ".png" else None
    fig.savefig(path, dpi=save_dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _plot_histogram(series: pd.Series, path: Path, *, title: str, xlabel: str, bins: int = 50, color: str = "#1f4e79", xlim: tuple[float, float] | None = None):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(series.to_numpy(dtype=np.float64), bins=bins, color=color, edgecolor="white", linewidth=0.3)
    if xlim is not None:
        ax.set_xlim(*xlim)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Count")
    ax.grid(axis="y", alpha=0.2, linewidth=0.5)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> int:
    args = build_parser().parse_args()

    filtered_path = Path(args.filtered_tsv).resolve()
    metadata_path = Path(args.metadata_yaml).resolve()
    prefix = args.output_prefix or _base_prefix(metadata_path)
    outdir = Path(args.outdir).resolve() if args.outdir else metadata_path.parent.resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    mplconfigdir = outdir / ".mplconfig"
    mplconfigdir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(mplconfigdir))
    os.environ.setdefault("MPLBACKEND", "Agg")

    import matplotlib

    matplotlib.use("Agg")

    metadata = _load_metadata(metadata_path)
    frame = pd.read_csv(filtered_path, sep="\t", compression="infer", low_memory=False)
    report_frame = _clean_report_frame(frame)

    valid_pvalue_series = _valid_pvalues(report_frame)
    clipped_pvalue_series = _clipped_pvalues(valid_pvalue_series)
    qq_expected, qq_observed = _qq_arrays(clipped_pvalue_series)
    lambda_summary = _lambda_gc_from_pvalues(clipped_pvalue_series)
    lambda_crosscheck = _lambda_gc_zscore_crosscheck(report_frame, lambda_summary["median_expected_chisq_df1"])

    beta_series = report_frame["beta_numeric"].dropna()
    eaf_series = report_frame.loc[
        report_frame["eaf_numeric"].notna()
        & np.isfinite(report_frame["eaf_numeric"])
        & report_frame["eaf_numeric"].ge(0)
        & report_frame["eaf_numeric"].le(1),
        "eaf_numeric",
    ].astype("float64")

    pvalue_summary = {
        "non_missing_count": int(len(valid_pvalue_series)),
        "min": float(valid_pvalue_series.min()) if not valid_pvalue_series.empty else None,
        "median": float(valid_pvalue_series.median()) if not valid_pvalue_series.empty else None,
        "p01": float(valid_pvalue_series.quantile(0.01)) if not valid_pvalue_series.empty else None,
        "p05": float(valid_pvalue_series.quantile(0.05)) if not valid_pvalue_series.empty else None,
        "p25": float(valid_pvalue_series.quantile(0.25)) if not valid_pvalue_series.empty else None,
        "p75": float(valid_pvalue_series.quantile(0.75)) if not valid_pvalue_series.empty else None,
        "p95": float(valid_pvalue_series.quantile(0.95)) if not valid_pvalue_series.empty else None,
        "p99": float(valid_pvalue_series.quantile(0.99)) if not valid_pvalue_series.empty else None,
        "count_below_5e8": int((valid_pvalue_series < 5e-8).sum()),
        "count_below_1e5": int((valid_pvalue_series < 1e-5).sum()),
    }
    effect_summary = {"non_missing_count": int(len(beta_series)), **_quantile_summary(beta_series)}
    frequency_summary = {"non_missing_count": int(len(eaf_series)), **_quantile_summary(eaf_series)}

    manhattan_frame = _manhattan_frame(report_frame)

    qq_plot_path = outdir / f"{prefix}.plot.qq.png"
    manhattan_plot_path = outdir / f"{prefix}.plot.manhattan.png"
    manhattan_plot_svg_path = outdir / f"{prefix}.plot.manhattan.svg"
    effect_plot_path = outdir / f"{prefix}.plot.effect_beta_distribution.png"
    frequency_plot_path = outdir / f"{prefix}.plot.effect_allele_frequency_distribution.png"
    pvalue_plot_path = outdir / f"{prefix}.plot.pvalue_distribution.png"
    stats_summary_path = outdir / f"{prefix}.report_stats.json"

    _plot_qq(qq_expected, qq_observed, qq_plot_path)
    if not manhattan_frame.empty:
        _plot_manhattan(manhattan_frame, manhattan_plot_path)
        _plot_manhattan(manhattan_frame, manhattan_plot_svg_path)
    else:
        manhattan_plot_path = None
        manhattan_plot_svg_path = None
    _plot_histogram(beta_series, effect_plot_path, title="Effect Size Distribution", xlabel="beta", color="#4c78a8")
    _plot_histogram(eaf_series, frequency_plot_path, title="Effect Allele Frequency Distribution", xlabel="effect_allele_frequency", color="#72b7b2", xlim=(0.0, 1.0))
    _plot_histogram(valid_pvalue_series, pvalue_plot_path, title="P-value Distribution", xlabel="pvalue", color="#dd8452", xlim=(0.0, 1.0))

    report_stats = {
        "report_layer_status": "pre_html_v1",
        "runtime_environment": {
            "report_stats_helper": _report_stats_runtime_environment(),
            "upstream_harmonization": metadata.get("runtime_environment", {}),
        },
        "inputs": {
            "filtered_tsv_path": str(filtered_path),
            "metadata_yaml_path": str(metadata_path),
            "reporting_dataset_definition": "canonical_grch37_filtered_output_only",
            "reporting_row_count": int(len(report_frame)),
            "metadata_canonical_filtered_row_count": metadata.get("builds", {}).get("canonical_grch37", {}).get("filtered_row_count"),
        },
        "field_semantics": {
            "effect_field_v1": "beta",
            "frequency_field_v1": "effect_allele_frequency",
            "chromosome_field_v1": "report_chr",
            "pvalue_field_v1": "pvalue",
            "chromosome_order_v1": CHROMOSOME_ORDER,
        },
        "transform_definitions": {
            "pvalue_clip_floor": PVALUE_CLIP_FLOOR,
            "pvalue_clip_ceiling": PVALUE_CLIP_CEILING,
            "pvalue_clip_rule": "For p-value based transforms and plots, clip pvalue into [numpy.finfo(float64).tiny, 1.0].",
            "qq_expected_definition": "expected = -log10(i / (n + 1)) for ranks i = 1..n",
            "qq_observed_definition": "observed = sorted(-log10(clipped pvalue)) on the canonical filtered output",
            "lambda_gc_definition": "lambda_gc = median(chi2.isf(clipped pvalue, df=1)) / chi2.ppf(0.5, df=1)",
            "lambda_gc_distribution_library": "scipy.stats.chi2",
            "manhattan_definition": "x-axis uses cumulative genomic position from report_chr and pos; y-axis uses -log10(clipped pvalue)",
        },
        "metadata_context": {
            "run_id": metadata.get("run_id"),
            "study_context": metadata.get("study_context", {}),
            "report_ready_semantics": metadata.get("report_ready_semantics", {}),
            "row_accounting": metadata.get("summaries", {}).get("row_accounting", {}),
            "review_tables": metadata.get("report_contract", {}).get("review_tables", {}),
        },
        "statistics": {
            "lambda_gc": {**lambda_summary, **lambda_crosscheck},
            "pvalue_summary": pvalue_summary,
            "effect_summary_beta": effect_summary,
            "frequency_summary_effect_allele_frequency": frequency_summary,
        },
        "plots": {
            "qq_plot_png": str(qq_plot_path),
            "manhattan_plot_png": str(manhattan_plot_path) if manhattan_plot_path is not None else None,
            "manhattan_plot_svg": str(manhattan_plot_svg_path) if manhattan_plot_svg_path is not None else None,
            "effect_size_distribution_png": str(effect_plot_path),
            "frequency_distribution_png": str(frequency_plot_path),
            "pvalue_distribution_png": str(pvalue_plot_path),
        },
    }

    with stats_summary_path.open("w", encoding="utf-8") as handle:
        json.dump(report_stats, handle, indent=2, sort_keys=False)

    print(f"Report stats summary: {stats_summary_path}")
    print(f"QQ plot: {qq_plot_path}")
    print(f"Manhattan plot: {manhattan_plot_path}" if manhattan_plot_path is not None else "Manhattan plot: not_generated")
    print(f"Effect distribution plot: {effect_plot_path}")
    print(f"Frequency distribution plot: {frequency_plot_path}")
    print(f"P-value distribution plot: {pvalue_plot_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

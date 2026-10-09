from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from gwas_pipeline.config import load_config


@dataclass(slots=True)
class ReportArtifact:
    status: str
    message: str
    path: str


def _escape(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _read_json(path: str | Path) -> dict:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _read_table(
    path: str | Path,
    usecols: list[str] | None = None,
    nrows: int | None = None,
) -> pd.DataFrame:
    return pd.read_csv(
        path,
        sep="\t",
        dtype=str,
        keep_default_na=False,
        na_filter=False,
        usecols=usecols,
        nrows=nrows,
    )


def _to_numeric(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").str.strip().replace(
        {"": pd.NA, "NA": pd.NA, "N/A": pd.NA, "NULL": pd.NA, "NONE": pd.NA, ".": pd.NA}
    )
    return pd.to_numeric(cleaned, errors="coerce")


def _stage_lookup(metrics: dict) -> dict[str, dict]:
    return {stage["stage"]: stage for stage in metrics.get("stages", [])}


def _summary_cards(context: dict, metrics: dict, study_cfg: dict) -> list[tuple[str, str]]:
    stages = _stage_lookup(metrics)
    harmonization = stages.get("harmonization", {}).get("details", {})
    qc = stages.get("qc_filtering", {}).get("details", {})
    return [
        ("Run ID", str(context.get("run_id", "NA"))),
        ("Phenotype", str(study_cfg.get("phenotype_name", "NA"))),
        ("Input Rows", str(harmonization.get("input_row_count", "NA"))),
        ("Harmonized Rows", str(harmonization.get("harmonized_row_count", "NA"))),
        ("Filtered Rows", str(qc.get("qc_passed_rows", "NA"))),
        ("Excluded Rows", str(qc.get("qc_excluded_rows", "NA"))),
    ]


def _render_cards(cards: list[tuple[str, str]]) -> str:
    blocks = []
    for label, value in cards:
        blocks.append(
            "<div class='card'>"
            f"<div class='card-label'>{_escape(label)}</div>"
            f"<div class='card-value'>{_escape(value)}</div>"
            "</div>"
        )
    return "<div class='cards'>" + "".join(blocks) + "</div>"


def _render_key_value_table(rows: list[tuple[str, str]], title: str) -> str:
    body = "".join(
        f"<tr><th>{_escape(label)}</th><td>{_escape(value)}</td></tr>"
        for label, value in rows
    )
    return f"<section><h2>{_escape(title)}</h2><table class='kv-table'>{body}</table></section>"


def _render_dataframe_table(frame: pd.DataFrame, title: str, limit: int | None = None) -> str:
    view = frame.head(limit) if limit is not None else frame
    header = "".join(f"<th>{_escape(column)}</th>" for column in view.columns)
    rows = []
    for _, row in view.iterrows():
        rows.append("<tr>" + "".join(f"<td>{_escape(row[column])}</td>" for column in view.columns) + "</tr>")
    note = ""
    if limit is not None and len(frame) > limit:
        note = f"<p class='caption'>Showing first {limit} of {len(frame)} rows.</p>"
    return (
        f"<section><h2>{_escape(title)}</h2>{note}"
        "<div class='table-wrap'><table>"
        f"<thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>"
    )


def _missingness_summary(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column in ["beta", "odds_ratio", "se", "effect_allele_frequency", "n_snp", "n_study"]:
        numeric = _to_numeric(frame[column]) if column in {"beta", "odds_ratio", "se", "effect_allele_frequency", "n_snp", "n_study"} else None
        missing = int(numeric.isna().sum()) if numeric is not None else 0
        rows.append({"field": column, "missing_count": missing, "row_count": len(frame)})
    return pd.DataFrame(rows)


def _failure_reason_summary(frame: pd.DataFrame) -> pd.DataFrame:
    reasons: dict[str, int] = {}
    for value in frame["qc_dropped_reason"].astype(str):
        if value in {"", "NA"}:
            continue
        for reason in value.split(";"):
            reasons[reason] = reasons.get(reason, 0) + 1
    rows = [{"reason": key, "count": count} for key, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0]))]
    if not rows:
        rows = [{"reason": "no_failures", "count": 0}]
    return pd.DataFrame(rows)


def _flag_summary(frame: pd.DataFrame) -> pd.DataFrame:
    flag_columns = [column for column in frame.columns if column.startswith("qc_") and column not in {"qc_dropped_reason", "qc_status"}]
    rows = []
    for column in flag_columns:
        rows.append({"flag": column, "true_count": int((frame[column] == "true").sum())})
    return pd.DataFrame(rows).sort_values(["true_count", "flag"], ascending=[False, True], ignore_index=True)


def _sample_size_summary(frame: pd.DataFrame) -> list[tuple[str, str]]:
    first = frame.iloc[0] if not frame.empty else {}
    # Per-variant sample sizes vary by row: the values shown are the first row's, labelled by sample_size_source.
    keys = ["study_type", "n_study", "sample_size_source", "n_cases", "n_controls", "neff", "total_n", "genome_build",
            "phenotype_name"]
    rows = []
    for key in keys:
        value = first.get(key, "NA") if hasattr(first, "get") else "NA"
        rows.append((key, str(value)))
    return rows


def _svg_canvas(inner: str, width: int = 760, height: int = 280) -> str:
    return (
        f"<svg class='plot' viewBox='0 0 {width} {height}' role='img' "
        f"aria-label='plot' xmlns='http://www.w3.org/2000/svg'>{inner}</svg>"
    )


def _empty_plot(message: str) -> str:
    return _svg_canvas(
        "<rect x='0' y='0' width='760' height='280' fill='#f8fafc' stroke='#cbd5e1'/>"
        f"<text x='380' y='145' text-anchor='middle' fill='#475569' font-size='16'>{_escape(message)}</text>"
    )


def _histogram_svg(values: pd.Series, title: str, color: str, bins: int = 20) -> str:
    numeric = values.dropna().to_numpy(dtype=float)
    if len(numeric) == 0:
        return f"<section><h2>{_escape(title)}</h2>{_empty_plot('No data available')}</section>"
    hist, edges = np.histogram(numeric, bins=min(bins, max(5, len(numeric))))
    width = 760
    height = 280
    left = 60
    right = 20
    top = 25
    bottom = 45
    plot_w = width - left - right
    plot_h = height - top - bottom
    max_count = max(hist.max(), 1)
    bars = []
    for idx, count in enumerate(hist):
        bar_w = plot_w / len(hist)
        x = left + idx * bar_w + 2
        bar_height = 0 if max_count == 0 else (count / max_count) * plot_h
        y = top + plot_h - bar_height
        bars.append(
            f"<rect x='{x:.2f}' y='{y:.2f}' width='{max(bar_w - 4, 1):.2f}' height='{bar_height:.2f}' fill='{color}' opacity='0.8'/>"
        )
    inner = (
        f"<text x='{width/2:.0f}' y='18' text-anchor='middle' class='plot-title'>{_escape(title)}</text>"
        f"<line x1='{left}' y1='{top + plot_h}' x2='{width - right}' y2='{top + plot_h}' class='axis'/>"
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top + plot_h}' class='axis'/>"
        + "".join(bars)
        + f"<text x='{left}' y='{height - 10}' class='tick'>{_escape(f'{edges[0]:.3g}')}</text>"
        + f"<text x='{width - right}' y='{height - 10}' text-anchor='end' class='tick'>{_escape(f'{edges[-1]:.3g}')}</text>"
        + f"<text x='{left - 10}' y='{top + 10}' text-anchor='end' class='tick'>{max_count}</text>"
        + f"<text x='{left - 10}' y='{top + plot_h}' text-anchor='end' class='tick'>0</text>"
    )
    return f"<section><h2>{_escape(title)}</h2>{_svg_canvas(inner, width=width, height=height)}</section>"


def _qq_plot_svg(pvalues: pd.Series) -> str:
    clean = pvalues[(pvalues > 0) & (pvalues <= 1)].dropna().sort_values().to_numpy(dtype=float)
    if len(clean) == 0:
        return f"<section><h2>QQ Plot</h2>{_empty_plot('No valid p-values available')}</section>"
    if len(clean) > 50000:
        sample_idx = np.linspace(0, len(clean) - 1, 50000, dtype=int)
        clean = clean[sample_idx]
    observed = -np.log10(clean)
    expected = -np.log10((np.arange(1, len(clean) + 1) - 0.5) / len(clean))
    limit = float(max(observed.max(), expected.max(), 1.0))
    width = 760
    height = 280
    left = 60
    right = 20
    top = 25
    bottom = 45
    plot_w = width - left - right
    plot_h = height - top - bottom
    points = []
    for x_val, y_val in zip(expected, observed):
        x = left + (x_val / limit) * plot_w
        y = top + plot_h - (y_val / limit) * plot_h
        points.append(f"<circle cx='{x:.2f}' cy='{y:.2f}' r='2.2' fill='#0f766e' opacity='0.85'/>")
    diag = (
        f"<line x1='{left}' y1='{top + plot_h}' x2='{width - right}' y2='{top}' stroke='#dc2626' stroke-width='1.5'/>"
    )
    inner = (
        "<text x='380' y='18' text-anchor='middle' class='plot-title'>QQ Plot</text>"
        f"<line x1='{left}' y1='{top + plot_h}' x2='{width - right}' y2='{top + plot_h}' class='axis'/>"
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top + plot_h}' class='axis'/>"
        + diag
        + "".join(points)
        + f"<text x='{left}' y='{height - 10}' class='tick'>0</text>"
        + f"<text x='{width - right}' y='{height - 10}' text-anchor='end' class='tick'>{_escape(f'{limit:.2f}')}</text>"
        + f"<text x='{left - 10}' y='{top + 10}' text-anchor='end' class='tick'>{_escape(f'{limit:.2f}')}</text>"
        + f"<text x='{left - 10}' y='{top + plot_h}' text-anchor='end' class='tick'>0</text>"
    )
    return f"<section><h2>QQ Plot</h2>{_svg_canvas(inner, width=width, height=height)}</section>"


def _manhattan_plot_svg(frame: pd.DataFrame) -> str:
    chrom = frame["chr"].astype("string").str.upper()
    pos = _to_numeric(frame["pos"])
    pvalue = _to_numeric(frame["pvalue"])
    valid = chrom.notna() & pos.notna() & (pos >= 1) & pvalue.notna() & (pvalue > 0) & (pvalue <= 1)
    plot_frame = pd.DataFrame({"chr": chrom[valid], "pos": pos[valid], "mlog10p": -np.log10(pvalue[valid])})
    if plot_frame.empty:
        return f"<section><h2>Manhattan Plot</h2>{_empty_plot('No valid coordinates and p-values available')}</section>"
    ordered_chroms = [str(chrom_num) for chrom_num in range(1, 23)] + ["X", "Y", "MT", "M"]
    plot_frame["chr"] = pd.Categorical(plot_frame["chr"], categories=ordered_chroms, ordered=True)
    plot_frame = plot_frame.sort_values(["chr", "pos"]).reset_index(drop=True)
    if len(plot_frame) > 50000:
        sample_idx = np.linspace(0, len(plot_frame) - 1, 50000, dtype=int)
        plot_frame = plot_frame.iloc[sample_idx].reset_index(drop=True)
    offsets = {}
    cumulative = 0.0
    tick_positions = []
    tick_labels = []
    for label, group in plot_frame.groupby("chr", observed=True):
        min_pos = float(group["pos"].min())
        max_pos = float(group["pos"].max())
        offsets[str(label)] = cumulative - min_pos
        group_start = cumulative
        group_end = cumulative + (max_pos - min_pos)
        tick_positions.append((group_start + group_end) / 2 if group_end > group_start else group_start)
        tick_labels.append(str(label))
        cumulative = group_end + 1_000_000.0
    plot_frame["x"] = plot_frame.apply(lambda row: float(row["pos"]) + offsets[str(row["chr"])], axis=1)
    max_x = float(plot_frame["x"].max()) if not plot_frame.empty else 1.0
    max_y = float(max(plot_frame["mlog10p"].max(), 1.0))
    width = 760
    height = 320
    left = 60
    right = 20
    top = 25
    bottom = 60
    plot_w = width - left - right
    plot_h = height - top - bottom
    palette = ["#1d4ed8", "#0f766e"]
    points = []
    xs = left + (plot_frame["x"].astype(float).to_numpy() / max_x) * plot_w if max_x > 0 else np.full(len(plot_frame), left)
    ys = top + plot_h - (plot_frame["mlog10p"].astype(float).to_numpy() / max_y) * plot_h
    for idx, (x, y) in enumerate(zip(xs, ys)):
        fill = palette[idx % len(palette)]
        points.append(f"<circle cx='{x:.2f}' cy='{y:.2f}' r='2' fill='{fill}' opacity='0.85'/>")
    tick_markup = []
    for xpos, label in zip(tick_positions, tick_labels):
        x = left + (xpos / max_x) * plot_w if max_x > 0 else left
        tick_markup.append(f"<text x='{x:.2f}' y='{height - 18}' text-anchor='middle' class='tick'>{_escape(label)}</text>")
    inner = (
        "<text x='380' y='18' text-anchor='middle' class='plot-title'>Manhattan Plot</text>"
        f"<line x1='{left}' y1='{top + plot_h}' x2='{width - right}' y2='{top + plot_h}' class='axis'/>"
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top + plot_h}' class='axis'/>"
        + "".join(points)
        + "".join(tick_markup)
        + f"<text x='{left - 10}' y='{top + 10}' text-anchor='end' class='tick'>{_escape(f'{max_y:.2f}')}</text>"
        + f"<text x='{left - 10}' y='{top + plot_h}' text-anchor='end' class='tick'>0</text>"
    )
    return f"<section><h2>Manhattan Plot</h2>{_svg_canvas(inner, width=width, height=height)}</section>"


def _artifact_links(context: dict) -> list[tuple[str, str]]:
    rows = []
    for label, path in context.get("artifacts", {}).items():
        rows.append((label, str(path)))
    return rows


def build_report(context_path: str | Path, metrics_path: str | Path) -> ReportArtifact:
    context = _read_json(context_path)
    metrics = _read_json(metrics_path)
    harmonized_usecols = [
        "chr",
        "pos",
        "pvalue",
        "beta",
        "odds_ratio",
        "se",
        "effect_allele_frequency",
        "n_snp",
        "n_study",
        "n_cases",
        "n_controls",
        "neff",
        "total_n",
        "study_type",
        "phenotype_name",
        "genome_build",
        "qc_dropped_reason",
        "qc_status",
        "qc_missing_core",
        "qc_invalid_chr_pos",
        "qc_invalid_alleles",
        "qc_non_biallelic",
        "qc_invalid_pvalue",
        "qc_invalid_effect",
        "qc_missing_se",
        "qc_invalid_se",
        "qc_duplicate_variant",
        "qc_strand_ambiguous",
        "qc_effect_allele_frequency_out_of_bounds",
        "qc_below_min_n_snp",
        "qc_passes_filter",
    ]
    harmonized = _read_table(context["artifacts"]["harmonized_tsv_gz"], usecols=harmonized_usecols)
    filtered = _read_table(context["artifacts"]["filtered_tsv_gz"], nrows=10)
    qc_steps = _read_table(context["artifacts"]["qc_steps_tsv"])
    study_cfg = load_config(context["configs"]["study_config"])
    qc_cfg = load_config(context["configs"]["qc_profile"])

    pvalues = _to_numeric(harmonized["pvalue"])
    beta = _to_numeric(harmonized["beta"])
    qc_rows = [
        ("Profile", str(qc_cfg.get("profile_name", "NA"))),
        ("Run Started", str(context.get("started_at_utc", "NA"))),
        ("Input Path", str(context.get("input_path", "NA"))),
        ("Study Type", str(study_cfg.get("study_type", "NA"))),
        ("Genome Build", str(study_cfg.get("genome_build", "NA"))),
        ("Ancestry", str(study_cfg.get("ancestry_label", "NA"))),
    ]

    sections = [
        "<section><h1>GWAS QC Report</h1><p class='lede'>Phase 5 static HTML report generated from the pipeline outputs.</p></section>",
        _render_cards(_summary_cards(context, metrics, study_cfg)),
        _render_key_value_table(qc_rows, "Run Overview"),
        _render_key_value_table(_sample_size_summary(harmonized), "Sample Size Summary"),
        _render_dataframe_table(qc_steps, "QC Steps"),
        _render_dataframe_table(_failure_reason_summary(harmonized), "Failure Reasons"),
        _render_dataframe_table(_flag_summary(harmonized), "QC Flag Counts"),
        _render_dataframe_table(_missingness_summary(harmonized), "Missingness Summary"),
        _render_key_value_table(_artifact_links(context), "Artifacts"),
        _histogram_svg(pvalues[(pvalues > 0) & (pvalues <= 1)], "P-Value Distribution", "#2563eb"),
        _histogram_svg(beta, "Effect Size Distribution", "#ea580c"),
        _qq_plot_svg(pvalues),
        _manhattan_plot_svg(harmonized),
        _render_dataframe_table(filtered, "Filtered Output Preview", limit=10),
    ]

    html_text = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GWAS QC Report</title>
  <style>
    :root { color-scheme: light; --bg:#f8fafc; --fg:#0f172a; --muted:#475569; --line:#cbd5e1; --card:#ffffff; --accent:#0f766e; }
    * { box-sizing:border-box; }
    body { margin:0; padding:32px; background:linear-gradient(180deg,#eff6ff 0%,#f8fafc 32%,#f8fafc 100%); color:var(--fg); font:15px/1.5 "Iowan Old Style","Palatino Linotype","Book Antiqua",Palatino,serif; }
    main { max-width:1100px; margin:0 auto; }
    h1,h2 { margin:0 0 12px; font-family:"Avenir Next Condensed","Franklin Gothic Medium","Arial Narrow",sans-serif; letter-spacing:0.02em; }
    h1 { font-size:2.3rem; }
    h2 { font-size:1.35rem; margin-top:28px; }
    .lede { color:var(--muted); margin:0; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px; margin:18px 0 10px; }
    .card, section, .table-wrap { background:rgba(255,255,255,0.88); backdrop-filter:blur(4px); border:1px solid rgba(148,163,184,0.35); border-radius:14px; box-shadow:0 10px 30px rgba(15,23,42,0.05); }
    .card { padding:14px 16px; }
    .card-label { color:var(--muted); font-size:0.8rem; text-transform:uppercase; letter-spacing:0.08em; }
    .card-value { font-size:1.5rem; font-weight:700; margin-top:4px; }
    section { padding:18px; margin-top:16px; }
    table { width:100%; border-collapse:collapse; font-size:0.95rem; }
    th, td { border-bottom:1px solid var(--line); padding:8px 10px; text-align:left; vertical-align:top; }
    th { color:var(--muted); font-weight:700; }
    .kv-table th { width:220px; }
    .table-wrap { overflow:auto; padding:0; }
    .caption { margin:0 0 8px; color:var(--muted); }
    .plot { width:100%; height:auto; display:block; background:#fff; border:1px solid var(--line); border-radius:12px; }
    .plot-title { font-size:15px; fill:#0f172a; font-weight:700; }
    .axis { stroke:#475569; stroke-width:1.2; }
    .tick { fill:#475569; font-size:11px; }
    @media (max-width: 720px) { body { padding:16px; } .kv-table th { width:140px; } }
  </style>
</head>
<body>
  <main>""" + "".join(sections) + """</main>
</body>
</html>
"""

    output_path = Path(context["artifacts"]["qc_report_html"])
    output_path.write_text(html_text, encoding="utf-8")
    return ReportArtifact(
        status="completed",
        message="HTML report generated successfully.",
        path=str(output_path),
    )


def build_report_placeholder() -> ReportArtifact:
    return ReportArtifact(
        status="not_implemented",
        message="HTML reporting begins in Phase 5.",
        path="",
    )

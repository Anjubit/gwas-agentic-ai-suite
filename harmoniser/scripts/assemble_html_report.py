# ----------------------------------------------------------------------------
# What:    Assemble the static HTML harmonisation report from existing artifacts.
# Inputs:  --report-stats-json, --metadata-yaml, optional --outdir and --output-prefix
# Outputs: <prefix>.report.html
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from pathlib import Path

import pandas as pd
import yaml


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Assemble a static HTML GWAS harmonization report from existing artifacts.")
    parser.add_argument("--report-stats-json", required=True)
    parser.add_argument("--metadata-yaml", required=True)
    parser.add_argument("--outdir", default=None)
    parser.add_argument("--output-prefix", default=None)
    return parser


def _load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _base_prefix(metadata_path: Path) -> str:
    suffix = ".metadata.yaml"
    if metadata_path.name.endswith(suffix):
        return metadata_path.name[: -len(suffix)]
    return metadata_path.stem


def _package_versions(distributions: list[str]) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in distributions:
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _html_report_runtime_environment() -> dict:
    return {
        "component": "html_report_assembly",
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
        },
        "python_packages": _package_versions(
            [
                "pandas",
                "PyYAML",
            ]
        ),
        "active_cli_tools": {},
        "notes": [
            "Only packages directly used by the HTML report assembly helper are captured here.",
            "The HTML report remains a downstream presentation artifact and does not rerun harmonization or recompute report statistics.",
        ],
    }


def _format_number(value) -> str:
    if value is None:
        return "NA"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if value == 0:
            return "0"
        if abs(value) >= 1e4 or abs(value) < 1e-3:
            return f"{value:.6g}"
        return f"{value:,.6f}".rstrip("0").rstrip(".")
    return str(value)


def _format_text(value) -> str:
    if value is None:
        return "NA"
    return str(value)


def _html_table_from_pairs(rows: list[tuple[str, object]], *, headers: tuple[str, str] = ("Field", "Value")) -> str:
    frame = pd.DataFrame(rows, columns=list(headers))
    return _html_table(frame)


def _html_table(frame: pd.DataFrame) -> str:
    escaped = frame.copy()
    for column in escaped.columns:
        escaped[column] = escaped[column].map(lambda value: html.escape(_format_text(value)))
    table = escaped.to_html(index=False, classes="report-table", border=0, escape=False)
    return f'<div class="table-scroll">{table}</div>'


def _version_rows_from_environment(label: str, environment: dict | None) -> list[tuple[str, object]]:
    if not environment:
        return [(f"{label} status", "not_recorded")]
    rows: list[tuple[str, object]] = []
    python_info = environment.get("python", {}) or {}
    rows.append((f"{label} component", environment.get("component")))
    rows.append((f"{label} python_version", python_info.get("version")))
    rows.append((f"{label} python_executable", python_info.get("executable")))
    for package_name, version in (environment.get("python_packages", {}) or {}).items():
        rows.append((f"{label} package:{package_name}", version if version is not None else "not_available"))
    cli_tools = environment.get("active_cli_tools", {}) or {}
    if cli_tools:
        for tool_name, version in cli_tools.items():
            rows.append((f"{label} cli:{tool_name}", version if version is not None else "not_available"))
    else:
        rows.append((f"{label} active_cli_tools", "none_recorded"))
    notes = environment.get("notes", []) or []
    for idx, note in enumerate(notes, start=1):
        rows.append((f"{label} note_{idx}", note))
    return rows


def _summary_cards(rows: list[tuple[str, object]]) -> str:
    cards = []
    for label, value in rows:
        cards.append(
            f"""
            <div class="summary-card">
              <div class="summary-label">{html.escape(label)}</div>
              <div class="summary-value">{html.escape(_format_number(value))}</div>
            </div>
            """
        )
    return '<div class="summary-grid">' + "".join(cards) + "</div>"


def _figure_block(title: str, path: Path, description: str) -> str:
    return f"""
    <figure class="figure-card">
      <figcaption>{html.escape(title)}</figcaption>
      <button class="figure-button" type="button" data-figure-src="{html.escape(path.name)}" data-figure-title="{html.escape(title)}">
        <img src="{html.escape(path.name)}" alt="{html.escape(title)}" />
      </button>
      <p class="figure-note">{html.escape(description)}</p>
    </figure>
    """


def _featured_figure_block(title: str, image_path: Path, description: str, *, alternate_path: Path | None = None) -> str:
    links = [f'<a href="{html.escape(image_path.name)}" target="_blank" rel="noopener">Open PNG</a>']
    if alternate_path is not None:
        links.append(f'<a href="{html.escape(alternate_path.name)}" target="_blank" rel="noopener">Open SVG</a>')
    return f"""
    <figure class="featured-figure">
      <figcaption>{html.escape(title)}</figcaption>
      <button class="featured-figure-button" type="button" data-figure-src="{html.escape(image_path.name)}" data-figure-title="{html.escape(title)}">
        <img src="{html.escape(image_path.name)}" alt="{html.escape(title)}" />
      </button>
      <div class="figure-links">{' · '.join(links)}</div>
      <p class="figure-note">{html.escape(description)}</p>
    </figure>
    """


def _status_line(label: str, value: object) -> str:
    return f'<div class="status-line"><span class="status-label">{html.escape(label)}</span><span class="status-value">{html.escape(_format_text(value))}</span></div>'


def _review_table_rows(review_tables: dict) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    ordered = [
        "dbsnp_mismatch",
        "dbsnp_no_match",
        "derived_liftover_unmapped",
        "strand_ambiguous",
        "duplicate_variant",
        "multiallelic_style",
    ]
    for key in ordered:
        entry = review_tables.get(key, {})
        rows.append(
            {
                "review_bucket": key,
                "row_count": entry.get("row_count"),
                "output_build": entry.get("output_build"),
                "status": "populated" if (entry.get("row_count") or 0) > 0 else "implemented_unpopulated",
            }
        )
    return pd.DataFrame(rows)


def _top_hits_table(metadata: dict, limit: int = 10) -> pd.DataFrame:
    hits = metadata.get("summaries", {}).get("top_hits_snapshot", []) or []
    rows = []
    for hit in hits[:limit]:
        rows.append(
            {
                "snp_id": hit.get("snp_id"),
                "report_chr": hit.get("report_chr"),
                "pos": hit.get("pos"),
                "effect_allele": hit.get("effect_allele"),
                "other_allele": hit.get("other_allele"),
                "pvalue": _format_number(hit.get("pvalue")),
                "beta": _format_number(hit.get("beta")),
                "effect_allele_frequency": _format_number(hit.get("effect_allele_frequency")),
                "dbsnp_rsid_match_status": hit.get("dbsnp_rsid_match_status"),
            }
        )
    return pd.DataFrame(rows)


def _section(title: str, body: str, *, section_id: str | None = None) -> str:
    attr = f' id="{html.escape(section_id)}"' if section_id else ""
    return f'<section class="report-section"{attr}><h2>{html.escape(title)}</h2>{body}</section>'


def _report_scope_note(metadata: dict, stats: dict) -> str:
    input_path = metadata.get("input", {}).get("path")
    row_count = stats.get("inputs", {}).get("reporting_row_count")
    return (
        "<strong>Run scope:</strong> this report is based on the artifact set generated from input "
        f"<code>{html.escape(_format_text(input_path))}</code>. It summarizes the canonical filtered "
        f"GRCh37 reporting dataset for this run only ({html.escape(_format_number(row_count))} rows) and "
        "should not be interpreted as the original full summary-statistics file unless that exact file was "
        "used as the report input."
    )


def main() -> int:
    args = build_parser().parse_args()

    report_stats_path = Path(args.report_stats_json).resolve()
    metadata_path = Path(args.metadata_yaml).resolve()
    stats = _load_json(report_stats_path)
    metadata = _load_yaml(metadata_path)

    outdir = Path(args.outdir).resolve() if args.outdir else report_stats_path.parent.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    prefix = args.output_prefix or _base_prefix(metadata_path)
    report_path = outdir / f"{prefix}.report.html"

    study_context = metadata.get("study_context", {})
    builds = metadata.get("builds", {})
    report_semantics = metadata.get("report_ready_semantics", {})
    row_accounting = metadata.get("summaries", {}).get("row_accounting", {})
    tools = metadata.get("tools", {})
    harmonization_environment = metadata.get("runtime_environment", {})
    report_stats_environment = (stats.get("runtime_environment", {}) or {}).get("report_stats_helper", {})
    html_environment = _html_report_runtime_environment()
    review_tables = stats.get("metadata_context", {}).get("review_tables", {})
    stat_block = stats.get("statistics", {})
    plots = stats.get("plots", {})
    generated_at = datetime.now(timezone.utc).isoformat()

    summary_cards = _summary_cards(
        [
            ("Reporting Rows", stats.get("inputs", {}).get("reporting_row_count")),
            ("Lambda GC", stat_block.get("lambda_gc", {}).get("lambda_gc")),
            ("Minimum P-value", stat_block.get("pvalue_summary", {}).get("min")),
            ("P < 5e-8", stat_block.get("pvalue_summary", {}).get("count_below_5e8")),
            ("P < 1e-5", stat_block.get("pvalue_summary", {}).get("count_below_1e5")),
            ("dbSNP Confirmed", metadata.get("summaries", {}).get("dbsnp_annotation", {}).get("confirmed_count")),
            ("dbSNP Backfilled", metadata.get("summaries", {}).get("dbsnp_annotation", {}).get("backfilled_count")),
            ("Derived Unmapped", row_accounting.get("derived_unmapped_rows")),
        ]
    )

    run_context = (
        _status_line("Report title", "GWAS Harmonization Report")
        + _status_line("Generation timestamp", generated_at)
        + _status_line("Input dataset path", metadata.get("input", {}).get("path"))
        + _status_line("Phenotype / trait", study_context.get("phenotype_name"))
        + _status_line("Study type", study_context.get("study_type"))
        + _status_line("Ancestry label", study_context.get("ancestry_label"))
        + _status_line("Canonical build", builds.get("canonical_grch37", {}).get("build"))
        + _status_line("Derived build", builds.get("derived_grch38", {}).get("build"))
        + _status_line("Source build declared", builds.get("source_build_declared"))
        + _status_line("Source build inferred", "not_recorded")
        + _status_line("Source build assumed", builds.get("source_build_assumption_for_reference_check"))
    )

    tools_table = _html_table_from_pairs(
        [
            ("reference_check_tool", tools.get("reference_check_tool")),
            ("dbsnp_annotation_tool", tools.get("dbsnp_annotation_tool")),
            ("liftover_tool", tools.get("liftover_tool")),
        ],
        headers=("Tool / field", "Value"),
    )
    version_table = _html_table_from_pairs(
        _version_rows_from_environment("harmonization", harmonization_environment)
        + _version_rows_from_environment("report_stats", report_stats_environment)
        + _version_rows_from_environment("html_report", html_environment),
        headers=("Version provenance field", "Value"),
    )

    row_accounting_table = _html_table_from_pairs(
        [(key, _format_number(value)) for key, value in row_accounting.items()],
        headers=("Workflow step", "Row count"),
    )
    pvalue_table = _html_table_from_pairs(
        [(key, _format_number(value)) for key, value in stat_block.get("pvalue_summary", {}).items()],
        headers=("P-value metric", "Value"),
    )
    effect_table = _html_table_from_pairs(
        [(key, _format_number(value)) for key, value in stat_block.get("effect_summary_beta", {}).items()],
        headers=("Effect metric", "Value"),
    )
    frequency_table = _html_table_from_pairs(
        [(key, _format_number(value)) for key, value in stat_block.get("frequency_summary_effect_allele_frequency", {}).items()],
        headers=("Frequency metric", "Value"),
    )
    review_count_table = _html_table(_review_table_rows(review_tables))
    top_hits_table = _html_table(_top_hits_table(metadata)) if not _top_hits_table(metadata).empty else "<p>No top-hit snapshot recorded.</p>"

    review_lines = []
    for key in [
        "dbsnp_mismatch",
        "dbsnp_no_match",
        "derived_liftover_unmapped",
        "strand_ambiguous",
        "duplicate_variant",
        "multiallelic_style",
    ]:
        entry = review_tables.get(key, {})
        row_count = entry.get("row_count", 0)
        status = "implemented but unpopulated in this run" if row_count == 0 else f"{_format_number(row_count)} row(s)"
        review_lines.append(_status_line(key, status))

    methods_table = _html_table_from_pairs(
        [
            ("Reporting dataset", stats.get("inputs", {}).get("reporting_dataset_definition")),
            ("Effect field used", stats.get("field_semantics", {}).get("effect_field_v1")),
            ("Frequency field used", stats.get("field_semantics", {}).get("frequency_field_v1")),
            ("Chromosome field used", stats.get("field_semantics", {}).get("chromosome_field_v1")),
            ("Chromosome order", ", ".join(stats.get("field_semantics", {}).get("chromosome_order_v1", []))),
            ("Lambda GC definition", stats.get("transform_definitions", {}).get("lambda_gc_definition")),
            ("P-value clipping rule", stats.get("transform_definitions", {}).get("pvalue_clip_rule")),
            ("Derived build role", "Derived GRCh38 is summarized for provenance only; report statistics use canonical filtered GRCh37 output."),
        ],
        headers=("Method / semantics", "Definition"),
    )

    provenance_table = _html_table_from_pairs(
        [
            ("Report stats JSON", report_stats_path),
            ("Metadata YAML", metadata_path),
            ("Canonical filtered TSV", stats.get("inputs", {}).get("filtered_tsv_path")),
            ("Report HTML output", report_path),
            ("QQ plot", plots.get("qq_plot_png")),
            ("Manhattan plot", plots.get("manhattan_plot_png")),
            ("Effect-size plot", plots.get("effect_size_distribution_png")),
            ("Frequency plot", plots.get("frequency_distribution_png")),
            ("P-value plot", plots.get("pvalue_distribution_png")),
        ],
        headers=("Artifact", "Path"),
    )

    figure_grid = '<div class="figure-grid">' + "".join(
        [
            _figure_block("QQ Plot", Path(plots["qq_plot_png"]), "Observed versus expected association signal based on canonical filtered p-values."),
            _figure_block("Effect-size Distribution", Path(plots["effect_size_distribution_png"]), "Distribution of beta values used in the report."),
            _figure_block("Effect Allele Frequency Distribution", Path(plots["frequency_distribution_png"]), "Distribution of effect_allele_frequency values used in the report."),
            _figure_block("P-value Distribution", Path(plots["pvalue_distribution_png"]), "Distribution of p-values in the reporting dataset."),
        ]
    ) + "</div>"
    featured_manhattan = _featured_figure_block(
        "Manhattan Plot",
        Path(plots["manhattan_plot_png"]),
        "Genome-wide signal across cumulative genomic position on canonical GRCh37 filtered output. This figure is presented separately at larger scale because it is the primary genome-wide visual summary for the current run.",
        alternate_path=Path(plots["manhattan_plot_svg"]) if plots.get("manhattan_plot_svg") else None,
    )
    scope_note = _report_scope_note(metadata, stats)

    html_text = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>GWAS Harmonization Report</title>
  <style>
    :root {{
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #1b2430;
      --muted: #5d6b82;
      --border: #d9dee7;
      --accent: #1f4e79;
      --accent-soft: #e9f1f8;
      --warn: #8a5a00;
      --warn-soft: #fff4dd;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 0;
      background: linear-gradient(180deg, #eef3f8 0%, var(--bg) 260px);
      color: var(--text);
      font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .page {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 32px 24px 56px;
    }}
    .hero {{
      background: linear-gradient(135deg, #16324f 0%, #245b8f 100%);
      color: #fff;
      border-radius: 18px;
      padding: 28px 30px;
      box-shadow: 0 14px 36px rgba(15, 37, 61, 0.18);
      margin-bottom: 24px;
    }}
    .hero h1 {{
      margin: 0 0 6px;
      font-size: 34px;
      line-height: 1.1;
    }}
    .hero p {{
      margin: 0;
      color: rgba(255,255,255,0.88);
      max-width: 860px;
    }}
    .report-section {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 22px 24px;
      margin-bottom: 18px;
      box-shadow: 0 6px 18px rgba(27, 36, 48, 0.05);
    }}
    .report-section h2 {{
      margin: 0 0 14px;
      font-size: 22px;
      color: var(--accent);
    }}
    .report-section h3 {{
      margin: 18px 0 10px;
      font-size: 17px;
      color: var(--text);
    }}
    .summary-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
    }}
    .summary-card {{
      border: 1px solid var(--border);
      background: #fbfcfe;
      border-radius: 14px;
      padding: 14px 16px;
    }}
    .summary-label {{
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      margin-bottom: 6px;
    }}
    .summary-value {{
      font-size: 22px;
      font-weight: 700;
      color: var(--accent);
    }}
    .status-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 10px 20px;
    }}
    .status-line {{
      display: flex;
      justify-content: space-between;
      gap: 16px;
      border-bottom: 1px dashed var(--border);
      padding: 7px 0;
    }}
    .status-label {{
      color: var(--muted);
      font-weight: 600;
    }}
    .status-value {{
      text-align: right;
      word-break: break-word;
    }}
    .figure-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 16px;
    }}
    .figure-card {{
      margin: 0;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px;
      background: #fcfdff;
    }}
    .figure-card figcaption {{
      font-weight: 700;
      color: var(--accent);
      margin-bottom: 10px;
    }}
    .figure-card img {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #fff;
    }}
    .figure-note {{
      color: var(--muted);
      margin: 10px 0 0;
      font-size: 13px;
    }}
    .figure-button,
    .featured-figure-button {{
      display: block;
      width: 100%;
      padding: 0;
      border: none;
      background: transparent;
      cursor: zoom-in;
    }}
    .featured-figure {{
      margin: 0;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      background: #fcfdff;
    }}
    .featured-figure figcaption {{
      font-weight: 700;
      color: var(--accent);
      margin-bottom: 12px;
      font-size: 18px;
    }}
    .featured-figure img {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: #fff;
    }}
    .figure-links {{
      margin-top: 10px;
      font-size: 13px;
      color: var(--muted);
    }}
    .figure-links a {{
      color: var(--accent);
      text-decoration: none;
    }}
    .figure-links a:hover {{
      text-decoration: underline;
    }}
    .report-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
      min-width: 100%;
    }}
    .report-table th {{
      text-align: left;
      background: var(--accent-soft);
      color: var(--accent);
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
    }}
    .report-table td {{
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
      word-break: break-word;
    }}
    .report-table tr:last-child td {{
      border-bottom: none;
    }}
    .warning-box {{
      border: 1px solid #f2d087;
      background: var(--warn-soft);
      border-radius: 14px;
      padding: 14px 16px;
      color: #4d3b09;
      margin-top: 8px;
    }}
    .two-col {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 16px;
    }}
    .footnote {{
      color: var(--muted);
      font-size: 13px;
      margin-top: 10px;
    }}
    .table-scroll {{
      width: 100%;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }}
    .subset-note {{
      margin-top: 14px;
      padding: 12px 14px;
      border: 1px solid #c9dbec;
      background: #eef6fc;
      border-radius: 12px;
      color: #21486f;
    }}
    .lightbox {{
      position: fixed;
      inset: 0;
      background: rgba(10, 18, 28, 0.88);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 26px;
      z-index: 9999;
    }}
    .lightbox.is-open {{
      display: flex;
    }}
    .lightbox-inner {{
      max-width: min(1400px, 96vw);
      max-height: 94vh;
      width: 100%;
    }}
    .lightbox-topbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
      color: #fff;
      margin-bottom: 12px;
    }}
    .lightbox-title {{
      font-size: 16px;
      font-weight: 700;
    }}
    .lightbox-actions {{
      display: flex;
      gap: 10px;
      align-items: center;
    }}
    .lightbox-actions a,
    .lightbox-actions button {{
      appearance: none;
      border: 1px solid rgba(255,255,255,0.3);
      background: rgba(255,255,255,0.08);
      color: #fff;
      padding: 8px 12px;
      border-radius: 10px;
      cursor: pointer;
      font: inherit;
      text-decoration: none;
    }}
    .lightbox-image-wrap {{
      background: #fff;
      border-radius: 14px;
      padding: 10px;
    }}
    .lightbox img {{
      display: block;
      max-width: 100%;
      max-height: calc(94vh - 90px);
      width: auto;
      height: auto;
      margin: 0 auto;
    }}
    @media (max-width: 720px) {{
      .page {{ padding: 18px 14px 40px; }}
      .hero {{ padding: 22px 20px; }}
      .hero h1 {{ font-size: 28px; }}
      .status-line {{ flex-direction: column; align-items: flex-start; }}
      .status-value {{ text-align: left; }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header class="hero">
      <h1>GWAS Harmonization Report</h1>
      <p>Static HTML summary assembled from validated GWAS harmonization artifacts. This report is scientific and reproducible by design: it reads the canonical filtered output, structured metadata, review buckets, report-ready statistics, and pre-generated static plots without rerunning the harmonization workflow.</p>
      <div class="subset-note">{scope_note}</div>
    </header>

    {_section("Run Context", f'<div class="status-grid">{run_context}</div><h3>Tools</h3>{tools_table}<h3>Version Provenance</h3>{version_table}', section_id="run-context")}
    {_section("Executive Summary", summary_cards, section_id="executive-summary")}
    {_section("Manhattan Plot", featured_manhattan, section_id="manhattan")}
    {_section("Figures", figure_grid + '<p class="footnote">Click any figure to expand it in a full-screen modal, or use the dedicated file links where provided.</p>', section_id="figures")}

    {_section("Summary Tables", f'''
      <div class="two-col">
        <div><h3>Row Accounting</h3>{row_accounting_table}</div>
        <div><h3>Review Bucket Counts</h3>{review_count_table}</div>
      </div>
      <div class="two-col">
        <div><h3>P-value Summary</h3>{pvalue_table}</div>
        <div><h3>Effect Summary (beta)</h3>{effect_table}</div>
      </div>
      <div class="two-col">
        <div><h3>Frequency Summary (effect_allele_frequency)</h3>{frequency_table}</div>
        <div><h3>Top-hit Snapshot</h3>{top_hits_table}</div>
      </div>
    ''', section_id="summary-tables")}

    {_section("Review And Warnings", f'''
      <div class="status-grid">
        {"".join(review_lines)}
      </div>
      <div class="warning-box">
        <strong>Interpretation note:</strong> review categories are part of the current curated GWAS harmonization contract. Some categories are fully implemented but may be unpopulated in a given run. The report uses the canonical filtered GRCh37 output only, so retained flagged rows such as strand-ambiguous rows can still appear in statistics and figures when current policy allows them.
      </div>
    ''', section_id="review")}

    {_section("Methods And Semantics", methods_table, section_id="methods")}
    {_section("Artifact Appendix And Provenance", provenance_table + '<p class="footnote">Paths are recorded directly from emitted skill artifacts. Exact Python and package versions are shown above when they can be captured reliably from the active local environment.</p>', section_id="appendix")}
  </main>
  <div class="lightbox" id="figure-lightbox" aria-hidden="true">
    <div class="lightbox-inner">
      <div class="lightbox-topbar">
        <div class="lightbox-title" id="lightbox-title">Figure</div>
        <div class="lightbox-actions">
          <a id="lightbox-open" href="#" target="_blank" rel="noopener">Open in new tab</a>
          <button type="button" id="lightbox-close">Close</button>
        </div>
      </div>
      <div class="lightbox-image-wrap">
        <img id="lightbox-image" src="" alt="" />
      </div>
    </div>
  </div>
  <script>
    (function () {{
      const modal = document.getElementById('figure-lightbox');
      const modalImg = document.getElementById('lightbox-image');
      const modalTitle = document.getElementById('lightbox-title');
      const modalOpen = document.getElementById('lightbox-open');
      const modalClose = document.getElementById('lightbox-close');
      const buttons = document.querySelectorAll('[data-figure-src]');

      function closeModal() {{
        modal.classList.remove('is-open');
        modal.setAttribute('aria-hidden', 'true');
        modalImg.setAttribute('src', '');
        modalImg.setAttribute('alt', '');
      }}

      buttons.forEach((button) => {{
        button.addEventListener('click', () => {{
          const src = button.getAttribute('data-figure-src');
          const title = button.getAttribute('data-figure-title') || 'Figure';
          modalImg.setAttribute('src', src);
          modalImg.setAttribute('alt', title);
          modalTitle.textContent = title;
          modalOpen.setAttribute('href', src);
          modal.classList.add('is-open');
          modal.setAttribute('aria-hidden', 'false');
        }});
      }});

      modalClose.addEventListener('click', closeModal);
      modal.addEventListener('click', (event) => {{
        if (event.target === modal) {{
          closeModal();
        }}
      }});
      document.addEventListener('keydown', (event) => {{
        if (event.key === 'Escape' && modal.classList.contains('is-open')) {{
          closeModal();
        }}
      }});
    }})();
  </script>
</body>
</html>
"""

    report_path.write_text(html_text, encoding="utf-8")
    print(f"HTML report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

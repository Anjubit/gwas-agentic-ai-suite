from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from gwas_build_agent.models import BuildDetectionResult


REPORT_CSS = """
:root {
  --navy: #142b4a;
  --navy-soft: #203f67;
  --teal: #16847b;
  --teal-soft: #e8f5f3;
  --blue: #547ca7;
  --page: #f5f7f9;
  --card: #ffffff;
  --text: #1e2936;
  --muted: #657384;
  --border: #dfe5eb;
  --green: #26734d;
  --green-bg: #e9f5ee;
  --amber: #9a6700;
  --amber-bg: #fff7df;
  --orange: #a84d12;
  --orange-bg: #fff0e6;
  --red: #a33a3a;
  --red-bg: #fbecec;
  --shadow: 0 2px 10px rgba(20, 43, 74, 0.06);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--page);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica,
    Arial, sans-serif;
  line-height: 1.55;
}
.page { max-width: 1180px; margin: 0 auto; padding: 36px 28px 48px; }
.report-header {
  background: linear-gradient(135deg, var(--navy), var(--navy-soft));
  color: #fff;
  border-radius: 16px;
  padding: 32px 36px;
  box-shadow: var(--shadow);
  margin-bottom: 24px;
}
.eyebrow {
  margin: 0 0 6px;
  color: #a7e3dc;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}
h1 { margin: 0; font-size: clamp(1.8rem, 4vw, 2.6rem); line-height: 1.15; }
.subtitle { margin: 8px 0 0; color: #dbe6f1; font-size: 1.08rem; }
.dataset-name {
  display: inline-block;
  margin-top: 18px;
  max-width: 100%;
  color: #edf4f8;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.86rem;
  overflow-wrap: anywhere;
}
.panel {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow);
  padding: 26px;
  margin-bottom: 22px;
}
.panel h2 { margin: 0 0 18px; color: var(--navy); font-size: 1.2rem; }
.panel-intro { margin: -8px 0 20px; color: var(--muted); }
.result-panel { border-top: 5px solid var(--teal); padding-top: 24px; }
.result-panel.result-ambiguous { border-top-color: var(--amber); }
.result-panel.result-unknown { border-top-color: var(--red); }
.result-panel.result-error { border-top-color: #8f2020; }
.result-grid {
  display: grid;
  grid-template-columns:
    minmax(210px, 1.2fr) minmax(165px, 0.9fr) minmax(175px, 0.9fr)
    minmax(245px, 1.4fr);
  gap: 14px;
}
.result-item {
  min-width: 0;
  border-left: 1px solid var(--border);
  padding: 7px 16px;
}
.result-item:first-child { border-left: 0; padding-left: 0; }
.label {
  display: block;
  margin-bottom: 7px;
  color: var(--muted);
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
}
.build-value { color: var(--navy); font-size: 2.35rem; font-weight: 750; line-height: 1; }
.value { color: var(--navy); font-size: 1.03rem; font-weight: 700; overflow-wrap: anywhere; }
.badge {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 5px 10px;
  font-size: 0.76rem;
  font-weight: 750;
  letter-spacing: 0.025em;
}
.badge-high, .badge-success { color: var(--green); background: var(--green-bg); }
.badge-medium, .badge-ambiguous { color: var(--amber); background: var(--amber-bg); }
.badge-low { color: var(--orange); background: var(--orange-bg); }
.badge-none, .badge-unknown { color: var(--red); background: var(--red-bg); }
.badge-error { color: #8f2020; background: #f8dddd; }
.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(150px, 1fr));
  gap: 13px;
}
.metric-card {
  min-width: 0;
  background: #fbfcfd;
  border: 1px solid var(--border);
  border-radius: 11px;
  padding: 17px;
}
.metric-card .metric-value {
  color: var(--navy);
  font-size: 1.45rem;
  font-weight: 750;
  overflow-wrap: anywhere;
}
.comparison-row {
  display: grid;
  grid-template-columns: 90px 70px 1fr;
  gap: 14px;
  align-items: center;
  margin: 17px 0;
}
.comparison-name { color: var(--navy); font-weight: 750; }
.comparison-percent { color: var(--muted); font-variant-numeric: tabular-nums; }
.bar-track {
  height: 16px;
  overflow: hidden;
  background: #e9edf2;
  border: 1px solid #dde3e9;
  border-radius: 999px;
}
.bar-fill { height: 100%; border-radius: inherit; }
.bar-grch37 { background: var(--blue); }
.bar-grch38 { background: var(--teal); }
.evidence-list { display: grid; gap: 12px; }
.evidence-item {
  border: 1px solid var(--border);
  border-left: 4px solid var(--teal);
  border-radius: 9px;
  padding: 14px 16px;
  background: #fcfdfd;
}
.evidence-title { color: var(--navy); font-weight: 750; }
.evidence-meta { margin-top: 5px; color: var(--muted); font-size: 0.9rem; }
.path, code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.warning-card {
  border: 1px solid #e8cf8a;
  border-left: 5px solid #d69a16;
  border-radius: 10px;
  background: var(--amber-bg);
  padding: 17px 19px;
}
.warning-card ul { margin: 0; padding-left: 20px; }
.no-warning {
  border: 1px solid #bbdaca;
  border-left: 5px solid var(--green);
  border-radius: 10px;
  background: var(--green-bg);
  color: var(--green);
  padding: 16px 19px;
}
.details-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 28px;
}
.detail-row { padding: 11px 0; border-bottom: 1px solid #edf0f3; min-width: 0; }
.detail-value { overflow-wrap: anywhere; word-break: break-word; }
details {
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 12px;
  box-shadow: var(--shadow);
  margin-bottom: 22px;
}
summary {
  cursor: pointer;
  color: var(--navy);
  font-weight: 750;
  padding: 18px 22px;
}
details[open] summary { border-bottom: 1px solid var(--border); }
pre {
  max-height: 540px;
  overflow: auto;
  margin: 0;
  padding: 22px;
  background: #f8fafb;
  color: #26384a;
  font-size: 0.81rem;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}
table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
th {
  background: #eef3f6;
  color: var(--navy);
  font-size: 0.75rem;
  letter-spacing: 0.04em;
  text-align: left;
  text-transform: uppercase;
}
th, td { border-bottom: 1px solid var(--border); padding: 12px 11px; vertical-align: top; }
tbody tr:hover { background: #f8fafb; }
.table-wrap { overflow-x: auto; }
.footer {
  padding-top: 8px;
  color: var(--muted);
  font-size: 0.83rem;
  text-align: center;
}
@media (max-width: 900px) {
  .result-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .result-item, .result-item:first-child { border-left: 0; padding: 10px 4px; }
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .page { padding: 18px 14px 32px; }
  .report-header, .panel { padding: 22px 19px; border-radius: 12px; }
  .result-grid, .metric-grid, .details-grid { grid-template-columns: 1fr; }
  .comparison-row { grid-template-columns: 72px 58px 1fr; gap: 8px; }
}
"""


def _escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def _result_dict(result: BuildDetectionResult | dict[str, Any]) -> dict[str, Any]:
    return result.to_dict() if isinstance(result, BuildDetectionResult) else result


def _known_class(value: object, mapping: dict[str, str], fallback: str) -> str:
    return mapping.get(str(value).upper(), fallback)


def _result_class(status: object) -> str:
    return _known_class(
        status,
        {
            "BUILD_DETECTED": "result-success",
            "BUILD_INFERRED": "result-success",
            "AMBIGUOUS": "result-ambiguous",
            "UNKNOWN": "result-unknown",
            "ERROR": "result-error",
        },
        "result-unknown",
    )


def _status_badge(status: object) -> str:
    css_class = _known_class(
        status,
        {
            "BUILD_DETECTED": "badge-success",
            "BUILD_INFERRED": "badge-success",
            "AMBIGUOUS": "badge-ambiguous",
            "UNKNOWN": "badge-unknown",
            "ERROR": "badge-error",
        },
        "badge-unknown",
    )
    return f'<span class="badge {css_class}">{_escape(status)}</span>'


def _confidence_badge(confidence: object) -> str:
    normalized = str(confidence).upper()
    css_class = _known_class(
        normalized,
        {
            "HIGH": "badge-high",
            "MEDIUM": "badge-medium",
            "LOW": "badge-low",
            "NONE": "badge-none",
        },
        "badge-none",
    )
    label = f"{normalized} CONFIDENCE" if normalized != "NONE" else "NONE"
    return f'<span class="badge {css_class}">{_escape(label)}</span>'


def _number(value: object) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.6f}".rstrip("0").rstrip(".")
    return _escape(value)


def _rate(value: object) -> float | None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return min(1.0, max(0.0, numeric))


def _metric_cards(diagnostics: dict[str, Any]) -> str:
    metrics = (
        ("Variants sampled", "variants_sampled", "count"),
        ("Variants evaluable", "variants_evaluable", "count"),
        ("Unique IDs requested", "variant_ids_requested", "count"),
        ("GRCh37 matches", "grch37_matches", "count"),
        ("GRCh38 matches", "grch38_matches", "count"),
        ("GRCh37 match rate", "grch37_match_rate", "rate"),
        ("GRCh38 match rate", "grch38_match_rate", "rate"),
        ("Match-rate margin", "match_rate_margin", "rate"),
    )
    cards: list[str] = []
    for label, key, kind in metrics:
        if diagnostics.get(key) is None:
            continue
        value = diagnostics[key]
        rendered = (
            f"{float(value) * 100:.1f}%"
            if kind == "rate"
            else _number(value)
        )
        cards.append(
            '<div class="metric-card">'
            f'<span class="label">{_escape(label)}</span>'
            f'<div class="metric-value">{_escape(rendered)}</div>'
            "</div>"
        )
    return "".join(cards)


def _comparison_bars(diagnostics: dict[str, Any]) -> str:
    rate37 = _rate(diagnostics.get("grch37_match_rate"))
    rate38 = _rate(diagnostics.get("grch38_match_rate"))
    if rate37 is None and rate38 is None:
        return ""
    rows = []
    for name, rate, css_class in (
        ("GRCh37", rate37, "bar-grch37"),
        ("GRCh38", rate38, "bar-grch38"),
    ):
        if rate is None:
            continue
        percent = rate * 100
        rows.append(
            '<div class="comparison-row">'
            f'<div class="comparison-name">{name}</div>'
            f'<div class="comparison-percent">{percent:.1f}%</div>'
            '<div class="bar-track" role="img" '
            f'aria-label="{name} match rate {percent:.1f} percent">'
            f'<div class="bar-fill {css_class}" style="width:{percent:.3f}%"></div>'
            "</div></div>"
        )
    return "".join(rows)


def _evidence_section(payload: dict[str, Any]) -> str:
    evidence = payload.get("evidence") or []
    diagnostics = payload.get("diagnostics") or {}
    items: list[str] = []
    for record in evidence:
        if not isinstance(record, dict):
            continue
        source = record.get("source") or "evidence"
        field = record.get("field") or "unspecified"
        value = record.get("value")
        build = record.get("normalized_build")
        strength = record.get("strength")
        meta = [
            f"Field: {field}",
            f"Build: {build}" if build else "",
            f"Strength: {strength}" if strength else "",
        ]
        items.append(
            '<div class="evidence-item">'
            f'<div class="evidence-title">{_escape(source)}</div>'
            + (
                f'<div class="evidence-meta">{_escape(value)}</div>'
                if value not in (None, "")
                else ""
            )
            + f'<div class="evidence-meta">{_escape(" · ".join(x for x in meta if x))}</div>'
            "</div>"
        )

    explicit = diagnostics.get("explicit_result")
    if isinstance(explicit, dict):
        explicit_text = " · ".join(
            f"{key}: {explicit[key]}"
            for key in ("status", "genome_build", "confidence", "method")
            if explicit.get(key) not in (None, "")
        )
        items.append(
            '<div class="evidence-item">'
            '<div class="evidence-title">Explicit evidence stage</div>'
            f'<div class="evidence-meta">{_escape(explicit_text)}</div>'
            "</div>"
        )

    references = diagnostics.get("references")
    if isinstance(references, dict):
        for build, details in references.items():
            if not isinstance(details, dict):
                continue
            path = details.get("source_path")
            provider = details.get("provider_type")
            text = " · ".join(
                item
                for item in (
                    f"Provider: {provider}" if provider else "",
                    f"Path: {path}" if path else "",
                )
                if item
            )
            items.append(
                '<div class="evidence-item">'
                f'<div class="evidence-title">{_escape(build)} reference</div>'
                f'<div class="evidence-meta path">{_escape(text)}</div>'
                "</div>"
            )
    if not items:
        items.append(
            '<div class="evidence-item">'
            '<div class="evidence-title">No detailed evidence records available</div>'
            '<div class="evidence-meta">See the method and technical details for this result.</div>'
            "</div>"
        )
    return "".join(items)


def _warnings(payload: dict[str, Any]) -> str:
    warnings = payload.get("warnings") or []
    if not warnings:
        return '<div class="no-warning">No warnings reported.</div>'
    items = "".join(f"<li>{_escape(warning)}</li>" for warning in warnings)
    return f'<div class="warning-card"><ul>{items}</ul></div>'


def _run_details(
    payload: dict[str, Any],
    manifest: dict[str, Any] | None,
) -> str:
    diagnostics = payload.get("diagnostics") or {}
    details: list[tuple[str, object]] = []
    if manifest:
        for label, key in (
            ("Input file", "input_filename"),
            ("Input path", "input_path"),
            ("Metadata path", "metadata_path"),
            ("GRCh37 reference", "grch37_reference"),
            ("GRCh38 reference", "grch38_reference"),
            ("Generated at", "generated_at_utc"),
            ("Software version", "software_version"),
        ):
            value = manifest.get(key)
            if value not in (None, ""):
                details.append((label, value))
        parameters = manifest.get("parameters")
        if isinstance(parameters, dict):
            for key, value in parameters.items():
                if value not in (None, ""):
                    details.append((key.replace("_", " ").title(), value))
    else:
        for label, key in (
            ("Input path", "summary_path"),
            ("Metadata path", "metadata_path"),
        ):
            value = diagnostics.get(key)
            if value not in (None, ""):
                details.append((label, value))
    details.append(("Method", payload.get("method", "")))
    rendered = []
    for label, value in details:
        if value in (None, ""):
            continue
        rendered.append(
            '<div class="detail-row">'
            f'<span class="label">{_escape(label)}</span>'
            f'<div class="detail-value path">{_escape(value)}</div>'
            "</div>"
        )
    return "".join(rendered)


def write_json(payload: object, path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_tsv(results: list[dict], path: str | Path) -> None:
    fields = [
        "file",
        "status",
        "genome_build",
        "confidence",
        "method",
        "metadata",
        "warnings",
    ]
    lines = ["\t".join(fields)]
    for row in results:
        values = [
            str(row.get("file", "")),
            str(row.get("status", "")),
            str(row.get("genome_build", "")),
            str(row.get("confidence", "")),
            str(row.get("method", "")),
            str(row.get("metadata", "")),
            " | ".join(row.get("warnings", [])),
        ]
        lines.append(
            "\t".join(value.replace("\t", " ").replace("\n", " ") for value in values)
        )
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_single_html(
    result: BuildDetectionResult | dict[str, Any],
    path: str | Path,
    *,
    manifest: dict[str, Any] | None = None,
) -> None:
    payload = _result_dict(result)
    diagnostics = payload.get("diagnostics") or {}
    dataset_path = (
        (manifest or {}).get("input_path")
        or diagnostics.get("summary_path")
        or payload.get("file")
        or ""
    )
    dataset_name = (
        (manifest or {}).get("input_filename")
        or (Path(str(dataset_path)).name if dataset_path else "Dataset not recorded")
    )
    status = payload.get("status", "UNKNOWN")
    build = payload.get("genome_build", "UNKNOWN")
    confidence = payload.get("confidence", "NONE")
    method = payload.get("method", "none")
    metric_cards = _metric_cards(diagnostics)
    comparison = _comparison_bars(diagnostics)
    technical_payload: dict[str, Any] = {"result": payload}
    if manifest:
        technical_payload["run_manifest"] = manifest
    technical_json = json.dumps(technical_payload, indent=2, sort_keys=False)

    coordinate_panel = ""
    if metric_cards:
        coordinate_panel = (
            '<section class="panel"><h2>Coordinate evidence</h2>'
            '<p class="panel-intro">Values below are reported directly from the '
            "deterministic coordinate-concordance diagnostics.</p>"
            f'<div class="metric-grid">{metric_cards}</div></section>'
        )
    comparison_panel = ""
    if comparison:
        comparison_panel = (
            '<section class="panel"><h2>GRCh37 vs GRCh38 comparison</h2>'
            '<p class="panel-intro">Exact-coordinate match rates for evaluable '
            "variants.</p>"
            f"{comparison}</section>"
        )

    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GWAS Build Agent — {_escape(dataset_name)}</title>
  <style>{REPORT_CSS}</style>
</head>
<body>
  <main class="page">
    <header class="report-header">
      <p class="eyebrow">GWAS Build Agent</p>
      <h1>Genome Assembly Resolution Report</h1>
      <p class="subtitle">Deterministic and reference-backed build assessment</p>
      <div class="dataset-name">{_escape(dataset_name)}</div>
    </header>

    <section class="panel result-panel {_result_class(status)}">
      <h2>Main result</h2>
      <div class="result-grid">
        <div class="result-item">
          <span class="label">Genome build</span>
          <div class="build-value">{_escape(build)}</div>
        </div>
        <div class="result-item">
          <span class="label">Confidence</span>
          {_confidence_badge(confidence)}
        </div>
        <div class="result-item">
          <span class="label">Status</span>
          {_status_badge(status)}
        </div>
        <div class="result-item">
          <span class="label">Method</span>
          <div class="value"><code>{_escape(method)}</code></div>
        </div>
      </div>
    </section>

    {coordinate_panel}
    {comparison_panel}

    <section class="panel">
      <h2>Evidence and provenance</h2>
      <p class="panel-intro">How the build result was established and which
      deterministic resources contributed.</p>
      <div class="evidence-list">{_evidence_section(payload)}</div>
    </section>

    <section class="panel">
      <h2>Warnings</h2>
      {_warnings(payload)}
    </section>

    <section class="panel">
      <h2>Reproducibility and run details</h2>
      <div class="details-grid">{_run_details(payload, manifest)}</div>
    </section>

    <details>
      <summary>View technical details</summary>
      <pre>{_escape(technical_json)}</pre>
    </details>

    <footer class="footer">
      GWAS Build Agent — Research software for genome-build resolution in GWAS
      summary statistics.
    </footer>
  </main>
</body>
</html>
"""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(document, encoding="utf-8")


def write_run_bundle(
    result: BuildDetectionResult | dict[str, Any],
    output_dir: str | Path,
    *,
    manifest: dict[str, Any],
) -> dict[str, Path]:
    output = Path(output_dir)
    result_path = output / "result.json"
    manifest_path = output / "run_manifest.json"
    html_path = output / "html" / "index.html"
    payload = _result_dict(result)
    complete_manifest = dict(manifest)
    complete_manifest["outputs"] = {
        "result_json": str(result_path),
        "run_manifest_json": str(manifest_path),
        "html_report": str(html_path),
    }
    write_json(payload, result_path)
    write_json(complete_manifest, manifest_path)
    write_single_html(payload, html_path, manifest=complete_manifest)
    return {
        "result_json": result_path,
        "run_manifest_json": manifest_path,
        "html_report": html_path,
    }


def write_html(
    results: list[dict],
    path: str | Path,
    title: str = "GWAS Build Agent Report",
) -> None:
    counts: dict[str, int] = {}
    for row in results:
        key = str(row.get("genome_build", "UNKNOWN"))
        counts[key] = counts.get(key, 0) + 1
    cards = "".join(
        '<div class="metric-card">'
        f'<span class="label">{_escape(build)}</span>'
        f'<div class="metric-value">{count:,}</div></div>'
        for build, count in sorted(counts.items())
    )
    rows = []
    for row in results:
        warnings = row.get("warnings") or []
        warning_text = " | ".join(str(item) for item in warnings) or "None"
        rows.append(
            "<tr>"
            f'<td class="path">{_escape(row.get("file", ""))}</td>'
            f'<td>{_escape(row.get("genome_build", ""))}</td>'
            f'<td>{_confidence_badge(row.get("confidence", "NONE"))}</td>'
            f'<td><code>{_escape(row.get("method", ""))}</code></td>'
            f'<td>{_status_badge(row.get("status", "UNKNOWN"))}</td>'
            f"<td>{_escape(warning_text)}</td>"
            "</tr>"
        )
    document = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_escape(title)}</title>
  <style>{REPORT_CSS}</style>
</head>
<body>
  <main class="page">
    <header class="report-header">
      <p class="eyebrow">GWAS Build Agent</p>
      <h1>{_escape(title)}</h1>
      <p class="subtitle">Genome assembly resolution summary</p>
    </header>
    <section class="panel">
      <h2>Build summary</h2>
      <div class="metric-grid">{cards}</div>
    </section>
    <section class="panel">
      <h2>Dataset results</h2>
      <p class="panel-intro">Review AMBIGUOUS and UNKNOWN rows before
      coordinate-dependent analysis.</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>File</th><th>Build</th><th>Confidence</th>
          <th>Method</th><th>Status</th><th>Warnings</th></tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table>
      </div>
    </section>
    <footer class="footer">
      GWAS Build Agent — Research software for genome-build resolution in GWAS
      summary statistics.
    </footer>
  </main>
</body>
</html>
"""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(document, encoding="utf-8")

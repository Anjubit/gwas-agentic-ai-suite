from __future__ import annotations

import json
from pathlib import Path

from gwas_build_agent.cli import main
from gwas_build_agent.report import write_run_bundle, write_single_html


def _inferred_result() -> dict:
    return {
        "status": "BUILD_INFERRED",
        "genome_build": "GRCh38",
        "confidence": "HIGH",
        "method": "coordinate_concordance",
        "evidence": [
            {
                "source": "reference",
                "field": "coordinate_concordance",
                "value": "GRCh38: best_rate=0.919, margin=0.919",
                "normalized_build": "GRCh38",
                "strength": "strong",
                "details": {},
            }
        ],
        "warnings": ["Unsafe-looking value: <script>alert('x')</script>"],
        "diagnostics": {
            "variants_sampled": 1000,
            "variants_evaluable": 965,
            "variant_ids_requested": 980,
            "grch37_matches": 0,
            "grch38_matches": 887,
            "grch37_match_rate": 0.0,
            "grch38_match_rate": 0.919,
            "match_rate_margin": 0.919,
            "references": {
                "GRCh37": {
                    "provider_type": "raw_table",
                    "source_path": "/references/ref37.tsv.gz",
                },
                "GRCh38": {
                    "provider_type": "raw_table",
                    "source_path": "/references/ref38.tsv.gz",
                },
            },
        },
    }


def test_single_report_is_offline_responsive_and_escapes_content(tmp_path: Path):
    output = tmp_path / "index.html"
    manifest = {
        "input_filename": "study <one>.tsv",
        "input_path": "/data/study <one>.tsv",
        "software_version": "1.0.0",
    }
    write_single_html(_inferred_result(), output, manifest=manifest)
    document = output.read_text(encoding="utf-8")

    assert "Genome Assembly Resolution Report" in document
    assert "BUILD_INFERRED" in document
    assert "GRCh38" in document
    assert 'style="width:0.000%"' in document
    assert 'style="width:91.900%"' in document
    assert "<details>" in document
    assert "study &lt;one&gt;.tsv" in document
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in document
    assert "<script" not in document.lower()
    assert "<link" not in document.lower()
    assert "http://" not in document.lower()
    assert "https://" not in document.lower()


def test_run_bundle_preserves_result_and_expected_layout(tmp_path: Path):
    result = _inferred_result()
    paths = write_run_bundle(
        result,
        tmp_path / "run_name",
        manifest={"input_filename": "study.tsv", "input_path": "/data/study.tsv"},
    )

    assert paths["result_json"] == tmp_path / "run_name" / "result.json"
    assert paths["run_manifest_json"] == tmp_path / "run_name" / "run_manifest.json"
    assert paths["html_report"] == tmp_path / "run_name" / "html" / "index.html"
    assert json.loads(paths["result_json"].read_text(encoding="utf-8")) == result
    manifest = json.loads(paths["run_manifest_json"].read_text(encoding="utf-8"))
    assert manifest["outputs"]["html_report"] == str(paths["html_report"])


def test_detect_output_writes_bundle_without_changing_json_stdout(
    tmp_path: Path, capsys
):
    summary = tmp_path / "study-Build37.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t100\n", encoding="utf-8")
    output = tmp_path / "results" / "explicit_run"

    exit_code = main(["detect", str(summary), "--output", str(output), "--json"])
    stdout_result = json.loads(capsys.readouterr().out)
    saved_result = json.loads((output / "result.json").read_text(encoding="utf-8"))

    assert exit_code == 0
    assert stdout_result == saved_result
    assert stdout_result["genome_build"] == "GRCh37"
    assert (output / "run_manifest.json").is_file()
    assert (output / "html" / "index.html").is_file()

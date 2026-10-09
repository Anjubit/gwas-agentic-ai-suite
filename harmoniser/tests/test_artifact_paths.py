"""Output file names must keep the full prefix, including dots (e.g. run IDs like v0.3)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("run_canonical_grch37", ROOT / "scripts" / "run_canonical_grch37.py")
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)


def test_prefix_with_dots_is_not_treated_as_a_file_extension(tmp_path):
    paths = runner._artifact_paths(tmp_path, "howard2019-10k-v0.3-canonical-grch37")
    assert paths["canonical_harmonized_tsv_gz"].name == "howard2019-10k-v0.3-canonical-grch37.harmonized.tsv.gz"
    assert paths["canonical_filtered_tsv_gz"].name == "howard2019-10k-v0.3-canonical-grch37.filtered.tsv.gz"
    assert paths["qc_metrics_json"].name == "howard2019-10k-v0.3-canonical-grch37.qc_metrics.json"
    assert paths["derived_harmonized_tsv_gz"].name == "howard2019-10k-v0.3-derived-grch38.harmonized.tsv.gz"
    assert paths["metadata_yaml"].name == "howard2019-10k-v0.3-canonical-grch37.metadata.yaml"
    assert paths["run_log"].name == "howard2019-10k-v0.3-canonical-grch37.run.log"


def test_legacy_cli_artifact_paths_keep_dotted_prefix(tmp_path):
    from gwas_pipeline.schema import build_artifact_paths

    paths = build_artifact_paths(tmp_path, "study-v1.2")
    assert Path(paths.harmonized_tsv_gz).name == "study-v1.2.harmonized.tsv.gz"
    assert Path(paths.qc_report_html).name == "study-v1.2.qc_report.html"

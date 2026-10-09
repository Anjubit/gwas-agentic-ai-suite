from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1
from gwas_agentic_ai.contracts.enums import GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.evidence import (
    EvidenceQueryPolicyV1,
    EvidenceRequestV1,
    EvidenceSource,
    EvidenceTargetType,
    EvidenceTargetV1,
    QueryExpansionMethod,
)
from gwas_agentic_ai.contracts.postgwas import PostGWASOperation, PostGWASResultV1
from gwas_agentic_ai.tools.postgwas.validation import sha256_file


def artifact(path: Path, artifact_id: str, role: str) -> ArtifactRefV1:
    return ArtifactRefV1(
        artifact_id=artifact_id,
        role=role,
        uri=path.resolve().as_uri(),
        sha256=sha256_file(path),
        size_bytes=path.stat().st_size,
    )


def make_evidence_request(tmp_path: Path, *, query: str = "GENE1 disease GWAS") -> EvidenceRequestV1:
    canonical_path = tmp_path / "canonical.tsv"
    canonical_path.write_text("source_row_id\tsnp_id\nrow-1\trs1\n", encoding="utf-8")
    ranking_path = tmp_path / "gene_ranking.tsv"
    ranking_path.write_text(
        "gene_id\tgene_symbol\tprioritisation_score\nENSG1\tGENE1\t3.5\n",
        encoding="utf-8",
    )
    provenance = ProvenanceLinkV1(run_id="run-evidence", recorded_at=datetime.now(UTC))
    result = PostGWASResultV1(
        analysis_id="postgwas-1",
        status=ResultStatus.SUCCEEDED,
        canonical_input=artifact(canonical_path, "canonical-ready", "analysis_ready_sumstats"),
        genome_build=GenomeBuild.GRCH37,
        operations_requested=[PostGWASOperation.DETERMINISTIC_GENE_RANKING],
        operations_completed=[PostGWASOperation.DETERMINISTIC_GENE_RANKING],
        gene_ranking_artifact=artifact(ranking_path, "gene-ranking", "gene_ranking"),
        provenance=provenance,
    )
    result_path = tmp_path / "postgwas_result.json"
    result_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return EvidenceRequestV1(
        request_id="evidence-1",
        originating_analysis_id=result.analysis_id,
        postgwas_result=result,
        postgwas_result_artifact=artifact(
            result_path, "postgwas-result", "postgwas_result_contract"
        ),
        targets=[
            EvidenceTargetV1(
                target_id="gene-GENE1",
                target_type=EvidenceTargetType.GENE,
                target_identifier="GENE1",
                phenotype="fixture disease",
                analysis_context="deterministic gene prioritisation",
                original_query=query,
                source_artifact=result.gene_ranking_artifact,
                source_field="gene_symbol",
            )
        ],
        requested_sources=[EvidenceSource.PUBMED, EvidenceSource.EUROPE_PMC],
        query_policy=EvidenceQueryPolicyV1(
            policy_id="structured-biomedical-search",
            policy_version="1.0.0",
            max_results_per_source=5,
            expansion_method=QueryExpansionMethod.DETERMINISTIC_RULES,
            cache_enabled=False,
        ),
        provenance=provenance,
    )


def make_fake_litagent(tmp_path: Path) -> Path:
    root = tmp_path / "fake-litagent"
    package = root / "src" / "litagent"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "literature-evidence-agent"\nversion = "0.2.0"\n',
        encoding="utf-8",
    )
    code = '''
import json, pathlib, sys
from datetime import datetime, timezone

args = sys.argv[1:]
assert args[0] == "search"
query = args[1]
out = pathlib.Path(args[args.index("--out") + 1])
include_arxiv = args[args.index("--include-arxiv") + 1]
out.mkdir(parents=True, exist_ok=True)
expanded = [query]
if "GWAS" in query.upper():
    expanded.extend([query + " functional evidence", query + " replication"])
(out / "query.json").write_text(json.dumps({
    "query": query, "expanded_queries": expanded, "include_arxiv": include_arxiv
}, indent=2), encoding="utf-8")
errors = []
articles = []
if query == "API_FAIL":
    errors = ["PubMed: RuntimeError: unavailable", "Europe PMC: RuntimeError: unavailable"]
elif query != "NO_RESULTS":
    articles = [
        {
            "source": "PubMed", "source_id": "12345", "title": "GENE1 study",
            "abstract": "GENE1 was associated with the fixture phenotype.",
            "authors": ["A Author"], "year": 2024, "journal": "Fixture Journal",
            "doi": "https://doi.org/10.1000/fixture", "pmid": "12345", "pmcid": None,
            "arxiv_id": None, "url": "https://pubmed.ncbi.nlm.nih.gov/12345/",
            "pdf_url": None, "publication_type": None, "peer_reviewed": None,
            "is_preprint": False, "access_status": "ABSTRACT_ONLY", "oa_url": None,
            "license": None, "cited_by_count": None, "retrieval_notes": []
        },
        {
            "source": "Europe PMC", "source_id": "MED:12345", "title": "GENE1 study",
            "abstract": "GENE1 was associated with the fixture phenotype.",
            "authors": ["A Author", "B Author"], "year": 2024,
            "journal": "Fixture Journal", "doi": "10.1000/FIXTURE", "pmid": "12345",
            "pmcid": "PMC999", "arxiv_id": None, "url": "https://europepmc.org/article/MED/12345",
            "pdf_url": None, "publication_type": None, "peer_reviewed": None,
            "is_preprint": False, "access_status": "FULL_TEXT_OA",
            "oa_url": "https://europepmc.org/articles/PMC999", "license": "CC BY",
            "cited_by_count": 2, "retrieval_notes": []
        },
        {
            "source": "Europe PMC", "source_id": "MED:67890", "title": "Title-only record",
            "abstract": "", "authors": [], "year": 2020, "journal": None, "doi": None,
            "pmid": "67890", "pmcid": None, "arxiv_id": None,
            "url": "https://europepmc.org/article/MED/67890", "pdf_url": None,
            "publication_type": None, "peer_reviewed": None, "is_preprint": False,
            "access_status": "UNKNOWN_ACCESS", "oa_url": None, "license": None,
            "cited_by_count": None, "retrieval_notes": []
        }
    ]
(out / "articles.json").write_text(json.dumps(articles, indent=2), encoding="utf-8")
(out / "manifest.json").write_text(json.dumps({
    "created_at": datetime.now(timezone.utc).isoformat(),
    "sources_requested": ["PubMed", "Europe PMC"],
    "article_count": len(articles), "errors": errors,
    "policy": {"paywall_bypass": False, "abstract_fulltext_distinction": True}
}, indent=2), encoding="utf-8")
if query == "MALFORMED":
    (out / "articles.json").write_text("{broken", encoding="utf-8")
print("Articles:", len(articles))
'''
    (package / "cli.py").write_text(code, encoding="utf-8")
    return root

from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json
from .http import HTTPClient
from .models import SearchRun
from .router import should_include_arxiv, expand_query
from .dedup import merge_articles
from .access import resolve_access
from .sources import pubmed, europe_pmc, arxiv

def execute_search(query: str, outdir: Path, max_results: int = 10, include_arxiv: str = "auto") -> SearchRun:
    outdir.mkdir(parents=True, exist_ok=True)
    client = HTTPClient()
    expanded = expand_query(query)
    use_arxiv = should_include_arxiv(query, include_arxiv)
    sources = ["PubMed", "Europe PMC"] + (["arXiv"] if use_arxiv else [])

    articles = []
    errors = []
    # Search the main query only by default to control API traffic.
    try:
        articles += pubmed.search(expanded[0], max_results=max_results, client=client)
    except Exception as e:
        errors.append(f"PubMed: {type(e).__name__}: {e}")
    try:
        articles += europe_pmc.search(expanded[0], max_results=max_results, client=client)
    except Exception as e:
        errors.append(f"Europe PMC: {type(e).__name__}: {e}")
    if use_arxiv:
        try:
            articles += arxiv.search(expanded[0], max_results=max_results, client=client)
        except Exception as e:
            errors.append(f"arXiv: {type(e).__name__}: {e}")

    articles = merge_articles(articles)
    for a in articles:
        try:
            resolve_access(a, client=client)
        except Exception as e:
            a.retrieval_notes.append(f"Access resolution error: {type(e).__name__}")

    run = SearchRun(
        query=query,
        expanded_queries=expanded,
        sources=sources,
        include_arxiv=include_arxiv,
        created_at=datetime.now(timezone.utc).isoformat(),
        articles=articles,
    )
    (outdir / "query.json").write_text(json.dumps({
        "query": query,
        "expanded_queries": expanded,
        "include_arxiv": include_arxiv,
    }, indent=2), encoding="utf-8")
    (outdir / "articles.json").write_text(
        json.dumps([a.model_dump() for a in articles], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (outdir / "manifest.json").write_text(json.dumps({
        "created_at": run.created_at,
        "sources_requested": sources,
        "article_count": len(articles),
        "errors": errors,
        "policy": {
            "paywall_bypass": False,
            "preprints_separated": True,
            "abstract_fulltext_distinction": True,
        },
    }, indent=2), encoding="utf-8")
    return run

def execute_ask(query: str, outdir: Path, provider: str = "ollama", model: str = "qwen3:4b", max_results: int = 10, include_arxiv: str = "auto", temperature: float = 0.1):
    import time
    from .llm_reasoning import synthesize
    t0=time.perf_counter()
    run=execute_search(query,outdir,max_results=max_results,include_arxiv=include_arxiv)
    retrieval_s=time.perf_counter()-t0
    answer=synthesize(query,run.articles,provider,model,temperature)
    metrics={
        "retrieval_latency_s":retrieval_s,
        "llm_latency_s":answer.get("latency_s"),
        "end_to_end_latency_s":time.perf_counter()-t0,
        "prompt_tokens":answer.get("prompt_tokens"),
        "completion_tokens":answer.get("completion_tokens"),
        "total_tokens":answer.get("total_tokens"),
        "tokens_per_s":answer.get("tokens_per_s"),
        "citation_validation":answer.get("citation_validation"),
        "pmid_grounding":(answer.get("pmid_grounding") or {}).get("counts"),
        "provider_raw_metrics":answer.get("raw_metrics",{}),
    }
    (outdir/"answer.json").write_text(json.dumps(answer,indent=2,ensure_ascii=False),encoding="utf-8")
    (outdir/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf-8")
    manifest=json.loads((outdir/"manifest.json").read_text(encoding="utf-8"))
    manifest.update({"provider":provider,"model":model,"temperature":temperature,"llm_reasoning":True})
    (outdir/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return run,answer,metrics

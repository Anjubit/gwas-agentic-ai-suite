from __future__ import annotations
import re

AI_TERMS = {
    "llm", "large language model", "language model", "agent", "agentic", "multi-agent",
    "rag", "retrieval augmented", "transformer", "gpt", "bert", "deepseek", "qwen",
    "gemma", "ollama", "biomni", "clawbio", "neuroclaw", "ai scientist",
}

def should_include_arxiv(query: str, mode: str = "auto") -> bool:
    if mode == "yes":
        return True
    if mode == "no":
        return False
    q = query.lower()
    return any(term in q for term in AI_TERMS)

def expand_query(query: str) -> list[str]:
    # Deliberately conservative: the base query is always preserved.
    q = " ".join(query.split())
    expansions = [q]
    if re.search(r"\bGWAS\b|genome[- ]wide association", q, re.I):
        expansions += [f"{q} functional evidence", f"{q} replication"]
    if any(x in q.lower() for x in ["llm", "language model", "agent", "agentic"]):
        expansions += [f"{q} benchmark", f"{q} biomedical"]
    # de-duplicate while preserving order
    seen, out = set(), []
    for x in expansions:
        if x.lower() not in seen:
            out.append(x)
            seen.add(x.lower())
    return out[:3]

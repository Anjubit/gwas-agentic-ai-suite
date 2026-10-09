# Example commands

Biomedical query without arXiv by default:

```bash
litagent search "SNCA Parkinson disease GWAS" --max-results 15
```

AI/LLM query with automatic arXiv routing:

```bash
litagent search "LLM agents for biomedical research" --include-arxiv auto --max-results 15
```

Force arXiv on:

```bash
litagent search "GWAS harmonization AI" --include-arxiv yes
```

Force arXiv off:

```bash
litagent search "LLM agents for biomedical research" --include-arxiv no
```

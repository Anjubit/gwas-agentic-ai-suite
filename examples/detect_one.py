from gwas_build_agent.agent import GenomeBuildAgent

agent = GenomeBuildAgent()
result = agent.detect("study.tsv.gz", metadata_path="study.tsv.gz-meta.yaml")
print(result.to_dict())

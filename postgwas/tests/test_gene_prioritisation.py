from gwas_postgwas.annotation.gene_mapping import GeneEvidence
from gwas_postgwas.prioritisation.gene_scoring import CAUSALITY_LIMITATION, prioritise_genes


def evidence(gene, locus, method, p, distance=0):
    return GeneEvidence(
        locus, "lead", p, "rs", gene, gene, method, distance, "",
        "GRCh37", "test", method,
    )


def test_tier_precedence_and_multi_locus_tie_breaking():
    rows = [
        evidence("GENE_NEAR", "L1", "nearest", 1e-10, 1),
        evidence("GENE_OVER", "L1", "overlap", 1e-6),
        evidence("GENE_CODE", "L1", "coding_consequence", 1e-4),
        evidence("GENE_OVER2", "L1", "overlap", 1e-6),
        evidence("GENE_OVER2", "L2", "overlap", 2e-6),
    ]
    ranked = prioritise_genes(rows)
    assert [row.gene_id for row in ranked] == ["GENE_CODE", "GENE_OVER2", "GENE_OVER", "GENE_NEAR"]
    assert ranked[1].supporting_loci == 2
    assert ranked[0].limitations == CAUSALITY_LIMITATION


def test_deterministic_stable_identifier_tie_break():
    rows = [evidence("ENSG2", "L1", "proximity", 0.1, 20), evidence("ENSG1", "L1", "proximity", 0.1, 20)]
    first = prioritise_genes(rows)
    second = prioritise_genes(reversed(rows))
    assert [item.gene_id for item in first] == ["ENSG1", "ENSG2"]
    assert first == second


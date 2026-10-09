from gwas_postgwas.loci.locus_definition import ParsedClump, construct_loci


def test_locus_construction_preserves_members_and_label():
    loci = construct_loci(
        [ParsedClump("1", "rs1", 100, 2e-5, ("rs2", "rs1"))],
        p1=1e-4, p2=0.01, r2=0.2, kb=250,
        reference_panel="ref", ancestry="EUR", genome_build="GRCh37",
        method="plink1.9", command_used=["plink", "--clump"],
    )
    assert loci[0].locus_label == "exploratory"
    assert loci[0].clump_members == ("rs1", "rs2")
    assert loci[0].number_of_members == 2


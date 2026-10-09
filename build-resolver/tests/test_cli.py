from gwas_build_agent.cli import build_parser


def test_reference_cli_formats_and_threshold_alias():
    parser = build_parser()
    args = parser.parse_args(
        [
            "detect",
            "study.tsv",
            "--infer-coordinates",
            "--grch37-reference",
            "grch37.txt.gz",
            "--grch38-reference",
            "grch38.sqlite",
            "--sample-size",
            "2000",
            "--min-evaluable-variants",
            "1000",
            "--min-match-rate",
            "0.75",
            "--min-match-rate-difference",
            "0.15",
            "--output",
            "results/run-name",
        ]
    )
    assert args.sample_size == 2000
    assert args.min_evaluable == 1000
    assert args.min_match_rate == 0.75
    assert args.min_match_rate_difference == 0.15
    assert args.output.name == "run-name"

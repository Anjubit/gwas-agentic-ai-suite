# Architecture

The package follows a deterministic evidence hierarchy and separates orchestration from scientific operations.

```text
CLI / Python API
      |
GenomeBuildAgent
      |-- metadata_reader
      |-- header_detector
      |-- filename_detector
      |-- evidence_combiner
      |-- coordinate_inference (optional)
              |
              |-- column_detector
              |-- reference format resolver
                    |-- raw TSV/TXT/GZ provider
                    |-- SQLite provider
      |
BuildDetectionResult
```

## Design rules

1. Strong explicit evidence outranks weak filename evidence.
2. Strong explicit conflicts become `AMBIGUOUS`.
3. Reference inference is deterministic and requires local reference mappings.
4. Coordinate inference can replace weak filename-only evidence but does not silently override strong metadata/header evidence.
5. Optional coordinate validation can turn an explicit-vs-reference conflict into `AMBIGUOUS`.
6. Insufficient data produces `UNKNOWN` rather than a guess.
7. Large GWAS files are streamed.
8. Reference data are external to the Git repository.

## Reference provider contract

Coordinate inference samples the GWAS first, then sends the bounded set of
identifiers and coordinate-only queries to each provider. A provider returns
only matching identifier-coordinate sets and coordinates.

The raw provider streams each reference once and retains only requested hits.
The SQLite provider performs bounded indexed queries. SQLite selection requires
the real SQLite file signature; gzip selection requires gzip magic. This avoids
treating a valid `.txt.gz` table as a database.

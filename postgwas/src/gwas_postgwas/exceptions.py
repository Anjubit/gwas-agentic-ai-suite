"""Structured package exceptions."""


class PostGWASError(Exception):
    """Base class for deterministic post-GWAS failures."""

    code = "postgwas_error"


class InputValidationError(PostGWASError):
    code = "input_validation_failed"


class GenomeBuildMismatchError(PostGWASError):
    code = "genome_build_mismatch"


class ReferencePanelError(PostGWASError):
    code = "reference_panel_error"


class ExternalToolError(PostGWASError):
    code = "external_tool_error"


class AnnotationError(PostGWASError):
    code = "annotation_error"


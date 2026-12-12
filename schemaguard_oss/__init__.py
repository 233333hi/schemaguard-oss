"""SchemaGuard OSS v1.0.0 (MIT Core) — Offline JSON-Schema Validator, 3-Provider Tool Linter & JSON Repairer."""

from __future__ import annotations

from .core import (
    SANDBOX_PRESETS,
    LintFinding,
    ProviderLintReport,
    RepairResult,
    ValidationErrorItem,
    ValidationResult,
    __version__,
    audit_preset,
    lint_tool_schema,
    repair_llm_json,
    validate_payload,
)

__all__ = [
    "__version__",
    "SANDBOX_PRESETS",
    "ValidationErrorItem",
    "ValidationResult",
    "LintFinding",
    "ProviderLintReport",
    "RepairResult",
    "repair_llm_json",
    "validate_payload",
    "lint_tool_schema",
    "audit_preset",
]

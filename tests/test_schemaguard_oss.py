"""Standalone tests for SchemaGuard OSS v1.0.0 (MIT Core)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

from schemaguard_oss import (
    __version__,
    audit_preset,
    lint_tool_schema,
    repair_llm_json,
    validate_payload,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_core_is_pure_stdlib_ast() -> None:
    assert __version__ == "1.0.0"
    tree = ast.parse((REPO_ROOT / "schemaguard_oss" / "core.py").read_text(encoding="utf-8"))
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    non_stdlib = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in stdlib:
                    non_stdlib.append(top)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            top = node.module.split(".")[0]
            if top not in stdlib:
                non_stdlib.append(top)
    assert non_stdlib == []


def test_repair_validate_and_provider_lint_oracles() -> None:
    a1 = audit_preset("broken_fenced_agent_json")
    assert a1["repair"]["ok"] is True
    assert "strip_markdown_fence" in a1["repair"]["repairs_applied"]
    assert "close_truncated_delimiters" in a1["repair"]["repairs_applied"]
    assert [e["path"] for e in a1["validation"]["errors"]] == ["$.items[2].score"]

    a2 = audit_preset("provider_strict_pitfalls")
    assert a2["provider_lint"]["provider_passed"]["openai_strict"] is False
    assert a2["provider_lint"]["provider_passed"]["gemini_functions"] is False

    a3 = audit_preset("clean_valid_payload")
    assert a3["validation"]["valid"] is True and a3["provider_lint"]["compatible_all"] is True


def test_cli_self_test() -> None:
    cp = subprocess.run([sys.executable, "-m", "schemaguard_oss.cli", "self-test"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
    assert cp.returncode == 0, cp.stderr
    assert json.loads(cp.stdout)["ok"] is True

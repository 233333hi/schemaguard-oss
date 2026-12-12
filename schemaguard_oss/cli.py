"""Minimal MIT CLI for SchemaGuard OSS v1.0.0 (`validate`, `repair`, `lint-schema`, `self-test`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .core import __version__, audit_preset, lint_tool_schema, repair_llm_json, validate_payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="schemaguard-oss",
        description="SchemaGuard OSS v1.0.0 (MIT) — Offline JSON-Schema Validator, 3-Provider Linter & LLM-JSON Repairer",
    )
    sub = ap.add_subparsers(dest="subcmd", required=True)

    p_val = sub.add_parser("validate", help="Validate payload against JSON Schema")
    p_val.add_argument("--schema", required=True)
    p_val.add_argument("--payload", default="-")
    p_val.add_argument("--repair", action="store_true")

    p_rep = sub.add_parser("repair", help="Deterministically repair broken LLM JSON")
    p_rep.add_argument("input", nargs="?", default="-")

    p_lnt = sub.add_parser("lint-schema", help="Lint tool schema for OpenAI Strict, Anthropic & Gemini")
    p_lnt.add_argument("--schema", required=True)
    p_lnt.add_argument("--tool-name", default="tool")

    sub.add_parser("self-test", help="Run offline pure-stdlib verification")

    args = ap.parse_args(argv)
    if args.subcmd == "validate":
        schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
        raw = sys.stdin.read() if args.payload == "-" else Path(args.payload).read_text(encoding="utf-8")
        data = repair_llm_json(raw).parsed if args.repair else json.loads(raw)
        res = validate_payload(data, schema)
        print(json.dumps(res.to_dict(), indent=2))
        return res.exit_code

    if args.subcmd == "repair":
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        rep = repair_llm_json(raw)
        print(json.dumps(rep.to_dict(), indent=2))
        return 0 if rep.ok else 1

    if args.subcmd == "lint-schema":
        schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
        rep = lint_tool_schema(schema, tool_name=args.tool_name)
        print(json.dumps(rep.to_dict(), indent=2))
        return rep.exit_code

    a1 = audit_preset("broken_fenced_agent_json")
    a2 = audit_preset("provider_strict_pitfalls")
    a3 = audit_preset("clean_valid_payload")
    ok = (
        a1["repair"]["ok"] is True
        and any(e["path"] == "$.items[2].score" for e in a1["validation"]["errors"])
        and a2["provider_lint"]["provider_passed"]["openai_strict"] is False
        and a2["provider_lint"]["provider_passed"]["gemini_functions"] is False
        and a3["validation"]["valid"] is True
        and a3["provider_lint"]["compatible_all"] is True
    )
    print(json.dumps({"ok": ok, "version": __version__}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

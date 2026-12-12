"""SchemaGuard Core Engine: Offline JSON-Schema Contract Validator, 3-Provider Strict
Tool-Schema Linter (OpenAI Strict Mode, Anthropic Tool Use, Gemini FunctionDeclaration),
and Deterministic Broken-LLM-JSON Auto-Repairer.

100% Pure Python standard library (zero external dependencies, zero network calls).
Copied byte-identical to MIT `schemaguard-oss`.
"""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

__version__ = "1.0.0"

_FENCE_RX = re.compile(r"```(?:json|JSON)?\s*\n(.*?)```", re.DOTALL)
_OPEN_FENCE_RX = re.compile(r"^\s*```(?:json|JSON)?\s*\n?", re.MULTILINE)
_CLOSE_FENCE_RX = re.compile(r"\n?```\s*$")

_OPENAI_UNSUPPORTED_KW = (
    "oneOf",
    "not",
    "patternProperties",
    "dependentRequired",
    "minProperties",
    "maxProperties",
    "if",
    "then",
    "else",
)

_GEMINI_COMBINATOR_KW = ("oneOf", "anyOf", "allOf", "not", "const")


@dataclasses.dataclass
class ValidationErrorItem:
    """Single JSON-Schema contract violation with exact JSON-Path."""

    path: str
    rule: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclasses.dataclass
class ValidationResult:
    """Structured result of offline JSON-Schema validation."""

    valid: bool
    error_count: int
    errors: List[ValidationErrorItem]
    exit_code: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "error_count": self.error_count,
            "errors": [e.to_dict() for e in self.errors],
            "exit_code": self.exit_code,
        }


@dataclasses.dataclass
class LintFinding:
    """Single provider compatibility issue with exact JSON-Path & remediation."""

    provider: str
    severity: str
    rule_id: str
    path: str
    message: str
    remediation: str

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclasses.dataclass
class ProviderLintReport:
    """3-provider strict tool-schema compatibility report."""

    tool_name: str
    compatible_all: bool
    provider_scores: Dict[str, int]
    provider_passed: Dict[str, bool]
    error_count: int
    warning_count: int
    findings: List[LintFinding]
    exit_code: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "compatible_all": self.compatible_all,
            "provider_scores": dict(self.provider_scores),
            "provider_passed": dict(self.provider_passed),
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "findings": [f.to_dict() for f in self.findings],
            "exit_code": self.exit_code,
        }


@dataclasses.dataclass
class RepairResult:
    """Structured result of deterministic broken-LLM-JSON repair."""

    ok: bool
    original_valid: bool
    repairs_applied: List[str]
    repaired_text: str
    parsed: Any
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


# ---- 1. Deterministic Broken-LLM-JSON Auto-Repairer ----


def _strip_comments_outside_strings(text: str) -> Tuple[str, bool]:
    out: List[str] = []
    n = len(text)
    i = 0
    in_dq = False
    in_sq = False
    changed = False
    while i < n:
        ch = text[i]
        if in_dq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if in_sq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if ch == '"':
            in_dq = True
            out.append(ch)
            i += 1
            continue
        if ch == "'":
            in_sq = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            changed = True
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            changed = True
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i = min(n, i + 2)
            continue
        out.append(ch)
        i += 1
    return "".join(out), changed


def _convert_single_quoted_strings(text: str) -> Tuple[str, bool]:
    out: List[str] = []
    n = len(text)
    i = 0
    in_dq = False
    changed = False
    while i < n:
        ch = text[i]
        if in_dq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if ch == '"':
            in_dq = True
            out.append(ch)
            i += 1
            continue
        if ch == "'":
            changed = True
            out.append('"')
            i += 1
            while i < n:
                c2 = text[i]
                if c2 == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt == "'":
                        out.append("'")
                    elif nxt == '"':
                        out.append('\\"')
                    else:
                        out.append("\\")
                        out.append(nxt)
                    i += 2
                    continue
                if c2 == '"':
                    out.append('\\"')
                    i += 1
                    continue
                if c2 == "'":
                    out.append('"')
                    i += 1
                    break
                out.append(c2)
                i += 1
            else:
                out.append('"')
            continue
        out.append(ch)
        i += 1
    return "".join(out), changed


def _replace_py_literals_outside_strings(text: str) -> Tuple[str, bool]:
    lit_map = {"True": "true", "False": "false", "None": "null", "NaN": "null"}
    out: List[str] = []
    n = len(text)
    i = 0
    in_dq = False
    changed = False
    while i < n:
        ch = text[i]
        if in_dq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if ch == '"':
            in_dq = True
            out.append(ch)
            i += 1
            continue
        if ch in ("T", "F", "N"):
            matched = False
            for kw, repl in lit_map.items():
                klen = len(kw)
                if text[i : i + klen] == kw:
                    prev_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
                    next_ok = (i + klen >= n) or not (text[i + klen].isalnum() or text[i + klen] == "_")
                    if prev_ok and next_ok:
                        out.append(repl)
                        i += klen
                        changed = True
                        matched = True
                        break
            if matched:
                continue
        out.append(ch)
        i += 1
    return "".join(out), changed


def _remove_trailing_commas_outside_strings(text: str) -> Tuple[str, bool]:
    out: List[str] = []
    n = len(text)
    i = 0
    in_dq = False
    changed = False
    while i < n:
        ch = text[i]
        if in_dq:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if ch == '"':
            in_dq = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                changed = True
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out), changed


def _close_truncated_delimiters(text: str) -> Tuple[str, bool]:
    stack: List[str] = []
    in_dq = False
    escaped = False
    for ch in text:
        if in_dq:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_dq = False
            continue
        if ch == '"':
            in_dq = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in ("}", "]"):
            if stack and stack[-1] == ch:
                stack.pop()

    if not in_dq and not stack:
        return text, False

    fixed = text
    if in_dq:
        fixed = fixed + '"'
    fixed = fixed.rstrip()
    if fixed.endswith(","):
        fixed = fixed[:-1]
    if stack:
        fixed = fixed + "".join(reversed(stack))
    return fixed, True


def repair_llm_json(raw_text: str) -> RepairResult:
    """Deterministically repair broken LLM JSON outputs with a full audit log of repair ops."""
    src = raw_text or ""
    # Fast path: already valid JSON
    try:
        parsed_ok = json.loads(src)
        return RepairResult(
            ok=True,
            original_valid=True,
            repairs_applied=[],
            repaired_text=src.strip(),
            parsed=parsed_ok,
        )
    except Exception:
        pass

    cur = src.strip()
    repairs: List[str] = []

    # 1. Extract markdown fenced block or strip stray opening/closing fences
    m_fence = _FENCE_RX.search(cur)
    if m_fence:
        cur = m_fence.group(1).strip()
        repairs.append("strip_markdown_fence")
    elif cur.startswith("```"):
        cur = _OPEN_FENCE_RX.sub("", cur, count=1)
        cur = _CLOSE_FENCE_RX.sub("", cur, count=1).strip()
        repairs.append("strip_markdown_fence")
    else:
        # Strip leading/trailing prose wrapper around outermost { ... } or [ ... ]
        first_obj = cur.find("{")
        first_arr = cur.find("[")
        starts = [idx for idx in (first_obj, first_arr) if idx >= 0]
        if starts:
            s_idx = min(starts)
            if s_idx > 0:
                cur = cur[s_idx:].strip()
                repairs.append("extract_json_envelope")

    # 2. Strip JS comments
    cur, c_cmt = _strip_comments_outside_strings(cur)
    if c_cmt:
        repairs.append("strip_js_comments")

    # 3. Normalize single-quoted keys/strings
    cur, c_sq = _convert_single_quoted_strings(cur)
    if c_sq:
        repairs.append("normalize_single_quotes")

    # 4. Normalize Python/JS literals (True/False/None/NaN)
    cur, c_lit = _replace_py_literals_outside_strings(cur)
    if c_lit:
        repairs.append("normalize_py_literals")

    # 5. Remove trailing commas
    cur, c_tc = _remove_trailing_commas_outside_strings(cur)
    if c_tc:
        repairs.append("remove_trailing_commas")

    # 6. Balance truncated delimiters (and re-strip trailing comma if exposed)
    cur, c_bal = _close_truncated_delimiters(cur)
    if c_bal:
        repairs.append("close_truncated_delimiters")
        cur, c_tc2 = _remove_trailing_commas_outside_strings(cur)
        if c_tc2 and "remove_trailing_commas" not in repairs:
            repairs.append("remove_trailing_commas")

    try:
        parsed = json.loads(cur)
        return RepairResult(
            ok=True,
            original_valid=False,
            repairs_applied=repairs,
            repaired_text=cur,
            parsed=parsed,
        )
    except Exception as exc:
        return RepairResult(
            ok=False,
            original_valid=False,
            repairs_applied=repairs,
            repaired_text=cur,
            parsed=None,
            error=str(exc),
        )


# ---- 2. High-Throughput Offline JSON-Schema Contract Validator ----


def _matches_json_type(val: Any, expected: str) -> bool:
    if expected == "object":
        return type(val) is dict or isinstance(val, dict)
    if expected == "array":
        return type(val) is list or isinstance(val, list)
    if expected == "string":
        return type(val) is str
    if expected == "boolean":
        return type(val) is bool
    if expected == "null":
        return val is None
    if expected == "integer":
        return type(val) is int
    if expected == "number":
        tv = type(val)
        return tv is int or tv is float
    return True


def _enum_contains(enum_vals: Sequence[Any], val: Any) -> bool:
    tv = type(val)
    for item in enum_vals:
        if type(item) is bool or tv is bool:
            if type(item) is tv and item == val:
                return True
        elif item == val:
            return True
    return False


def _validate_node(val: Any, schema: Dict[str, Any], path: str, errs: List[ValidationErrorItem]) -> None:
    if not schema:
        return

    # Type check
    exp_type = schema.get("type")
    if exp_type is not None:
        if type(exp_type) is str:
            if not _matches_json_type(val, exp_type):
                errs.append(
                    ValidationErrorItem(
                        path=path,
                        rule="type",
                        message=f"Expected type '{exp_type}', got {type(val).__name__}",
                    )
                )
                return
        elif isinstance(exp_type, (list, tuple)):
            if not any(_matches_json_type(val, t) for t in exp_type):
                errs.append(
                    ValidationErrorItem(
                        path=path,
                        rule="type",
                        message=f"Expected one of {list(exp_type)}, got {type(val).__name__}",
                    )
                )
                return

    # Enum check
    enum_vals = schema.get("enum")
    if enum_vals is not None and not _enum_contains(enum_vals, val):
        errs.append(
            ValidationErrorItem(
                path=path,
                rule="enum",
                message=f"Value {val!r} is not in allowed enum {list(enum_vals)!r}",
            )
        )

    tv = type(val)

    # Object checks
    if tv is dict:
        req = schema.get("required")
        if req:
            for key in req:
                if key not in val:
                    errs.append(
                        ValidationErrorItem(
                            path=f"{path}.{key}",
                            rule="required",
                            message=f"Missing required property '{key}'",
                        )
                    )
        props = schema.get("properties")
        add_props = schema.get("additionalProperties", True)
        if props is not None:
            for k, v in val.items():
                sub = props.get(k)
                if sub is not None:
                    _validate_node(v, sub, f"{path}.{k}", errs)
                elif add_props is False:
                    errs.append(
                        ValidationErrorItem(
                            path=f"{path}.{k}",
                            rule="additionalProperties",
                            message=f"Unexpected additional property '{k}'",
                        )
                    )
                elif isinstance(add_props, dict):
                    _validate_node(v, add_props, f"{path}.{k}", errs)
        elif add_props is False and val:
            for k in val:
                errs.append(
                    ValidationErrorItem(
                        path=f"{path}.{k}",
                        rule="additionalProperties",
                        message=f"Unexpected additional property '{k}'",
                    )
                )
        return

    # Array checks
    if tv is list:
        n_items = len(val)
        min_i = schema.get("minItems")
        if min_i is not None and n_items < min_i:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="minItems",
                    message=f"Array length {n_items} is less than minItems {min_i}",
                )
            )
        max_i = schema.get("maxItems")
        if max_i is not None and n_items > max_i:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="maxItems",
                    message=f"Array length {n_items} exceeds maxItems {max_i}",
                )
            )
        item_sch = schema.get("items")
        if isinstance(item_sch, dict):
            for idx, elem in enumerate(val):
                _validate_node(elem, item_sch, f"{path}[{idx}]", errs)
        return

    # String checks
    if tv is str:
        n_ch = len(val)
        min_l = schema.get("minLength")
        if min_l is not None and n_ch < min_l:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="minLength",
                    message=f"String length {n_ch} is shorter than minLength {min_l}",
                )
            )
        max_l = schema.get("maxLength")
        if max_l is not None and n_ch > max_l:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="maxLength",
                    message=f"String length {n_ch} exceeds maxLength {max_l}",
                )
            )
        pat = schema.get("pattern")
        if pat is not None and re.search(pat, val) is None:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="pattern",
                    message=f"String {val!r} does not match pattern {pat!r}",
                )
            )
        return

    # Numeric checks (excluding bool)
    if tv is int or tv is float:
        mn = schema.get("minimum")
        if mn is not None and val < mn:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="minimum",
                    message=f"Value {val} is less than minimum {mn}",
                )
            )
        mx = schema.get("maximum")
        if mx is not None and val > mx:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="maximum",
                    message=f"Value {val} exceeds maximum {mx}",
                )
            )
        emn = schema.get("exclusiveMinimum")
        if emn is not None and val <= emn:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="exclusiveMinimum",
                    message=f"Value {val} must be strictly greater than {emn}",
                )
            )
        emx = schema.get("exclusiveMaximum")
        if emx is not None and val >= emx:
            errs.append(
                ValidationErrorItem(
                    path=path,
                    rule="exclusiveMaximum",
                    message=f"Value {val} must be strictly less than {emx}",
                )
            )


def validate_payload(payload: Any, schema: Dict[str, Any], root_path: str = "$") -> ValidationResult:
    """Validate a decoded JSON payload against a JSON-Schema dict with exact JSON-Path errors."""
    errs: List[ValidationErrorItem] = []
    _validate_node(payload, schema, root_path, errs)
    ok = len(errs) == 0
    return ValidationResult(
        valid=ok,
        error_count=len(errs),
        errors=errs,
        exit_code=0 if ok else 1,
    )


# ---- 3. 3-Provider Strict Tool-Schema Compatibility Linter ----


def _lint_node(
    node: Any,
    path: str,
    is_root: bool,
    findings: List[LintFinding],
) -> None:
    if not isinstance(node, dict):
        return

    ntype = node.get("type")

    # Root-level object requirement across all 3 providers
    if is_root:
        if ntype != "object":
            for prov, rid in (
                ("openai_strict", "OAI_ROOT_OBJECT"),
                ("anthropic_tools", "ANTH_ROOT_OBJECT"),
                ("gemini_functions", "GEM_ROOT_OBJECT"),
            ):
                findings.append(
                    LintFinding(
                        provider=prov,
                        severity="ERROR",
                        rule_id=rid,
                        path=path,
                        message=f"Root tool schema must have type 'object' (got {ntype!r}).",
                        remediation="Set top-level \"type\": \"object\" and wrap fields under \"properties\".",
                    )
                )
        if not isinstance(node.get("properties"), dict):
            findings.append(
                LintFinding(
                    provider="anthropic_tools",
                    severity="WARNING",
                    rule_id="ANTH_MISSING_PROPERTIES",
                    path=path,
                    message="Root tool schema has no 'properties' object.",
                    remediation="Declare \"properties\": {...} on the root input_schema.",
                )
            )
        for comb in ("oneOf", "allOf", "anyOf"):
            if comb in node:
                findings.append(
                    LintFinding(
                        provider="anthropic_tools",
                        severity="WARNING",
                        rule_id="ANTH_ROOT_COMBINATOR",
                        path=path,
                        message=f"Top-level '{comb}' degrades tool-call reliability in Anthropic Tool Use.",
                        remediation=f"Flatten top-level '{comb}' into explicit root object properties.",
                    )
                )

    # OpenAI Strict Mode rules
    if ntype == "object" or isinstance(node.get("properties"), dict):
        if node.get("additionalProperties") is not False:
            findings.append(
                LintFinding(
                    provider="openai_strict",
                    severity="ERROR",
                    rule_id="OAI_STRICT_ADDITIONAL_PROPS",
                    path=path,
                    message="OpenAI Strict Mode requires \"additionalProperties\": false on every object node.",
                    remediation=f"Add \"additionalProperties\": false at {path}.",
                )
            )
        props = node.get("properties")
        if isinstance(props, dict) and props:
            req_set = set(node.get("required") or [])
            missing_req = [k for k in props.keys() if k not in req_set]
            if missing_req:
                findings.append(
                    LintFinding(
                        provider="openai_strict",
                        severity="ERROR",
                        rule_id="OAI_STRICT_REQUIRED_ALL",
                        path=path,
                        message=f"OpenAI Strict Mode requires every property in 'required'; missing {missing_req}.",
                        remediation=f"Add {missing_req} to \"required\" at {path}.",
                    )
                )

    for kw in _OPENAI_UNSUPPORTED_KW:
        if kw in node:
            findings.append(
                LintFinding(
                    provider="openai_strict",
                    severity="ERROR",
                    rule_id=f"OAI_UNSUPPORTED_{kw.upper()}",
                    path=path,
                    message=f"Keyword '{kw}' is rejected by OpenAI Structured Outputs Strict Mode.",
                    remediation=f"Replace '{kw}' at {path} with explicit object fields or 'anyOf' branches.",
                )
            )

    # Gemini FunctionDeclaration rules
    if "$ref" in node or "$defs" in node:
        ref_val = str(node.get("$ref", ""))
        is_recursive = bool(ref_val and ("#" == ref_val or ref_val.startswith("#/$defs/") or path.endswith(ref_val.split("/")[-1])))
        findings.append(
            LintFinding(
                provider="gemini_functions",
                severity="ERROR",
                rule_id="GEM_NO_REF_OR_DEFS",
                path=path,
                message="Gemini FunctionDeclaration rejects JSON Schema '$ref' and '$defs' pointers.",
                remediation=f"Inline referenced sub-schemas directly at {path} and remove '$defs'/'$ref'.",
            )
        )
        if is_recursive and "$ref" in node:
            findings.append(
                LintFinding(
                    provider="gemini_functions",
                    severity="ERROR",
                    rule_id="GEM_RECURSIVE_OR_REF_CYCLE",
                    path=path,
                    message=f"Recursive or indirect '$ref' pointer ({ref_val}) fails Gemini OpenAPI schema compilation.",
                    remediation=f"Unroll bounded depth at {path} into explicit flat properties.",
                )
            )
    if "additionalProperties" in node:
        findings.append(
            LintFinding(
                provider="gemini_functions",
                severity="WARNING",
                rule_id="GEM_ADDITIONAL_PROPS_UNSUPPORTED",
                path=path,
                message="Gemini FunctionDeclaration Schema rejects 'additionalProperties' in strict OpenAPI 3.0 subset.",
                remediation=f"Strip 'additionalProperties' when serializing {path} for Gemini SDK.",
            )
        )
    if isinstance(ntype, list):
        findings.append(
            LintFinding(
                provider="gemini_functions",
                severity="ERROR",
                rule_id="GEM_ARRAY_TYPE_UNSUPPORTED",
                path=path,
                message=f"Gemini requires a single string type, not array type {ntype!r}.",
                remediation=f"Convert {ntype!r} at {path} to single \"type\" plus \"nullable\": true.",
            )
        )
    for kw in _GEMINI_COMBINATOR_KW:
        if kw in node:
            findings.append(
                LintFinding(
                    provider="gemini_functions",
                    severity="ERROR",
                    rule_id=f"GEM_UNSUPPORTED_{kw.upper()}",
                    path=path,
                    message=f"Keyword '{kw}' is unsupported in Gemini FunctionDeclaration schemas.",
                    remediation=f"Replace '{kw}' at {path} with flat typed properties or enum strings.",
                )
            )

    # Recurse into child schemas
    props = node.get("properties")
    if isinstance(props, dict):
        for k, sub in props.items():
            _lint_node(sub, f"{path}.{k}", False, findings)

    items = node.get("items")
    if isinstance(items, dict):
        _lint_node(items, f"{path}[]", False, findings)

    for br_kw in ("anyOf", "oneOf", "allOf"):
        branches = node.get(br_kw)
        if isinstance(branches, list):
            for idx, br in enumerate(branches):
                _lint_node(br, f"{path}.{br_kw}[{idx}]", False, findings)


def lint_tool_schema(schema: Dict[str, Any], tool_name: str = "tool") -> ProviderLintReport:
    """Audit a tool JSON schema against OpenAI Strict Mode, Anthropic Tool Use & Gemini FunctionDeclaration."""
    findings: List[LintFinding] = []
    _lint_node(schema, "$", True, findings)

    providers = ("openai_strict", "anthropic_tools", "gemini_functions")
    scores: Dict[str, int] = {}
    passed: Dict[str, bool] = {}
    for prov in providers:
        p_errs = sum(1 for f in findings if f.provider == prov and f.severity == "ERROR")
        p_warns = sum(1 for f in findings if f.provider == prov and f.severity == "WARNING")
        score = max(0, 100 - p_errs * 25 - p_warns * 10)
        scores[prov] = score
        passed[prov] = p_errs == 0

    err_cnt = sum(1 for f in findings if f.severity == "ERROR")
    warn_cnt = sum(1 for f in findings if f.severity == "WARNING")
    return ProviderLintReport(
        tool_name=tool_name,
        compatible_all=all(passed.values()),
        provider_scores=scores,
        provider_passed=passed,
        error_count=err_cnt,
        warning_count=warn_cnt,
        findings=findings,
        exit_code=0 if err_cnt == 0 else 1,
    )


# ---- 4. Built-In Sandbox & CLI Presets (3 Scenarios) ----

SANDBOX_PRESETS: Dict[str, Dict[str, Any]] = {
    "broken_fenced_agent_json": {
        "preset_id": "broken_fenced_agent_json",
        "title": "Broken Fenced Agent JSON + Nested Contract Violation",
        "description": "Repairs markdown fence, single quotes, Python True/None, trailing comma & truncated brace, then flags $.items[2].score > 1.0.",
        "tool_name": "rank_support_tickets",
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["batch_id", "ok", "note", "items"],
            "properties": {
                "batch_id": {"type": "string", "minLength": 3},
                "ok": {"type": "boolean"},
                "note": {"type": ["string", "null"]},
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["id", "score", "priority"],
                        "properties": {
                            "id": {"type": "string"},
                            "score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                            "priority": {"type": "string", "enum": ["low", "med", "high"]},
                        },
                    },
                },
            },
        },
        "raw_payload": (
            "Here is the ranked JSON output:\n"
            "```json\n"
            "{\n"
            "  'batch_id': 'B-2026-04',\n"
            "  \"ok\": True,\n"
            "  \"note\": None,\n"
            "  \"items\": [\n"
            "    {\"id\": \"T-101\", \"score\": 0.92, \"priority\": \"high\"},\n"
            "    {\"id\": \"T-102\", \"score\": 0.64, \"priority\": \"med\"},\n"
            "    {\"id\": \"T-103\", \"score\": 1.45, \"priority\": \"high\"},\n"
            "  ]\n"
            "```\n"
        ),
    },
    "provider_strict_pitfalls": {
        "preset_id": "provider_strict_pitfalls",
        "title": "OpenAI / Anthropic / Gemini Strict-Schema Pitfalls",
        "description": "Schema misses additionalProperties: false & required keys, uses oneOf, $ref/$defs, and array type ['string','null'].",
        "tool_name": "dispatch_ci_job",
        "schema": {
            "type": "object",
            "$defs": {
                "RetryPolicy": {
                    "type": "object",
                    "properties": {"max_attempts": {"type": "integer", "minimum": 1}},
                }
            },
            "required": ["repo"],
            "properties": {
                "repo": {"type": "string"},
                "branch": {"type": ["string", "null"]},
                "retry": {"$ref": "#/$defs/RetryPolicy"},
                "target": {
                    "oneOf": [
                        {"type": "string"},
                        {"type": "integer"},
                    ]
                },
            },
        },
        "raw_payload": json.dumps(
            {
                "repo": "acme/core-api",
                "branch": "main",
                "retry": {"max_attempts": 3},
                "target": "linux-x64",
            },
            indent=2,
        ),
    },
    "clean_valid_payload": {
        "preset_id": "clean_valid_payload",
        "title": "Clean Valid Payload & 3-Provider Compatible Schema",
        "description": "Valid JSON requiring 0 repairs, 0 contract errors, and 0 provider errors across OpenAI Strict, Anthropic & Gemini.",
        "tool_name": "create_incident_ticket",
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["service", "severity", "summary", "items"],
            "properties": {
                "service": {"type": "string", "minLength": 2},
                "severity": {"type": "string", "enum": ["sev1", "sev2", "sev3"]},
                "summary": {"type": "string", "minLength": 5},
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["step", "score"],
                        "properties": {
                            "step": {"type": "string"},
                            "score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                        },
                    },
                },
            },
        },
        "raw_payload": json.dumps(
            {
                "service": "billing-api",
                "severity": "sev2",
                "summary": "Elevated p99 latency on invoice worker",
                "items": [
                    {"step": "check-pool", "score": 0.95},
                    {"step": "scale-replicas", "score": 0.88},
                ],
            },
            indent=2,
        ),
    },
}


def audit_preset(preset_id: str = "broken_fenced_agent_json") -> Dict[str, Any]:
    """Run auto-repair, JSON-Schema validation & 3-provider schema lint on a named preset."""
    preset = SANDBOX_PRESETS.get(preset_id, SANDBOX_PRESETS["broken_fenced_agent_json"])
    repair = repair_llm_json(preset["raw_payload"])
    if repair.ok:
        val = validate_payload(repair.parsed, preset["schema"])
    else:
        val = ValidationResult(
            valid=False,
            error_count=1,
            errors=[ValidationErrorItem(path="$", rule="json_parse", message=repair.error)],
            exit_code=1,
        )
    lint = lint_tool_schema(preset["schema"], tool_name=preset["tool_name"])
    return {
        "preset_id": preset["preset_id"],
        "title": preset["title"],
        "description": preset["description"],
        "tool_name": preset["tool_name"],
        "repair": repair.to_dict(),
        "validation": val.to_dict(),
        "provider_lint": lint.to_dict(),
    }

# SchemaGuard OSS v1.0.0: Offline JSON-Schema Validator, 3-Provider Tool Linter & LLM-JSON Repairer

![SchemaGuard Banner](docs/assets/schemaguard-github-og-1280x640.png)

**Validate structured LLM outputs against JSON Schema with exact JSON-Path errors (`$.items[2].score`), lint tool schemas across OpenAI Strict Mode, Anthropic Tool Use, and Gemini FunctionDeclaration, and deterministically repair fenced or truncated model JSON — 100% pure Python stdlib with zero API calls.**

Structured outputs break production agents when a model wraps JSON in markdown fences, drops a closing brace, emits Python `True`/`None` literals, or when a tool schema works on one provider but fails OpenAI Strict Mode (`additionalProperties: false` / full `required`) or Gemini (`$ref`/`$defs`/multi-type arrays). SchemaGuard OSS runs 150,000+ validations/sec offline in pure Python stdlib.

- **Try Live in Browser (Zero Install):** [SchemaGuard Live Sandbox](https://caliperdev.site/playgrounds/schemaguard_live_sandbox.html)
- **AI Developer Tools Portal:** [CaliperDev DevTools (`caliperdev.site/devtools.html`)](https://caliperdev.site/devtools.html)
- **Pro Edition Checkout (itch.io):** [https://lllooo165.itch.io/schemaguard-pro](https://lllooo165.itch.io/schemaguard-pro)

## Core Capabilities (Pure Python Stdlib, 0 External Deps)

1. **Exact JSON-Path Contract Validation**: Checks `type`, `required`, `properties`, `additionalProperties`, `enum`, `minimum`/`maximum`, `minLength`/`maxLength`, `items`, `minItems`/`maxItems`, and nested trees at 150k+ payloads/sec.
2. **3-Provider Strict Tool-Schema Linter**: Audits OpenAI Strict Mode, Anthropic Tool Use, and Gemini FunctionDeclaration rules offline with concrete remediation hints.
3. **Deterministic Broken-LLM-JSON Auto-Repairer**: Repairs markdown fences, JS comments, single-quoted keys, Python `True`/`False`/`None`, trailing commas, and truncated braces/brackets with a complete audit trail.

## 30-Second Quickstart

```bash
pip install -e .

# 1. Verify repair, contract validation & 3-provider lint (< 100 ms)
python -m schemaguard_oss.cli self-test

# 2. Repair and validate an LLM payload in CI
python -m schemaguard_oss.cli validate --schema schema.json --payload output.txt --repair

# 3. Lint a tool JSON Schema for OpenAI Strict, Anthropic & Gemini
python -m schemaguard_oss.cli lint-schema --schema tool.json --tool-name dispatch_ci_job
```

## MIT Core vs SchemaGuard Pro v1.0.0

![SchemaGuard Pro Feature Card](docs/assets/schemaguard-feature-1200x675.png)

| Capability | SchemaGuard OSS v1.0.0 (MIT, Free) | SchemaGuard Pro v1.0.0 (`$19` Indie / `$49` Team / `$129` Org) |
|---|:---:|:---:|
| JSON-Schema Contract Validator, 3-Provider Tool Linter & JSON Auto-Repairer | Included | Included |
| Printable Light/Dark HTML Schema Contract Scorecard (`--html-out`, 0 CDNs) | No | **Included (`schemaguard.report`)** |
| Built-In Demo Presets, JSON Artifact Writers & `benchmark` CLI | No | **Included** |
| Offline `SCHG` Ed25519 Commercial License (`1 / 5 / Unlimited` seats, 14-day refund) | MIT | **Included** |

- **Direct Checkout (itch.io, $19 Indie / $49 Team / $129 Org):** [https://lllooo165.itch.io/schemaguard-pro](https://lllooo165.itch.io/schemaguard-pro)
- **AI DevTools Hub:** [https://caliperdev.site/devtools.html](https://caliperdev.site/devtools.html)

## License

MIT License (see [LICENSE](LICENSE)).

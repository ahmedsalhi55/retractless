"""Command-line interface.

``retractless check <file> --regime ca|au|both`` prints a findings table (or JSON/HTML/PDF).
``retractless validate-rules`` validates every rule pack (used in CI).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from retractless.application.ports import UnsupportedFormatError
from retractless.application.questions import context_from_answers
from retractless.domain.rules import DocType
from retractless.infrastructure.parsers import parse_bytes
from retractless.infrastructure.rulepacks.yaml_repository import (
    RulePackError,
    YamlRulePackRepository,
)
from retractless.interface.logging_setup import configure_logging
from retractless.interface.wiring import build_check_document, renderer_for


def _validate_rules(_: argparse.Namespace) -> int:
    try:
        packs = YamlRulePackRepository().list_packs()
    except RulePackError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    for pack in packs:
        enabled = sum(rule.enabled for rule in pack.rules)
        print(f"{pack.id} v{pack.version} [{pack.status}]: {len(pack.rules)} rules, {enabled} on")
    return 0


def _check(args: argparse.Namespace) -> int:
    path = Path(args.file)
    try:
        document = parse_bytes(path.read_bytes(), path.name)
    except (OSError, UnsupportedFormatError) as exc:
        print(f"Cannot read {path.name}: {exc}", file=sys.stderr)
        return 2
    context = context_from_answers(
        {
            "regime": args.regime,
            "doc_type": args.doc_type,
            "first_disclosure": not args.not_first_disclosure,
            "material_project": not args.not_material,
        }
    )
    result = build_check_document(use_llm=not args.no_llm, checklist=not args.strict).execute(
        document, context
    )
    output = renderer_for(args.format, args.show_pass).render(result.report, result.document)
    if args.output:
        Path(args.output).write_bytes(output)
        print(f"Report written to {args.output}", file=sys.stderr)
    else:
        sys.stdout.buffer.write(output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retractless",
        description="Disclosure pre-check tool. "
        "Advisory only - not legal advice or a compliance opinion.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate-rules", help="validate every rule pack against the schema")
    validate.set_defaults(handler=_validate_rules)
    check = sub.add_parser("check", help="check a draft disclosure (.txt, .md, .docx, .pdf)")
    check.add_argument("file")
    check.add_argument("--regime", choices=["ca", "au", "both"], default="ca")
    check.add_argument("--doc-type", choices=[d.value for d in DocType], default="news_release")
    check.add_argument(
        "--not-first-disclosure",
        action="store_true",
        help="the results/estimates were already disclosed unchanged",
    )
    check.add_argument("--not-material", action="store_true", help="the project is not material")
    check.add_argument("--format", choices=["table", "json", "html", "pdf"], default="table")
    check.add_argument("--output", "-o", help="write the report to this file")
    check.add_argument("--show-pass", action="store_true", help="also list passed checks")
    check.add_argument("--no-llm", action="store_true", help="never call an AI provider")
    check.add_argument(
        "--strict",
        action="store_true",
        help="show raw rule results (every rule-based failure as a fail, not 'to confirm')",
    )
    check.set_defaults(handler=_check)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = build_parser().parse_args(argv)
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
L180 AI Eval Pipeline  --  Layer 1 + Layer 2 (Automated + LLM Judge)
BRD S6.1  --  Layer 1: Compiler, security, tests, linting. Layer 2: LLM judge on code quality & docs.

Usage:
  # Evaluate a single target directory (runs Layer 1 + Layer 2)
  python eval/run_eval.py --target backend --build-id content-studio-v1.0

  # Evaluate multiple directories (e.g. backend + frontend separately)
  python eval/run_eval.py --target backend --target frontend --build-id content-studio-v1.0

  # Save results as baseline (first-ever run)
  python eval/run_eval.py --target backend --build-id content-studio-v1.0 --save-baseline

  # Compare against saved baseline (subsequent runs)
  python eval/run_eval.py --target backend --build-id content-studio-v1.0 --use-baseline

  # Skip specific checks (useful for CI pre-flight)
  python eval/run_eval.py --target backend --build-id content-studio-v1.0 --skip security

Exit codes:
  0  --  DRS >= 85 (PASS)
  1  --  DRS < 85 or BLOCKED
  2  --  unexpected error
"""
import argparse
import json
import sys
import time
from pathlib import Path

# Allow running from repo root without installing the package
_EVAL_ROOT = Path(__file__).parent
_REPO_ROOT = _EVAL_ROOT.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from eval.layer1 import runner as layer1_runner
from eval.layer2 import runner as layer2_runner
from eval.report import EvalReport, print_report


def _resolve_target(raw: str) -> Path:
    """Resolve target path relative to CWD or repo root."""
    p = Path(raw)
    if p.is_absolute() and p.exists():
        return p
    # Try relative to CWD first, then repo root
    for base in (Path.cwd(), _REPO_ROOT):
        candidate = base / raw
        if candidate.exists():
            return candidate.resolve()
    raise FileNotFoundError(f"Target not found: '{raw}'")


def _build_argparser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_eval.py",
        description="L180 AI Eval  --  Layer 1 automated gate",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--target", "-t",
        action="append",
        dest="targets",
        metavar="PATH",
        required=True,
        help="Directory to evaluate (repeat for multiple targets).",
    )
    parser.add_argument(
        "--build-id", "-b",
        required=True,
        metavar="ID",
        help="Build identifier, e.g. 'content-studio-v1.0'.",
    )
    parser.add_argument(
        "--save-baseline",
        action="store_true",
        default=False,
        help="Save this run's test results as the baseline for future bug-rate comparisons.",
    )
    parser.add_argument(
        "--use-baseline",
        action="store_true",
        default=False,
        help="Load the existing baseline to compute bug introduction rate.",
    )
    parser.add_argument(
        "--skip",
        action="append",
        dest="skip",
        metavar="CHECK",
        default=[],
        choices=["compilation", "security", "testing", "linting"],
        help="Skip a specific check (can repeat). Useful for targeted runs.",
    )
    parser.add_argument(
        "--output-dir", "-o",
        metavar="DIR",
        default=None,
        help="Directory to write the JSON report (default: eval/reports/).",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        default=False,
        help="Suppress human-readable output; write JSON report only.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        default=False,
        help="Do not persist the JSON report to disk.",
    )
    return parser


def _run_single(
    target: Path,
    build_id: str,
    baseline: EvalReport | None,
    save_baseline: bool,
    skip: list[str],
) -> EvalReport:
    """Run Layer 1, then Layer 2 if Layer 1 passes."""
    if skip:
        from eval.layer1.checks import compilation as comp_mod
        from eval.layer1.checks import security as sec_mod
        from eval.layer1.checks import linting as lint_mod
        from eval.layer1.checks import testing as test_mod

        noop_comp = lambda t: comp_mod.CompilationResult()  # noqa: E731
        noop_sec = lambda t: sec_mod.SecurityResult()       # noqa: E731
        noop_lint = lambda t: lint_mod.LintResult()         # noqa: E731
        noop_test = lambda t: test_mod.TestResult()         # noqa: E731

        if "compilation" in skip:
            comp_mod.run = noop_comp
        if "security" in skip:
            sec_mod.run = noop_sec
        if "linting" in skip:
            lint_mod.run = noop_lint
        if "testing" in skip:
            test_mod.run = noop_test

    # Layer 1: Automated checks
    report = layer1_runner.run(
        target=target,
        build_id=build_id,
        baseline=baseline,
        save_baseline=save_baseline,
    )

    # Layer 2: LLM judge (runs only if Layer 1 passes)
    if report.status == "LAYER1_PASS":
        report = layer2_runner.run(target=target, report=report)

    return report


def main() -> int:
    parser = _build_argparser()
    args = parser.parse_args()

    # -- Resolve targets ------------------------------------------------------
    targets: list[Path] = []
    for raw in args.targets:
        try:
            targets.append(_resolve_target(raw))
        except FileNotFoundError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    # -- Load baseline (if requested) -----------------------------------------
    baseline: EvalReport | None = None
    if args.use_baseline:
        baseline = EvalReport.load_baseline(args.build_id)
        if baseline is None:
            print(
                f"WARNING: No baseline found for '{args.build_id}'. "
                "Bug introduction rate will be 0% (treating as first run).",
                file=sys.stderr,
            )

    # -- Run Layer 1 + Layer 2 per target -----------------------------------------------
    all_reports: list[EvalReport] = []
    overall_status = "PENDING"

    for target in targets:
        print(f"\n{'='*64}")
        print(f"  Evaluating: {target}")
        print(f"{'='*64}")
        report = _run_single(
            target=target,
            build_id=args.build_id,
            baseline=baseline,
            save_baseline=args.save_baseline,
            skip=args.skip,
        )
        all_reports.append(report)
        if report.status == "BLOCKED":
            overall_status = "BLOCKED"
        elif report.status == "PASS":
            if overall_status != "BLOCKED":
                overall_status = "PASS"
        elif report.status == "FAIL":
            if overall_status not in ["BLOCKED", "PASS"]:
                overall_status = "FAIL"

    # -- Merge multi-target reports into one summary ---------------------------
    if len(all_reports) == 1:
        final = all_reports[0]
    else:
        final = _merge_reports(all_reports, args.build_id)

    final.status = overall_status

    # -- Output ---------------------------------------------------------------
    if not args.json_only:
        print_report(final)

    if not args.no_save:
        out_dir = Path(args.output_dir) if args.output_dir else None
        report_path = final.save(out_dir)
        print(f"Report saved -> {report_path}")

    return 0 if final.status == "PASS" else 1


def _merge_reports(reports: list[EvalReport], build_id: str) -> EvalReport:
    """Merge multiple per-target reports into one aggregate report."""
    merged = EvalReport(build_id=build_id)

    all_issues = []
    all_tools_skipped: set[str] = set()
    blocked_by: list[str] = []
    total_runtime = 0

    for r in reports:
        all_issues.extend(r.issues)
        all_tools_skipped.update(r.tools_skipped)
        blocked_by.extend(r.blocked_by)
        total_runtime += r.runtime_seconds

        if not r.compilation_success:
            merged.compilation_success = False

        merged.security_findings["critical"] += r.security_findings.get("critical", 0)
        merged.security_findings["high"] += r.security_findings.get("high", 0)
        merged.security_findings["medium"] += r.security_findings.get("medium", 0)
        merged.security_findings["low"] += r.security_findings.get("low", 0)

    # Average functional and coverage scores
    fn_scores = [r.functional_score for r in reports if r.functional_score > 0]
    merged.functional_score = round(sum(fn_scores) / len(fn_scores), 2) if fn_scores else 0.0

    cov_scores = [r.coverage_score for r in reports if r.coverage_score > 0]
    merged.coverage_score = round(sum(cov_scores) / len(cov_scores), 2) if cov_scores else 0.0

    bug_rates = [r.bug_introduction_rate for r in reports]
    merged.bug_introduction_rate = round(max(bug_rates), 4) if bug_rates else 0.0

    merged.issues = all_issues
    merged.tools_skipped = list(all_tools_skipped)
    merged.blocked_by = blocked_by
    merged.runtime_seconds = total_runtime

    return merged


if __name__ == "__main__":
    sys.exit(main())

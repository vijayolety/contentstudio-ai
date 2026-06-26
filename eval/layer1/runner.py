"""
Layer 1 Runner  --  BRD S6.1 Steps 1-6
Orchestrates all automated checks, applies hard gates, computes bug introduction rate,
and produces a partially-filled EvalReport (Layer 2 fills code_quality + documentation + DRS).

Hard gate evaluation order (BRD S6.1):
  1. Compilation   --  any failure -> BLOCKED
  2. Security      --  any critical/high -> BLOCKED
  3. Functional    --  Pass@1 < 90% -> BLOCKED
  4. Bug rate      --  >= 5% -> BLOCKED
  After gates: compute partial DRS and emit PASS/FAIL
"""
import time
from pathlib import Path

from eval.config import HARD_GATES
from eval.layer1.checks import compilation, security, linting, testing
from eval.report import EvalReport, Issue


# -- Bug Introduction Rate -----------------------------------------------------

def _compute_bug_rate(
    current: testing.TestResult,
    baseline: EvalReport | None,
) -> tuple[float, list[Issue]]:
    """
    Compare current test results with the stored baseline report.
    Bug rate = newly_failing / baseline_total.
    Returns (rate_0_to_1, issues).
    """
    issues: list[Issue] = []

    if baseline is None:
        # No baseline  --  first run; rate is 0, will save current as baseline
        return 0.0, issues

    baseline_total = int(baseline.layer1_detail.get("test_total", 0))
    baseline_passed = int(baseline.layer1_detail.get("test_passed", 0))

    if baseline_total == 0:
        return 0.0, issues

    current_failed = current.failed + current.errors
    baseline_failed = baseline_total - baseline_passed

    newly_failed = max(0, current_failed - baseline_failed)
    rate = newly_failed / baseline_total

    if newly_failed > 0:
        issues.append(Issue(
            severity="P0" if rate >= HARD_GATES["bug_introduction_rate"] else "P1",
            metric="functional_correctness",
            file="",
            line=None,
            description=(
                f"Bug introduction rate {rate*100:.1f}%  --  "
                f"{newly_failed} test(s) newly failing vs baseline "
                f"(baseline={baseline_total} total, {baseline_failed} previously failing)"
            ),
        ))

    return rate, issues


# -- Gate Checks ---------------------------------------------------------------

def _gate_compilation(report: EvalReport, comp: compilation.CompilationResult) -> bool:
    if not comp.passed:
        report.blocked_by.append(
            f"compilation_success_rate={comp.success_rate*100:.1f}% (required 100%)"
        )
        return False
    return True


def _gate_security(report: EvalReport, sec: security.SecurityResult) -> bool:
    if not sec.passed:
        report.blocked_by.append(
            f"security_critical={sec.critical}, security_high={sec.high} (required 0)"
        )
        return False
    return True


def _gate_functional(report: EvalReport, tests: testing.TestResult) -> bool:
    if tests.no_tests_found:
        # No tests -> functional gate fails (cannot confirm >= 90%)
        report.blocked_by.append(
            "functional_correctness=N/A  --  no test suite found (required Pass@1 >= 90%)"
        )
        return False
    if tests.pass_at_1 < HARD_GATES["functional_correctness"] * 100:
        report.blocked_by.append(
            f"functional_correctness={tests.pass_at_1:.1f}% "
            f"(required >= {HARD_GATES['functional_correctness']*100:.0f}%)"
        )
        return False
    return True


def _gate_bug_rate(report: EvalReport, rate: float) -> bool:
    threshold = HARD_GATES["bug_introduction_rate"]
    if rate >= threshold:
        report.blocked_by.append(
            f"bug_introduction_rate={rate*100:.1f}% (required < {threshold*100:.0f}%)"
        )
        return False
    return True


# -- Main Entry ----------------------------------------------------------------

def run(
    target: Path,
    build_id: str,
    baseline: EvalReport | None = None,
    save_baseline: bool = False,
) -> EvalReport:
    """
    Run Layer 1 against `target` directory.

    Args:
        target:       Path to the product directory (can be backend, frontend, or root).
        build_id:     Identifier string, e.g. 'content-studio-v1.0'.
        baseline:     Previously saved EvalReport used for bug rate comparison.
        save_baseline: If True, save current results as the new baseline.

    Returns:
        Partially-filled EvalReport (Layer 2 fills code_quality, documentation, drs).
    """
    start = time.monotonic()
    report = EvalReport(build_id=build_id)
    all_issues: list[Issue] = []
    all_tools_skipped: list[str] = []

    print(f"[Layer 1] Target: {target}")
    print(f"[Layer 1] Build:  {build_id}")
    print()

    # -- Step 2: Compilation --------------------------------------------------
    print("[Layer 1] >> Compilation check...")
    comp = compilation.run(target)
    report.compilation_success = comp.passed
    all_issues.extend(comp.issues)
    all_tools_skipped.extend(comp.tools_skipped)

    status_str = "PASS" if comp.passed else f"FAIL ({comp.failed_files}/{comp.total_files} files)"
    print(f"[Layer 1]   Compilation:  {status_str}  "
          f"({', '.join(comp.languages_checked) or 'no files found'})")

    # -- Step 3: Security gate ------------------------------------------------
    print("[Layer 1] >> Security scan...")
    sec = security.run(target)
    report.security_findings = {
        "critical": sec.critical,
        "high": sec.high,
        "medium": sec.medium,
        "low": sec.low,
    }
    all_issues.extend(sec.issues)
    all_tools_skipped.extend(sec.tools_skipped)

    print(f"[Layer 1]   Security:     "
          f"critical={sec.critical}, high={sec.high}, medium={sec.medium}, low={sec.low}  "
          f"(tools: {', '.join(sec.tools_run) or 'none'})")

    if not _gate_compilation(report, comp):
        report.status = "BLOCKED"
        report.issues = all_issues
        report.tools_skipped = list(set(all_tools_skipped))
        report.runtime_seconds = int(time.monotonic() - start)
        print(f"[Layer 1] [BLOCKED] BLOCKED  --  {report.blocked_by[-1]}")
        return report

    if not _gate_security(report, sec):
        report.status = "BLOCKED"
        report.issues = all_issues
        report.tools_skipped = list(set(all_tools_skipped))
        report.runtime_seconds = int(time.monotonic() - start)
        print(f"[Layer 1] [BLOCKED] BLOCKED  --  {report.blocked_by[-1]}")
        return report

    # -- Step 4: Functional tests + coverage ----------------------------------
    print("[Layer 1] >> Running tests...")
    tests = testing.run(target)
    report.functional_score = round(tests.pass_at_1, 2)
    report.coverage_score = round(tests.coverage_pct, 2)
    all_issues.extend(tests.issues)
    all_tools_skipped.extend(tests.tools_skipped)

    print(f"[Layer 1]   Tests:        "
          f"total={tests.total}, passed={tests.passed}, "
          f"failed={tests.failed}, errors={tests.errors}")
    print(f"[Layer 1]   Pass@1:       {tests.pass_at_1:.1f}%")
    print(f"[Layer 1]   Coverage:     {tests.coverage_pct:.1f}%")

    # -- Bug Introduction Rate -------------------------------------------------
    bug_rate, bug_issues = _compute_bug_rate(tests, baseline)
    report.bug_introduction_rate = round(bug_rate, 4)
    all_issues.extend(bug_issues)
    print(f"[Layer 1]   Bug rate:     {bug_rate*100:.1f}% vs baseline")

    # -- Step 5: Linting (informational  --  feeds Layer 2 pre-score) ------------
    print("[Layer 1] >> Linting...")
    lint = linting.run(target)
    all_issues.extend(lint.issues)
    all_tools_skipped.extend(lint.tools_skipped)
    print(f"[Layer 1]   Lint:         "
          f"errors={lint.error_count}, warnings={lint.warning_count}  "
          f"pre-score={lint.pre_score:.0f}/100  "
          f"(tools: {', '.join(lint.tools_run) or 'none'})")

    # -- Step 6: Apply remaining hard gates -----------------------------------
    gates_passed = all([
        _gate_functional(report, tests),
        _gate_bug_rate(report, bug_rate),
    ])

    # -- Store layer1 detail for downstream use -------------------------------
    report.layer1_detail = {
        "test_total": tests.total,
        "test_passed": tests.passed,
        "test_failed": tests.failed,
        "test_errors": tests.errors,
        "test_skipped": tests.skipped,
        "lint_errors": lint.error_count,
        "lint_warnings": lint.warning_count,
        "lint_pre_score": round(lint.pre_score, 2),
        "compilation_total": comp.total_files,
        "compilation_failed": comp.failed_files,
        "languages_checked": comp.languages_checked,
    }

    # -- Determine status -----------------------------------------------------
    if report.blocked_by:
        report.status = "BLOCKED"
    elif not gates_passed:
        report.status = "BLOCKED"
    else:
        # All Layer 1 gates passed  --  DRS is TBD until Layer 2 runs
        report.status = "LAYER1_PASS"

    report.issues = all_issues
    report.tools_skipped = list(set(all_tools_skipped))
    report.runtime_seconds = int(time.monotonic() - start)

    if save_baseline and report.status == "LAYER1_PASS":
        baseline_path = report.save_as_baseline(build_id)
        print(f"[Layer 1] [OK] Baseline saved -> {baseline_path}")

    print(f"\n[Layer 1] Status: {report.status}  |  Runtime: {report.runtime_seconds}s")
    if report.blocked_by:
        for reason in report.blocked_by:
            print(f"[Layer 1]   Blocked by: {reason}")

    return report

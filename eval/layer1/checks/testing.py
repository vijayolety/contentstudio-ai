"""
Layer 1  --  Test Execution
BRD §5.1:
  Functional Correctness (Pass@1)  --  hard gate, must be >= 90%
  Test Coverage Generated        --  DRS input, target >= 80%
  Bug Introduction Rate          --  hard gate, must be < 5% (vs baseline)

Python: pytest + pytest-cov (JUnit XML + JSON coverage)
JS/TS:  jest / vitest via npm test (JUnit XML output)
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from eval.config import EXCLUDED_DIRS, TIMEOUTS
from eval.report import Issue


@dataclass
class TestResult:
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    coverage_pct: float = 0.0          # 0-100
    issues: list[Issue] = field(default_factory=list)
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)
    no_tests_found: bool = False

    @property
    def runnable(self) -> int:
        return self.total - self.skipped

    @property
    def pass_at_1(self) -> float:
        """Pass@1: fraction of runnable tests that passed (0-100)."""
        return (self.passed / self.runnable * 100) if self.runnable > 0 else 100.0

    @property
    def functional_passed(self) -> bool:
        return not self.no_tests_found and self.pass_at_1 >= 90.0

    def merge(self, other: "TestResult") -> None:
        self.total += other.total
        self.passed += other.passed
        self.failed += other.failed
        self.errors += other.errors
        self.skipped += other.skipped
        # Weighted average of coverage (proportional to total files)
        if other.coverage_pct > 0:
            self.coverage_pct = (self.coverage_pct + other.coverage_pct) / 2
        self.issues.extend(other.issues)
        self.tools_run.extend(other.tools_run)
        self.tools_skipped.extend(other.tools_skipped)
        if other.no_tests_found:
            self.no_tests_found = True


# -- Helpers -------------------------------------------------------------------

def _parse_junit_xml(xml_path: Path, target: Path) -> tuple[int, int, int, int, list[Issue]]:
    """Parse a JUnit XML report. Returns (total, passed, failed, errors, issues)."""
    total = passed = failed = errors_count = 0
    issues: list[Issue] = []

    try:
        tree = ET.parse(str(xml_path))
        root = tree.getroot()

        # Handle both <testsuites> wrapper and bare <testsuite>
        suites = root.findall(".//testsuite") or [root]
        for suite in suites:
            for tc in suite.findall("testcase"):
                total += 1
                fail_el = tc.find("failure")
                err_el = tc.find("error")
                skip_el = tc.find("skipped")

                if skip_el is not None:
                    pass  # skipped not counted as failure
                elif fail_el is not None:
                    failed += 1
                    issues.append(Issue(
                        severity="P1",
                        metric="functional_correctness",
                        file=tc.get("classname", ""),
                        line=None,
                        description=f"FAIL: {tc.get('name','')}  --  "
                                    f"{(fail_el.get('message') or fail_el.text or '')[:200]}",
                    ))
                elif err_el is not None:
                    errors_count += 1
                    issues.append(Issue(
                        severity="P1",
                        metric="functional_correctness",
                        file=tc.get("classname", ""),
                        line=None,
                        description=f"ERROR: {tc.get('name','')}  --  "
                                    f"{(err_el.get('message') or err_el.text or '')[:200]}",
                    ))
                else:
                    passed += 1

    except ET.ParseError:
        pass

    return total, passed, failed, errors_count, issues


# -- Python: pytest ------------------------------------------------------------

_JUNIT_FILE = ".eval_junit.xml"
_COV_JSON_FILE = ".eval_coverage.json"


def check_pytest(target: Path) -> TestResult:
    result = TestResult()

    tests_dir = target / "tests"
    if not tests_dir.exists():
        result.no_tests_found = True
        result.issues.append(Issue(
            severity="P1",
            metric="test_coverage",
            file="tests/",
            line=None,
            description="No tests/ directory found  --  functional correctness and coverage cannot be measured.",
        ))
        return result

    junit_path = target / _JUNIT_FILE
    cov_json_path = target / _COV_JSON_FILE

    # Build pytest command; add coverage if pytest-cov is importable
    cmd = [
        sys.executable, "-m", "pytest",
        str(tests_dir),
        "--tb=short", "-q",
        f"--junit-xml={junit_path}",
        "--no-header",
    ]

    # Check if pytest-cov is available
    try:
        import importlib
        importlib.import_module("pytest_cov")
        app_dir = target / "app"
        if app_dir.exists():
            cmd += [f"--cov={app_dir}", f"--cov-report=json:{cov_json_path}"]
    except ModuleNotFoundError:
        pass

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=TIMEOUTS["testing"],
        )
        result.tools_run.append("pytest")

        if junit_path.exists():
            total, passed, failed, errors_count, issues = _parse_junit_xml(junit_path, target)
            result.total = total
            result.passed = passed
            result.failed = failed
            result.errors = errors_count
            result.issues.extend(issues)
            junit_path.unlink(missing_ok=True)

        if cov_json_path.exists():
            try:
                cov_data = json.loads(cov_json_path.read_text(encoding="utf-8"))
                result.coverage_pct = cov_data.get("totals", {}).get("percent_covered", 0.0)
            except (json.JSONDecodeError, KeyError):
                pass
            cov_json_path.unlink(missing_ok=True)

        if result.total == 0 and proc.returncode not in (0, 5):
            # exit 5 = no tests collected
            result.issues.append(Issue(
                severity="P2",
                metric="functional_correctness",
                file="",
                line=None,
                description=f"pytest exited with code {proc.returncode}: "
                            f"{proc.stderr[:300] or proc.stdout[:300]}",
            ))

    except (FileNotFoundError, ModuleNotFoundError):
        result.tools_skipped.append("pytest")
        result.issues.append(Issue(
            severity="P2",
            metric="functional_correctness",
            file="",
            line=None,
            description="pytest not installed  --  Python test run skipped.",
        ))
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P1",
            metric="functional_correctness",
            file="",
            line=None,
            description=f"pytest timed out after {TIMEOUTS['testing']}s",
        ))

    return result


# -- TypeScript/JS: npm test (jest / vitest) -----------------------------------

_JEST_JUNIT_FILE = ".eval_jest_junit.xml"


def check_jest(target: Path) -> TestResult:
    result = TestResult()

    pkg = target / "package.json"
    if not pkg.exists():
        return result

    try:
        pkg_data = json.loads(pkg.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return result

    scripts = pkg_data.get("scripts", {})
    if "test" not in scripts:
        result.no_tests_found = True
        return result

    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    junit_path = target / _JEST_JUNIT_FILE

    # Run jest with JUnit reporter; pass env vars for jest-junit output
    cmd = ["npm", "test", "--", "--watchAll=false", "--ci"]

    # Try jest-junit for structured output; fall back to text parsing
    env_extra = {
        "JEST_JUNIT_OUTPUT_FILE": str(junit_path),
        "CI": "true",
    }

    import os
    env = {**os.environ, **env_extra}

    npm = "npm.cmd" if sys.platform == "win32" else "npm"

    try:
        proc = subprocess.run(
            [npm, "test", "--", "--watchAll=false", "--ci",
             "--reporters=default", "--reporters=jest-junit"],
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=TIMEOUTS["testing"],
            env=env,
        )
        result.tools_run.append("jest")

        if junit_path.exists():
            total, passed, failed, errors_count, issues = _parse_junit_xml(junit_path, target)
            result.total = total
            result.passed = passed
            result.failed = failed
            result.errors = errors_count
            result.issues.extend(issues)
            junit_path.unlink(missing_ok=True)
        else:
            # jest-junit not installed  --  parse stdout counts
            _parse_jest_stdout(proc.stdout + proc.stderr, result)

    except FileNotFoundError:
        result.tools_skipped.append("npm/jest")
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P1",
            metric="functional_correctness",
            file="",
            line=None,
            description=f"jest timed out after {TIMEOUTS['testing']}s",
        ))

    return result


def _parse_jest_stdout(output: str, result: TestResult) -> None:
    """Fallback: extract pass/fail counts from jest text output."""
    import re
    # "Tests: 3 failed, 12 passed, 15 total"
    m = re.search(
        r"Tests:\s+(?:(\d+) failed(?:,\s+)?)?"
        r"(?:(\d+) passed(?:,\s+)?)?"
        r"(?:(\d+) skipped(?:,\s+)?)?"
        r"(\d+) total",
        output,
    )
    if m:
        result.failed = int(m.group(1) or 0)
        result.passed = int(m.group(2) or 0)
        result.skipped = int(m.group(3) or 0)
        result.total = int(m.group(4) or 0)


def run(target: Path) -> TestResult:
    """Run test suites for all detected languages; merge results."""
    combined = TestResult()
    combined.merge(check_pytest(target))
    combined.merge(check_jest(target))
    return combined

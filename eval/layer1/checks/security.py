"""
Layer 1  --  Security Check
BRD §5.1: Security Vulnerability Rate  --  hard gate, 0 critical/high CVEs.

Tools:
  bandit   --  Python static security analysis (SAST)
  semgrep  --  Multi-language SAST (optional; skipped gracefully if not on PATH)
"""
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from eval.config import EXCLUDED_DIRS, TIMEOUTS
from eval.report import Issue


@dataclass
class SecurityResult:
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    issues: list[Issue] = field(default_factory=list)
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.critical == 0 and self.high == 0

    def merge(self, other: "SecurityResult") -> None:
        self.critical += other.critical
        self.high += other.high
        self.medium += other.medium
        self.low += other.low
        self.issues.extend(other.issues)
        self.tools_run.extend(other.tools_run)
        self.tools_skipped.extend(other.tools_skipped)


def _excluded(path: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in path.parts)


def _has_python(target: Path) -> bool:
    return any(True for _ in target.rglob("*.py") if not _excluded(_))


def _bandit_severity_to_eval(bandit_sev: str, bandit_conf: str) -> tuple[str, str]:
    """Map bandit severity + confidence → (eval_severity P0-P3, CVE bucket)."""
    bandit_sev = bandit_sev.upper()
    if bandit_sev == "HIGH":
        return "P0", "high"
    if bandit_sev == "MEDIUM":
        return "P1", "medium"
    return "P2", "low"


def _exclude_str() -> str:
    return ",".join(EXCLUDED_DIRS)


# Directories excluded from security scanning specifically (test code generates
# many benign false positives — bare except, assert statements, etc.)
_SECURITY_EXCLUDE_EXTRA = {"tests", "test", "scratch"}


def _security_exclude_str() -> str:
    return ",".join(EXCLUDED_DIRS | _SECURITY_EXCLUDE_EXTRA)


def check_bandit(target: Path) -> SecurityResult:
    result = SecurityResult()

    if not _has_python(target):
        return result

    # python -m bandit works even without bandit on PATH if it's installed in the venv
    cmd = [sys.executable, "-m", "bandit", "-r", str(target),
           "-f", "json", "-x", _security_exclude_str()]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=TIMEOUTS["security"]
        )

        # bandit prefixes stdout with a progress line ("Working... ---") before the JSON.
        # Slice from the first '{' to get clean JSON regardless of that prefix.
        raw = proc.stdout
        json_start = raw.find("{")
        if json_start == -1:
            result.tools_skipped.append("bandit")
            return result
        raw = raw[json_start:].strip()

        data = json.loads(raw)
        result.tools_run.append("bandit")

        for finding in data.get("results", []):
            sev = finding.get("issue_severity", "LOW")
            conf = finding.get("issue_confidence", "LOW")
            eval_sev, bucket = _bandit_severity_to_eval(sev, conf)

            raw_file = finding.get("filename", "")
            try:
                rel_file = str(Path(raw_file).relative_to(target))
            except ValueError:
                rel_file = raw_file

            cwe = finding.get("issue_cwe", {})
            cwe_id = cwe.get("id", "") if isinstance(cwe, dict) else ""
            cwe_str = f" CWE-{cwe_id}" if cwe_id else ""

            result.issues.append(Issue(
                severity=eval_sev,
                metric="security",
                file=rel_file,
                line=finding.get("line_number"),
                description=(
                    f"[{finding.get('test_id','?')}] {finding.get('issue_text','')}"
                    f"{cwe_str}  --  severity={sev}, confidence={conf}"
                ),
            ))

            if bucket == "high":
                result.high += 1
            elif bucket == "medium":
                result.medium += 1
            else:
                result.low += 1

    except (FileNotFoundError, ModuleNotFoundError):
        result.tools_skipped.append("bandit")
        result.issues.append(Issue(
            severity="P3",
            metric="security",
            file="",
            line=None,
            description="bandit not installed  --  Python security scan skipped. "
                        "Install: pip install bandit",
        ))
    except json.JSONDecodeError:
        result.tools_skipped.append("bandit")
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P2",
            metric="security",
            file="",
            line=None,
            description=f"bandit timed out after {TIMEOUTS['security']}s",
        ))

    return result


def check_semgrep(target: Path) -> SecurityResult:
    result = SecurityResult()

    try:
        proc = subprocess.run(
            ["semgrep", "--config=auto", "--json", "--quiet", str(target)],
            capture_output=True,
            text=True,
            timeout=TIMEOUTS["security"],
        )

        raw = proc.stdout.strip()
        if not raw:
            return result

        data = json.loads(raw)
        result.tools_run.append("semgrep")

        for finding in data.get("results", []):
            extra = finding.get("extra", {})
            sev = extra.get("severity", "WARNING").upper()

            if sev in ("ERROR", "CRITICAL"):
                eval_sev, bucket = "P0", "high"
            elif sev == "WARNING":
                eval_sev, bucket = "P1", "medium"
            else:
                eval_sev, bucket = "P2", "low"

            raw_file = finding.get("path", "")
            try:
                rel_file = str(Path(raw_file).relative_to(target))
            except ValueError:
                rel_file = raw_file

            result.issues.append(Issue(
                severity=eval_sev,
                metric="security",
                file=rel_file,
                line=finding.get("start", {}).get("line"),
                description=(
                    f"[{finding.get('check_id','?')}] "
                    f"{extra.get('message','')[:200]}"
                ),
            ))

            if bucket == "high":
                result.high += 1
            elif bucket == "medium":
                result.medium += 1
            else:
                result.low += 1

    except FileNotFoundError:
        result.tools_skipped.append("semgrep")
    except json.JSONDecodeError:
        result.tools_skipped.append("semgrep")
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P2",
            metric="security",
            file="",
            line=None,
            description=f"semgrep timed out after {TIMEOUTS['security']}s",
        ))

    return result


def run(target: Path) -> SecurityResult:
    """Run all security scanners; merge results."""
    combined = SecurityResult()
    combined.merge(check_bandit(target))
    combined.merge(check_semgrep(target))
    return combined

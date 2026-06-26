"""
Layer 1  --  Linting Check
BRD §5.1: Code Quality Score  --  linters feed into the weighted DRS (20%).
Linting findings at this layer are informational (P1/P2); they do not block Layer 1
but contribute to the code_quality pre-score passed to the LLM judge in Layer 2.

Tools:
  ruff     --  Python linter (already in backend dev deps)
  eslint   --  TypeScript/JS linter (already in frontend dev deps)
"""
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from eval.config import EXCLUDED_DIRS, TIMEOUTS
from eval.report import Issue


@dataclass
class LintResult:
    error_count: int = 0
    warning_count: int = 0
    issues: list[Issue] = field(default_factory=list)
    tools_run: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)
    # Heuristic pre-score (0-100): 100 − penalty per error/warning
    # Real code_quality_score comes from LLM judge in Layer 2
    pre_score: float = 100.0

    def merge(self, other: "LintResult") -> None:
        self.error_count += other.error_count
        self.warning_count += other.warning_count
        self.issues.extend(other.issues)
        self.tools_run.extend(other.tools_run)
        self.tools_skipped.extend(other.tools_skipped)
        self._recalculate_score()

    def _recalculate_score(self) -> None:
        # Heuristic: each error costs 3 pts, each warning costs 1 pt, floor 0
        self.pre_score = max(0.0, 100.0 - (self.error_count * 3) - (self.warning_count * 1))


def _excluded(path: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in path.parts)


# -- Python: ruff --------------------------------------------------------------

def check_ruff(target: Path) -> LintResult:
    result = LintResult()

    py_files = [f for f in target.rglob("*.py") if not _excluded(f)]
    if not py_files:
        return result

    exclude_csv = ",".join(EXCLUDED_DIRS)
    cmd = [
        sys.executable, "-m", "ruff", "check",
        str(target),
        "--output-format=json",
        f"--exclude={exclude_csv}",
    ]

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=TIMEOUTS["linting"]
        )

        raw = proc.stdout.strip()
        if not raw:
            result.tools_run.append("ruff")
            return result

        findings = json.loads(raw)
        result.tools_run.append("ruff")

        for item in findings:
            code = item.get("code") or ""
            msg = item.get("message", "")
            raw_file = item.get("filename", "")
            try:
                rel_file = str(Path(raw_file).relative_to(target))
            except ValueError:
                rel_file = raw_file
            line = (item.get("location") or {}).get("row")

            # ruff: E/F codes are errors, W/I/N/B/SIM/UP are warnings/style
            is_error = code[:1] in ("E", "F") and not code.startswith("F401")
            severity = "P1" if is_error else "P2"

            if is_error:
                result.error_count += 1
            else:
                result.warning_count += 1

            result.issues.append(Issue(
                severity=severity,
                metric="code_quality",
                file=rel_file,
                line=line,
                description=f"[{code}] {msg}",
            ))

    except (FileNotFoundError, ModuleNotFoundError):
        result.tools_skipped.append("ruff")
        result.issues.append(Issue(
            severity="P3",
            metric="code_quality",
            file="",
            line=None,
            description="ruff not installed  --  Python lint check skipped. "
                        "Install: pip install ruff",
        ))
    except json.JSONDecodeError:
        result.tools_skipped.append("ruff")
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P2",
            metric="code_quality",
            file="",
            line=None,
            description=f"ruff timed out after {TIMEOUTS['linting']}s",
        ))

    result._recalculate_score()
    return result


# -- TypeScript/JS: eslint -----------------------------------------------------

def check_eslint(target: Path) -> LintResult:
    result = LintResult()

    ts_files = [
        f for ext in ("*.ts", "*.tsx", "*.js", "*.jsx")
        for f in target.rglob(ext)
        if not _excluded(f)
    ]
    if not ts_files or not (target / "package.json").exists():
        return result

    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    cmd = [npx, "--yes", "eslint", "--format=json", "src/"]

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=TIMEOUTS["linting"],
        )

        raw = proc.stdout.strip()
        if not raw:
            return result

        data = json.loads(raw)
        result.tools_run.append("eslint")

        for file_result in data:
            raw_file = file_result.get("filePath", "")
            try:
                rel_file = str(Path(raw_file).relative_to(target))
            except ValueError:
                rel_file = raw_file

            for msg in file_result.get("messages", []):
                # eslint severity: 2=error, 1=warning
                sev_num = msg.get("severity", 1)
                is_error = sev_num == 2
                severity = "P1" if is_error else "P2"

                if is_error:
                    result.error_count += 1
                else:
                    result.warning_count += 1

                rule_id = msg.get("ruleId") or "unknown"
                result.issues.append(Issue(
                    severity=severity,
                    metric="code_quality",
                    file=rel_file,
                    line=msg.get("line"),
                    description=f"[{rule_id}] {msg.get('message','')}",
                ))

    except FileNotFoundError:
        result.tools_skipped.append("eslint")
    except json.JSONDecodeError:
        result.tools_skipped.append("eslint")
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P2",
            metric="code_quality",
            file="",
            line=None,
            description=f"eslint timed out after {TIMEOUTS['linting']}s",
        ))

    result._recalculate_score()
    return result


def run(target: Path) -> LintResult:
    """Run ruff + eslint; merge results."""
    combined = LintResult()
    combined.merge(check_ruff(target))
    combined.merge(check_eslint(target))
    return combined

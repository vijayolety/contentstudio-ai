"""
Layer 1  --  Compilation Check
BRD §5.1: Compilation Success Rate  --  hard gate, must be 100%.

Python: py_compile (stdlib, always available)
TypeScript: tsc --noEmit via npx
"""
import py_compile
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from eval.config import EXCLUDED_DIRS, TIMEOUTS
from eval.report import Issue


@dataclass
class CompilationResult:
    total_files: int = 0
    failed_files: int = 0
    issues: list[Issue] = field(default_factory=list)
    languages_checked: list[str] = field(default_factory=list)
    tools_skipped: list[str] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        return (self.total_files - self.failed_files) / self.total_files if self.total_files > 0 else 1.0

    @property
    def passed(self) -> bool:
        return self.failed_files == 0 and self.success_rate == 1.0


def _excluded(path: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in path.parts)


def _python_files(target: Path) -> list[Path]:
    return [f for f in target.rglob("*.py") if not _excluded(f)]


def _ts_files(target: Path) -> list[Path]:
    patterns = ("*.ts", "*.tsx")
    files = []
    for p in patterns:
        files.extend(f for f in target.rglob(p) if not _excluded(f))
    return files


def check_python(target: Path) -> CompilationResult:
    result = CompilationResult()
    py_files = _python_files(target)
    if not py_files:
        return result

    result.languages_checked.append("python")
    result.total_files = len(py_files)

    for filepath in py_files:
        try:
            py_compile.compile(str(filepath), doraise=True)
        except py_compile.PyCompileError as exc:
            result.failed_files += 1
            try:
                rel = str(filepath.relative_to(target))
            except ValueError:
                rel = str(filepath)
            result.issues.append(Issue(
                severity="P0",
                metric="compilation",
                file=rel,
                line=None,
                description=str(exc),
            ))

    return result


def check_typescript(target: Path) -> CompilationResult:
    result = CompilationResult()

    if not (target / "tsconfig.json").exists():
        return result

    ts_files = _ts_files(target)
    if not ts_files:
        return result

    result.languages_checked.append("typescript")
    result.total_files = len(ts_files)

    # Determine npx command (Windows: npx.cmd)
    npx = "npx.cmd" if sys.platform == "win32" else "npx"

    try:
        proc = subprocess.run(
            [npx, "--yes", "tsc", "--noEmit"],
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=TIMEOUTS["compilation"],
        )

        if proc.returncode == 0:
            return result

        output = proc.stdout + proc.stderr
        # tsc output: path(line,col): error TSxxxx: message
        pattern = re.compile(
            r"^(.+?)\((\d+),\d+\):\s+error\s+TS\d+:\s+(.+)$",
            re.MULTILINE,
        )
        seen: set[tuple] = set()
        for m in pattern.finditer(output):
            raw_file, line_no, msg = m.groups()
            rel_file = raw_file.strip().replace(str(target), "").lstrip("/\\")
            key = (rel_file, line_no, msg[:80])
            if key in seen:
                continue
            seen.add(key)
            result.failed_files += 1
            result.issues.append(Issue(
                severity="P0",
                metric="compilation",
                file=rel_file,
                line=int(line_no),
                description=msg.strip(),
            ))

        # No structured errors parsed but tsc still failed
        if not result.issues and proc.returncode != 0:
            result.failed_files = 1
            result.issues.append(Issue(
                severity="P0",
                metric="compilation",
                file="<tsc>",
                line=None,
                description=f"tsc failed (exit {proc.returncode}): "
                            f"{(proc.stderr or proc.stdout)[:400].strip()}",
            ))

    except FileNotFoundError:
        result.tools_skipped.append("npx/tsc")
        result.issues.append(Issue(
            severity="P3",
            metric="compilation",
            file="",
            line=None,
            description="npx/tsc not found  --  TypeScript compilation check skipped",
        ))
    except subprocess.TimeoutExpired:
        result.issues.append(Issue(
            severity="P2",
            metric="compilation",
            file="",
            line=None,
            description=f"TypeScript compilation timed out after {TIMEOUTS['compilation']}s",
        ))

    return result


def run(target: Path) -> CompilationResult:
    """Run compilation checks across all detected languages in target directory."""
    combined = CompilationResult()

    for checker in (check_python, check_typescript):
        r = checker(target)
        combined.total_files += r.total_files
        combined.failed_files += r.failed_files
        combined.issues.extend(r.issues)
        combined.languages_checked.extend(r.languages_checked)
        combined.tools_skipped.extend(r.tools_skipped)

    return combined

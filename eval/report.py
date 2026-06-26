"""
BRD S7.1  --  Eval Report JSON schema and writer.
Layer 1 fills all automated fields; Layer 2 fills code_quality_score, documentation_score, and drs.
"""
import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from eval.config import REPORTS_DIR, DATASET_VERSION, JUDGE_MODEL, DRS_WEIGHTS, DRS_FLOORS, DRS_TARGETS


@dataclass
class Issue:
    severity: str           # P0 | P1 | P2 | P3
    metric: str             # compilation | security | functional_correctness | code_quality | test_coverage
    description: str
    file: str = ""
    line: Optional[int] = None


@dataclass
class EvalReport:
    # Identity
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    build_id: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    dataset_version: str = DATASET_VERSION

    # Judge metadata (Layer 2 fills these)
    model: str = JUDGE_MODEL
    model_version: str = ""
    prompt_version: str = ""
    temperature: float = 0.0

    # Layer 1  --  automated check scores
    functional_score: float = 0.0        # Pass@1 percentage (0-100)
    compilation_success: bool = True
    security_findings: dict = field(default_factory=lambda: {"critical": 0, "high": 0, "medium": 0, "low": 0})
    coverage_score: float = 0.0          # Test coverage percentage (0-100)
    bug_introduction_rate: float = 0.0   # Percentage of newly failing tests

    # Layer 2  --  LLM judge scores (None until Layer 2 runs)
    code_quality_score: Optional[float] = None
    documentation_score: Optional[float] = None

    # Final DRS (computed after Layer 2)
    drs: Optional[float] = None

    # Gate outcome
    status: str = "PENDING"             # PASS | FAIL | BLOCKED | PENDING
    blocked_by: list[str] = field(default_factory=list)  # which hard gates failed

    # Findings
    issues: list[Issue] = field(default_factory=list)
    false_positive_flags: list[dict] = field(default_factory=list)

    # Runtime metadata
    cost_usd: float = 0.0               # Layer 1 = $0 (no LLM calls)
    runtime_seconds: int = 0
    tools_skipped: list[str] = field(default_factory=list)  # tools not found on PATH

    # Layer 1 sub-scores (not in BRD schema but useful for debugging)
    layer1_detail: dict = field(default_factory=dict)

    def security_score(self) -> float:
        """BRD S3.2  --  0 critical/high = 100; else scaled by medium/low count."""
        if self.security_findings["critical"] > 0 or self.security_findings["high"] > 0:
            return 0.0
        medium = self.security_findings.get("medium", 0)
        low = self.security_findings.get("low", 0)
        # Each medium costs 5 pts, each low costs 2 pts, floor at 0
        return max(0.0, 100.0 - (medium * 5) - (low * 2))

    def compute_drs(self) -> float:
        """
        BRD §3.2 — Compute Demo Ready Score (DRS).
        Returns weighted score or 0 if any floor is breached.

        DRS = weighted(functional=40%, security=25%, quality=20%, coverage=10%, docs=5%)
        If any metric is below floor, that metric scores 0 and status is P0.
        """
        metrics = {
            "functional_correctness": self.functional_score,
            "security": self.security_score(),
            "code_quality": self.code_quality_score or 0.0,
            "test_coverage": self.coverage_score,
            "documentation": self.documentation_score or 0.0,
        }

        # Check floors and flag P0 issues
        for metric_name, score in metrics.items():
            floor = DRS_FLOORS.get(metric_name)
            if floor is not None and score < floor:
                self.issues.append(Issue(
                    severity="P0",
                    metric=metric_name,
                    description=f"{metric_name} score {score:.1f} below floor {floor}",
                ))
                metrics[metric_name] = 0.0

        # Compute weighted DRS
        drs = sum(
            metrics[m] * DRS_WEIGHTS[m]
            for m in DRS_WEIGHTS.keys()
            if m in metrics
        )

        self.drs = round(drs, 2)
        return self.drs

    def to_dict(self) -> dict:
        d = asdict(self)
        d["issues"] = [asdict(i) for i in self.issues]
        return d

    def save(self, out_dir: Optional[Path] = None) -> Path:
        out_dir = out_dir or REPORTS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        filename = f"{self.build_id.replace('/', '-')}_{ts}_{self.run_id[:8]}.json"
        out_path = out_dir / filename
        out_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return out_path

    def save_as_baseline(self, build_id: str) -> Path:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        baseline_path = REPORTS_DIR / f"baseline_{build_id.replace('/', '-')}.json"
        baseline_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return baseline_path

    @classmethod
    def load_baseline(cls, build_id: str) -> Optional["EvalReport"]:
        baseline_path = REPORTS_DIR / f"baseline_{build_id.replace('/', '-')}.json"
        if not baseline_path.exists():
            return None
        data = json.loads(baseline_path.read_text(encoding="utf-8"))
        report = cls()
        for k, v in data.items():
            if k == "issues":
                report.issues = [Issue(**i) for i in v]
            elif hasattr(report, k):
                setattr(report, k, v)
        return report


def print_report(report: EvalReport) -> None:
    """Print a human-readable Layer 1 + Layer 2 summary to stdout."""
    status_icon = {
        "PASS": "[OK]", "LAYER1_PASS": "[LAYER1-OK]",
        "FAIL": "[FAIL]", "BLOCKED": "[BLOCKED]", "PENDING": "...",
    }.get(report.status, "?")
    sep = "-" * 64

    print(f"\n{sep}")
    print(f"  L180 AI Eval  --  Full Report (Layer 1 + Layer 2)")
    print(f"  Build:   {report.build_id}")
    print(f"  Run ID:  {report.run_id}")
    print(f"  Status:  {status_icon} {report.status}")
    print(sep)

    print(f"\n  HARD GATES (Layer 1)")
    print(f"    Compilation:          {'PASS' if report.compilation_success else 'FAIL'}")
    sec = report.security_findings
    sec_pass = sec['critical'] == 0 and sec['high'] == 0
    print(f"    Security (crit/high): {'PASS' if sec_pass else 'FAIL'}  "
          f"(critical={sec['critical']}, high={sec['high']}, medium={sec.get('medium',0)})")
    fn_pct = report.functional_score
    print(f"    Functional (Pass@1):  {'PASS' if fn_pct >= 90 else 'FAIL'}  ({fn_pct:.1f}%)")
    bug_pct = report.bug_introduction_rate * 100
    print(f"    Bug Introduction:     {'PASS' if bug_pct < 5 else 'FAIL'}  ({bug_pct:.1f}%)")

    print(f"\n  METRIC SCORES")
    print(f"    Functional Correct.   {report.functional_score:.1f}/100   (weight 40%)")
    print(f"    Security Score        {report.security_score():.1f}/100   (weight 25%)")
    cq = report.code_quality_score if report.code_quality_score is not None else 0.0
    print(f"    Code Quality          {cq:.1f}/100   (weight 20%)")
    print(f"    Test Coverage         {report.coverage_score:.1f}/100   (weight 10%)")
    docs = report.documentation_score if report.documentation_score is not None else 0.0
    print(f"    Documentation         {docs:.1f}/100   (weight 5%)")

    if report.drs is not None:
        drs_status = "[PASS]" if report.drs >= 85.0 else "[FAIL]"
        print(f"\n  DEMO READY SCORE (DRS)")
        print(f"    DRS:                  {report.drs:.1f}/100  {drs_status}  (threshold: 85)")

    if report.blocked_by:
        print(f"\n  BLOCKED BY: {', '.join(report.blocked_by)}")

    if report.issues:
        p0 = [i for i in report.issues if i.severity == "P0"]
        p1 = [i for i in report.issues if i.severity == "P1"]
        p2 = [i for i in report.issues if i.severity == "P2"]
        p3 = [i for i in report.issues if i.severity == "P3"]
        print(f"\n  ISSUES  (P0={len(p0)}, P1={len(p1)}, P2={len(p2)}, P3={len(p3)})")
        for issue in report.issues[:10]:  # Show first 10 issues
            loc = f"{issue.file}:{issue.line}" if issue.line else issue.file
            print(f"    [{issue.severity}] {issue.metric:25s}  {loc}")
            print(f"           {issue.description[:100]}")
        if len(report.issues) > 10:
            print(f"    ... and {len(report.issues) - 10} more issues")

    if report.tools_skipped:
        print(f"\n  TOOLS NOT FOUND (install to enable): {', '.join(report.tools_skipped)}")

    if report.model_version:
        print(f"\n  JUDGE (Layer 2)")
        print(f"    Model:                {report.model}")
        print(f"    Model Version:        {report.model_version}")
        print(f"    Prompt Version:       {report.prompt_version}")
        print(f"    Temperature:          {report.temperature}")

    print(f"\n  Runtime: {report.runtime_seconds}s  |  Cost: ${report.cost_usd:.4f}")
    print(sep + "\n")

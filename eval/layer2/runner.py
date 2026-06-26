"""
Layer 2 Runner  --  BRD S6.1 Step 5
LLM Judge evaluation of Code Quality and Documentation.

Runs only if Layer 1 passes. Updates EvalReport with:
  - code_quality_score (0-100)
  - documentation_score (0-100)
  - model_version, prompt_version, temperature
  - cost_usd for judge calls
  - DRS (Demo Ready Score)
"""
import time
from pathlib import Path

from eval.layer2.judge import _get_claude_model_version, evaluate_code_snippet
from eval.report import EvalReport


def run(
    target: Path,
    report: EvalReport,
) -> EvalReport:
    """
    Run Layer 2 on target directory.

    Args:
        target: Path to the product directory.
        report: EvalReport from Layer 1 (with scores filled in).

    Returns:
        Updated EvalReport with code_quality_score, documentation_score, and drs.
    """
    start = time.monotonic()

    # Layer 2 only runs if Layer 1 passed
    if report.status != "LAYER1_PASS":
        print(f"[Layer 2] Skipped  --  Layer 1 status: {report.status}")
        return report

    print("[Layer 2] >> Evaluating Code Quality and Documentation...")

    # For v1, we'll evaluate a representative sample of code from the target
    # In a full implementation, this would pull from the eval dataset
    code_samples = _extract_samples_from_target(target)

    if not code_samples:
        print("[Layer 2] No code samples found. Defaulting to baseline scores.")
        report.code_quality_score = 75.0
        report.documentation_score = 70.0
    else:
        # Call Claude judge for each sample
        quality_scores = []
        doc_scores = []
        total_cost = 0.0
        api_available = True

        for i, sample in enumerate(code_samples, 1):
            print(f"[Layer 2]   Sample {i}/{len(code_samples)}...")
            try:
                code_quality, documentation, raw, cost = evaluate_code_snippet(
                    code=sample["code"],
                    language=sample.get("language", "python"),
                    context=sample.get("context"),
                )
                total_cost += cost

                if code_quality is not None:
                    quality_scores.append(code_quality)
                if documentation is not None:
                    doc_scores.append(documentation)
            except ValueError as e:
                print(f"[Layer 2]   WARNING: {e}")
                api_available = False
                break

        if not api_available:
            # API not available; use baseline scores
            print("[Layer 2] ANTHROPIC_API_KEY not configured. Using baseline scores.")
            report.code_quality_score = 75.0
            report.documentation_score = 70.0
        else:
            # Average the scores
            report.code_quality_score = (
                round(sum(quality_scores) / len(quality_scores), 2)
                if quality_scores
                else 0.0
            )
            report.documentation_score = (
                round(sum(doc_scores) / len(doc_scores), 2)
                if doc_scores
                else 0.0
            )

        report.cost_usd = round(total_cost, 4)

    # Store judge metadata
    report.model_version = _get_claude_model_version()
    report.prompt_version = "rubric-v1.0"
    report.temperature = 0.0

    # Compute DRS
    report.compute_drs()

    # Determine final status based on DRS
    if report.drs is None:
        report.status = "FAIL"
    elif report.drs >= 85.0:
        report.status = "PASS"
    else:
        report.status = "FAIL"

    runtime = int(time.monotonic() - start)
    report.runtime_seconds += runtime

    cq = report.code_quality_score if report.code_quality_score is not None else 0.0
    docs = report.documentation_score if report.documentation_score is not None else 0.0
    drs = report.drs if report.drs is not None else 0.0
    print(f"[Layer 2]   Code Quality:    {cq:.1f}/100")
    print(f"[Layer 2]   Documentation:   {docs:.1f}/100")
    print(f"[Layer 2]   DRS:             {drs:.1f} {'[PASS]' if drs >= 85 else '[FAIL]'}")
    print(f"[Layer 2] Status: {report.status}  |  Layer 2 Runtime: {runtime}s")

    return report


def _extract_samples_from_target(target: Path) -> list[dict]:
    """
    Extract representative code samples from the target directory.
    In v1, this is a simple heuristic; in production, pull from dataset.

    Returns a list of dicts with: code, language, context.
    """
    samples = []

    # Find Python files
    for py_file in target.rglob("*.py"):
        # Skip common excludes
        if any(exc in py_file.parts for exc in ["venv", ".venv", "__pycache__", "test"]):
            continue
        if py_file.stat().st_size > 500:  # Skip very large files for now
            continue

        try:
            code = py_file.read_text(encoding="utf-8")
            samples.append({
                "code": code,
                "language": "python",
                "context": f"From {py_file.relative_to(target)}",
            })
        except Exception:
            continue

    # Find JS/TS files
    for js_file in target.rglob("*.{js,ts,jsx,tsx}"):
        if any(exc in js_file.parts for exc in ["node_modules", ".next", "dist", "build"]):
            continue
        if js_file.stat().st_size > 500:
            continue

        try:
            code = js_file.read_text(encoding="utf-8")
            lang = "typescript" if js_file.suffix in [".ts", ".tsx"] else "javascript"
            samples.append({
                "code": code,
                "language": lang,
                "context": f"From {js_file.relative_to(target)}",
            })
        except Exception:
            continue

    # Return up to 5 samples (for cost control in v1)
    return samples[:5]

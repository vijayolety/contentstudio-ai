"""
Layer 2 Judge  --  LLM-as-Judge using Claude Sonnet 4.6
BRD §5.2 — Evaluates Code Quality and Documentation using rubrics.

This module calls Claude to score code snippets against the defined rubrics.
Stores model version, prompt version, and scores in the EvalReport.
"""
import json
import os
import re
from typing import Optional

from eval.config import JUDGE_MODEL, PROMPTS_DIR


def _load_rubric() -> str:
    """Load the judge rubric prompt from disk."""
    rubric_path = PROMPTS_DIR / "rubric-v1.0.md"
    if not rubric_path.exists():
        raise FileNotFoundError(f"Rubric not found: {rubric_path}")
    return rubric_path.read_text(encoding="utf-8")


def _get_claude_model_version() -> str:
    """Get the exact Claude model version from the API."""
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        # Query the models API to get the actual model details
        # For now, return a hardcoded version; in production, query the API
        return "claude-sonnet-4-6-20250514"
    except Exception:
        return "claude-sonnet-4-6"


def evaluate_code_snippet(
    code: str,
    language: str = "python",
    context: Optional[str] = None,
) -> tuple[Optional[float], Optional[float], dict, float]:
    """
    Evaluate a code snippet using Claude as judge.

    Args:
        code: The code snippet to evaluate.
        language: Programming language (python, javascript, etc.).
        context: Optional context about the code (e.g., what it should do).

    Returns:
        Tuple of (code_quality_score, documentation_score, raw_judge_response, cost_usd).
        Scores are 0-100 or None if not evaluated.
        raw_judge_response contains dimension scores and notes.
    """
    try:
        import anthropic
    except ImportError:
        raise ImportError("anthropic SDK not installed. Install with: pip install anthropic")

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY environment variable not set")

    client = anthropic.Anthropic(api_key=api_key)
    rubric = _load_rubric()

    # Build the judge prompt
    judge_prompt = f"""{rubric}

---

## Code to Evaluate

**Language:** {language}

```{language}
{code}
```

{'**Context:** ' + context if context else ''}

Now score this code on both Code Quality and Documentation dimensions.
Return ONLY valid JSON (no markdown fence, no preamble).
"""

    try:
        response = client.messages.create(
            model=JUDGE_MODEL,
            max_tokens=1024,
            temperature=0.0,
            messages=[
                {
                    "role": "user",
                    "content": judge_prompt,
                }
            ],
        )

        # Extract the response text
        response_text = response.content[0].text.strip()

        # Try to parse as JSON
        judge_data = json.loads(response_text)

        # Extract scores
        code_quality = None
        documentation = None

        if "code_quality" in judge_data:
            code_quality = round(judge_data["code_quality"].get("weighted_score", 0), 2)

        if "documentation" in judge_data:
            documentation = round(judge_data["documentation"].get("weighted_score", 0), 2)

        # Compute API cost (rough estimate: Sonnet 4.6 input ~$3/M tokens, output ~$15/M tokens)
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens
        cost = (input_tokens * 3 + output_tokens * 15) / 1_000_000

        return code_quality, documentation, judge_data, cost

    except json.JSONDecodeError as e:
        # If Claude didn't return valid JSON, log and return None
        print(f"[Layer 2] Judge JSON parse error: {e}")
        return None, None, {"error": "invalid_json"}, 0.0
    except Exception as e:
        print(f"[Layer 2] Judge API error: {e}")
        return None, None, {"error": str(e)}, 0.0


def batch_evaluate(
    code_samples: list[dict],
) -> tuple[list[dict], float]:
    """
    Evaluate a batch of code samples.

    Args:
        code_samples: List of dicts with keys: code, language, context (optional).

    Returns:
        Tuple of (results_list, total_cost_usd).
        results_list contains dicts with: code_quality_score, documentation_score, raw_response.
    """
    results = []
    total_cost = 0.0

    for i, sample in enumerate(code_samples, 1):
        print(f"[Layer 2] Evaluating sample {i}/{len(code_samples)}...")
        code_quality, documentation, raw, cost = evaluate_code_snippet(
            code=sample["code"],
            language=sample.get("language", "python"),
            context=sample.get("context"),
        )
        results.append({
            "code_quality_score": code_quality,
            "documentation_score": documentation,
            "raw_response": raw,
        })
        total_cost += cost

    return results, total_cost

# L180 AI Eval — Judge Rubric v1.0
Based on BRD §5.2

## Code Quality Score (BRD §5.2a)

You are evaluating a code snippet for quality. Score each dimension independently on a 0-100 scale, then compute the weighted average.

**Dimensions:**
1. **Readability & naming (35%)** — Are variables, functions, classes named clearly? Is the logic easy to follow without context?
2. **Structure & modularity (30%)** — Is the code broken into logical units? No functions > 40 lines. No deep nesting (> 3 levels).
3. **Error handling (25%)** — Are exceptions caught and handled? Are edge inputs addressed? No silent failures.
4. **Inline comments (10%)** — Are non-obvious lines commented? No over-commenting of obvious code.

**Scoring:**
- 0-20: Poor — major issues in all dimensions
- 21-40: Fair — significant issues in 2+ dimensions
- 41-60: Acceptable — some issues in 1-2 dimensions
- 61-80: Good — mostly compliant, minor issues only
- 81-100: Excellent — compliant on all dimensions

**IMPORTANT:** If ANY dimension scores < 50, flag a P2 issue regardless of the weighted total.

---

## Documentation Quality Score (BRD §5.2b)

You are evaluating documentation (docstrings, comments, README snippets) for quality. Score each dimension independently on a 0-100 scale, then compute the weighted average.

**Dimensions:**
1. **Accuracy (40%)** — Does the docstring/comment correctly describe what the function does, including return values and exceptions?
2. **Completeness (30%)** — Are all parameters documented? Is the purpose of the function clear from the doc alone?
3. **Readability (20%)** — Is the language plain and unambiguous? Would a new team member understand it?
4. **Maintainability (10%)** — Does the doc reflect current code (not stale)? Are any TODO/FIXME items noted?

**Scoring:**
- 0-20: Poor — missing or inaccurate documentation
- 21-40: Fair — incomplete or unclear documentation
- 41-60: Acceptable — mostly present but with gaps
- 61-80: Good — complete and mostly clear
- 81-100: Excellent — complete, accurate, and clear

**IMPORTANT:** If ANY dimension scores < 50, flag a P2 issue regardless of the weighted total.

---

## Output Format

Return ONLY a JSON object (no markdown, no explanation) with this exact structure:

```json
{
  "code_quality": {
    "readability": <0-100>,
    "structure": <0-100>,
    "error_handling": <0-100>,
    "inline_comments": <0-100>,
    "weighted_score": <0-100>,
    "has_low_dimension": true|false,
    "notes": "<brief explanation of score>"
  },
  "documentation": {
    "accuracy": <0-100>,
    "completeness": <0-100>,
    "readability": <0-100>,
    "maintainability": <0-100>,
    "weighted_score": <0-100>,
    "has_low_dimension": true|false,
    "notes": "<brief explanation of score>"
  }
}
```

If code quality is not applicable (e.g., only evaluating docs), omit the `code_quality` object.
If documentation is not applicable (e.g., only evaluating code), omit the `documentation` object.

from pathlib import Path

# BRD §3.1 — Hard Gates (any failure blocks demo)
HARD_GATES = {
    "compilation_success_rate": 1.0,    # 100% — all files must compile
    "security_critical_high_count": 0,  # 0 critical or high CVEs
    "functional_correctness": 0.90,     # Pass@1 >= 90%
    "bug_introduction_rate": 0.05,      # < 5% new failures vs baseline
}

# BRD §3.2 — Weighted DRS formula
DRS_WEIGHTS = {
    "functional_correctness": 0.40,
    "security": 0.25,
    "code_quality": 0.20,
    "test_coverage": 0.10,
    "documentation": 0.05,
}

DRS_PASS_THRESHOLD = 85.0

# BRD §3.2 — P0 floor: any metric below this triggers P0 regardless of weighted DRS
DRS_FLOORS = {
    "functional_correctness": 80.0,
    "security": 100.0,
    "code_quality": 70.0,
    "test_coverage": 60.0,
}

# DRS target scores (Layer 1 computes what it can; Layer 2 fills code_quality + documentation)
DRS_TARGETS = {
    "functional_correctness": 90.0,
    "security": 100.0,
    "code_quality": 85.0,
    "test_coverage": 80.0,
    "documentation": 80.0,
}

# LLM judge model (used in Layer 2 report metadata)
JUDGE_MODEL = "claude-sonnet-4-6"

# Dataset version in use
DATASET_VERSION = "v1.0"

# Paths
EVAL_ROOT = Path(__file__).parent
REPORTS_DIR = EVAL_ROOT / "reports"
DATASET_DIR = EVAL_ROOT / "datasets"
PROMPTS_DIR = EVAL_ROOT / "prompts"

# Subprocess timeouts (seconds)
TIMEOUTS = {
    "compilation": 120,
    "linting": 90,
    "security": 180,
    "testing": 300,
}

# Directory/file patterns to skip across all checks
EXCLUDED_DIRS = {
    "venv", ".venv", "env", "node_modules", ".git", "__pycache__",
    "migrations", "dist", ".next", "build", ".mypy_cache", ".ruff_cache",
    "coverage", ".pytest_cache",
}

# Severity → priority mapping (BRD §4)
# P0: block release, P1: fix before demo, P2: fix in sprint, P3: backlog
SEVERITY_LABELS = {
    "P0": "Security / crash / data loss — block release",
    "P1": "Major functional issue — fix before demo",
    "P2": "Code quality / maintainability — fix in sprint",
    "P3": "Cosmetic / style — backlog",
}

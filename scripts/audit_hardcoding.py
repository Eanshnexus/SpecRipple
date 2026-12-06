"""Hardcoding and ground-truth leakage audit script.

Verifies that production runtime code (`src/specripple/` excluding `datagen/` and `eval/`,
plus `frontend/src/`) never contains scenario-specific IDs, expected answers, demo-seed
special cases, or benchmark ground-truth paths.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"project[-_]meridian", "Demo project identifier referenced in production code"),
    (r"20261206", "Demo seed constant referenced in production code"),
    (r"ground_truth", "Benchmark ground_truth path referenced in production code"),
    (r"expected_evaluations", "Ground truth field referenced in production code"),
    (r"expected_recovery", "Ground truth field referenced in production code"),
    (r"OPT-WAIVER-CHEAP", "Scenario-specific recovery ID hardcoded in production code"),
    (r"OPT-UPGRADE-OEM", "Scenario-specific recovery ID hardcoded in production code"),
    (r"PO-2026-100", "Scenario-specific PO number hardcoded in production code"),
]


def audit_repository(root: Path) -> list[str]:
    violations: list[str] = []
    scan_roots = [root / "src" / "specripple", root / "frontend" / "src"]

    for base in scan_roots:
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix not in {".py", ".ts", ".tsx"}:
                continue
            rel = path.relative_to(root).as_posix()
            # Exclude synthetic data generator and offline evaluation runner from runtime check
            if rel.startswith("src/specripple/datagen/") or rel.startswith("src/specripple/eval/"):
                continue

            content = path.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(content.splitlines(), start=1):
                for pat, reason in FORBIDDEN_PATTERNS:
                    if re.search(pat, line, re.IGNORECASE):
                        violations.append(f"{rel}:{lineno}: [{reason}] -> {line.strip()[:100]}")
    return violations


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    violations = audit_repository(root)
    if violations:
        print("HARDCODING AUDIT FAILED:")
        for v in violations:
            print("  -", v)
        sys.exit(1)
    print("HARDCODING AUDIT PASSED: 0 violations found in production backend & frontend code.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Validate the agent-neutral instruction and skill surfaces.

AGENTS.md is the canonical project instruction file. CLAUDE.md remains a
supplementary brief with the same core rules, not a plugin manifest. This gate
checks those rules, the brief's size, the design-doctrine skill, and the
frontmatter shape for every skill under .agents/skills/.

Usage:
  python3 scripts/validate_instruction_surface.py
Exit 0 = surface intact, 1 = a rule was demoted, orphaned, or the brief regrew.
"""

import json
import re
import sys
from pathlib import Path

from _console import configure_utf8_output

KIT = Path(__file__).resolve().parent.parent


def _root():
    """Where to look. Defaults to the repo this script lives in.

    `--root <dir>` points the gate at a copy instead, which is the only way to
    prove it still REJECTS a broken one: hardwired to its own repo, a gate can
    only ever be shown passing, and a gate that has never said no is a claim,
    not a check.
    """
    argv = sys.argv[1:]
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 < len(argv):
            return Path(argv[i + 1]).resolve()
    return KIT


ROOT = _root()
BRIEF = ROOT / "CLAUDE.md"
MAX_LINES = 320
SKILLS = ROOT / ".agents" / "skills"
DOCTRINE = SKILLS / "design-doctrine" / "SKILL.md"
PKG = ROOT / "package.json"

# The agent-neutral skill must keep the verification rules available on demand.
DOCTRINE_ALWAYS_ON = [
    ("emoji ban, stated as absolute", r"ABSOLUTE: zero emoji"),
    ("one-command gate named", r"accuracy_report\.mjs"),
    (
        "never claim an unmeasured number",
        r"[Nn]ever state a number you did not measure",
    ),
    ("token by intent", r"[Tt]oken by intent"),
    ("single shared theme", r"[Oo]ne theme, one source of truth"),
    ("the 8 states", r"eight states"),
    ("output completeness", r"partial output is a broken output"),
    ("no native select", r"[Nn]ever a native `?<select>?`?|[Nn]ever ship a native"),
    ("no one-sided accent border", r"colored border on one side only|ONE SIDE ONLY"),
]

# (label, regex) - must be present in CLAUDE.md itself, not only in a rule file.
ALWAYS_ON = [
    ("emoji ban, stated as absolute", r"ABSOLUTE: zero emoji"),
    ("emoji gate named", r"check_no_emoji\.py"),
    ("one-command gate named", r"accuracy_report\.mjs"),
    (
        "never state an unmeasured number",
        r"[Nn]ever state a number you did not measure",
    ),
    ("render and look", r"RENDER AND LOOK|screenshot"),
    ("decision framework", r"##\s+Decision Framework"),
    ("request router", r"##\s+Request Router"),
    ("token by intent", r"[Tt]oken by intent"),
    (
        "single shared theme",
        r"[Oo]ne theme, one source of truth|Single-Theme Consistency",
    ),
    ("no native select", r"[Nn]ever a native `?<select>?`?|[Nn]ever ship a native"),
    ("no one-sided accent border", r"colored border on one side only|ONE SIDE ONLY"),
    ("the 8 states", r"\|\s*8\s*\|\s*Selected"),
    ("output completeness", r"partial output is a broken output"),
]


def main():
    issues = []
    brief = BRIEF.read_text(encoding="utf-8")
    n_lines = len(brief.splitlines())

    for label, pattern in ALWAYS_ON:
        if not re.search(pattern, brief):
            issues.append(f"demoted: CLAUDE.md no longer states the {label}")

    if n_lines > MAX_LINES:
        issues.append(
            f"size: CLAUDE.md is {n_lines} lines, over the "
            f"{MAX_LINES}-line always-on budget"
        )

    if not DOCTRINE.is_file():
        issues.append("agent skill: .agents/skills/design-doctrine/SKILL.md is missing")
    else:
        doctrine = DOCTRINE.read_text(encoding="utf-8")
        for label, pattern in DOCTRINE_ALWAYS_ON:
            if not re.search(pattern, doctrine):
                issues.append(
                    f"agent skill: design-doctrine no longer states the {label}"
                )

    for skill in sorted(SKILLS.glob("*/SKILL.md")):
        parts = skill.read_text(encoding="utf-8").split("---")
        if len(parts) < 3:
            issues.append(f"agent skill: {skill.relative_to(ROOT)} has no frontmatter")
            continue
        if not re.search(r"^name:\s*\S+", parts[1], re.M):
            issues.append(f"agent skill: {skill.relative_to(ROOT)} has no name")
        if not re.search(r"^description:\s*\S+", parts[1], re.M):
            issues.append(f"agent skill: {skill.relative_to(ROOT)} has no description")
        for line in parts[1].splitlines():
            m = re.match(r"^([A-Za-z][\w-]*):[ \t]+(\S.*)$", line)
            if (
                m
                and m.group(2)[0] not in "\"'|>[{"
                and (": " in m.group(2) or " #" in m.group(2))
            ):
                issues.append(
                    f"frontmatter: {skill.relative_to(ROOT)} "
                    f"`{m.group(1)}` is an unquoted "
                    "value containing ': ' or ' #' - invalid YAML; quote it"
                )

    for path in re.findall(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md", brief):
        if not (SKILLS / path / "SKILL.md").is_file():
            issues.append(f"dangling skill reference: .agents/skills/{path}/SKILL.md")

    version = "not packaged"
    if PKG.is_file():
        version = json.loads(PKG.read_text(encoding="utf-8")).get("version", "unknown")

    print(
        f"CLAUDE.md: {n_lines}/{MAX_LINES} lines, "
        f"{len(ALWAYS_ON)} always-on rules checked, "
        f"{len(list(SKILLS.glob('*/SKILL.md')))} agent skill(s)."
    )
    print(
        f"Agent-neutral surface: {len(DOCTRINE_ALWAYS_ON)} doctrine rules checked, "
        f"package version {version}; no Claude plugin required."
    )
    if issues:
        print(f"\nFAIL: {len(issues)} problem(s) on the instruction surface:")
        for i in issues:
            print("  x " + i)
        return 1
    print("OK: always-on rules intact, agent skills valid, brief within budget.")
    return 0


if __name__ == "__main__":
    # Findings quote what they found (an arrow, an emoji, a Thai name), and a
    # Windows console in a legacy code page cannot print it.
    configure_utf8_output()
    sys.exit(main())

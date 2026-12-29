#!/usr/bin/env python3
"""Verify that all kit/skills/*/SKILL.md path references resolve in the packaged plugin."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

FORBIDDEN_PATTERNS = [
    (
        "hardcoded_agents_kit_path",
        re.compile(r"\.agents/(?:skills|scripts|schemas|rules)/[A-Za-z0-9_.\-/]+"),
    ),
    (
        "hardcoded_shuharispec_root",
        re.compile(r"<shuharispec-root>/[A-Za-z0-9_.\-/]+"),
    ),
    (
        "hardcoded_gemini_plugin_path",
        re.compile(r"~/\.gemini/config/plugins/shuharispec/[A-Za-z0-9_.\-/]+"),
    ),
]

PLUGIN_ROOT_REF = re.compile(r"<plugin-root>/([A-Za-z0-9_.\-/]+)")
SKILL_ROOT_REF = re.compile(r"<skill-root>/([A-Za-z0-9_.\-/]+)")


def collect_skill_path_errors(repo_root: Path, packaged_root: Path) -> list[str]:
    """Return a list of validation errors across all kit/skills/*/SKILL.md files."""
    errors: list[str] = []
    skills_dir = repo_root / "kit" / "skills"
    if not skills_dir.is_dir():
        return [f"Missing skills directory: {skills_dir}"]

    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        skill_name = skill_md.parent.name
        rel_skill_md = skill_md.relative_to(repo_root).as_posix()
        lines = skill_md.read_text(encoding="utf-8").splitlines()

        for line_no, line in enumerate(lines, 1):
            for code, pattern in FORBIDDEN_PATTERNS:
                for match in pattern.finditer(line):
                    errors.append(
                        f"{rel_skill_md}:{line_no}: [{code}] Forbidden path reference '{match.group(0)}'"
                    )

            for match in PLUGIN_ROOT_REF.finditer(line):
                rel_target = match.group(1).rstrip(".,:;)")
                if not (packaged_root / rel_target).exists():
                    errors.append(
                        f"{rel_skill_md}:{line_no}: [missing_packaged_path] '<plugin-root>/{rel_target}' not found in packaged plugin"
                    )

            for match in SKILL_ROOT_REF.finditer(line):
                rel_target = match.group(1).rstrip(".,:;)")
                if not (packaged_root / "skills" / skill_name / rel_target).exists():
                    errors.append(
                        f"{rel_skill_md}:{line_no}: [missing_skill_path] '<skill-root>/{rel_target}' not found in packaged skill '{skill_name}'"
                    )

    return errors


def build_packaged_antigravity_plugin(repo_root: Path, sandbox_home: Path) -> Path:
    """Publish the Antigravity plugin into an isolated SHUHARISPEC_HOME and return its root."""
    env = dict(os.environ)
    env["SHUHARISPEC_HOME"] = str(sandbox_home)
    subprocess.run(
        ["node", str(repo_root / "bin" / "cli.js"), "publish-plugin", "--tool", "antigravity"],
        cwd=str(repo_root),
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return sandbox_home / "gemini" / "config" / "plugins" / "shuharispec"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate SKILL.md paths against packaged plugin")
    parser.add_argument("--root", default=".", help="Repository root path")
    args = parser.parse_args()

    repo_root = Path(args.root).resolve()
    with tempfile.TemporaryDirectory(prefix="shuharispec-pkg-check-") as tmp:
        packaged_root = build_packaged_antigravity_plugin(repo_root, Path(tmp))
        errors = collect_skill_path_errors(repo_root, packaged_root)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print("OK: All kit/skills/*/SKILL.md references resolve in packaged plugin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

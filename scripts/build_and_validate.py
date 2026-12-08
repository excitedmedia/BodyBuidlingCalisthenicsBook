#!/usr/bin/env python3
"""Validate chapters and templates, check macro math, and build manuscript.md."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CHAPTER_FILES = [
    "chapters/00-front-matter.md",
    "chapters/01-hybrid-biomechanics.md",
    "chapters/02-hypertrophy-science.md",
    "chapters/03-calisthenics-mastery.md",
    "chapters/04-hybrid-exercise-pairing.md",
    "chapters/05-periodization-models.md",
    "chapters/06-advanced-intensification.md",
    "chapters/07-energy-balance-macros.md",
    "chapters/08-nutrient-timing-periodization.md",
    "chapters/09-micronutrients-supplements.md",
    "chapters/10-twelve-week-programs.md",
    "chapters/11-meal-templates-recipes.md",
    "chapters/12-recovery-longevity.md",
]

TEMPLATE_FILES = [
    "templates/hybrid-training-log.md",
    "templates/skill-progression-matrix.md",
    "templates/nutrition-prep-cheatsheet.md",
]

MIN_CHAPTER_WORDS = 500
MIN_TEMPLATE_WORDS = 150

MACRO_LINE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*kcal\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*P\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*C\s*\|\s*(\d+(?:\.\d+)?)\s*g\s*F",
    re.IGNORECASE,
)

LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def slugify(heading: str) -> str:
    """Create a GitHub-style anchor slug from a Markdown heading."""
    slug = heading.strip().lower()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"\s+", "-", slug)
    return slug


def strip_code_blocks(text: str) -> list[str]:
    """Return lines outside fenced code blocks."""
    lines: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            lines.append(line)
    return lines


def validate_file(rel_path: str, min_words: int) -> tuple[list[str], int, str]:
    """Validate a single Markdown file and return (errors, word_count, title)."""
    path = ROOT / rel_path
    errors: list[str] = []
    if not path.exists():
        return [f"Missing required file: {rel_path}"], 0, ""

    content = path.read_text(encoding="utf-8")
    words = len(content.split())
    if words < min_words:
        errors.append(f"{rel_path}: word count {words} < minimum {min_words}")

    lines = strip_code_blocks(content)
    h1_titles: list[str] = []
    prev_level = 0
    for idx, line in enumerate(lines, start=1):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if not match:
            continue
        level = len(match.group(1))
        title = match.group(2)
        if level == 1:
            h1_titles.append(title)
        if prev_level and level > prev_level + 1:
            errors.append(
                f"{rel_path}:{idx}: heading skips level (H{prev_level} -> H{level}: '{title}')"
            )
        prev_level = level

    if len(h1_titles) != 1:
        errors.append(f"{rel_path}: expected exactly 1 H1 heading, found {len(h1_titles)}")

    # Check relative file links
    for match in LINK_RE.finditer("\n".join(lines)):
        target = match.group(2).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target_path = target.split("#", 1)[0]
        if target_path:
            resolved = (path.parent / target_path).resolve()
            if not resolved.exists():
                errors.append(f"{rel_path}: broken relative link '{target}'")

    # Check macro calorie reconciliation
    for idx, line in enumerate(lines, start=1):
        for m in MACRO_LINE_RE.finditer(line):
            kcal, p, c, f = (float(x) for x in m.groups())
            computed = 4.0 * p + 4.0 * c + 9.0 * f
            diff = abs(computed - kcal)
            tolerance = max(15.0, kcal * 0.05)
            if diff > tolerance:
                errors.append(
                    f"{rel_path}:{idx}: macro kcal mismatch (listed {kcal:.0f} vs 4P+4C+9F={computed:.0f})"
                )

    title = h1_titles[0] if h1_titles else rel_path
    return errors, words, title


def build_manuscript(entries: list[tuple[str, str]]) -> Path:
    """Compile all chapters and templates into manuscript.md with a TOC."""
    parts: list[str] = [
        "# Iron & Leverage — Complete Manuscript\n",
        "## Complete Manuscript Table of Contents\n",
    ]
    seen_slugs: dict[str, int] = {}
    for _, title in entries:
        base_slug = slugify(title)
        count = seen_slugs.get(base_slug, 0)
        seen_slugs[base_slug] = count + 1
        anchor = base_slug if count == 0 else f"{base_slug}-{count}"
        parts.append(f"- [{title}](#{anchor})")

    parts.append("\n---\n")

    for rel_path, _ in entries:
        content = (ROOT / rel_path).read_text(encoding="utf-8").strip()
        parts.append(content)
        parts.append("\n---\n")

    output_path = ROOT / "manuscript.md"
    output_path.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")
    return output_path


def main() -> int:
    all_errors: list[str] = []
    entries: list[tuple[str, str]] = []
    total_words = 0

    print("Validating chapters and templates...")
    for rel_path in CHAPTER_FILES:
        errors, words, title = validate_file(rel_path, MIN_CHAPTER_WORDS)
        all_errors.extend(errors)
        entries.append((rel_path, title))
        total_words += words
        print(f"  {rel_path:<42} {words:>5} words")

    for rel_path in TEMPLATE_FILES:
        errors, words, title = validate_file(rel_path, MIN_TEMPLATE_WORDS)
        all_errors.extend(errors)
        entries.append((rel_path, title))
        total_words += words
        print(f"  {rel_path:<42} {words:>5} words")

    if all_errors:
        print("\nValidation FAILED:")
        for err in all_errors:
            print(f"  ERROR: {err}")
        return 1

    output_path = build_manuscript(entries)
    print(f"\nValidation PASSED. Total words: {total_words:,}")
    print(f"Compiled manuscript written to: {output_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

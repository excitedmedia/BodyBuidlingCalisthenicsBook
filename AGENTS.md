---
description: Workspace rules, architecture, commands, and validation guidelines for the Iron & Leverage handbook and coaching agent project.
---

# AGENTS.md — Iron & Leverage Project Guide

This repository contains two tightly coupled components:
1. **The Handbook (`chapters/`, `templates/`, `manuscript.md`):** *Iron & Leverage: The Advanced Guide to Hybrid Bodybuilding, Calisthenics, and Performance Nutrition*, targeting intermediate-to-advanced athletes.
2. **The Coaching Agent (`agent.py`, `coach_agent/`):** A zero-dependency Python CLI coaching assistant (works offline out of the box via deterministic tools + BM25 book retrieval, and upgrades to Gemini REST function-calling when `GEMINI_API_KEY` is set).

## Repository Layout

- `chapters/00-front-matter.md` – `12-recovery-longevity.md`: Modular book chapters (single source of truth).
- `templates/`: Printable tracking templates (`hybrid-training-log.md`, `skill-progression-matrix.md`, `nutrition-prep-cheatsheet.md`).
- `manuscript.md`: Auto-generated full manuscript with Table of Contents. **Do not edit directly**—edit `chapters/` or `templates/` and rebuild.
- `scripts/build_and_validate.py`: Validates chapters/templates and compiles `manuscript.md`.
- `agent.py`: CLI entrypoint for the coaching agent (`--ask`, `--offline`, `--model`, `--profile`).
- `coach_agent/`:
  - `knowledge_base.py`: Indexes `chapters/` and `templates/` into `SectionChunk`s (BM25 retrieval) and parses Chapter 11 recipes dynamically.
  - `profile.py`: Persistent JSON `AthleteProfile` store (`athlete_profile.json` by default).
  - `tools.py`: Shared deterministic coaching tools (`calculate_tdee_and_macros`, `calculate_carb_cycling`, `evaluate_deload_readiness`, `assess_benchmarks_and_program`, `find_recipes`, `search_book`, `get_athlete_profile`).
  - `llm_client.py`: Pure-stdlib Gemini REST API client with multi-round function calling.
  - `offline_coach.py`: Slash-command and natural-language router for offline mode.
- `tests/test_coach_agent.py`: Unit test suite covering knowledge base indexing, coaching math, offline routing, profile persistence, and mocked Gemini tool-calling + fallback.

## Authoring & Editing Rules

1. **Maintain Book Structural Integrity:**
   - Every file in `chapters/` and `templates/` must have **exactly one `# H1` heading** and must not skip heading levels (e.g., do not jump from `##` to `####`).
   - Whenever editing `chapters/11-meal-templates-recipes.md`, keep recipe headers in `#### <N>. <Recipe Name>` format and macro lines in `` `XXX kcal | XX g P | XX g C | XX g F` `` format so both `build_and_validate.py` and `coach_agent/knowledge_base.py` parse them cleanly.
   - Macro arithmetic (`4*P + 4*C + 9*F`) must reconcile within `max(15 kcal, 5%)` of listed calories.
   - Rebuild `manuscript.md` after any chapter or template change by running `build_and_validate.py`.

2. **Preserve Zero-Dependency Runtime for `agent.py`:**
   - `coach_agent/` uses Python standard library only (`json`, `re`, `os`, `pathlib`, `urllib.request`, `argparse`). Do not add third-party `pip` dependencies unless explicitly requested.
   - Keep coaching math and recipe data single-sourced in `coach_agent/tools.py` and `chapters/11-meal-templates-recipes.md` rather than duplicating logic between `offline_coach.py` and `llm_client.py`.

3. **Keep `athlete_profile.json` User-Local:**
   - Do not commit personal `athlete_profile.json` files containing user biometrics if adding version control.

## Common Commands (Windows PowerShell)

Use the workspace Python binary (avoid the Windows Store `python.exe` app execution alias if blocked in sandboxed terminals):

```powershell
# 1. Validate chapters/templates, verify macro math, and rebuild manuscript.md
& "C:\Users\Elias\AppData\Local\Python\bin\python.exe" scripts/build_and_validate.py

# 2. Run unit tests
& "C:\Users\Elias\AppData\Local\Python\bin\python.exe" -m unittest discover -s tests -v

# 3. Run the coaching agent (interactive or one-shot)
& "C:\Users\Elias\AppData\Local\Python\bin\python.exe" agent.py
& "C:\Users\Elias\AppData\Local\Python\bin\python.exe" agent.py --ask "Calculate lean bulk macros at 82 kg"
```

## Verification Checklist Before Finishing Changes

- If chapters or templates changed: run `scripts/build_and_validate.py` and confirm `Validation PASSED` (exit code `0`).
- If `agent.py` or `coach_agent/` changed: run `python -m unittest discover -s tests -v` and confirm all tests pass.

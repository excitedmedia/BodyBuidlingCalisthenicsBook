#!/usr/bin/env python3
"""Interactive terminal CLI for the Iron & Leverage Hybrid Coaching Agent."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from coach_agent.knowledge_base import BookKnowledgeBase
from coach_agent.llm_client import DEFAULT_MODEL, GeminiCoachClient
from coach_agent.offline_coach import OfflineCoach
from coach_agent.profile import AthleteProfile
from coach_agent.tools import CoachingToolset

ROOT = Path(__file__).resolve().parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Iron & Leverage Hybrid Bodybuilding, Calisthenics & Nutrition Coaching Agent"
    )
    parser.add_argument(
        "--ask",
        type=str,
        default=None,
        help="Ask a single question or run one slash command and exit.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Force offline deterministic mode even if GEMINI_API_KEY is set.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=f"Gemini model name when running in LLM mode (default: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=ROOT / "athlete_profile.json",
        help="Path to persistent athlete profile JSON.",
    )
    return parser


def run_turn(
    user_input: str,
    offline_coach: OfflineCoach,
    llm_client: GeminiCoachClient | None,
) -> str:
    """Route slash commands locally and send natural language to Gemini when active."""
    stripped = user_input.strip()
    if not stripped:
        return ""
    if stripped.lower() == "/reset":
        if llm_client is not None:
            llm_client.reset()
        return "Conversation context cleared."
    if stripped.startswith("/") or llm_client is None:
        return offline_coach.handle_command(stripped)
    try:
        return llm_client.ask(stripped)
    except RuntimeError as exc:
        fallback = offline_coach.handle_command(stripped)
        return f"[Gemini unavailable: {exc} -- falling back to offline coach]\n\n{fallback}"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    kb = BookKnowledgeBase(ROOT)
    profile = AthleteProfile.load(args.profile)
    toolset = CoachingToolset(kb, profile)
    offline_coach = OfflineCoach(toolset, args.profile)

    api_key = "" if args.offline else os.environ.get("GEMINI_API_KEY", "").strip()
    llm_client = GeminiCoachClient(toolset, api_key=api_key, model=args.model) if api_key else None

    if args.ask is not None:
        print(run_turn(args.ask, offline_coach, llm_client))
        return 0

    mode_label = (
        f"Gemini LLM Coach ({llm_client.model}) + Book Tools"
        if llm_client is not None
        else "Offline Deterministic Coach (set GEMINI_API_KEY for LLM mode)"
    )
    print("=" * 68)
    print("Iron & Leverage -- Hybrid Bodybuilding, Calisthenics & Nutrition Agent")
    print(f"Mode:    {mode_label}")
    print(f"Indexed: {len(kb.chunks)} book sections | {len(kb.recipes)} macro-verified recipes")
    print(f"Profile: {profile.summary()}")
    print("Type /help for commands, or ask any coaching question. Type /quit to exit.")
    print("=" * 68)

    while True:
        try:
            user_input = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nStay strong. Exiting coach.")
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"/quit", "/exit", "quit", "exit"}:
            print("Stay strong. Exiting coach.")
            return 0

        reply = run_turn(user_input, offline_coach, llm_client)
        print(f"\ncoach>\n{reply}")


if __name__ == "__main__":
    sys.exit(main())

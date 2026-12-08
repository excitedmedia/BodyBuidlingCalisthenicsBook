"""Unit tests for the Iron & Leverage coaching agent."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent import run_turn
from coach_agent.knowledge_base import BookKnowledgeBase
from coach_agent.llm_client import GeminiCoachClient
from coach_agent.offline_coach import OfflineCoach
from coach_agent.profile import AthleteProfile
from coach_agent.tools import (
    CoachingToolset,
    assess_benchmarks_and_program,
    calculate_carb_cycling,
    calculate_tdee_and_macros,
    evaluate_deload_readiness,
)

ROOT = Path(__file__).resolve().parent.parent


class TestKnowledgeBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = BookKnowledgeBase(ROOT)

    def test_loads_chapters_and_all_16_recipes(self) -> None:
        self.assertGreaterEqual(len(self.kb.chunks), 40)
        self.assertEqual(len(self.kb.recipes), 16)
        plant_recipes = [r for r in self.kb.recipes if r.plant_based]
        self.assertEqual(len(plant_recipes), 3)

    def test_bm25_retrieval_relevance(self) -> None:
        lever_hits = self.kb.search("front lever tuck tendon straight arm", top_k=3)
        self.assertTrue(any("03-calisthenics-mastery" in c.source for c in lever_hits))

        supp_hits = self.kb.search("creatine monohydrate citrulline collagen", top_k=3)
        self.assertTrue(any("09-micronutrients-supplements" in c.source for c in supp_hits))


class TestCoachingTools(unittest.TestCase):
    def test_tdee_and_macros_cut_vs_bulk(self) -> None:
        cut = calculate_tdee_and_macros(80.0, 14.0, 5, 9000, phase="cut")
        bulk = calculate_tdee_and_macros(80.0, 14.0, 5, 9000, phase="lean_bulk")
        self.assertLess(cut["target_kcal"], bulk["target_kcal"])
        self.assertGreater(cut["protein_g"], bulk["protein_g"])
        self.assertGreaterEqual(cut["fat_g"], round(80.0 * 0.6))

    def test_carb_cycling_isocaloric_balance(self) -> None:
        base = calculate_tdee_and_macros(80.0, 14.0, 5, 9000, phase="cut")
        cyc = calculate_carb_cycling(
            base["target_kcal"], base["protein_g"], base["carbs_g"], base["fat_g"]
        )
        self.assertNotIn("error", cyc)
        self.assertGreater(
            cyc["heavy_training_days"]["carbs_g"],
            cyc["rest_days"]["carbs_g"],
        )
        self.assertAlmostEqual(cyc["weekly_average_kcal"], base["target_kcal"], delta=45)

        bad = calculate_carb_cycling(2400, 180, 250, 70, heavy_days=4, moderate_days=2, rest_days=2)
        self.assertIn("error", bad)

    def test_deload_readiness_levels(self) -> None:
        green = evaluate_deload_readiness("rising", 1, "good", 0)
        self.assertTrue(green["status"].startswith("GREEN"))

        red = evaluate_deload_readiness("regressing", 5, "poor", 6)
        self.assertTrue(red["status"].startswith("RED"))
        self.assertIn("50 / 80 / 0", red["prescription"])

    def test_benchmark_assessment_and_program_selection(self) -> None:
        adv = assess_benchmarks_and_program(80.0, 32.0, 40.0, 155.0, phase="lean_bulk")
        self.assertEqual(adv["classification"], "Advanced Hybrid")
        self.assertIn("Program A", adv["recommended_program"])

        cut = assess_benchmarks_and_program(80.0, 15.0, 20.0, 125.0, phase="cut")
        self.assertIn("Program B", cut["recommended_program"])


class TestOfflineAndProfile(unittest.TestCase):
    def setUp(self) -> None:
        self.kb = BookKnowledgeBase(ROOT)
        self.tmpdir = tempfile.TemporaryDirectory()
        self.profile_path = Path(self.tmpdir.name) / "profile.json"
        self.profile = AthleteProfile()
        self.toolset = CoachingToolset(self.kb, self.profile)
        self.coach = OfflineCoach(self.toolset, self.profile_path)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_profile_persistence_and_set_command(self) -> None:
        reply = self.coach.handle_command("/set bw 85")
        self.assertIn("85.0 kg", reply)
        reloaded = AthleteProfile.load(self.profile_path)
        self.assertEqual(reloaded.bodyweight_kg, 85.0)

    def test_offline_natural_language_routing(self) -> None:
        macro_reply = self.coach.handle_command("Calculate my cut macros at 82 kg with carb cycling")
        self.assertIn("Performance Cut", macro_reply)
        self.assertIn("Carb-Cycling Breakdown", macro_reply)

        recipe_reply = self.coach.handle_command("Find plant based recipes under 600 kcal")
        self.assertIn("[Plant-Based]", recipe_reply)
        self.assertNotIn("620 kcal", recipe_reply)


class TestGeminiToolCallingLoop(unittest.TestCase):
    def test_mocked_gemini_function_calling_and_fallback(self) -> None:
        kb = BookKnowledgeBase(ROOT)
        profile = AthleteProfile()
        toolset = CoachingToolset(kb, profile)
        captured_payloads: list[dict] = []

        def fake_transport(url: str, payload: dict) -> dict:
            captured_payloads.append(payload)
            if len(captured_payloads) == 1:
                return {
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "calculate_tdee_and_macros",
                                            "args": {"bodyweight_kg": 80, "phase": "cut"},
                                        }
                                    }
                                ],
                            }
                        }
                    ]
                }
            return {
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {"text": "For an 80 kg cut, target around 2300 kcal with high protein."}
                            ],
                        }
                    }
                ]
            }

        client = GeminiCoachClient(toolset, api_key="test-key", transport=fake_transport)
        answer = client.ask("What are my cut macros?")
        self.assertIn("80 kg cut", answer)
        self.assertEqual(len(captured_payloads), 2)
        second_turn_parts = captured_payloads[1]["contents"][-1]["parts"]
        self.assertIn("functionResponse", second_turn_parts[0])
        self.assertEqual(
            second_turn_parts[0]["functionResponse"]["name"],
            "calculate_tdee_and_macros",
        )

        # Network error falls back cleanly to OfflineCoach
        def failing_transport(url: str, payload: dict) -> dict:
            raise RuntimeError("offline simulated")

        with tempfile.TemporaryDirectory() as tmpdir:
            offline = OfflineCoach(toolset, Path(tmpdir) / "p.json")
            failing_client = GeminiCoachClient(
                toolset, api_key="test-key", transport=failing_transport
            )
            fallback_reply = run_turn("Find recipes under 500 kcal", offline, failing_client)
            self.assertIn("falling back to offline coach", fallback_reply)
            self.assertIn("Chapter 11", fallback_reply)


if __name__ == "__main__":
    unittest.main()

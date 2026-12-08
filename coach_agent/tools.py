"""Deterministic coaching tools backed by the Iron & Leverage handbook."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Callable

from .knowledge_base import BookKnowledgeBase
from .profile import AthleteProfile


def _activity_factor(training_days: int, daily_steps: int) -> float:
    """Compute activity multiplier per Chapter 7 guidelines."""
    base = 1.42 + max(0, min(training_days, 7)) * 0.03
    if daily_steps >= 10000:
        base += 0.07
    elif daily_steps >= 8000:
        base += 0.04
    elif daily_steps < 5000:
        base -= 0.05
    return round(min(max(base, 1.35), 1.80), 2)


def calculate_tdee_and_macros(
    bodyweight_kg: float,
    body_fat_pct: float = 14.0,
    training_days_per_week: int = 5,
    daily_steps: int = 9000,
    phase: str = "lean_bulk",
) -> dict[str, Any]:
    """Calculate BMR (Katch-McArdle), TDEE, phase calories, and P/C/F targets."""
    phase_norm = phase.strip().lower().replace(" ", "_")
    lbm = bodyweight_kg * (1.0 - max(3.0, min(body_fat_pct, 50.0)) / 100.0)
    bmr = 370.0 + 21.6 * lbm
    af = _activity_factor(training_days_per_week, daily_steps)
    tdee = round(bmr * af)

    if phase_norm in {"cut", "fat_loss", "shred"}:
        offset = -450
        protein_per_kg = 2.3
        fat_per_kg = 0.72
        phase_label = "Performance Cut (-450 kcal)"
    elif phase_norm in {"maintenance", "recomp", "maintain"}:
        offset = 0
        protein_per_kg = 2.1
        fat_per_kg = 0.85
        phase_label = "Maintenance / Recomposition"
    else:
        offset = 250
        protein_per_kg = 2.05
        fat_per_kg = 0.88
        phase_label = "Lean Bulk (+250 kcal)"

    target_kcal = max(1500, tdee + offset)
    protein_g = round(bodyweight_kg * protein_per_kg)
    fat_floor_g = round(bodyweight_kg * 0.6)
    fat_g = max(fat_floor_g, round(bodyweight_kg * fat_per_kg))

    remaining_kcal = target_kcal - (protein_g * 4 + fat_g * 9)
    if remaining_kcal < 400:
        fat_g = fat_floor_g
        remaining_kcal = max(400, target_kcal - (protein_g * 4 + fat_g * 9))
    carbs_g = round(remaining_kcal / 4.0)
    actual_kcal = protein_g * 4 + carbs_g * 4 + fat_g * 9

    return {
        "phase": phase_label,
        "lean_body_mass_kg": round(lbm, 1),
        "bmr_kcal": round(bmr),
        "activity_factor": af,
        "tdee_kcal": tdee,
        "target_kcal": actual_kcal,
        "protein_g": protein_g,
        "carbs_g": carbs_g,
        "fat_g": fat_g,
        "hydration_ml_baseline": round(bodyweight_kg * 40),
        "per_meal_protein_target_4_meals_g": round(protein_g / 4.0),
    }


def calculate_carb_cycling(
    target_kcal: int,
    protein_g: int,
    carbs_g: int,
    fat_g: int,
    heavy_days: int = 3,
    moderate_days: int = 2,
    rest_days: int = 2,
) -> dict[str, Any]:
    """Generate an isocaloric 7-day training/rest carb-cycling plan per Chapter 8."""
    total_days = heavy_days + moderate_days + rest_days
    if total_days != 7:
        return {"error": f"heavy_days + moderate_days + rest_days must equal 7 (got {total_days})."}

    carb_shift = round(carbs_g * 0.25)
    # Balance extra heavy-day carbs against rest-day carb reductions so weekly kcal stays equal
    rest_carb_drop = round((heavy_days * carb_shift) / max(1, rest_days))
    heavy_carbs = carbs_g + carb_shift
    rest_carbs = max(60, carbs_g - rest_carb_drop)
    rest_fat = fat_g + 6
    heavy_fat = max(40, fat_g - round((rest_days * 6) / max(1, heavy_days)))

    def day_block(c: int, f: int) -> dict[str, int]:
        return {
            "kcal": protein_g * 4 + c * 4 + f * 9,
            "protein_g": protein_g,
            "carbs_g": c,
            "fat_g": f,
        }

    heavy = day_block(heavy_carbs, heavy_fat)
    moderate = day_block(carbs_g, fat_g)
    rest = day_block(rest_carbs, rest_fat)
    weekly_avg = round(
        (heavy["kcal"] * heavy_days + moderate["kcal"] * moderate_days + rest["kcal"] * rest_days)
        / 7.0
    )

    return {
        "heavy_training_days": {"count": heavy_days, **heavy},
        "moderate_training_days": {"count": moderate_days, **moderate},
        "rest_days": {"count": rest_days, **rest},
        "weekly_average_kcal": weekly_avg,
        "reference_flat_kcal": target_kcal,
    }


def evaluate_deload_readiness(
    compound_trend: str,
    joint_pain_score: int,
    sleep_quality: str,
    resting_hr_elevated_bpm: int = 0,
) -> dict[str, Any]:
    """Assess Chapter 6 readiness markers and return action + 50/80/0 deload spec if needed."""
    red_flags: list[str] = []
    yellow_flags: list[str] = []

    trend = compound_trend.strip().lower()
    sleep = sleep_quality.strip().lower()

    if "regress" in trend:
        red_flags.append("Compound performance regressing across sessions")
    elif "flat" in trend or "stable" in trend:
        yellow_flags.append("Compound performance plateaued")

    if joint_pain_score >= 4:
        red_flags.append(f"Joint/tendon pain {joint_pain_score}/10 (>=4/10 threshold)")
    elif joint_pain_score >= 2:
        yellow_flags.append(f"Mild morning joint stiffness ({joint_pain_score}/10)")

    if "poor" in sleep or "insomnia" in sleep:
        red_flags.append("Persistent poor sleep / insomnia")
    elif "fragment" in sleep or "fair" in sleep:
        yellow_flags.append("Mildly fragmented sleep")

    if resting_hr_elevated_bpm >= 5:
        red_flags.append(f"Resting heart rate elevated +{resting_hr_elevated_bpm} bpm")
    elif resting_hr_elevated_bpm >= 3:
        yellow_flags.append(f"Resting heart rate slightly elevated (+{resting_hr_elevated_bpm} bpm)")

    if red_flags:
        status = "RED - Trigger Immediate Deload"
        prescription = (
            "Run the 50 / 80 / 0 Deload Protocol for 5-7 days: cut working sets by 50%, "
            "keep primary compound load at ~80%-90% (4 RIR), drop all intensifiers (partials/myo-reps), "
            "and replace straight-arm max holds with 10-minute joint prehab."
        )
    elif len(yellow_flags) >= 2:
        status = "YELLOW - Hold Volume & Monitor"
        prescription = (
            "Do not add sets or advance lever tiers this week. Keep 2-3 RIR, prioritize 8h sleep, "
            "and swap any irritating grip to neutral rings or cables."
        )
    else:
        status = "GREEN - Push Progression"
        prescription = "Continue planned double progression and mesocycle volume ramp."

    return {
        "status": status,
        "red_flags": red_flags,
        "yellow_flags": yellow_flags,
        "prescription": prescription,
    }


def assess_benchmarks_and_program(
    bodyweight_kg: float,
    weighted_pullup_added_kg: float,
    weighted_dip_added_kg: float,
    squat_5rm_kg: float,
    phase: str = "lean_bulk",
) -> dict[str, Any]:
    """Compare athlete ratios to Chapter 0 benchmarks and recommend Program A or B."""
    pull_pct = round((weighted_pullup_added_kg / bodyweight_kg) * 100.0, 1)
    dip_pct = round((weighted_dip_added_kg / bodyweight_kg) * 100.0, 1)
    squat_ratio = round(squat_5rm_kg / bodyweight_kg, 2)

    if pull_pct >= 35.0 and dip_pct >= 45.0 and squat_ratio >= 1.85:
        tier = "Advanced Hybrid"
    elif pull_pct >= 10.0 and dip_pct >= 15.0 and squat_ratio >= 1.45:
        tier = "Solid Intermediate Hybrid"
    else:
        tier = "Early Intermediate (Focus on Weighted Big-3 Base)"

    phase_norm = phase.strip().lower()
    if "cut" in phase_norm or "fat" in phase_norm:
        program = "Program B: Relative-Strength Cut & Skill Maintenance (4 Days/Week, Ch. 10)"
    else:
        program = "Program A: Lean Mass & Weighted Calisthenics Specialization (5 Days/Week, Ch. 10)"

    return {
        "classification": tier,
        "pullup_added_bw_pct": pull_pct,
        "pullup_total_system_load_kg": round(bodyweight_kg + weighted_pullup_added_kg, 1),
        "dip_added_bw_pct": dip_pct,
        "dip_total_system_load_kg": round(bodyweight_kg + weighted_dip_added_kg, 1),
        "squat_5rm_bw_ratio": squat_ratio,
        "recommended_program": program,
    }


class CoachingToolset:
    """Binds BookKnowledgeBase + AthleteProfile into callable tools for LLM & offline modes."""

    def __init__(self, kb: BookKnowledgeBase, profile: AthleteProfile) -> None:
        self.kb = kb
        self.profile = profile

    def search_book(self, query: str, top_k: int = 3) -> dict[str, Any]:
        """Search the Iron & Leverage handbook for biomechanical, training, or nutrition rules."""
        chunks = self.kb.search(query, top_k=max(1, min(int(top_k), 6)))
        return {
            "query": query,
            "matches": [
                {
                    "source": c.source,
                    "chapter": c.chapter_title,
                    "heading": c.heading,
                    "excerpt": c.text[:1400],
                }
                for c in chunks
            ],
        }

    def find_recipes(
        self,
        query: str = "",
        max_kcal: int | None = None,
        min_protein_g: int = 0,
        plant_based_only: bool | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Filter and rank macro-verified recipes from Chapter 11."""
        use_plant = self.profile.plant_based_only if plant_based_only is None else plant_based_only
        q_terms = [t for t in query.lower().split() if len(t) > 1]
        scored: list[tuple[int, dict[str, Any]]] = []

        for recipe in self.kb.recipes:
            if use_plant and not recipe.plant_based:
                continue
            if max_kcal is not None and recipe.kcal > max_kcal:
                continue
            if recipe.protein_g < min_protein_g:
                continue
            haystack = f"{recipe.name} {recipe.category} {recipe.ingredients}".lower()
            score = sum(2 for t in q_terms if t in haystack) if q_terms else 1
            if q_terms and score == 0:
                continue
            scored.append((score, asdict(recipe)))

        scored.sort(key=lambda item: (item[0], item[1]["protein_g"]), reverse=True)
        return {
            "count": min(len(scored), limit),
            "recipes": [item[1] for item in scored[:limit]],
        }

    def get_athlete_profile(self) -> dict[str, Any]:
        """Return the active athlete profile metrics."""
        return {**asdict(self.profile), "lean_mass_kg": self.profile.lean_mass_kg}

    def gemini_function_declarations(self) -> list[dict[str, Any]]:
        """Return Gemini REST API functionDeclarations schema for all coaching tools."""
        return [
            {
                "name": "search_book",
                "description": "Search the Iron & Leverage book chapters and templates for exact science, programming rules, progression ladders, or nutrition protocols.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {"type": "STRING", "description": "Search keywords or question"},
                        "top_k": {"type": "INTEGER", "description": "Number of sections to return (1-6)"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "calculate_tdee_and_macros",
                "description": "Calculate lean body mass, BMR, TDEE, phase calories, and daily protein/carb/fat targets.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "bodyweight_kg": {"type": "NUMBER"},
                        "body_fat_pct": {"type": "NUMBER"},
                        "training_days_per_week": {"type": "INTEGER"},
                        "daily_steps": {"type": "INTEGER"},
                        "phase": {"type": "STRING", "description": "lean_bulk, maintenance, or cut"},
                    },
                    "required": ["bodyweight_kg"],
                },
            },
            {
                "name": "calculate_carb_cycling",
                "description": "Distribute daily calories into heavy, moderate, and rest day carb cycling targets.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "target_kcal": {"type": "INTEGER"},
                        "protein_g": {"type": "INTEGER"},
                        "carbs_g": {"type": "INTEGER"},
                        "fat_g": {"type": "INTEGER"},
                        "heavy_days": {"type": "INTEGER"},
                        "moderate_days": {"type": "INTEGER"},
                        "rest_days": {"type": "INTEGER"},
                    },
                    "required": ["target_kcal", "protein_g", "carbs_g", "fat_g"],
                },
            },
            {
                "name": "evaluate_deload_readiness",
                "description": "Evaluate training performance, joint pain, sleep, and resting HR to decide whether to progress, hold, or trigger a 50/80/0 deload.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "compound_trend": {"type": "STRING", "description": "rising, stable, or regressing"},
                        "joint_pain_score": {"type": "INTEGER", "description": "0 to 10 pain scale"},
                        "sleep_quality": {"type": "STRING", "description": "good, fragmented, or poor"},
                        "resting_hr_elevated_bpm": {"type": "INTEGER"},
                    },
                    "required": ["compound_trend", "joint_pain_score", "sleep_quality"],
                },
            },
            {
                "name": "assess_benchmarks_and_program",
                "description": "Assess weighted pull-up, dip, and squat relative strength and recommend Program A or Program B.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "bodyweight_kg": {"type": "NUMBER"},
                        "weighted_pullup_added_kg": {"type": "NUMBER"},
                        "weighted_dip_added_kg": {"type": "NUMBER"},
                        "squat_5rm_kg": {"type": "NUMBER"},
                        "phase": {"type": "STRING"},
                    },
                    "required": [
                        "bodyweight_kg",
                        "weighted_pullup_added_kg",
                        "weighted_dip_added_kg",
                        "squat_5rm_kg",
                    ],
                },
            },
            {
                "name": "find_recipes",
                "description": "Search macro-verified recipes from Chapter 11 by keyword, max calories, minimum protein, or plant-based filter.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {"type": "STRING"},
                        "max_kcal": {"type": "INTEGER"},
                        "min_protein_g": {"type": "INTEGER"},
                        "plant_based_only": {"type": "BOOLEAN"},
                        "limit": {"type": "INTEGER"},
                    },
                },
            },
            {
                "name": "get_athlete_profile",
                "description": "Read the current user's saved biometrics, phase, and strength benchmarks.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
        ]

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a tool call by name."""
        dispatch: dict[str, Callable[..., dict[str, Any]]] = {
            "search_book": self.search_book,
            "calculate_tdee_and_macros": calculate_tdee_and_macros,
            "calculate_carb_cycling": calculate_carb_cycling,
            "evaluate_deload_readiness": evaluate_deload_readiness,
            "assess_benchmarks_and_program": assess_benchmarks_and_program,
            "find_recipes": self.find_recipes,
            "get_athlete_profile": self.get_athlete_profile,
        }
        fn = dispatch.get(name)
        if fn is None:
            return {"error": f"Unknown tool '{name}'"}
        try:
            return fn(**args)
        except TypeError as exc:
            return {"error": f"Invalid arguments for '{name}': {exc}"}

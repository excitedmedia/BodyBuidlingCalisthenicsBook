"""Offline deterministic coach & slash-command router for Iron & Leverage."""

from __future__ import annotations

import re
from pathlib import Path

from .profile import AthleteProfile
from .tools import (
    CoachingToolset,
    assess_benchmarks_and_program,
    calculate_carb_cycling,
    calculate_tdee_and_macros,
    evaluate_deload_readiness,
)

WEIGHT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*kg\b", re.IGNORECASE)
BF_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:bf|body\s*fat)?", re.IGNORECASE)
KCAL_RE = re.compile(r"(?:under|<=|<|max)\s*(\d{3,4})\s*kcal", re.IGNORECASE)
PROTEIN_RE = re.compile(r"(?:>=|>|min)\s*(\d{2,3})\s*g\s*p(?:rotein)?", re.IGNORECASE)


def format_macros(m: dict) -> str:
    """Format macro calculator output cleanly for terminal display."""
    return (
        f"Phase: {m['phase']}\n"
        f"  Lean Body Mass: {m['lean_body_mass_kg']} kg | BMR: {m['bmr_kcal']} kcal | "
        f"TDEE: {m['tdee_kcal']} kcal (AF {m['activity_factor']})\n"
        f"  Daily Target:   {m['target_kcal']} kcal -> "
        f"{m['protein_g']}g P | {m['carbs_g']}g C | {m['fat_g']}g F\n"
        f"  Hydration Base: {m['hydration_ml_baseline']} mL/day | "
        f"Protein/Meal (4x): ~{m['per_meal_protein_target_4_meals_g']}g"
    )


class OfflineCoach:
    """Deterministic coaching assistant that runs completely offline."""

    def __init__(self, toolset: CoachingToolset, profile_path: Path) -> None:
        self.toolset = toolset
        self.profile_path = profile_path

    @property
    def profile(self) -> AthleteProfile:
        return self.toolset.profile

    def help_text(self) -> str:
        return (
            "Available commands:\n"
            "  /profile                 Show current athlete profile\n"
            "  /set <field> <value>     Update profile (bw, bf, days, steps, phase, pullup, dip, squat, plant)\n"
            "  /macros [phase]          Calculate TDEE and daily macros (lean_bulk | maintenance | cut)\n"
            "  /cycle                   Build a 7-day isocaloric carb-cycling split\n"
            "  /program                 Assess benchmarks and recommend Program A or Program B\n"
            "  /deload <trend> <pain> <sleep> [hr+]  Run 4-marker deload readiness check\n"
            "  /recipes [query]         Search macro-verified recipes from Chapter 11\n"
            "  /search <query>          Search any topic in the Iron & Leverage book\n"
            "  /reset                   Reset conversation (LLM mode) or reload profile\n"
            "  /quit                    Exit the coach\n"
            "\nOr simply ask any training, calisthenics, or nutrition question in plain English."
        )

    def handle_command(self, text: str) -> str:
        """Handle slash commands or natural language coaching queries."""
        stripped = text.strip()
        if not stripped:
            return "Enter a question or type /help for commands."

        if stripped.startswith("/"):
            return self._dispatch_slash(stripped)
        return self._handle_natural_language(stripped)

    def _dispatch_slash(self, raw: str) -> str:
        parts = raw.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in {"/help", "/?"}:
            return self.help_text()

        if cmd == "/profile":
            return f"Active Profile:\n  {self.profile.summary()}"

        if cmd == "/set":
            return self._handle_set(arg)

        if cmd == "/macros":
            phase = arg or self.profile.phase
            res = calculate_tdee_and_macros(
                bodyweight_kg=self.profile.bodyweight_kg,
                body_fat_pct=self.profile.body_fat_pct,
                training_days_per_week=self.profile.training_days_per_week,
                daily_steps=self.profile.daily_steps,
                phase=phase,
            )
            return format_macros(res)

        if cmd == "/cycle":
            base = calculate_tdee_and_macros(
                bodyweight_kg=self.profile.bodyweight_kg,
                body_fat_pct=self.profile.body_fat_pct,
                training_days_per_week=self.profile.training_days_per_week,
                daily_steps=self.profile.daily_steps,
                phase=self.profile.phase,
            )
            cyc = calculate_carb_cycling(
                target_kcal=base["target_kcal"],
                protein_g=base["protein_g"],
                carbs_g=base["carbs_g"],
                fat_g=base["fat_g"],
            )
            h = cyc["heavy_training_days"]
            m = cyc["moderate_training_days"]
            r = cyc["rest_days"]
            return (
                f"7-Day Carb Cycling ({base['phase']} | Weekly Avg {cyc['weekly_average_kcal']} kcal):\n"
                f"  Heavy Days (x{h['count']}):    {h['kcal']} kcal | {h['protein_g']}g P | {h['carbs_g']}g C | {h['fat_g']}g F\n"
                f"  Moderate Days (x{m['count']}): {m['kcal']} kcal | {m['protein_g']}g P | {m['carbs_g']}g C | {m['fat_g']}g F\n"
                f"  Rest Days (x{r['count']}):     {r['kcal']} kcal | {r['protein_g']}g P | {r['carbs_g']}g C | {r['fat_g']}g F"
            )

        if cmd == "/program":
            res = assess_benchmarks_and_program(
                bodyweight_kg=self.profile.bodyweight_kg,
                weighted_pullup_added_kg=self.profile.weighted_pullup_added_kg,
                weighted_dip_added_kg=self.profile.weighted_dip_added_kg,
                squat_5rm_kg=self.profile.squat_5rm_kg,
                phase=self.profile.phase,
            )
            return (
                f"Benchmark Classification: {res['classification']}\n"
                f"  Pull-Up: +{res['pullup_added_bw_pct']}% BW (Total System Load {res['pullup_total_system_load_kg']} kg)\n"
                f"  Dip:     +{res['dip_added_bw_pct']}% BW (Total System Load {res['dip_total_system_load_kg']} kg)\n"
                f"  Squat:   {res['squat_5rm_bw_ratio']}x BW (5RM)\n"
                f"  Recommended Track: {res['recommended_program']}"
            )

        if cmd == "/deload":
            tokens = arg.split()
            if len(tokens) < 3:
                return "Usage: /deload <rising|stable|regressing> <pain 0-10> <good|fragmented|poor> [hr_elevated_bpm]"
            trend, pain_str, sleep = tokens[0], tokens[1], tokens[2]
            hr_bump = int(tokens[3]) if len(tokens) >= 4 else 0
            try:
                pain = int(pain_str)
            except ValueError:
                return "Pain score must be an integer from 0 to 10."
            res = evaluate_deload_readiness(trend, pain, sleep, hr_bump)
            flags = res["red_flags"] + res["yellow_flags"]
            flag_str = "\n  - " + "\n  - ".join(flags) if flags else " None"
            return f"Readiness: {res['status']}\nFlags:{flag_str}\nAction: {res['prescription']}"

        if cmd == "/recipes":
            return self._format_recipes(arg)

        if cmd == "/search":
            if not arg:
                return "Usage: /search <topic or question>"
            return self._format_book_search(arg)

        return f"Unknown command '{cmd}'. Type /help to see available commands."

    def _handle_set(self, arg: str) -> str:
        tokens = arg.split(maxsplit=1)
        if len(tokens) != 2:
            return "Usage: /set <bw|bf|days|steps|phase|pullup|dip|squat|plant|name> <value>"
        field, val = tokens[0].lower(), tokens[1].strip()
        try:
            if field in {"bw", "bodyweight", "weight"}:
                self.profile.bodyweight_kg = float(val)
            elif field in {"bf", "bodyfat"}:
                self.profile.body_fat_pct = float(val)
            elif field in {"days", "training_days"}:
                self.profile.training_days_per_week = int(val)
            elif field == "steps":
                self.profile.daily_steps = int(val)
            elif field == "phase":
                norm = val.lower().replace(" ", "_")
                if norm not in {"lean_bulk", "maintenance", "cut"}:
                    return "Phase must be one of: lean_bulk, maintenance, cut"
                self.profile.phase = norm
            elif field == "pullup":
                self.profile.weighted_pullup_added_kg = float(val)
            elif field == "dip":
                self.profile.weighted_dip_added_kg = float(val)
            elif field == "squat":
                self.profile.squat_5rm_kg = float(val)
            elif field == "plant":
                self.profile.plant_based_only = val.lower() in {"true", "yes", "1", "on"}
            elif field == "name":
                self.profile.name = val
            else:
                return f"Unknown profile field '{field}'."
        except ValueError:
            return f"Invalid value '{val}' for '{field}'."

        self.profile.save(self.profile_path)
        return f"Saved profile -> {self.profile.summary()}"

    def _format_recipes(self, query: str) -> str:
        max_kcal_match = KCAL_RE.search(query)
        min_p_match = PROTEIN_RE.search(query)
        plant_flag = True if "plant" in query.lower() or "vegan" in query.lower() else None
        cleaned_q = KCAL_RE.sub("", PROTEIN_RE.sub("", query)).strip()
        for stop in ("recipe", "recipes", "meal", "meals", "show", "find", "plant", "vegan"):
            cleaned_q = re.sub(rf"\b{stop}\b", "", cleaned_q, flags=re.IGNORECASE).strip()

        res = self.toolset.find_recipes(
            query=cleaned_q,
            max_kcal=int(max_kcal_match.group(1)) if max_kcal_match else None,
            min_protein_g=int(min_p_match.group(1)) if min_p_match else 0,
            plant_based_only=plant_flag,
            limit=5,
        )
        if not res["recipes"]:
            return "No recipes matched those filters. Try `/recipes` with fewer constraints."

        lines = [f"Found {res['count']} macro-verified recipe(s) from Chapter 11:"]
        for r in res["recipes"]:
            tag = " [Plant-Based]" if r["plant_based"] else ""
            lines.append(
                f"- {r['name']}{tag} ({r['kcal']} kcal | {r['protein_g']}g P | "
                f"{r['carbs_g']}g C | {r['fat_g']}g F)\n"
                f"  Ingredients: {r['ingredients']}"
            )
        return "\n".join(lines)

    def _format_book_search(self, query: str) -> str:
        res = self.toolset.search_book(query, top_k=3)
        if not res["matches"]:
            return "No matching sections found in the handbook. Try more specific training or nutrition keywords."
        blocks: list[str] = ["From the Iron & Leverage handbook:"]
        for m in res["matches"]:
            snippet = m["excerpt"].strip()
            if len(snippet) > 550:
                snippet = snippet[:547].rsplit(" ", 1)[0] + "..."
            blocks.append(f"\n[{m['chapter']} -> {m['heading']}]\n{snippet}")
        return "\n".join(blocks)

    def _handle_natural_language(self, query: str) -> str:
        q = query.lower()

        if any(w in q for w in ("recipe", "meal", "breakfast", "dinner", "shake", "oats", "cook", "eat")):
            return self._format_recipes(query)

        if any(w in q for w in ("macro", "tdee", "calorie", "kcal", "carb cycling", "bulk", "cut", "recomp")):
            bw_match = WEIGHT_RE.search(query)
            bf_match = BF_RE.search(query)
            bw = float(bw_match.group(1)) if bw_match else self.profile.bodyweight_kg
            bf = float(bf_match.group(1)) if bf_match else self.profile.body_fat_pct
            phase = self.profile.phase
            if any(k in q for k in ("cut", "shred", "lose fat", "deficit")):
                phase = "cut"
            elif any(k in q for k in ("maint", "recomp")):
                phase = "maintenance"
            elif any(k in q for k in ("bulk", "mass", "gain")):
                phase = "lean_bulk"

            macros = calculate_tdee_and_macros(
                bodyweight_kg=bw,
                body_fat_pct=bf,
                training_days_per_week=self.profile.training_days_per_week,
                daily_steps=self.profile.daily_steps,
                phase=phase,
            )
            out = [format_macros(macros)]
            if "cycl" in q:
                cyc = calculate_carb_cycling(
                    target_kcal=macros["target_kcal"],
                    protein_g=macros["protein_g"],
                    carbs_g=macros["carbs_g"],
                    fat_g=macros["fat_g"],
                )
                h, m, r = cyc["heavy_training_days"], cyc["moderate_training_days"], cyc["rest_days"]
                out.append(
                    f"\nCarb-Cycling Breakdown (Weekly Avg {cyc['weekly_average_kcal']} kcal):\n"
                    f"  Heavy (x{h['count']}): {h['kcal']} kcal | {h['protein_g']}g P | {h['carbs_g']}g C | {h['fat_g']}g F\n"
                    f"  Mod   (x{m['count']}): {m['kcal']} kcal | {m['protein_g']}g P | {m['carbs_g']}g C | {m['fat_g']}g F\n"
                    f"  Rest  (x{r['count']}): {r['kcal']} kcal | {r['protein_g']}g P | {r['carbs_g']}g C | {r['fat_g']}g F"
                )
            return "\n".join(out)

        if any(w in q for w in ("deload", "elbow pain", "tendon pain", "overtrain", "regress")):
            pain = 4 if "pain" in q or "hurt" in q else 1
            trend = "regressing" if "regress" in q or "weaker" in q else "stable"
            sleep = "poor" if "insomnia" in q or "bad sleep" in q else "good"
            res = evaluate_deload_readiness(trend, pain, sleep)
            return (
                f"Readiness Assessment: {res['status']}\n"
                f"Recommendation: {res['prescription']}\n\n"
                + self._format_book_search(query)
            )

        if any(w in q for w in ("benchmark", "program a", "program b", "which program", "my stats")):
            return self._dispatch_slash("/program") + "\n\n" + self._format_book_search(query)

        return self._format_book_search(query)

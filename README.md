# Iron & Leverage: The Advanced Guide to Hybrid Bodybuilding, Calisthenics, and Performance Nutrition

A comprehensive 12-chapter handbook and training manual for intermediate-to-advanced athletes who want to maximize muscular hypertrophy, master high-level weighted and skill-based calisthenics, and fuel both systems with precision performance nutrition.

## Book Structure

### Front Matter & Part I: Biomechanics, Hypertrophy & Leverage
- [00 — Front Matter & Readiness Benchmarks](chapters/00-front-matter.md)
- [Chapter 1 — Hybrid Biomechanics: Iron Meets Leverage](chapters/01-hybrid-biomechanics.md)
- [Chapter 2 — Hypertrophy Science & Volume Landmarks](chapters/02-hypertrophy-science.md)
- [Chapter 3 — Calisthenics Mastery & Connective Tissue Engineering](chapters/03-calisthenics-mastery.md)

### Part II: Hybrid Programming & Periodization
- [Chapter 4 — Hybrid Exercise Pairing & Split Architecture](chapters/04-hybrid-exercise-pairing.md)
- [Chapter 5 — Periodization Models for Concurrent Size & Skill](chapters/05-periodization-models.md)
- [Chapter 6 — Advanced Intensification & Fatigue Management](chapters/06-advanced-intensification.md)

### Part III: Performance Nutrition & Body Recomposition
- [Chapter 7 — Energy Balance, Macro Architecture & Metabolic Adaptation](chapters/07-energy-balance-macros.md)
- [Chapter 8 — Nutrient Timing, Carb Cycling & Refeed Protocols](chapters/08-nutrient-timing-periodization.md)
- [Chapter 9 — Hydration, Micronutrients & Evidence-Tiered Supplements](chapters/09-micronutrients-supplements.md)

### Part IV: Applied Programs, Meal Plans & Longevity
- [Chapter 10 — Complete 12-Week Hybrid Training Programs](chapters/10-twelve-week-programs.md)
- [Chapter 11 — Macro-Balanced Meal Templates, Batch Prep & Recipes](chapters/11-meal-templates-recipes.md)
- [Chapter 12 — Recovery Architecture, Prehab & Multi-Year Longevity](chapters/12-recovery-longevity.md)

### Printable Templates & Logs
- [Hybrid Training Log](templates/hybrid-training-log.md)
- [Skill Progression Matrix](templates/skill-progression-matrix.md)
- [Nutrition & Prep Cheat Sheet](templates/nutrition-prep-cheatsheet.md)

## Building & Validating the Manuscript

Run the validation and assembly script from the repository root to compile `manuscript.md` and verify heading structure, links, word counts, and recipe macro math:

```powershell
python scripts/build_and_validate.py
```

## Running the Coaching Agent CLI

The repository includes an interactive terminal coaching agent (`agent.py`) grounded in the book's chapters, formulas, 12-week programs, and macro-verified recipes. It works **100% offline out of the box** using deterministic tools and BM25 book retrieval, and automatically upgrades to **Gemini LLM conversational tool-calling mode** when `GEMINI_API_KEY` is set.

```powershell
# Start interactive coach (offline mode if GEMINI_API_KEY is unset)
python agent.py

# Ask a single question directly
python agent.py --ask "Calculate lean bulk macros at 84 kg and 13% bf with carb cycling"

# Force offline deterministic mode even with an API key set
python agent.py --offline

# Enable Gemini LLM conversational mode
$env:GEMINI_API_KEY = "your-api-key-here"
python agent.py
```

Inside the interactive prompt, type `/help` for slash commands (`/profile`, `/set`, `/macros`, `/cycle`, `/program`, `/deload`, `/recipes`, `/search`), or ask any training, skill, or nutrition question naturally.


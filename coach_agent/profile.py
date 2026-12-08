"""Persistent athlete profile storage for personalized coaching recommendations."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class AthleteProfile:
    """Stores an athlete's biometrics, training phase, and skill tiers."""

    name: str = "Athlete"
    bodyweight_kg: float = 80.0
    body_fat_pct: float = 14.0
    training_days_per_week: int = 5
    daily_steps: int = 9000
    phase: str = "lean_bulk"  # lean_bulk | maintenance | cut
    plant_based_only: bool = False
    priority_targets: list[str] = field(default_factory=lambda: ["weighted pull-ups", "front lever"])
    weighted_pullup_added_kg: float = 20.0
    weighted_dip_added_kg: float = 30.0
    squat_5rm_kg: float = 130.0

    @property
    def lean_mass_kg(self) -> float:
        return round(self.bodyweight_kg * (1.0 - self.body_fat_pct / 100.0), 1)

    @classmethod
    def load(cls, path: Path) -> "AthleteProfile":
        """Load profile from JSON if present, otherwise return defaults."""
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)

    def save(self, path: Path) -> None:
        """Persist profile cleanly to disk."""
        path.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")

    def summary(self) -> str:
        """Human-readable profile summary."""
        return (
            f"{self.name}: {self.bodyweight_kg:.1f} kg ({self.body_fat_pct:.1f}% BF, "
            f"~{self.lean_mass_kg:.1f} kg LBM) | Phase: {self.phase} | "
            f"{self.training_days_per_week} days/wk, {self.daily_steps:,} steps/day | "
            f"Pull-Up +{self.weighted_pullup_added_kg:.1f} kg, Dip +{self.weighted_dip_added_kg:.1f} kg, "
            f"Squat 5RM {self.squat_5rm_kg:.1f} kg"
        )

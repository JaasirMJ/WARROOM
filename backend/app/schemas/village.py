"""Village contracts (spec 7.3 + WARROOM_RULES 9)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from .battle import CostSummary, NonNegInt, PosInt, Source, UserRule


# ---------------------------------------------------------------- 7.3 Village
class Builder(BaseModel):
    name: str = Field(min_length=1)
    minutes_remaining: Optional[NonNegInt] = None   # None = idle
    locked: bool = False
    source: Source = "manual"


class Lab(BaseModel):
    minutes_remaining: Optional[NonNegInt] = None   # None = idle
    source: Source = "manual"


class Hero(BaseModel):
    name: str = Field(min_length=1)
    available: bool = True
    upgrading_minutes_remaining: Optional[NonNegInt] = None
    source: Source = "manual"


class Candidate(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: Literal["lab", "hero", "defense", "economy", "other", "pet", "equipment", "wall"]
    hero: Optional[str] = None
    uses: Optional[Literal["builder", "lab", "pet_house", "blacksmith", "none"]] = None
    # default: lab->lab, pet->pet_house, equipment->blacksmith, others->builder
    target_level: Optional[PosInt] = None   # checked against max_levels_by_th when configured
    use_book: bool = False                   # spend a matching magic item (book) if in stock
    duration_minutes: int = Field(gt=0)
    cost: NonNegInt
    resource: str = Field(min_length=1)
    priority: Optional[NonNegInt] = None                        # lower = earlier
    source: Source = "manual"

    @model_validator(mode="after")
    def hero_named(self):
        if self.category == "hero" and not self.hero:
            raise ValueError("A hero candidate must name its hero")
        return self


class TimeWindow(BaseModel):
    start: NonNegInt
    end: NonNegInt
    label: str = ""

    @model_validator(mode="after")
    def order(self):
        if self.end <= self.start:
            raise ValueError("Window end must be after start")
        return self


class VillageInput(BaseModel):
    builders: list[Builder] = Field(default_factory=list)
    lab: Lab = Field(default_factory=Lab)
    pet_house: Optional[Lab] = None          # None = player has no Pet House
    blacksmith: Optional[Lab] = None         # None = player has no Blacksmith
    town_hall: Optional[PosInt] = None
    war_windows: list[TimeWindow] = Field(default_factory=list)      # war Battle Days (in addition to war_start/end)
    cwl_windows: list[TimeWindow] = Field(default_factory=list)
    raid_windows: list[TimeWindow] = Field(default_factory=list)     # Raid Weekend (soft)
    allow_hero_upgrade_during_war: bool = False                       # user override of RULES 9.5
    storage_caps: dict[str, NonNegInt] = Field(default_factory=dict)
    income_per_hour: dict[str, NonNegInt] = Field(default_factory=dict)
    magic_items: dict[str, NonNegInt] = Field(default_factory=dict)
    heroes: list[Hero] = Field(default_factory=list)
    war_start_in_minutes: Optional[NonNegInt] = None
    war_end_in_minutes: Optional[NonNegInt] = None
    war_source: Source = "manual"
    candidates: list[Candidate] = Field(default_factory=list)
    resources: dict[str, NonNegInt] = Field(default_factory=dict)
    resources_source: Source = "manual"
    horizon_minutes: int = Field(default=10080, gt=0)
    rules: list[UserRule] = Field(default_factory=list)

    @model_validator(mode="after")
    def checks(self):
        a, b = self.war_start_in_minutes, self.war_end_in_minutes
        if (a is None) != (b is None):
            raise ValueError("Give both war start and war end, or neither")
        if a is not None and b <= a:
            raise ValueError("War end must be after war start")
        for label, names in (("candidate ids", [c.id for c in self.candidates]),
                             ("builder names", [x.name for x in self.builders]),
                             ("hero names", [h.name for h in self.heroes])):
            if len(names) != len(set(names)):
                raise ValueError(f"Duplicate {label}")
        return self


class ScheduleItem(BaseModel):
    candidate_id: str
    name: str
    category: str
    slot: str                 # "builder:<name>" | "lab" | "none"
    start_minute: int
    finish_minute: int
    reason: str
    used_item: Optional[str] = None        # magic item spent (finishes instantly)


SkipCode = Literal["war_conflict", "user_rule", "insufficient_resources", "beyond_horizon", "no_slot",
                   "unknown_hero", "hero_unavailable", "cwl_conflict", "exceeds_storage_cap", "exceeds_th_max"]


class SkippedItem(BaseModel):
    candidate_id: str
    name: str
    reason_code: SkipCode
    reason: str


class HeroDowntime(BaseModel):
    hero: str
    start_minute: int
    finish_minute: int
    source: Literal["in_progress", "scheduled"]


class LedgerRow(BaseModel):
    resource: str
    stock: int
    income_per_hour: int = 0
    storage_cap: Optional[int] = None
    total_cost: int
    projected_end_balance: int
    min_balance: int
    notes: list[str] = Field(default_factory=list)


class VillagePlan(BaseModel):
    ledger: list[LedgerRow] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    items_spent: dict[str, int] = Field(default_factory=dict)
    schedule: list[ScheduleItem] = Field(default_factory=list)
    skipped: list[SkippedItem] = Field(default_factory=list)
    hero_downtime: list[HeroDowntime] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class VillageReview(BaseModel):
    approved: bool
    problems: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    explanation: str = ""
    labels: list[str] = Field(default_factory=lambda: ["recommended"])


class VillageResponse(BaseModel):
    plan: VillagePlan
    review: VillageReview
    cost: Optional[CostSummary] = None


__all__ = [
    "SkipCode",
    "Builder",
    "Candidate",
    "Hero",
    "HeroDowntime",
    "Lab",
    "LedgerRow",
    "ScheduleItem",
    "SkippedItem",
    "TimeWindow",
    "VillageInput",
    "VillagePlan",
    "VillageResponse",
    "VillageReview",
]

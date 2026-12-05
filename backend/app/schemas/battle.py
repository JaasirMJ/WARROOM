"""Battle contracts (spec 7.1 + WARROOM_RULES 0, 2, 10, 12)."""
from __future__ import annotations

from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------- 7.1 Battle
Status = Literal["confirmed", "estimated", "unknown"]   # confirmed = human-verified only
Source = Literal["screenshot", "manual", "game_data", "api", "simulated"]
ScoutMode = Literal["llm", "yolo", "hybrid", "mock", "manual"]
DetectionType = Literal["town_hall", "clan_castle", "inferno_tower", "scattershot", "air_defense",
                        "eagle_artillery", "x_bow", "wizard_tower", "air_sweeper"]
NonNegInt = Annotated[int, Field(ge=0)]
PosInt = Annotated[int, Field(ge=1)]
Unit = Annotated[float, Field(ge=0, le=1)]


class Point(BaseModel):
    x: Unit
    y: Unit


class Detection(BaseModel):
    id: str = Field(min_length=1)
    type: DetectionType
    x: Unit
    y: Unit
    level: Optional[PosInt] = None
    confidence: Unit
    status: Status = "estimated"
    source: Source                        # required: provenance is never defaulted


class GridCalibration(BaseModel):
    """Image positions (normalized) of the village diamond's corners (RULES 0.1)."""
    top: Point
    right: Point
    bottom: Point
    left: Point
    source: Source = "manual"


class BaseMap(BaseModel):
    image_ok: bool = True
    detections: list[Detection] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    scout_mode: Optional[ScoutMode] = None
    grid: Optional[GridCalibration] = None

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [d.id for d in self.detections]
        if len(ids) != len(set(ids)):
            raise ValueError("Detection ids must be unique")
        return self


class ArmyInput(BaseModel):
    town_hall: NonNegInt                  # 0 is accepted by the schema; intake asks for it
    troops: dict[str, NonNegInt] = Field(default_factory=dict)
    spells: dict[str, NonNegInt] = Field(default_factory=dict)
    heroes_available: list[str] = Field(default_factory=list)
    army_capacity: NonNegInt
    spell_capacity: NonNegInt
    cc_troops: dict[str, NonNegInt] = Field(default_factory=dict)
    cc_spells: dict[str, NonNegInt] = Field(default_factory=dict)
    cc_troop_capacity: NonNegInt = 0      # user-entered from the game; never assumed
    cc_spell_capacity: NonNegInt = 0      # user-entered from the game; never assumed
    # RULES 2.1 (all optional; checked when given)
    siege: Optional["SiegeInput"] = None
    has_workshop: bool = False
    troop_levels: dict[str, PosInt] = Field(default_factory=dict)
    spell_levels: dict[str, PosInt] = Field(default_factory=dict)
    player_levels: dict[str, PosInt] = Field(default_factory=dict)     # player's current max per unit/hero
    hero_loadout: list["HeroLoadout"] = Field(default_factory=list)
    unlocked_equipment: dict[str, list[str]] = Field(default_factory=dict)


class SiegeInput(BaseModel):
    type: str = Field(min_length=1)
    level: Optional[PosInt] = None


class HeroLoadout(BaseModel):
    name: str = Field(min_length=1)
    level: Optional[PosInt] = None
    equipment: list[str] = Field(default_factory=list)
    pet: Optional[str] = None
    upgrading: bool = False


class DeploymentStep(BaseModel):
    order: PosInt
    action: str = Field(min_length=1)
    x: Optional[Unit] = None
    y: Optional[Unit] = None
    target_id: Optional[str] = None       # detection id this step acts on, if any

    @model_validator(mode="after")
    def xy_pair(self):
        if (self.x is None) != (self.y is None):
            raise ValueError("Give both x and y, or neither")
        return self


class EntryPoint(BaseModel):
    point: Point
    label: str                            # e.g. "South-west edge"; emptiness checked by the Critic


class TrapZone(BaseModel):
    polygon: list[Point] = Field(min_length=3, max_length=12)
    label: str                            # must contain "possible" or "uncertain" (Critic check)
    uncertain: Literal[True] = True       # no confidence number: traps are not visible


class ThreatResponse(BaseModel):
    detection_id: str
    response: str                         # concrete counter-action; emptiness checked by the Critic
    deployment_orders: list[PosInt] = Field(default_factory=list)   # must reference plan.deployment
    explanation: str = ""


TIME_RE = r"^\d{1,2}:[0-5]\d$"
BattleMode = Literal["farming", "ranked", "legend", "war", "cwl", "friendly", "builder_base", "capital_raid"]


class Drop(BaseModel):
    unit: str = Field(min_length=1)
    kind: Literal["troop", "hero", "cc", "siege"] = "troop"
    count: PosInt = 1
    action: Literal["tap", "hold", "drag", "cc_icon", "siege_icon", "hero_icon"] = "tap"
    at: Point
    to: Optional[Point] = None             # end of a drag line
    at_time: Optional[str] = Field(default=None, pattern=TIME_RE)   # exact elapsed "m:ss" (voice coach, R4.1)


class SpellCast(BaseModel):
    spell: str = Field(min_length=1)
    at: Point
    trigger: str = ""
    at_time: Optional[str] = Field(default=None, pattern=TIME_RE)   # exact elapsed "m:ss" (voice coach, R4.1)


class AbilityCall(BaseModel):
    hero: str = Field(min_length=1)
    trigger: str = ""
    at_time: Optional[str] = Field(default=None, pattern=TIME_RE)   # exact elapsed "m:ss" (voice coach, R4.1)


class Phase(BaseModel):
    name: str = Field(min_length=1)
    start: str = Field(pattern=TIME_RE)    # elapsed battle time "m:ss"
    end: str = Field(pattern=TIME_RE)
    drops: list[Drop] = Field(default_factory=list)
    spells: list[SpellCast] = Field(default_factory=list)
    abilities: list[AbilityCall] = Field(default_factory=list)


class LiveCall(BaseModel):
    at: str = Field(pattern=TIME_RE)       # elapsed battle time checkpoint
    metric: Literal["destruction", "th_alive", "hero_hp", "defense_alive", "stars"]
    op: Literal["lt", "gt", "eq", "is"] = "lt"
    value: Union[float, bool] = 0
    target_id: Optional[str] = None        # detection id for defense_alive
    hero: Optional[str] = None             # for hero_hp
    then: str = Field(min_length=1)


class ObjectionResponse(BaseModel):
    objection_id: str = Field(min_length=1)
    action: Literal["fixed", "justified"]
    note: str = Field(min_length=1)


class AttackPlan(BaseModel):
    summary: str
    entry: EntryPoint
    funnel: str                           # description
    funnel_points: list[Point] = Field(default_factory=list)       # drawable funnel path
    priority_targets: list[str] = Field(default_factory=list)      # detection ids
    threat_responses: list[ThreatResponse] = Field(default_factory=list)
    deployment: list[DeploymentStep] = Field(default_factory=list)
    spell_timings: list[str] = Field(default_factory=list)
    possible_trap_zones: list[TrapZone] = Field(default_factory=list)
    troops_used: dict[str, NonNegInt] = Field(default_factory=dict)
    spells_used: dict[str, NonNegInt] = Field(default_factory=dict)
    cc_troops_used: dict[str, NonNegInt] = Field(default_factory=dict)
    cc_spells_used: dict[str, NonNegInt] = Field(default_factory=dict)
    heroes_used: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    # RULES 10 attack plan format
    mode: BattleMode = "war"
    star_goal: int = Field(default=3, ge=1, le=3)
    star_reasoning: str = ""
    attack_style: str = ""
    siege_used: Optional[str] = None
    phases: list[Phase] = Field(default_factory=list)
    live_calls: list[LiveCall] = Field(default_factory=list)
    objection_responses: list[ObjectionResponse] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_orders(self):
        orders = [s.order for s in self.deployment]
        if len(orders) != len(set(orders)):
            raise ValueError("Deployment orders must be unique")
        return self


class ValidatorResult(BaseModel):
    passed: bool
    errors: list[str] = Field(default_factory=list)
    provisional: bool = False             # true when validated against unverified game data


class VerifierCheck(BaseModel):
    rule_id: str
    title: str
    status: Literal["pass", "fail", "not_checked"]
    detail: str = ""


class VerifierReport(BaseModel):
    passed: bool
    checks: list[VerifierCheck] = Field(default_factory=list)

    @property
    def failures(self) -> list[VerifierCheck]:
        return [c for c in self.checks if c.status == "fail"]


class Objection(BaseModel):
    id: str
    rule_id: str                           # rule id from the catalog, or "MEM" for a past-run citation
    severity: Literal["major", "minor"] = "major"
    reason: str
    required_change: str = ""
    past_run_id: Optional[str] = None


class CriticVerdict(BaseModel):
    approved: bool
    unaddressed_threats: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    required_changes: list[str] = Field(default_factory=list)
    objections: list[Objection] = Field(default_factory=list)
    score: Optional[int] = None            # 0-100 soft-rule score (computed in code)


class UserRule(BaseModel):
    id: str = Field(min_length=1)
    kind: Literal["hold_hero_for_war", "never_use_troop", "max_run_cost_usd",
                  "no_hero_upgrade_during_cwl", "max_builders_on_category", "farming_only", "allowed_attack_styles"]
    hero: Optional[str] = None            # hold_hero_for_war: None = all heroes
    troop: Optional[str] = None
    category: Optional[str] = None        # max_builders_on_category (e.g. "wall")
    styles: list[str] = Field(default_factory=list)   # allowed_attack_styles
    value: Optional[float] = Field(default=None, ge=0)   # buffer minutes or USD cap
    enabled: bool = True

    @model_validator(mode="after")
    def per_kind(self):
        if self.kind == "never_use_troop" and not self.troop:
            raise ValueError("never_use_troop requires troop")
        if self.kind == "max_run_cost_usd" and self.value is None:
            raise ValueError("max_run_cost_usd requires value")
        if self.kind == "hold_hero_for_war" and self.value is None:
            self.value = 0
        if self.kind == "max_builders_on_category" and (not self.category or self.value is None):
            raise ValueError("max_builders_on_category requires category and value")
        if self.kind == "allowed_attack_styles" and not self.styles:
            raise ValueError("allowed_attack_styles requires styles")
        return self


class RuleViolation(BaseModel):
    rule_id: str
    message: str


class CostSummary(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    usd: float
    budget_usd: float
    exceeded: bool
    includes_scout: bool = False


ReportStatus = Literal["approved", "rejected", "needs_info", "budget_exceeded"]


class FinalReport(BaseModel):
    status: ReportStatus
    plan: Optional[AttackPlan] = None
    confidence: float = 0.0
    risks: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    rule_violations: list[RuleViolation] = Field(default_factory=list)
    similar_past_runs: list[dict] = Field(default_factory=list)    # empty until M10
    cost: Optional[CostSummary] = None
    explanation: str = ""
    labels: list[str] = Field(default_factory=lambda: ["recommended"])
    game_data_verified: bool = False
    game_data_version: Optional[str] = None
    validation_provisional: bool = True
    # RULES 12 / 13 run log
    mode: Optional[str] = None
    verifier: Optional[VerifierReport] = None
    objections: list[Objection] = Field(default_factory=list)
    critic_score: Optional[int] = None
    rounds_used: int = 0
    stop_reason: str = ""
    hard_failures: list[str] = Field(default_factory=list)
    human_decision: Optional[Literal["approved", "rejected"]] = None


# Raw LLM output for the Scout tool schema (8.3): type is a free string so that
# post-processing can drop unknown/trap types before strict validation.
class RawDetection(BaseModel):
    id: str = ""
    type: str
    x: float
    y: float
    level: Optional[int] = None
    confidence: float
    status: str = "estimated"


class RawScoutOutput(BaseModel):
    image_ok: bool = True
    grid: Optional[dict] = None            # {"top": {x,y}, "right", "bottom", "left"}: village diamond corners
    detections: list[RawDetection] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


ArmyInput.model_rebuild()


__all__ = [
    "AbilityCall",
    "ArmyInput",
    "AttackPlan",
    "BaseMap",
    "BattleMode",
    "CostSummary",
    "CriticVerdict",
    "DeploymentStep",
    "Detection",
    "ReportStatus",
    "DetectionType",
    "Drop",
    "EntryPoint",
    "FinalReport",
    "GridCalibration",
    "HeroLoadout",
    "LiveCall",
    "NonNegInt",
    "Objection",
    "ObjectionResponse",
    "Phase",
    "Point",
    "PosInt",
    "RawDetection",
    "RawScoutOutput",
    "RuleViolation",
    "ScoutMode",
    "SiegeInput",
    "Source",
    "SpellCast",
    "Status",
    "TIME_RE",
    "ThreatResponse",
    "TrapZone",
    "Unit",
    "UserRule",
    "ValidatorResult",
    "VerifierCheck",
    "VerifierReport",
]

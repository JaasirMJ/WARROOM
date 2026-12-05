"""API request/response models (spec 7.4) and rules/advisor/video additions."""
from __future__ import annotations

from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .battle import (TIME_RE, ArmyInput, BaseMap, BattleMode, CostSummary, Detection, FinalReport, GridCalibration,
                     NonNegInt, Point, PosInt, UserRule, VerifierCheck)


# ---------------------------------------------------------------- 7.4 API models
RunState = Literal["running", "done", "error"]
ProviderName = Literal["mock", "anthropic"]
ScoutModeName = Literal["llm", "yolo", "hybrid"]
BuildingCategory = Literal["defense", "resource", "army", "trap", "wall", "townhall", "clan_castle", "hero_altar", "other"]
LayoutSlot = Literal["home", "war", "cwl", "ranked"]
WarState = Literal["none", "preparation", "battle"]
WarWinner = Literal["us", "them", "tie"]


class ErrorResponse(BaseModel):
    error: str
    details: Optional[list] = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    llm_provider: ProviderName
    llm_configured: bool
    config_error: Optional[str] = None
    llm_model: Optional[str] = None        # model name only; never the key
    scout_mode: ScoutModeName
    yolo_available: bool
    scout_model: Optional[dict] = None     # scout.meta.json contents or None
    game_data_verified: bool
    game_data_version: Optional[str] = None


class ScoutResponse(BaseModel):
    scan_id: str
    base_map: BaseMap
    image_width: int
    image_height: int
    cost: CostSummary


class AnalyzeRequest(BaseModel):
    scan_id: Optional[str] = None          # links scout cost and stored provenance
    mode: BattleMode = "war"
    base_map: BaseMap
    army: ArmyInput
    budget_override: bool = False
    rules: Optional[list[UserRule]] = None # None = use stored rules.json


class AnalyzeResponse(BaseModel):
    run_id: str


class RunStatusResponse(BaseModel):
    run_id: str
    state: RunState
    report: Optional[FinalReport] = None
    error: Optional[str] = None


class OutcomeRequest(BaseModel):
    text: str = Field(default="", max_length=500)
    stars: Optional[int] = Field(default=None, ge=0, le=3)
    destruction: Optional[float] = Field(default=None, ge=0, le=100)
    what_failed: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def something(self):
        if not self.text and self.stars is None and self.destruction is None and not self.what_failed:
            raise ValueError("Give at least one of text, stars, destruction or what_failed")
        return self


class OkResponse(BaseModel):
    ok: Literal[True] = True


class EmptyDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RejectPlanDetail(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class EditArmyDetail(BaseModel):
    army: ArmyInput


class EditDetectionDetail(BaseModel):
    detection: Optional[Detection] = None
    delete_id: Optional[str] = None
    rerun: bool = False

    @model_validator(mode="after")
    def one_of(self):
        if (self.detection is None) == (self.delete_id is None):
            raise ValueError("Give exactly one of detection or delete_id")
        return self


class ApprovePlanDetail(BaseModel):
    note: str = Field(default="", max_length=500)


class EditDropDetail(BaseModel):
    phase: NonNegInt
    drop: NonNegInt
    at: Point


class EditGridDetail(BaseModel):
    grid: GridCalibration


class ToggleRuleDetail(BaseModel):
    rule_id: str = Field(min_length=1)
    enabled: bool


class LockBuilderDetail(BaseModel):
    builder: str = Field(min_length=1)
    locked: bool


class RejectPlanOverride(BaseModel):
    action: Literal["reject_plan"]
    detail: RejectPlanDetail


class EditArmyOverride(BaseModel):
    action: Literal["edit_army"]
    detail: EditArmyDetail


class EditDetectionOverride(BaseModel):
    action: Literal["edit_detection"]
    detail: EditDetectionDetail


class RerunCriticOverride(BaseModel):
    action: Literal["rerun_critic"]
    detail: EmptyDetail = Field(default_factory=EmptyDetail)


class BudgetOverrideRequest(BaseModel):
    action: Literal["budget_override"]
    detail: EmptyDetail = Field(default_factory=EmptyDetail)


class ApprovePlanOverride(BaseModel):
    action: Literal["approve_plan"]
    detail: ApprovePlanDetail = Field(default_factory=ApprovePlanDetail)


class EditDropOverride(BaseModel):
    action: Literal["edit_drop"]
    detail: EditDropDetail


class EditGridOverride(BaseModel):
    action: Literal["edit_grid"]
    detail: EditGridDetail


RunOverrideRequest = Annotated[
    Union[RejectPlanOverride, EditArmyOverride, EditDetectionOverride,
          RerunCriticOverride, BudgetOverrideRequest, ApprovePlanOverride, EditDropOverride, EditGridOverride],
    Field(discriminator="action"),
]


class LockBuilderLog(BaseModel):
    action: Literal["lock_builder"]
    detail: LockBuilderDetail


class ToggleRuleLog(BaseModel):
    action: Literal["toggle_rule"]
    detail: ToggleRuleDetail


# The action decides which detail shape is valid (a lock_builder log can no longer carry a toggle detail).
OverrideLogRequest = Annotated[Union[LockBuilderLog, ToggleRuleLog], Field(discriminator="action")]


class OverrideResponse(BaseModel):
    run_id: str
    state: RunState


class HistoryItem(BaseModel):          # M10
    run_id: str
    ts: float
    th: int
    entry_label: str
    status: str
    outcome: Optional[str] = None


class ScanLogItem(BaseModel):
    """One Scout run, kept in DATA_DIR/scans.json. Details only: the image itself is never written to disk."""
    scan_id: str
    ts: float
    kind: Literal["image", "video"]
    image_ok: bool
    detections: int
    threats: int
    unknown: int
    scout_mode: Optional[str] = None
    width: int
    height: int
    image_available: bool = False      # the processed image is still in memory (lost on backend restart)


class SimilarRun(BaseModel):           # M10
    run_id: str
    ts: float
    th: int
    distance: int
    entry_label: str
    outcome: Optional[str] = None


# ---------------------------------------------------------------- Advisor + video (added after spec v2; DECISIONS D-16, D-17)
class StrategyOption(BaseModel):
    """A different way to attack with the army the player already has."""
    name: str = Field(min_length=1)
    summary: str
    entry_label: str = ""
    troops_used: dict[str, NonNegInt] = Field(default_factory=dict)
    spells_used: dict[str, NonNegInt] = Field(default_factory=dict)
    heroes_used: list[str] = Field(default_factory=list)
    counters: list[str] = Field(default_factory=list)       # detection ids this option has a counter for
    risks: list[str] = Field(default_factory=list)


class ArmySuggestion(BaseModel):
    """An alternative troop and spell set within the same capacities and Town Hall."""
    name: str = Field(min_length=1)
    troops: dict[str, NonNegInt] = Field(default_factory=dict)
    spells: dict[str, NonNegInt] = Field(default_factory=dict)
    rationale: str = ""
    counters: list[str] = Field(default_factory=list)
    tradeoffs: list[str] = Field(default_factory=list)


class RawAdvice(BaseModel):
    strategies: list[StrategyOption] = Field(default_factory=list)
    alternative_armies: list[ArmySuggestion] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class CheckedStrategy(StrategyOption):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    threat_coverage: int = 0          # key defenses (known type) this option names a counter for


class CheckedArmy(ArmySuggestion):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    threat_coverage: int = 0
    housing_used: int = 0
    spell_space_used: int = 0


class AdviceReport(BaseModel):
    run_id: str
    strategies: list[CheckedStrategy] = Field(default_factory=list)
    alternative_armies: list[CheckedArmy] = Field(default_factory=list)
    threats_total: int = 0
    assumptions: list[str] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=lambda: ["suggested", "not simulated"])
    game_data_verified: bool = False
    note: str = ("Ranked by code checks only: validity against your army or capacities, then how many key "
                 "defenses each option names a counter for. This is not a win probability.")
    cost: Optional[CostSummary] = None


class VideoFrameInfo(BaseModel):
    t_s: float
    sharpness: float


class VideoScoutResponse(ScoutResponse):
    frame_t_s: float
    duration_s: float
    frames_sampled: int
    frames_distinct: int
    frame_sharpness: float
    candidates: list[VideoFrameInfo] = Field(default_factory=list)


# ---------------------------------------------------------------- RULES additions: live calls, layout, loot, war
class LiveStateRequest(BaseModel):
    elapsed: str = Field(pattern=TIME_RE)
    destruction: float = Field(ge=0, le=100)
    th_alive: bool = True
    stars: Optional[int] = Field(default=None, ge=0, le=3)
    hero_hp: dict[str, float] = Field(default_factory=dict)        # percent
    defenses_alive: list[str] = Field(default_factory=list)       # detection ids still standing


class LiveCallResult(BaseModel):
    at: str
    fired: bool
    due: bool
    then: str
    reason: str


class LiveCallResponse(BaseModel):
    elapsed_s: int
    remaining_s: int
    stars_now: int
    calls: list[LiveCallResult] = Field(default_factory=list)
    advice: list[str] = Field(default_factory=list)


class LayoutBuilding(BaseModel):
    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    category: BuildingCategory
    level: Optional[PosInt] = None
    x: NonNegInt
    y: NonNegInt
    w: PosInt = 1
    h: PosInt = 1
    hidden: bool = False
    upgrading: bool = False


class LayoutCheckRequest(BaseModel):
    town_hall: Optional[PosInt] = None
    slot: LayoutSlot = "home"
    war_state: WarState = "none"
    farming: bool = False
    owned_counts: dict[str, NonNegInt] = Field(default_factory=dict)
    buildings: list[LayoutBuilding] = Field(default_factory=list)


class LayoutCheckResponse(BaseModel):
    slot: str
    editable_now: bool
    applies: str
    hard: list[VerifierCheck] = Field(default_factory=list)
    soft: list[VerifierCheck] = Field(default_factory=list)
    passed_hard: bool


class LootRequest(BaseModel):
    defender_th: PosInt
    attacker_th: PosInt
    storages: dict[str, NonNegInt] = Field(default_factory=dict)       # gold / elixir / dark_elixir
    collectors: dict[str, NonNegInt] = Field(default_factory=dict)     # uncollected
    th_loot: dict[str, NonNegInt] = Field(default_factory=dict)


class LootResponse(BaseModel):
    available: bool
    estimate: dict[str, int] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class WarAttack(BaseModel):
    attacker: str
    side: Literal["us", "them"]
    target_base: str
    stars: int = Field(ge=0, le=3)
    destruction: float = Field(ge=0, le=100)


class WarScoreRequest(BaseModel):
    attacks: list[WarAttack] = Field(default_factory=list)
    bases_per_side: PosInt


class WarScoreResponse(BaseModel):
    stars: dict[str, int]
    destruction: dict[str, float]
    winner: WarWinner
    best_per_base: dict[str, dict] = Field(default_factory=dict)



__all__ = [
    "BuildingCategory",
    "LayoutSlot",
    "LockBuilderLog",
    "ProviderName",
    "RunState",
    "ScoutModeName",
    "ToggleRuleLog",
    "WarState",
    "WarWinner",
    "AdviceReport",
    "AnalyzeRequest",
    "AnalyzeResponse",
    "ApprovePlanDetail",
    "ApprovePlanOverride",
    "ArmySuggestion",
    "BudgetOverrideRequest",
    "CheckedArmy",
    "CheckedStrategy",
    "EditArmyDetail",
    "EditArmyOverride",
    "EditDetectionDetail",
    "EditDetectionOverride",
    "EditDropDetail",
    "EditDropOverride",
    "EditGridDetail",
    "EditGridOverride",
    "EmptyDetail",
    "ErrorResponse",
    "HealthResponse",
    "HistoryItem",
    "ScanLogItem",
    "LayoutBuilding",
    "LayoutCheckRequest",
    "LayoutCheckResponse",
    "LiveCallResponse",
    "LiveCallResult",
    "LiveStateRequest",
    "LockBuilderDetail",
    "LootRequest",
    "LootResponse",
    "OkResponse",
    "OutcomeRequest",
    "OverrideLogRequest",
    "OverrideResponse",
    "RawAdvice",
    "RejectPlanDetail",
    "RejectPlanOverride",
    "RerunCriticOverride",
    "RunOverrideRequest",
    "RunStatusResponse",
    "ScoutResponse",
    "SimilarRun",
    "StrategyOption",
    "ToggleRuleDetail",
    "VideoFrameInfo",
    "VideoScoutResponse",
    "WarAttack",
    "WarScoreRequest",
    "WarScoreResponse",
]

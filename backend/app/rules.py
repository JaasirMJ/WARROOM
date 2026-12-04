"""User rules: persistence and battle checks (spec 8.9). Village rules live in the planner."""
from __future__ import annotations

import logging

from pydantic import ValidationError

from . import config
from .jsonstore import read_json, write_json
from .schemas import AttackPlan, RuleViolation, UserRule

log = logging.getLogger(__name__)


def _path():
    return config.settings().data_dir / "rules.json"


def load_rules() -> list[UserRule]:
    raw = read_json(_path(), [])
    if not isinstance(raw, list):
        log.warning("rules.json is not a list; ignoring it")
        return []
    rules: list[UserRule] = []
    for item in raw:
        try:
            rules.append(UserRule.model_validate(item))
        except ValidationError:
            log.warning("Skipping invalid rule entry in rules.json")
    return rules


def save_rules(rules: list[UserRule]) -> list[UserRule]:
    ids = [r.id for r in rules]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate rule ids")
    write_json(_path(), [r.model_dump() for r in rules])
    return rules


def check_battle(plan: AttackPlan | None, rules: list[UserRule], cost_usd: float) -> list[RuleViolation]:
    out: list[RuleViolation] = []
    for r in rules:
        if not r.enabled:
            continue
        if r.kind == "never_use_troop" and plan is not None:
            troop = r.troop or ""
            used = plan.troops_used.get(troop, 0) + plan.cc_troops_used.get(troop, 0)
            if used > 0:
                out.append(RuleViolation(rule_id=r.id, message=f"Rule '{r.id}': plan uses {r.troop} ({used}), which you never want to use"))
        elif r.kind == "farming_only" and plan is not None and plan.mode != "farming":
            out.append(RuleViolation(rule_id=r.id, message=f"Rule '{r.id}': farming only, but the plan is for '{plan.mode}'"))
        elif r.kind == "allowed_attack_styles" and plan is not None and plan.attack_style not in r.styles:
            out.append(RuleViolation(rule_id=r.id, message=f"Rule '{r.id}': attack style '{plan.attack_style or 'unspecified'}' "
                                                           f"is not one of {r.styles}"))
        elif r.kind == "max_run_cost_usd" and cost_usd > (r.value or 0):
            out.append(RuleViolation(rule_id=r.id, message=f"Rule '{r.id}': run cost ${cost_usd:.4f} exceeds your cap ${r.value:.4f}"))
    return out

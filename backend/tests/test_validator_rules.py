from app import rules, service
from app.intake import Q_ARMY, Q_CAPACITY, Q_IMAGE, Q_TH, check_intake
from app.schemas import ArmyInput, AttackPlan, UserRule
from app.validators.army import validate_army, validate_plan_against_army
from tests.samples import army_valid, base_clear, base_empty, plan_for


def test_v01_valid():
    r = validate_army(army_valid())
    assert r.passed, r.errors


def test_v02_exactly_at_capacity():
    # alpha 10*1 + bravo 4*5 = 30
    assert validate_army(army_valid(army_capacity=30)).passed


def test_v03_one_over_capacity():
    # Spec: R2.1-a
    r = validate_army(army_valid(army_capacity=29))
    assert not r.passed and any("30" in e and "29" in e for e in r.errors)


def test_v04_not_unlocked():
    r = validate_army(army_valid(town_hall=2))
    assert not r.passed and any("bravo" in e and "Town Hall 3" in e for e in r.errors)


def test_v05_v08_unknown_troop_and_spell():
    r = validate_army(army_valid(troops={"ghost": 1}, spells={"nope": 1}))
    assert any("ghost" in e and "not in game data" in e for e in r.errors)
    assert any("nope" in e for e in r.errors)


def test_v06_negative_count_defense_in_depth():
    a = ArmyInput.model_construct(**{**army_valid().model_dump(), "troops": {"alpha": -3}})
    r = validate_army(a)
    assert not r.passed and any("negative" in e for e in r.errors)


def test_v07_spell_over_capacity():
    # Spec: R2.1-b
    assert not validate_army(army_valid(spell_capacity=3)).passed   # zap 2 + boost 2 = 4


def test_v12_v13_cc_separate_pools():
    # Spec: R2.1-d
    r = validate_army(army_valid(cc_troop_capacity=9))      # bravo 2*5 = 10 > 9
    assert not r.passed and all("Clan Castle" in e for e in r.errors)
    assert not validate_army(army_valid(cc_spell_capacity=0)).passed


def test_v15_unknown_or_duplicate_hero():
    assert not validate_army(army_valid(heroes_available=["Ghost"])).passed
    assert not validate_army(army_valid(heroes_available=["King", "King"])).passed


def test_v16_unverified_provisional():
    r = validate_army(army_valid())
    assert r.passed and r.provisional


def test_verified_not_provisional(verified_gamedata):
    assert validate_army(army_valid()).provisional is False


def test_v09_v10_v14_plan_vs_army():
    army = army_valid()
    plan = plan_for(base_clear(), army)
    assert validate_plan_against_army(plan, army).passed
    for kw in ({"troops_used": {"alpha": 11}}, {"spells_used": {"ghostspell": 1}},
               {"heroes_used": ["Warden"]}, {"cc_troops_used": {"bravo": 3}}, {"heroes_used": ["King", "King"]}):
        p = plan.model_copy(update=kw)
        assert not validate_plan_against_army(p, army).passed, kw


def test_v11_negative_planned_count():
    army = army_valid()
    p = AttackPlan.model_construct(**{**plan_for(base_clear(), army).__dict__, "troops_used": {"alpha": -1}})
    r = validate_plan_against_army(p, army)
    assert not r.passed and any("negative" in e for e in r.errors)


def test_intake_i01_to_i05():
    assert check_intake(None, base_clear()) == [Q_ARMY]
    assert check_intake(army_valid(town_hall=0), base_clear()) == [Q_TH]
    assert check_intake(army_valid(army_capacity=0), base_clear()) == [Q_CAPACITY]
    assert check_intake(army_valid(), base_clear()) == []
    assert check_intake(army_valid(), base_empty()) == [Q_IMAGE]


def test_ur01_ur02_ur03_never_use_troop():
    army = army_valid()
    plan = plan_for(base_clear(), army)
    rule = UserRule(id="no_bravo", kind="never_use_troop", troop="bravo")
    assert rules.check_battle(plan, [rule], 0)[0].rule_id == "no_bravo"
    p2 = plan.model_copy(update={"troops_used": {"alpha": 1}, "cc_troops_used": {}})
    assert rules.check_battle(p2, [rule], 0) == []
    assert rules.check_battle(plan, [rule.model_copy(update={"enabled": False})], 0) == []
    p3 = plan.model_copy(update={"troops_used": {}})    # still used via Clan Castle
    assert rules.check_battle(p3, [rule], 0)


def test_ur04_cost_rule():
    rule = UserRule(id="cap", kind="max_run_cost_usd", value=0.01)
    assert rules.check_battle(None, [rule], 0.02) and not rules.check_battle(None, [rule], 0.005)


def test_ur05_a10_persist_round_trip():
    r = [UserRule(id="r1", kind="never_use_troop", troop="bravo")]
    service.put_rules(r)
    assert service.get_rules() == r
    assert rules.load_rules() == r


def test_ur06_corrupt_rules_json():
    from app import config
    p = config.settings().data_dir / "rules.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{{{ not json")
    assert rules.load_rules() == []
    p.write_text('[{"id": "ok", "kind": "never_use_troop", "troop": "x"}, {"id": "bad", "kind": "zzz"}]')
    assert [r.id for r in rules.load_rules()] == ["ok"]

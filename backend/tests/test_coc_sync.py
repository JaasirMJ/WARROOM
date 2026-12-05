"""R14 Clash of Clans API -> WARROOM inputs, against a fake transport shaped like the official API responses."""
import io
import json
import urllib.error
from datetime import datetime, timezone

import pytest

from app import coc_api, coc_sync, service, service_rules
from app.schemas import ArmyInput, WarScoreRequest

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
CLAN, ENEMY = "#CLAN1", "#ENEMY1"


def t(day, hour):
    return datetime(2026, 12, day, hour, tzinfo=timezone.utc).strftime("%Y%m%dT%H%M%S.000Z")


PLAYER = {
    "tag": "#2PP", "name": "Jaasir", "townHallLevel": 15, "expLevel": 210, "trophies": 5100, "bestTrophies": 5400,
    "warStars": 1200, "role": "coLeader", "warPreference": "in", "league": {"name": "Legend League"},
    "clan": {"tag": CLAN, "name": "Us", "clanLevel": 20},
    "troops": [{"name": "Dragon", "level": 9, "village": "home"}, {"name": "P.E.K.K.A", "level": 10, "village": "home"},
               {"name": "Raged Barbarian", "level": 5, "village": "builderBase"}],
    "spells": [{"name": "Rage Spell", "level": 6, "village": "home"}],
    "heroes": [{"name": "Barbarian King", "level": 85, "village": "home",
                "equipment": [{"name": "Rage Vial", "level": 12}, {"name": "Earthquake Boots", "level": 9}]},
               {"name": "Archer Queen", "level": 85, "village": "home", "equipment": []},
               {"name": "Battle Machine", "level": 30, "village": "builderBase"}],
    "heroEquipment": [{"name": "Rage Vial", "level": 12, "village": "home"}],
}


def member(tag, name, pos, th, attacks=(), best=None):
    m = {"tag": tag, "name": name, "mapPosition": pos, "townhallLevel": th, "attacks": list(attacks)}
    if best:
        m["bestOpponentAttack"] = best
    return m


def war(state, clan=CLAN, opp=ENEMY, start=t(6, 12), end=t(7, 12), members=True):
    a1 = {"attackerTag": "#U1", "defenderTag": "#E2", "stars": 3, "destructionPercentage": 100, "order": 2}
    a2 = {"attackerTag": "#E1", "defenderTag": "#U1", "stars": 2, "destructionPercentage": 81, "order": 1}
    return {"state": state, "teamSize": 2, "attacksPerMember": 2, "startTime": start, "endTime": end,
            "clan": {"tag": clan, "name": "Us", "stars": 3, "destructionPercentage": 50.0, "attacks": 1,
                     "members": [member("#U1", "Ally", 1, 15, [a1], {"stars": 2, "destructionPercentage": 81}),
                                 member("#U2", "Ally2", 2, 14)] if members else []},
            "opponent": {"tag": opp, "name": "Them", "stars": 2, "destructionPercentage": 40.5, "attacks": 1,
                         "members": [member("#E1", "Foe", 1, 15, [a2]),
                                     member("#E2", "Foe2", 2, 14, best={"stars": 3, "destructionPercentage": 100})]}}


def install(monkeypatch, routes, seen=None):
    monkeypatch.setenv("COC_API_TOKEN", "test-token")

    def fake(req, timeout):
        url = req.full_url
        if seen is not None:
            seen.append(url)
        for key, value in routes.items():
            if key in url:
                if isinstance(value, int):
                    body = json.dumps({"reason": "notFound" if value == 404 else "accessDenied"}).encode()
                    raise urllib.error.HTTPError(url, value, "err", {}, io.BytesIO(body))
                return json.dumps(value).encode()
        raise AssertionError(f"unexpected URL {url}")
    coc_api.set_opener(fake)


@pytest.fixture(autouse=True)
def restore_transport():
    yield
    coc_api.set_opener(coc_api._default_open)


# ---------------------------------------------------------------- army
def test_r14_army_fill_maps_player_into_the_army_form(monkeypatch):
    seen = []
    install(monkeypatch, {"/players/": PLAYER}, seen)
    a = service_rules.coc("army", "2pp")
    assert seen == ["https://api.clashofclans.com/v1/players/%232PP"]
    assert a["town_hall"] == 15 and a["source"] == "api"
    assert a["heroes_available"] == ["barbarian_king", "archer_queen"]           # builder base hero left out
    assert a["hero_loadout"][0] == {"name": "barbarian_king", "level": 85,
                                    "equipment": ["rage_vial", "earthquake_boots"], "upgrading": False}
    assert a["player_levels"]["pekka"] == 10 and "raged_barbarian" not in a["player_levels"]
    assert a["player_levels"]["rage"] == 6                       # "Rage Spell" -> game-data key "rage"
    assert any("army composition" in n for n in a["notes"])
    assert a["profile"] == {"exp_level": 210, "trophies": 5100, "best_trophies": 5400, "war_stars": 1200,
                            "league": "Legend League", "role": "coLeader", "war_preference": "in",
                            "clan": {"tag": CLAN, "name": "Us", "level": 20}}
    # the result plugs straight into the army schema next to the user's own counts
    army = ArmyInput(town_hall=a["town_hall"], troops={"dragon": 10}, spells={"rage_spell": 2}, army_capacity=300,
                     spell_capacity=11, heroes_available=a["heroes_available"], hero_loadout=a["hero_loadout"],
                     player_levels=a["player_levels"], unlocked_equipment=a["unlocked_equipment"])
    assert army.hero_loadout[0].equipment == ["rage_vial", "earthquake_boots"]
    assert a["unlocked_equipment"] == {"barbarian_king": ["rage_vial", "earthquake_boots"], "archer_queen": []}


# ---------------------------------------------------------------- village windows
def test_r14_village_fill_war_cwl_raid_and_gold_pass(monkeypatch):
    cwl_mine = war("preparation", start=t(6, 20), end=t(7, 20))
    cwl_other = war("preparation", clan="#X1", opp="#X2")
    install(monkeypatch, {
        "/currentwar/leaguegroup": {"state": "inWar", "rounds": [{"warTags": ["#W1", "#W2"]}, {"warTags": ["#0", "#0"]}]},
        "/clanwarleagues/wars/%23W1": cwl_other, "/clanwarleagues/wars/%23W2": cwl_mine,
        "/currentwar": war("inWar", start=t(5, 6), end=t(6, 6)),
        "/capitalraidseasons": {"items": [{"state": "ongoing", "startTime": t(4, 7), "endTime": t(8, 7)}]},
        "/goldpass/seasons/current": {"startTime": t(1, 8), "endTime": t(31, 8)},
    })
    v = coc_sync.village_fill(CLAN, now=NOW)
    assert v["war_state"] == "battle" and (v["war_start_in_minutes"], v["war_end_in_minutes"]) == (0, 18 * 60)
    assert v["cwl_windows"] == [{"start": 32 * 60, "end": 56 * 60, "label": "CWL battle day (api)"}]
    assert v["raid_windows"] == [{"start": 0, "end": 67 * 60, "label": "Raid Weekend (api)"}]
    assert v["gold_pass_ends_in_minutes"] == 25 * 24 * 60 + 20 * 60


def test_r14_village_fill_says_what_is_missing_instead_of_guessing(monkeypatch):
    install(monkeypatch, {"/currentwar/leaguegroup": 404, "/currentwar": {"state": "notInWar"},
                          "/capitalraidseasons": {"items": [{"state": "ended", "startTime": t(1, 7), "endTime": t(4, 7)}]},
                          "/goldpass/seasons/current": {"endTime": t(31, 8)}})
    v = coc_sync.village_fill(CLAN, now=NOW)
    assert v["war_start_in_minutes"] is None and v["cwl_windows"] == [] and v["raid_windows"] == []
    text = " ".join(v["notes"])
    assert "notInWar" in text and "CWL" in text and "Raid Weekend" in text


# ---------------------------------------------------------------- war roster
def test_r14_war_roster_lineups_and_attacks_feed_war_score(monkeypatch):
    install(monkeypatch, {"/currentwar": war("inWar")})
    r = service_rules.coc("roster", CLAN)
    assert r["kind"] == "war" and r["us"]["tag"] == CLAN and r["them"]["destruction"] == 40.5
    assert [o["map_position"] for o in r["opponents"]] == [1, 2]
    assert r["opponents"][1]["best_attack_against"] == {"stars": 3, "destruction": 100}
    assert r["attacks"] == [{"attacker": "Foe", "side": "them", "target_base": "1", "stars": 2, "destruction": 81.0},
                            {"attacker": "Ally", "side": "us", "target_base": "2", "stars": 3, "destruction": 100.0}]
    score = service_rules.war_score(WarScoreRequest(attacks=r["attacks"], bases_per_side=r["team_size"]))
    assert score.stars == {"us": 3, "them": 2} and score.winner == "us"


def test_r14_war_roster_falls_back_to_the_cwl_round_and_orients_sides(monkeypatch):
    cwl = war("inWar", clan=ENEMY, opp=CLAN)       # CWL lists our clan second here
    install(monkeypatch, {"/currentwar/leaguegroup": {"rounds": [{"warTags": ["#W9"]}]},
                          "/clanwarleagues/wars/%23W9": cwl, "/currentwar": {"state": "notInWar"}})
    r = coc_sync.war_roster(CLAN)
    assert r["kind"] == "cwl" and r["us"]["tag"] == CLAN and r["them"]["tag"] == ENEMY
    # the helper put "Ally" under the war's first clan, which is the enemy here, so their attack counts for "them"
    assert {a["attacker"]: a["side"] for a in r["attacks"]} == {"Foe": "us", "Ally": "them"}


def test_r14_no_war_and_private_war_log_errors_are_clear(monkeypatch):
    install(monkeypatch, {"/currentwar/leaguegroup": 404, "/currentwar": {"state": "notInWar"}})
    assert coc_sync.war_roster(CLAN)["kind"] is None
    install(monkeypatch, {"/currentwar": 403})
    with pytest.raises(service.ApiError) as e:
        service_rules.coc("roster", CLAN)
    assert e.value.status == 403 and "war log is private" in e.value.message
    with pytest.raises(service.ApiError) as e2:
        service_rules.coc("nonsense", CLAN)
    assert e2.value.status == 404


def test_r14_filled_army_passes_the_validator_with_levels_and_equipment(monkeypatch, tmp_path):
    """Levels and worn equipment from the API satisfy R2.1-g and R2.1-h. Uses a small game-data folder with
    snake_case names (the shipped data's naming), since the shared fixture uses made-up names."""
    from app.validators.army import validate_army
    gd = tmp_path / "gd"
    gd.mkdir()
    meta = {"version": "t", "verified": False}
    (gd / "troops.json").write_text(json.dumps({**meta, "troops": {"dragon": {"space": 20, "min_th": 7}}}))
    (gd / "spells.json").write_text(json.dumps({**meta, "spells": {"rage": {"space": 2, "min_th": 6}}}))
    (gd / "heroes.json").write_text(json.dumps({**meta, "heroes": {"barbarian_king": {"min_th": 7},
                                                                   "archer_queen": {"min_th": 9}}}))
    monkeypatch.setenv("GAME_DATA_DIR", str(gd))
    install(monkeypatch, {"/players/": PLAYER})
    a = coc_sync.army_fill("#2PP")
    army = ArmyInput(town_hall=a["town_hall"], troops={"dragon": 10}, spells={"rage": 2}, army_capacity=200,
                     spell_capacity=4, heroes_available=a["heroes_available"], hero_loadout=a["hero_loadout"],
                     player_levels=a["player_levels"], unlocked_equipment=a["unlocked_equipment"],
                     troop_levels={"dragon": 9}, spell_levels={"rage": 6})
    assert validate_army(army).errors == []
    too_high = army.model_copy(update={"troop_levels": {"dragon": 10}})
    assert any("dragon" in e and "R2.1-g" in e for e in validate_army(too_high).errors)

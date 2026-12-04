"""Clan War / CWL scoring (WARROOM_RULES 11): only the best attack per enemy base counts
(most stars, then destruction %); winner = most stars, tie -> higher total destruction."""
from __future__ import annotations

from .schemas import WarScoreRequest, WarScoreResponse, WarWinner


def score(req: WarScoreRequest) -> WarScoreResponse:
    best: dict[tuple[str, str], tuple[int, float, str]] = {}
    for a in req.attacks:
        key = (a.side, a.target_base)
        cand = (a.stars, a.destruction, a.attacker)
        if key not in best or cand[:2] > best[key][:2]:
            best[key] = cand
    stars = {"us": 0, "them": 0}
    dest = {"us": 0.0, "them": 0.0}
    for (side, _), (st, d, _) in best.items():
        stars[side] += st
        dest[side] += d
    for side in dest:     # total destruction is averaged over the opponent's bases
        dest[side] = round(dest[side] / req.bases_per_side, 2)
    winner: WarWinner
    if stars["us"] != stars["them"]:
        winner = "us" if stars["us"] > stars["them"] else "them"
    elif dest["us"] != dest["them"]:
        winner = "us" if dest["us"] > dest["them"] else "them"
    else:
        winner = "tie"
    return WarScoreResponse(stars=stars, destruction=dest, winner=winner,
                            best_per_base={f"{s}:{b}": {"stars": v[0], "destruction": v[1], "attacker": v[2]}
                                           for (s, b), v in best.items()})

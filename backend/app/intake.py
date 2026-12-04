"""Intake questions, in order (spec 8.6). The UI asks one at a time."""
from __future__ import annotations

from typing import Optional

from .schemas import ArmyInput, BaseMap

Q_ARMY = "What army are you bringing? Enter your troops, spells and capacities."
Q_TH = "What is your Town Hall level?"
Q_TROOPS = "Which troops are in your army?"
Q_CAPACITY = "What is your army camp capacity?"
Q_IMAGE = "The screenshot could not be read. Please upload a clearer image or tag the buildings manually."


def check_intake(army: Optional[ArmyInput], base: Optional[BaseMap]) -> list[str]:
    questions: list[str] = []
    if army is None:
        questions.append(Q_ARMY)
    else:
        if army.town_hall <= 0:
            questions.append(Q_TH)
        if not any(n > 0 for n in army.troops.values()):
            questions.append(Q_TROOPS)
        if army.army_capacity <= 0:
            questions.append(Q_CAPACITY)
    if base is not None and not base.image_ok:
        questions.append(Q_IMAGE)
    return questions

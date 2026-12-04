"""Problem-statement alignment is enforced, not claimed: every automatable requirement in docs/spec/ must
have a test, and docs/TRACEABILITY.md must match the current tests (scripts/traceability.py)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("traceability", ROOT / "scripts" / "traceability.py")
traceability = importlib.util.module_from_spec(_spec)
sys.modules["traceability"] = traceability   # dataclasses look the module up by name
_spec.loader.exec_module(traceability)


def test_name_parsing_handles_pairs_ranges_and_use_cases():
    assert traceability.ids_from_test_name("test_vl05_vl06_war_conflict") == {"VL-05", "VL-06"}
    assert traceability.ids_from_test_name("test_i01_to_i03") == {"I-01", "I-02", "I-03"}
    assert traceability.ids_from_test_name("test_p03_ue_b7_critic") >= {"P-03", "UC-B7"}
    assert traceability.ids_from_test_name("test_r3_1_deploy_zone") == set()    # rule ids are not spec test ids


def test_every_automatable_requirement_has_a_test_and_the_matrix_is_current():
    assert traceability.main(["--check"]) == 0, "run: python scripts/traceability.py"

"""Build docs/TRACEABILITY.md: every requirement in the problem statement -> the test that proves it.

Sources of requirements (both shipped in docs/spec/):
  * WARROOM_BUILD_SPEC_v2.md sections 16 (use cases) and 17 (test cases), one row per ID;
  * the WARROOM_RULES.md catalog (backend/app/rules_catalog.py, one entry per rule id).

Evidence is found, not hand-written:
  * backend pytest names encode spec IDs (test_vl05_vl06_... covers VL-05 and VL-06; test_i01_to_i05 a range);
  * an ID written in a test's body or comment (e.g. "# CO-08: ...") counts for that test;
  * e2e and frontend checks are named after the ID they prove (check("F-09 cost incl. scout", ...)).

Usage:
  python scripts/traceability.py           # rewrite docs/TRACEABILITY.md
  python scripts/traceability.py --check   # exit 1 if the file is stale or an automatable ID has no test
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "spec" / "WARROOM_BUILD_SPEC_v2.md"
OUT = ROOT / "docs" / "TRACEABILITY.md"

ID_RE = re.compile(r"\b(UC-[BVX]\d{1,2}|SEC-\d{2}|IMG-\d{2}|CO-\d{2}b?|CR-\d{2}[bc]?|UR-\d{2}|PV-\d{2}|VL-\d{2}|SC-\d{2}|TR-\d{2}"
                   r"|[VISRPMHOAEFGD]-\d{2})\b")
ROW_RE = re.compile(r"^\| ([A-Z]+-[A-Z]?\d{1,2}[bc]?)((?: \((?:M|M10|P2)\))*) \| ([^|]+)\|")
NAME_PREFIXES = {"sc", "img", "pv", "cr", "co", "ur", "vl", "sec", "v", "i", "s", "r", "p", "m", "h", "o", "a", "e", "g", "f"}
NAME_TOKEN = re.compile(r"^([a-z]+)(\d{2})([bc]?)$")


@dataclass
class Req:
    id: str
    text: str
    section: str
    manual: bool
    evidence: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.evidence:
            return "automated"
        if self.section.startswith("Training and detector"):
            return "Part B (not built)"
        if self.section == "Demo readiness":
            return "human (demo prep)"
        if self.manual or self.section.startswith("Frontend"):
            return "manual check"
        return "GAP"


def spec_requirements() -> list[Req]:
    reqs: list[Req] = []
    section = ""
    in_scope = False
    for line in SPEC.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            in_scope = line.startswith(("## 16.", "## 17."))
        elif line.startswith("### "):
            section = line[4:].strip()
        if not in_scope:
            continue
        m = ROW_RE.match(line)
        if m and m.group(1) != "ID":
            reqs.append(Req(m.group(1), m.group(3).strip(), section, "(M)" in m.group(2)))
    return reqs


def ids_from_test_name(name: str) -> set[str]:
    """test_vl05_vl06_war_conflict -> {VL-05, VL-06}; test_i01_to_i05 -> I-01..I-05; ue_b7/uc_b7 -> UC-B7."""
    found: set[str] = set()
    tokens = name.removeprefix("test_").split("_")
    for i, tok in enumerate(tokens):
        m = NAME_TOKEN.match(tok)
        if tok in ("uc", "ue") and i + 1 < len(tokens) and re.fullmatch(r"[bvx]\d{1,2}", tokens[i + 1]):
            found.add(f"UC-{tokens[i + 1][0].upper()}{tokens[i + 1][1:]}")
        if not m or m.group(1) not in NAME_PREFIXES:
            continue
        prefix, num, suffix = m.group(1).upper(), int(m.group(2)), m.group(3)
        found.add(f"{prefix}-{num:02d}{suffix}")
        if i + 2 < len(tokens) and tokens[i + 1] == "to":
            end = NAME_TOKEN.match(tokens[i + 2])
            if end and end.group(1) == m.group(1):
                found.update(f"{prefix}-{n:02d}" for n in range(num + 1, int(end.group(2)) + 1))
    return found


def python_test_blocks(path: Path) -> list[tuple[str, str]]:
    """(test name, source of that test) for every top-level or method test in a pytest file."""
    text = path.read_text(encoding="utf-8")
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^(?:    )?def (test_\w+)", text, re.M)]
    blocks = []
    for i, (pos, name) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        blocks.append((name, text[pos:end]))
    return blocks


def collect_evidence(valid: set[str]) -> dict[str, list[str]]:
    ev: dict[str, list[str]] = {}

    def add(ids: set[str], where: str) -> None:
        for rid in sorted(ids & valid):
            if where not in ev.setdefault(rid, []):
                ev[rid].append(where)

    for path in sorted((ROOT / "backend" / "tests").glob("test_*.py")):
        for name, src in python_test_blocks(path):
            add(ids_from_test_name(name) | set(ID_RE.findall(src)), f"backend/tests/{path.name}::{name}")
    check_call = re.compile(r"""(?:check|check_ui|it|test|describe)\(\s*["'`]([^"'`]+)["'`]""")
    for path in sorted((ROOT / "e2e").glob("*.py")) + sorted((ROOT / "frontend" / "src").rglob("*.test.ts")):
        rel = path.relative_to(ROOT).as_posix()
        for label in check_call.findall(path.read_text(encoding="utf-8")):
            ids = set(ID_RE.findall(label))
            if ids:
                add(ids, f'{rel}: "{label[:60]}"')
    return ev


def rule_evidence(rule_id: str) -> list[str]:
    """Tests that name a WARROOM_RULES id (R3.1 / r3_1, R2.1-c / r2_1_c, W-PLAN / w_plan)."""
    as_name = rule_id.lower().replace(".", "_").replace("-", "_")
    name_re = re.compile(rf"(?<![a-z0-9]){re.escape(as_name)}(?![0-9a-z])")
    text_re = re.compile(rf"(?<![\w.]){re.escape(rule_id)}(?![\w.]|-[a-z]\b)")
    hits = []
    for path in sorted((ROOT / "backend" / "tests").glob("test_*.py")):
        for name, src in python_test_blocks(path):
            if name_re.search(name.removeprefix("test_")) or text_re.search(src):
                hits.append(f"backend/tests/{path.name}::{name}")
    for path in sorted((ROOT / "e2e").glob("ui_*.py")):
        for label in re.findall(r"""check(?:_ui)?\(\s*"([^"]+)\"""", path.read_text(encoding="utf-8")):
            if text_re.search(label):
                hits.append(f'{path.relative_to(ROOT).as_posix()}: "{label[:60]}"')
    return hits


def load_rules() -> list[dict[str, str]]:
    sys.path.insert(0, str(ROOT / "backend"))
    from app.rules_catalog import R  # noqa: E402  (import after path setup)
    return R


def render(reqs: list[Req], rules: list[dict[str, str]]) -> str:
    def cell(s: str) -> str:
        return s.replace("|", "\\|").strip()

    counts: dict[str, int] = {}
    for r in reqs:
        counts[r.status] = counts.get(r.status, 0) + 1
    lines = [
        "# Traceability: problem statement -> code -> test",
        "",
        "Generated by `python scripts/traceability.py` from `docs/spec/` and the test suites. "
        "Do not edit by hand; `pytest` (test_traceability.py) fails if this file is stale or if an "
        "automatable requirement has no test.",
        "",
        "## Summary",
        "",
        "| Status | Count |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(counts.items())],
        f"| **total spec IDs** | **{len(reqs)}** |",
        "",
        "`manual check` = needs a human, a real screenshot or a real API key (spec marks these M or "
        "\"manual unless noted\"). `Part B (not built)` = the post-MVP detector, which the spec schedules after M9.",
        "",
        "## Spec use cases and test cases (sections 16 and 17)",
        "",
        "| ID | Requirement | Status | Evidence |",
        "|---|---|---|---|",
    ]
    for r in reqs:
        evidence = "<br>".join(f"`{e}`" for e in r.evidence[:3]) + (f" (+{len(r.evidence) - 3} more)" if len(r.evidence) > 3 else "")
        lines.append(f"| {r.id} | {cell(r.text)} | {r.status} | {evidence or '-'} |")
    lines += [
        "",
        "## WARROOM_RULES.md rules",
        "",
        "`kind` and `status` come from `backend/app/rules_catalog.py` (also served at `GET /rules/catalog`).",
        "",
        "| Rule | Kind | Status | Enforced by | Tests |",
        "|---|---|---|---|---|",
    ]
    for rule in rules:
        hits = rule_evidence(rule["id"])
        tests = "<br>".join(f"`{h}`" for h in hits[:2]) + (f" (+{len(hits) - 2} more)" if len(hits) > 2 else "")
        lines.append(f"| {rule['id']} | {rule['kind']} | {rule['status']} | {cell(rule['enforced_by'])} | {tests or '-'} |")
    return "\n".join(lines) + "\n"


def build() -> tuple[str, list[Req], list[str]]:
    reqs = spec_requirements()
    ev = collect_evidence({r.id for r in reqs})
    for r in reqs:
        r.evidence = ev.get(r.id, [])
    rules = load_rules()
    untested_rules = [x["id"] for x in rules
                      if x["kind"] in ("HARD", "SOFT") and x["status"] == "enforced" and not rule_evidence(x["id"])]
    return render(reqs, rules), reqs, untested_rules


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="fail if docs/TRACEABILITY.md is stale or a requirement is untested")
    args = ap.parse_args(argv)
    text, reqs, untested_rules = build()
    gaps = [r.id for r in reqs if r.status == "GAP"]
    if args.check:
        problems = []
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            problems.append("docs/TRACEABILITY.md is stale: run python scripts/traceability.py")
        if gaps:
            problems.append("spec IDs with no automated test: " + ", ".join(gaps))
        if untested_rules:
            problems.append("enforced HARD/SOFT rules with no test: " + ", ".join(untested_rules))
        for p in problems:
            print("traceability:", p)
        if not problems:
            print(f"traceability: OK ({len(reqs)} spec IDs, every automatable one has a test)")
        return 1 if problems else 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}; gaps: {', '.join(gaps) or 'none'}; "
          f"untested enforced rules: {', '.join(untested_rules) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

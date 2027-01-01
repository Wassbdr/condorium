"""The Coach — closes the loop: measured errors -> rubric diffs.

ABSOLUTE RULES, enforced in code, not just in the prompt:
- the Coach NEVER applies a diff; each one goes through a human yes/no
- a proposal backed by fewer than 3 concordant cases is dropped
- every accepted diff is journaled in agents/CHANGELOG.md with its metric
"""

from __future__ import annotations

import difflib
import json
import time

from .config import SETTINGS
from .llm import complete_json
from .prompts import load_prompt, render
from .record import load_track_record

MIN_CASES = 3


def _collect_errors() -> tuple[list[dict], list[dict], dict]:
    bench_file = SETTINGS.evaluations_dir / "bench_results.json"
    bench_errors = []
    if bench_file.exists():
        report = json.loads(bench_file.read_text(encoding="utf-8"))
        bench_errors = [c for c in report.get("cases", []) if not c.get("correct")]

    track_errors = []
    for outcome in load_track_record():
        verdict, result = outcome.get("verdict"), (outcome.get("result") or "").lower()
        won = any(k in result for k in ("1st", "1er", "first", "winner", "won", "victoire", "place"))
        if (verdict == "GO" and not won) or (verdict in ("ITERATE", "PIVOT") and won):
            track_errors.append({"case_id": f"record-{outcome['eval_id']}", **outcome})

    syco_file = SETTINGS.evaluations_dir / "sycophancy_results.json"
    bias = {}
    if syco_file.exists():
        report = json.loads(syco_file.read_text(encoding="utf-8"))
        bias = {
            "global": report.get("formulation_bias_global"),
            "per_agent": report.get("formulation_bias_per_agent", {}),
            "n_cases": len(report.get("cases", [])),
        }
    return bench_errors, track_errors, bias


def _agent_files_block() -> str:
    parts = []
    for path in sorted((SETTINGS.agents_dir / "committee").glob("*.md")):
        parts.append(f"=== {path.relative_to(SETTINGS.agents_dir)} ===\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def propose(max_error_chars: int = 30000) -> list[dict]:
    """Analyze errors and return validated proposals (>= MIN_CASES each)."""
    bench_errors, track_errors, bias = _collect_errors()
    if len(bench_errors) + len(track_errors) < MIN_CASES and not (
        bias.get("per_agent") and bias.get("n_cases", 0) >= MIN_CASES
    ):
        return []  # not enough signal: no proposal on isolated cases, ever

    prompt = load_prompt("system/coach.md")
    system = render(
        prompt.body,
        bench_errors=json.dumps(bench_errors, ensure_ascii=False)[:max_error_chars],
        track_errors=json.dumps(track_errors, ensure_ascii=False)[:max_error_chars],
        bias_report=json.dumps(bias, ensure_ascii=False),
        agent_files=_agent_files_block(),
    )
    result = complete_json(system, "Analyze and propose now.")
    proposals = (result or {}).get("proposals", []) if isinstance(result, dict) else []

    validated = []
    for p in proposals:
        if len(set(p.get("case_ids", []))) < MIN_CASES:
            continue  # anti-overfitting guardrail
        path = SETTINGS.agents_dir / p.get("agent_file", "")
        if not path.is_file() or not p.get("rule_in_cause") or not p.get("replacement"):
            continue
        old_text = path.read_text(encoding="utf-8")
        if p["rule_in_cause"] not in old_text:
            continue  # the quoted rule must actually exist
        p["diff"] = _diff(p, old_text)[1]
        validated.append(p)
    return validated


def _diff(proposal: dict, old_text: str) -> tuple[str, str]:
    """The text once the proposal is applied, and the diff that leads there."""
    new_text = old_text.replace(proposal["rule_in_cause"], proposal["replacement"], 1)
    name = proposal["agent_file"]
    return new_text, "".join(difflib.unified_diff(
        old_text.splitlines(keepends=True), new_text.splitlines(keepends=True),
        fromfile=f"a/agents/{name}", tofile=f"b/agents/{name}",
    ))


def apply_proposal(proposal: dict) -> bool:
    """Called ONLY after explicit human acceptance of this individual diff.

    The file is read again, so an earlier accepted diff is kept. Returns False,
    without writing, when that diff removed the rule this one quotes.
    """
    path = SETTINGS.agents_dir / proposal["agent_file"]
    old_text = path.read_text(encoding="utf-8")
    if proposal["rule_in_cause"] not in old_text:
        return False
    new_text, diff = _diff(proposal, old_text)
    path.write_text(new_text, encoding="utf-8")
    changelog = SETTINGS.agents_dir / "CHANGELOG.md"
    entry = (
        f"\n## {time.strftime('%Y-%m-%d')} — {proposal['agent_file']}\n\n"
        f"**Metric**: {proposal.get('metric', 'n/a')}\n"
        f"**Cases**: {', '.join(proposal.get('case_ids', []))}\n"
        f"**Rationale**: {proposal.get('rationale', '')}\n\n"
        f"```diff\n{diff}\n```\n"
    )
    changelog.write_text(changelog.read_text(encoding="utf-8") + entry, encoding="utf-8")
    return True

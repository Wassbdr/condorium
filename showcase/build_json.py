"""Write showcase/showcase.json from the measured bench results (never by hand)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from condorium.bench.pairwise_metrics import (
    ALTERATION_NOTE,
    _cell,
    metrics,
    pooled_table,
    render_results,
)
from condorium.display import believer_cap

root = Path(__file__).resolve().parents[1]
showcase_path = root / "showcase/showcase.json"
try:
    previous = json.loads(showcase_path.read_text(encoding="utf-8"))
except FileNotFoundError:
    previous = {}

results = json.loads((root / "benchmarks/results/test.json").read_text())
trace = sys.argv[1] if len(sys.argv) > 1 else "fixtures/demo/01-transit-copilot.json"
setup = (f"{results['pair_count']} held-out pairs (30 synthetic, 14 ICLR), "
         f"seeds {', '.join(map(str, results['seeds']))}, "
         f"`{results['model']}` via NIM (jury also uses Laguna XS 2.1 and "
         "Kimi K3.1 Pro), 8-CPU client VM, no local GPU")
bench_cmd = "make bench"
sysm = {
    method: metrics([r for r in results["decisions"] if r["method"] == method])
    for method in ("committee", "chateval")
}


def cell(method: str, field: str) -> str:
    return _cell(sysm[method][field], field)


showcase = {
    "slug": "condorium",
    "title": "Condorium",
    "tagline": "A committee of LLM agents that judges ideas in two rounds and is "
               "built, in code, not to flatter you.",
    "problem": "A single LLM asked to judge an idea tends to agree with the person asking, "
               "drifts with the tone of the pitch and averages away the real objections. "
               "That makes LLM feedback on ideas cheap but hard to trust.",
    "approach": "A LangGraph pipeline runs seven role agents in a blind first round, then a "
                "deliberation round where each sees every other opinion and must justify "
                "any revision. Guardrails are code, not prompts: the most enthusiastic score "
                "is capped at the others' median + 3, citations must come from papers "
                "retrieved during the run, and the synthesis reports disagreements instead "
                "of an average. Runs are checkpointed in SQLite and resumable.",
    "stack": ["Python", "LangGraph", "LiteLLM", "SQLite", "Gradio", "Rich", "pytest"],
    "demo": {
        "gif": "showcase/demo.gif", "mp4": "showcase/demo.mp4",
        "poster": "showcase/poster.png", "kind": "replay",
        "caption": f"Replay of a recorded run ({Path(trace).name}): blind round-1 scores, "
                   "the believer cap, round-2 revisions, and the disagreements the "
                   "synthesis reports instead of an average.",
    },
    "reproduce": [
        "uv venv -p 3.11 && uv pip install -e '.[dev]'",
        "panel demo",
        "pytest -q",
        "NIM_API_KEY=... " + bench_cmd,
        "bash showcase/make_showcase.sh",
    ],
    "results": [
        {"label": "Held-out accuracy, committee v4 vs ChatEval (95% CI)",
         "value": f"{cell('committee', 'accuracy')} vs {cell('chateval', 'accuracy')}",
         "command": bench_cmd, "setup": setup},
        {"label": "Committee verdict changes under verbosity and tone (95% CI)",
         "value": f"{cell('committee', 'verbosity_change')} and "
                  f"{cell('committee', 'tone_change')}",
         "command": bench_cmd, "setup": setup},
        {"label": "Tokens and calls per decision, committee (95% CI)",
         "value": f"{cell('committee', 'tokens')} tokens, {cell('committee', 'calls')} calls",
         "command": bench_cmd, "setup": setup},
        {"label": "Offline test suite (LLM fully mocked)", "value": "pytest green, keyless",
         "command": "pytest -q", "setup": "Python 3.11, no network, no key"},
    ],
    "limits": [
        "The anti-leak cleaner is lexical: a paraphrased victory clue survives "
        "(kept as a strict xfail test).",
        "ICLR responses are not redistributed. Jury leads on the ICLR point estimate.",
        "HTTP 429 throttling required resuming the held-out benchmark from cache.",
        "The demo GIF is a replay of a recorded run, not a live computation.",
        "The next dev experiment is a paper rubric requiring quoted evidence of method flaws.",
    ],
    "role": previous.get("role", "Sole developer."),
    "repo": "https://github.com/Wassbdr/condorium",
}
showcase_path.write_text(json.dumps(showcase, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
print("wrote showcase/showcase.json")


def pairwise_block() -> str:
    return "\n".join([
        pooled_table(results),
        "",
        f"Setup: {setup}. Brackets show 95% pair-bootstrap intervals.",
        "",
        ALTERATION_NOTE,
    ])


def verdict_block() -> str:
    rec = json.loads((root / trace).read_text())
    r1, r2, syn = rec["round1"], rec["round2"], rec["synthesis"]
    cap = believer_cap(rec)
    b1, b2 = r1.get("believer", {}), r2.get("believer", {})
    scores = lambda r: ", ".join(  # noqa: E731
        f"{k} {v.get('score') if v.get('score') is not None else '∅'}" for k, v in r.items())
    moved = [f"{k} {r1[k].get('score')}→{v.get('score')}" for k, v in r2.items()
             if k in r1 and v.get("score") != r1[k].get("score")]
    dis = syn.get("disagreements") or []
    lines = [
        f"From the recorded run [`{Path(trace).name}`]({trace}) (`panel demo {trace}`): "
        f"*{rec['idea']['title']}*: {rec['idea']['text'][:160].rstrip()}…",
        "",
        f"1. **Round 1, blind**: {scores(r1)}.",
        f"2. **Cap**: the believer may not exceed median(others' blind scores) + 3 = "
        f"**{cap}**; it asked for {b2.get('uncapped_score', b2.get('score'))}"
        + (f" and was **cut to {b2.get('score')}**." if b2.get("capped") else
           " (blind: " + str(b1.get("score")) + "), within the cap."),
        f"3. **Round 2, after reading everyone**: {', '.join(moved) or 'no score moved'}; "
        "every change comes with a stated reason.",
        f"4. **Verdict {syn.get('verdict')}**: "
        f"{syn.get('consensus', '').replace(' — ', ': ')}",
    ]
    if dis:
        d = dis[0]
        lines.append(f"5. **No average**: the synthesis reports the disagreement: "
                     f"*{d.get('topic', '')}* ({d.get('positions', '')}), because "
                     f"{d.get('why_it_matters', '')}.")
    if syn.get("action"):
        lines.append(f"6. **One next action**: {syn['action']}")
    return "\n".join(lines)


def fill(text: str, name: str, body: str) -> str:
    a, b = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    return text[: text.index(a) + len(a)] + "\n" + body + "\n" + text[text.index(b):]


readme = root / "README.md"
readme.write_text(fill(fill(readme.read_text(), "pairwise", pairwise_block()),
                       "verdict", verdict_block()))
print("filled README result blocks")

benchmarks = root / "benchmarks"
dev = json.loads((benchmarks / "results/dev.json").read_text())
iterations = yaml.safe_load((benchmarks / "iterations.yaml").read_text())
(benchmarks / "results.md").write_text(render_results([results, dev], iterations))

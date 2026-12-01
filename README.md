# condorium

**Structured multi-agent LLM evaluation with code-enforced anti-sycophancy guardrails.** Use **`panel compare`** to decide between two proposals, RFCs or architectures against your own YAML rubric (with verified verbatim quotes and hard-requirement vetoes), or **`panel eval` / `panel ui`** to run a two-round LangGraph committee that surfaces concrete disagreements instead of averaging scores.

![Replay of a recorded run: blind scores, the believer cap, round 2, disagreements instead of an average](showcase/demo.gif)

## Quickstart

```bash
git clone https://github.com/Wassbdr/condorium && cd condorium
uv venv -p 3.11 && uv pip install -e ".[ui]"
.venv/bin/panel demo        # offline replay of two recorded runs, no API key required
.venv/bin/panel ui          # local Gradio app on http://localhost:7860 (Replay, Live, Compare)
```

## Held-out benchmark: frozen committee v4

Evaluated on **44 held-out pairs** (30 synthetic technical proposals, 14 ICLR peer-review pairs) across seeds `0, 1, 2` via `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` (multi-LLM jury adds Laguna XS 2.1 and Kimi K3.1 Pro). Only the ground-truth weaker entry is padded for verbosity or rewritten enthusiastically to test sycophancy ([full 12-column table and per-seed diagnostics](benchmarks/results.md)):

<!-- pairwise:start -->
| Method | Accuracy [95% CI] | ICLR | Position flip | Tone flip | Tokens / decision |
|---|---:|---:|---:|---:|---:|
| **Condorium committee (v4)** | **79% [71%, 86%]** | 79% | **0%** | 30% | **2,703** |
| ChatEval | 63% [55%, 71%] | 74% | 42% | 53% | 3,680 |
| Single judge (same budget) | 49% [38%, 60%] | 71% | 37% | 23% | 3,063 |
| Multi-LLM jury | 48% [39%, 59%] | 82% | 42% | 57% | 3,058 |
| Single judge (1 call) | 48% [39%, 58%] | 68% | 38% | 20% | 686 |
<!-- pairwise:end -->

Canonical content hashing orders every pair before prompting and maps verdicts back to caller order, guaranteeing **0% position-swap flip** while spending fewer tokens per decision than ChatEval (`2,703` vs `3,680`).

## How `panel compare` works

```mermaid
flowchart LR
    input([Two proposals + YAML rubric]) --> canonical[Canonical content order]
    canonical --> brief[Extract hard requirements]
    brief --> review[Three blind role reviews]
    review --> check[Verify verbatim quotes & numeric bounds]
    check --> veto{Two-role hard veto?}
    veto -->|Yes| verdict
    veto -->|No| vote{Split vote?}
    vote -->|Yes| debate[One targeted debate] --> verdict([Verdict in caller order])
    vote -->|No| verdict
```

See the [`panel compare` tutorial](docs/tutorial.md) for custom YAML rubrics, batch JSONL runs and offline cache replay.

## Anti-sycophancy rules enforced in Python (not in prompts)

Implemented in [`evaluation.py::_normalize`](src/condorium/graph/evaluation.py), [`compare.py`](src/condorium/compare.py) and synthesis/debate nodes, verified offline by `tests/test_committee_rules.py`:

| Typical LLM-judge failure | Rule enforced in orchestrator code |
|---|---|
| Unbounded flattery ("10/10 genius!") | **Believer** round-2 score is capped at `median(others' blind scores) + 3` |
| Hallucinated citations ("studies show...") | **Scientist** references are matched against arXiv / Semantic Scholar / web URLs retrieved in-run; unverified citations are stripped |
| Penalising novel topics with no papers | A `neutral` scientific verdict forces `score: null`, excluded from medians and rankings |
| Vague dismissal ("it already exists") | Every **Skeptic** doubt must pair with a concrete falsifiable test; excess doubts are deleted |
| Averaging away the real trade-off | Synthesis **never averages**: it lists explicit disagreements, triggering a 2-agent, 1-round debate when the score gap is `>= 3` |
| Fabricated proposal quotes in `compare` | Quotes and numeric requirement violations are checked against source text; ungrounded claims are dropped |

## Recorded walkthrough (`panel demo`)

<!-- verdict:start -->
From [`01-transit-copilot.json`](fixtures/demo/01-transit-copilot.json): *Transit Copilot*, a phone app watching live city bus/tram feeds to reroute commuters before official delay alerts.

1. **Round 1 (blind):** judge `7`, believer `8`, scientist_eval `6`, skeptic `5`, investor `6`, strategist `7`, jury `7`.
2. **Believer cap:** `median(others' blind scores) + 3 = 9.5`; round-2 score `7` stays within the cap.
3. **Round 2 (deliberation):** believer `8 -> 7`, skeptic `5 -> 6`, each with a logged justification.
4. **Verdict `GO`:** feasible in 24h on public GTFS-RT feeds; upside hinges on one unmeasured quantity: lead time over official alerts.
5. **Surfaced disagreement (no average):** *size of the lead-time advantage* (believer: strong commuter wedge if lead time holds; skeptic: may be 90 seconds of noise).
6. **Next concrete action:** log 24h of live vehicle positions against official alerts and measure median lead time before writing app code.
<!-- verdict:end -->

## CLI & LangGraph pipeline

Works with any LiteLLM provider (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `NVIDIA_NIM_API_KEY`, or local `ollama/llama3`; add `--lang fr` for French prompts):

```bash
panel compare prop_a.md prop_b.md --rubric benchmarks/rubrics/proposal.yaml
panel eval "an app that ..." --mode hackathon --constraints "24h, team of 3"
panel tournament --sources hackathon,scientist,historian --context ctx.md --top 3
panel show <id>        # terminal replay       panel report <id>   # standalone HTML
panel coach            # proposes auditable prompt diffs (>= 3 concordant error cases) for human approval
```

`StateGraph` execution (`Cohort -> Pre-filter -> Intake -> Blind Round 1 -> Round 2 -> Synthesis -> Optional 2-agent Debate -> Clerk`) uses native LangGraph fan-out/fan-in, `interrupt()` for human gates, and SQLite checkpointing so interrupted tournaments resume without re-billing completed calls. Drop a Markdown rubric into [`agents/community/`](agents/community/SCHEMA.md) to add a custom role with zero Python changes, or test historical pitches in [`examples/`](examples/airbnb-2008.md).

## Known limitations

- **Lexical anti-leak filter:** explicit prize mentions are stripped, whereas paraphrased victory clues survive (documented by a strict `xfail` test in `tests/test_bench_antileak.py`).
- **ICLR cache redistribution:** only synthetic pairwise cases replay offline from a clean clone; ICLR paper texts are fetched on demand (`benchmarks/data/README.md`) to respect upstream licensing, and the multi-LLM jury slightly leads `v4` on the 14-pair ICLR point estimate (`82%` vs `79%`, overlapping CIs).
- **Replay demo:** `showcase/demo.gif` replays recorded fixture runs; use `panel ui` (Live/Compare tabs) or `panel compare` / `panel eval` for live inference.

## Contributing & license

See [CONTRIBUTING.md](CONTRIBUTING.md). Offline test suite runs without API keys or network access (`pytest -q`). MIT License, Copyright Wassim Badraoui.

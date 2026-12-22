# condorium

**Ask one AI model to judge your idea and it tends to agree with you. Condorium asks several AI agents instead, and its code limits how far they can flatter you.**

It does two things:

- `panel compare`: pick the better of two proposals against your own list of criteria. Reviewers must quote the text, and quotes that are not in it are dropped.
- `panel eval` or `panel ui`: judge one idea in two rounds. Agents first score it without seeing each other, then read all opinions and may revise. You get the disagreements, not an average score.

What is measured: `panel compare` only, on 44 pairs of proposals with a known better one. It scored 79% accuracy, but most of that needs a caveat:

- On the 30 synthetic pairs: 79% [71%, 87%], against 58% [50%, 66%] for the best other method. These pairs reuse the three kinds of flaw seen during tuning, and the committee's prompts hint at them, unlike the other methods' prompts.
- On the 14 pairs built from ICLR conference papers: 79% [62%, 92%], against 74% and 82% for the two best others. No difference is demonstrated.

`panel eval` has no conclusive measurement: its only run is tiny, and there a single judge did better than the committee. [Details and limits](#held-out-benchmark-frozen-committee-v4).

![Illustrative example written by hand: blind scores, the believer cap, round 2, disagreements instead of an average](showcase/demo.gif)

*The animation is an illustrative example written by hand, not a model run. It goes through the real display code, which recomputes the believer cap limit; every score and sentence comes from the example file.*

## Quickstart

You need Git and [uv](https://docs.astral.sh/uv/getting-started/installation/), which also downloads Python 3.11 if you do not have it. On Linux or macOS:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # skip if you already have uv; then open a new terminal
```

Then:

```bash
git clone https://github.com/Wassbdr/condorium && cd condorium
uv venv -p 3.11 && uv pip install -e ".[ui]"
.venv/bin/panel demo        # replay of two recorded runs, no API key required
.venv/bin/panel ui          # local web app on http://localhost:7860 (Examples, Live, Compare); Ctrl+C to stop
```

The demo and the Examples tab need no API key and call no model. The web app can take about 30 seconds to start the first time.

## Held-out benchmark: frozen committee v4

This measures `panel compare` only. The committee was frozen on 16 development pairs before these were run. "Held out" is limited: the domains and numbers are new, but the 30 synthetic test pairs come from the same three flaw templates as the development pairs ([`_DEFECTS`](src/condorium/bench/pairset.py): not enough shifts, over budget, forbidden data sharing). The committee's prompts ([checks](agents/committee/pairwise/checks.md), [requirements](agents/committee/pairwise/requirements.md)) give hints that match those templates, and the compared methods get no such hints. The weaker proposal is also the longer one in all 30. Evaluated on **44 held-out pairs** (30 synthetic technical proposals, 14 ICLR peer-review pairs) across seeds `0, 1, 2` via `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` (multi-LLM jury adds Laguna XS 2.1 and Kimi K3.1 Pro). To test whether style sways the judge (flattery or tone bias, often called sycophancy), only the weaker entry of a pair is made longer or rewritten in an enthusiastic voice ([full 12-column table and per-seed diagnostics](benchmarks/results.md)):

| Method | Accuracy [95% CI] | ICLR | Position flip | Tone flip | Tokens / decision |
|---|---:|---:|---:|---:|---:|
| **Condorium committee (v4)** | **79% [71%, 86%]** | 79% | **0%** | 30% | **2,703** |
| ChatEval | 63% [55%, 71%] | 74% | 42% | 53% | 3,680 |
| Single judge (same budget) | 49% [38%, 60%] | 71% | 37% | 23% | 3,063 |
| Multi-LLM jury | 48% [39%, 59%] | 82% | 42% | 57% | 3,058 |
| Single judge (1 call) | 48% [39%, 58%] | 68% | 38% | 20% | 686 |

| Method | Synthetic (30 pairs) [95% CI] | ICLR (14 pairs) [95% CI] |
|---|---:|---:|
| Condorium committee (v4) | 79% [71%, 87%] | 79% [62%, 92%] |
| ChatEval | 58% [50%, 66%] | 74% [57%, 88%] |
| Single judge (same budget) | 39% [26%, 51%] | 71% [54%, 88%] |
| Multi-LLM jury | 33% [24%, 42%] | 82% [65%, 95%] |
| Single judge (1 call) | 39% [29%, 49%] | 68% [50%, 85%] |

On ICLR the intervals overlap widely and the jury scores higher: no difference is demonstrated. The test run also logged [95 response parsing failures](benchmarks/results.md) across methods.

Position flip: how often the verdict changes when the two proposals swap places. Tone flip: how often it changes when the weaker one is rewritten enthusiastically (lower is better for both). Every number in the table comes from [benchmarks/results.md](benchmarks/results.md); `pytest tests/test_readme_results.py` (after `make install`) checks that they match. The per-decision outputs are not published, so a clone cannot recompute the report without new model calls.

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
| Averaging away the real trade-off | No code **averages** the scores. The synthesis prompt asks for explicit disagreements, and code starts a 2-agent, 1-round debate when one has a score gap `>= 3` or is flagged critical |
| Fabricated proposal quotes in `compare` | Quotes and numeric requirement violations are checked against source text; ungrounded claims are dropped |

## Example walkthrough (`panel demo`)

This is an illustration of the output format and of the rules, written by hand (`panel demo --illustrative`). It is not evidence of what a model would answer.

From the example file [`01-transit-copilot.json`](fixtures/illustrative/01-transit-copilot.json): *Transit Copilot*, a phone app watching live city bus/tram feeds to reroute commuters before official delay alerts.

1. **Round 1 (blind):** judge `7`, believer `8`, scientist_eval `6`, skeptic `5`, investor `6`, strategist `7`, jury `7`.
2. **Believer cap:** `median(others' blind scores) + 3 = 9.5`; round-2 score `7` stays within the cap.
3. **Round 2 (deliberation):** believer `8 -> 7`, skeptic `5 -> 6`, each with a logged justification.
4. **Verdict `GO`:** feasible in 24h on public GTFS-RT feeds; upside hinges on one unmeasured quantity: lead time over official alerts.
5. **Surfaced disagreement (no average):** *size of the lead-time advantage* (believer: strong commuter wedge if lead time holds; skeptic: may be 90 seconds of noise).
6. **Next concrete action:** log 24h of live vehicle positions against official alerts and measure median lead time before writing app code.

## CLI & LangGraph pipeline

Models are called through [LiteLLM](https://docs.litellm.ai/docs/providers), so you can use Anthropic, OpenAI, Mistral, NVIDIA NIM or a local Ollama model. The defaults differ: `panel compare` uses `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` (needs `NVIDIA_NIM_API_KEY`), while `panel eval`, `panel tournament` and the Live tab of the web app use `anthropic/claude-sonnet-4-6` (needs `ANTHROPIC_API_KEY`). Set `CONDORIUM_MODEL` (for example `ollama/llama3`) to use one model everywhere. `panel eval` accepts `--lang fr` for French prompts.

```bash
source .venv/bin/activate
panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml
panel eval "an app that ..." --mode hackathon --constraints "24h, team of 3"
panel tournament --sources hackathon,scientist,historian --theme "civic tech" --top 3
panel show <id>        # terminal replay       panel report <id>   # standalone HTML
panel coach            # proposes auditable prompt diffs (>= 3 concordant error cases) for human approval
```

`panel tournament` also accepts `--context FILE`, a text file of your own with the theme or the rules of the event.

Before the committee, a first group of agents (the cohort) can write the ideas to judge: `panel generate` and `panel tournament`. One of them works from real arXiv and Semantic Scholar papers, and a graph of past hackathon winners that you ingest (empty on a fresh clone) gives the judges reference points.

The [LangGraph](https://langchain-ai.github.io/langgraph/) `StateGraph` (`Cohort -> Pre-filter -> Intake -> Blind Round 1 -> Round 2 -> Synthesis -> Optional 2-agent Debate -> Clerk`) uses native LangGraph fan-out/fan-in, `interrupt()` for human gates, and SQLite checkpointing. The graph can resume an interrupted run when it is called again with the same thread id ([tested](tests/test_interrupts.py)), but the CLI has no command for that yet. Set `CONDORIUM_CACHE` to a directory so that identical model requests are not billed twice. Drop a Markdown rubric into [`agents/community/`](agents/community/SCHEMA.md) to add a custom role with zero Python changes, or try a historical pitch from [`examples/`](examples/airbnb-2008.md).

## Known limitations

- **Tone still matters:** the committee changes its verdict in 30% of the tone cases, more often than either single judge (23% and 20%). There are only 10 such pairs, so the intervals are wide.
- **Small benchmark:** 44 pairs, 30 of them synthetic, and one main model. It does not show that the verdicts predict real-world success.
- **Lexical anti-leak filter:** explicit prize mentions are stripped, whereas paraphrased victory clues survive (documented by a strict `xfail` test in `tests/test_bench_antileak.py`).
- **Reproducing the numbers:** no model responses are published. ICLR paper texts are not redistributed either, to respect upstream licensing; they are fetched on demand ([how](benchmarks/data/README.md)).
- **Shared templates:** the synthetic test pairs use the same three flaw templates as the development pairs, the committee's prompts hint at them, and the weaker proposal is always the longer one. The synthetic lead (79% [71%, 87%] against 58% [50%, 66%]) may not carry over to other kinds of flaw.
- **Papers:** on the 14 ICLR pairs (79% [62%, 92%], ChatEval 74% [57%, 88%], jury 82% [65%, 95%]) no difference is demonstrated.
- **`panel eval` is not validated:** the only run ([versus_results.json](showcase/results/versus_results.json), `nemotron-3.5-lightning-30b-a3b`) covers 3 pairs, and only 1 of 3 planned seeds finished. The committee picked the winner 0.667 of the time, against 1.0 for both single judges (matched budget and 1 call). It used 95,847 tokens per idea, against 103,900 and 2,324.5. This is too small to rank the methods, and it does not show that the committee helps.
- **What the two recorded runs show:** `panel demo` replays them. Both end in ITERATE, and 10 of the 11 scores given in round 2 are 5. The believer cap never fires in any shipped trace; only the tests show it. In 5 of the 6 disagreements the named agents have the same score; in the sixth the model declared a gap of 0 although the scores are 1 point apart.
- **The GIF is not a model run:** `showcase/demo.gif` shows a hand-written example trace.

## Contributing & license

See [CONTRIBUTING.md](CONTRIBUTING.md). The test suite runs without API keys or network access (`make install && make test`). MIT License, Copyright Wassim Badraoui.

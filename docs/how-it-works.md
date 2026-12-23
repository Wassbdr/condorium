# How it works

Condorium has two modes. In both, the important rules are in Python code, not only in the prompts.

## `panel compare`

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

See the [`panel compare` tutorial](tutorial.md) for custom YAML rubrics, batch JSONL runs and offline cache replay.

The two texts are sorted by a hash of their content before any prompt, and the verdict is mapped back to your order. Swapping A and B therefore sends the same requests to the model, which [a test](../tests/test_swap.py) checks. The winner can still differ if the model answers the same request differently. This is a property of the protocol, not a proof that the model has no bias.

`panel rank` runs this comparison on every pair. It adds no judgement of its own.

## `panel eval`: rules enforced in Python, not in prompts

Implemented in [`evaluation.py::_normalize`](../src/condorium/graph/evaluation.py), [`compare.py`](../src/condorium/compare.py) and synthesis/debate nodes, verified offline by `tests/test_committee_rules.py`:

| Typical LLM-judge failure | Rule enforced in orchestrator code |
|---|---|
| Unbounded flattery ("10/10 genius!") | **Believer** round-2 score is capped at `median(others' blind scores) + 3` |
| Hallucinated citations ("studies show...") | **Scientist** references are matched against arXiv / Semantic Scholar / web URLs retrieved in-run; unverified citations are stripped |
| Penalising novel topics with no papers | A `neutral` scientific verdict forces `score: null`, excluded from medians and rankings |
| Vague dismissal ("it already exists") | Every **Skeptic** doubt must pair with a concrete falsifiable test; excess doubts are deleted |
| Averaging away the real trade-off | No code **averages** the scores. The synthesis prompt asks for explicit disagreements, and code starts a 2-agent, 1-round debate when one has a score gap `>= 3` or is flagged critical |
| Fabricated proposal quotes in `compare` | Quotes must be in the source text, or they are dropped. For a limit in numbers, the code makes the comparison; when the reviewer computed the number (a total, for example), the quote is checked but the number is not, and the output says so |

## Example of the format

This is an illustration of the output format and of the rules, written by hand (`panel demo --illustrative`). It is not evidence of what a model would answer.

From the example file [`01-transit-copilot.json`](../fixtures/illustrative/01-transit-copilot.json): *Transit Copilot*, a phone app watching live city bus/tram feeds to reroute commuters before official delay alerts.

1. **Round 1 (blind):** judge `7`, believer `8`, scientist_eval `6`, skeptic `5`, investor `6`, strategist `7`, jury `7`.
2. **Believer cap:** `median(others' blind scores) + 3 = 9.5`; round-2 score `7` stays within the cap.
3. **Round 2 (deliberation):** believer `8 -> 7`, skeptic `5 -> 6`, each with a logged justification.
4. **Verdict `GO`:** feasible in 24h on public GTFS-RT feeds; upside hinges on one unmeasured quantity: lead time over official alerts.
5. **Surfaced disagreement (no average):** *size of the lead-time advantage* (believer: strong commuter wedge if lead time holds; skeptic: may be 90 seconds of noise).
6. **Next concrete action:** log 24h of live vehicle positions against official alerts and measure median lead time before writing app code.

## Commands and pipeline

Models are called through [LiteLLM](https://docs.litellm.ai/docs/providers), so you can use Anthropic, OpenAI, Mistral, NVIDIA NIM or a local Ollama model. Every command and the web app default to `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` (needs `NVIDIA_NIM_API_KEY`). Set `CONDORIUM_MODEL` (for example `ollama/llama3`) to use another one. `panel eval` accepts `--lang fr` for French prompts.

```bash
panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml
panel eval "an app that ..." --mode hackathon --constraints "24h, team of 3"
panel tournament --sources hackathon,scientist,historian --theme "civic tech" --top 3
panel show <id>        # terminal replay       panel report <id>   # standalone HTML, report extra
panel coach            # proposes auditable prompt diffs (>= 3 concordant error cases) for human approval
```

`panel tournament` also accepts `--context FILE`, a text file of your own with the theme or the rules of the event.

Before the committee, a first group of agents (the cohort) can write the ideas to judge: `panel generate` and `panel tournament`. One of them works from real arXiv and Semantic Scholar papers, and a graph of past hackathon winners that you ingest (empty on a fresh clone) gives the judges reference points.

The [LangGraph](https://langchain-ai.github.io/langgraph/) `StateGraph` (`Cohort -> Pre-filter -> Intake -> Blind Round 1 -> Round 2 -> Synthesis -> Optional 2-agent Debate -> Clerk`) uses native LangGraph fan-out/fan-in, `interrupt()` for human gates, and SQLite checkpointing. The graph can resume an interrupted run when it is called again with the same thread id ([tested](../tests/test_interrupts.py)), but the CLI has no command for that yet. Set `CONDORIUM_CACHE` to a directory so that identical model requests are not billed twice. Drop a Markdown rubric into [`agents/community/`](../agents/community/SCHEMA.md) to add a custom role with zero Python changes, or try a historical pitch from [`examples/`](../examples/airbnb-2008.md).

See [architecture](architecture.md) for the graph, the invariants and the files.

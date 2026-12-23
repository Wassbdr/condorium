# condorium

**Choose between written proposals with your own criteria, and check every reason in the text.**

You have two or more proposals (project pitches, bids, design documents) and a list of what matters to you. Condorium has several AI reviewers read them, without seeing each other. Each one must quote the proposal it judges, and the code drops any quote that is not in the text. You get a winner, the votes and the quotes. The decision stays yours.

For a quick opinion, one call to one model is enough and costs about a quarter of the tokens. For hundreds of items, take [pairsort](https://github.com/ericflo/pairsort). [More cases](#when-to-use-something-else).

This is what `panel compare` prints. It is a real run on [two short examples](examples/pilot-a.md), with a 3B model on a laptop CPU ([replies](showcase/results/local_compare.json)):

```text
Winner: Proposal A (only 1 of 3 reviewers gave a usable vote)
Debate: no

Blind votes
  judge: abstain
  skeptic: a
    Proposal B: "skip baseline measurements to give staff more time for deployment"
  scientist: abstain

Scores out of 5, Proposal A/Proposal B, by judge, skeptic, scientist
  feasibility: -, 5/1, 5/1
  measurement: -, 3/2, 5/1

Model calls: 3, tokens: 1,276
```

The result is weak, and the first line says so: two reviewers out of three did not quote the text exactly, so their votes do not count.

## Try it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. Tested on Linux only.

```bash
uv tool install "condorium[ui] @ git+https://github.com/Wassbdr/condorium"
panel demo      # replays two recorded runs: no API key, no model call
panel ui        # local web app on http://localhost:7860, with the same runs
```

It takes about 700 MB of disk, or 350 MB without `[ui]`. `panel report` and `panel dashboard` draw charts with plotly: add the `report` extra for them (`condorium[ui,report]`).

## Use it on your proposals

**1. Write what matters.** Save this as `rubric.yaml` and change the criteria:

```yaml
name: Office energy pilot
criteria:
  - name: feasibility
    description: Check whether the team can run the pilot with its equipment and staff.
  - name: measurement
    description: Look for a baseline and a measurable outcome before wider rollout.
```

**2. Choose a model.** Any [LiteLLM provider](https://docs.litellm.ai/docs/providers) works. Your texts are sent to it.

```bash
# one of these
export NVIDIA_NIM_API_KEY=...             # default model; create the key on https://build.nvidia.com
export CONDORIUM_MODEL=openai/MODEL_NAME OPENAI_API_KEY=...
export CONDORIUM_MODEL=ollama/llama3      # local model: no key, no text sent to a provider
export CONDORIUM_LLM_TIMEOUT=600          # with a local model: seconds allowed per call
```

A local model on a CPU is slow, and the default limit is 90 seconds per call. The run at the top of this page (llama.cpp) had the limit at 600 and took 84 seconds in all.

**3. Compare.** Files or quoted text both work.

```bash
panel compare a.md b.md --rubric rubric.yaml --estimate         # calls and tokens, sends nothing
panel compare a.md b.md --rubric rubric.yaml
panel rank a.md b.md c.md --rubric rubric.yaml --max-calls 40   # every pair, then a ranking
```

Is there a hard limit, such as a maximum cost? Give it with `--brief "The pilot must cost no more than 5,000 USD."`. The code then compares the numbers itself, and a proposal over the limit loses when two reviewers report it. Without `--brief`, limits are read only from an opening paragraph that both texts share.

The [tutorial](docs/tutorial.md) covers batches, JSON output, the Python API, the local model setup and the limit on calls.

## The second mode: criticise one idea

`panel eval "your idea"` has reviewers score a single idea in two rounds, and shows where they disagree. `panel demo` replays the runs below.

![Replay of a recorded run of panel eval: blind scores, the believer cap, round 2, disagreements instead of an average](showcase/demo.gif)

*A real run of `panel eval`, recorded on 2026-12-22 with `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b`. No model is called during the replay. [What this run shows, and does not](#known-limitations).*

## When to use something else

- **You have hundreds of items to sort at low cost:** [pairsort](https://github.com/ericflo/pairsort) picks the useful pairs and gives a probability for each item.
- **You test the answers of an LLM application in a CI:** [DeepEval](https://github.com/confident-ai/deepeval) or [promptfoo](https://github.com/promptfoo/promptfoo).
- **You have an open question for models of several providers:** [the-llm-council](https://github.com/sherifkozman/the-llm-council).
- **A quick opinion is enough:** one call to one model costs about a quarter of the tokens (686 against 2,703 per decision, below).

Condorium has not been measured against these tools. The benchmark below compares it to other ways of judging, written in this repository: a single judge, a jury of models and ChatEval.

## Held-out benchmark: frozen committee v4

This measures `panel compare` only, on 44 pairs of proposals with a known better one, seeds `0, 1, 2`, with `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` (the jury adds Laguna XS 2.1 and Kimi K3.1 Pro). The committee was frozen on 16 development pairs first.

**How v4 was reached.** On a first set of pairs the committee (76.6%) was close to the jury (73.4%). The set was then replaced, and on the new one the same committee fell to 31%. Three rewrites later, v4 reached 75% on the development pairs, and only then ran on the pairs below ([every step](benchmarks/iterations.yaml)). Since that run, the code also drops quotes of three letters or fewer; the benchmark was not run again.

**Read the two kinds of pairs apart.** The lead comes from the 30 synthetic pairs, and they favour the committee: they reuse the three flaw templates of the development pairs ([`_DEFECTS`](src/condorium/bench/pairset.py)), and the committee's prompts ([checks](agents/committee/pairwise/checks.md), [requirements](agents/committee/pairwise/requirements.md)) hint at those flaws, unlike the other methods' prompts. The weaker proposal is also the longer one in all 30. On the 14 pairs built from ICLR papers, no difference is demonstrated and the jury scores higher.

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

Position flip: how often the verdict changes when the two proposals swap places. The committee's 0% is a property of the protocol, which sorts the two texts by content before asking: both orders send the same requests, and the benchmark replays the same replies. Tone flip: how often it changes when the weaker one is rewritten enthusiastically. Lower is better for both.

Every number comes from [benchmarks/results.md](benchmarks/results.md), and [a test](tests/test_readme_results.py) checks that they match. The run logged 95 replies that could not be parsed, across all methods; the published files do not split them by method. An unreadable ballot counts toward the majority needed in the jury, but not in the committee, where the majority is taken among the reviewers who voted. The per-decision outputs are not published, so a clone cannot recompute the report without new model calls.

## How it works

`panel compare`: three reviewers vote blind, each with quotes. The code checks the quotes and the numeric limits written in the brief. If two reviewers find that one proposal breaks a hard limit, and none is found for the other, it loses. If the votes are split, one short debate follows. `panel rank` repeats this for every pair: a win is 1 point, a tie 0.5, and cycles are reported.

`panel eval`: reviewers score one idea blind, read each other, then may revise. Code, not prompts, holds the rules against flattery: the enthusiastic reviewer (the believer) cannot score above the others' blind median plus 3 in round 2, a doubt without a test is deleted, and a reference that was not retrieved during the run is removed. No average is computed.

[How it works](docs/how-it-works.md) has the diagrams, all the rules, idea generation, tournaments and the other commands.

## Known limitations

- **The two recorded runs separate ideas poorly.** Both end in ITERATE, and 10 of the 11 scores given in round 2 are 5. The believer cap never fires in any shipped trace; only the tests show it. In 5 of the 6 disagreements the named agents have the same score. In the sixth, the model declared a gap of 0 although the scores are 1 point apart.
- **`panel eval` is not validated.** Its only benchmark ([results](showcase/results/versus_results.json), `nemotron-3.5-lightning-30b-a3b`) covers 3 pairs, and 1 of 3 planned seeds finished. The committee picked the winner 0.667 of the time, against 1.0 for both single judges (same budget and 1 call). It used 95,847 tokens per idea, against 103,900 and 2,324.5. This is too small to rank the methods, and it does not show that the committee helps.
- **`panel rank` is not measured.** Only the comparison of two proposals is.
- **Small benchmark.** 44 pairs, 30 of them synthetic, one main model. The synthetic lead may not carry over to other kinds of flaw, and nothing shows that the verdicts predict real success.
- **Tone still matters.** The committee changes its verdict in 30% of the tone cases, more often than either single judge (23% and 20%). There are only 10 such pairs, so the intervals are wide.
- **Small local models often fail to quote.** They then abstain, as in the output above.
- **No weights in a rubric.** Each reviewer gives one overall preference. Say in the description what matters most.
- **Lexical anti-leak filter.** In the winner benchmark, explicit prize mentions are removed but paraphrased clues survive (a strict `xfail` test in `tests/test_bench_antileak.py` records it).
- **ICLR texts are not redistributed.** They are [fetched on demand](benchmarks/data/README.md).

## Contributing and license

The tests need no key and no network: `make install && make test`. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [changelog](CHANGELOG.md). MIT License, Copyright Wassim Badraoui.

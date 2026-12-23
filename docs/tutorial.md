# Compare your own proposals

Install the `panel` command:

```sh
uv tool install "condorium[ui] @ git+https://github.com/Wassbdr/condorium"
```

The examples below use files from the repository. Clone it to run them as
written, or use your own files.

## Write a rubric

Give your rubric a name and list the criteria that should separate a stronger
proposal from a weaker one. Each criterion needs a unique name and a one-line
description. Write descriptions that point to something a reviewer can find
in the proposal.

Criteria have no `weight`. Each reviewer gives one overall preference for A or
B, so there is no sum that a weight could change. Say in the description what
matters most, for example `The budget limit matters more than any other point`.

See [the pilot rubric](../examples/pilot-rubric.yaml) for a
worked example. JSON files use the same fields.

## Compare two items

For the default NVIDIA NIM model, set `NVIDIA_NIM_API_KEY` in your environment.
For another provider, set its key (for example, `OPENAI_API_KEY`) and pass its
LiteLLM model ID with `--model` or set `CONDORIUM_MODEL`.

```sh
export CONDORIUM_CACHE="$HOME/.cache/condorium"
panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml
```

You can also pass quoted inline text. Use `--text` when that text resembles
a path, such as a sentence that ends in `.md`, or a single word with a slash or
an extension. Files must be plain text: convert a PDF or a DOCX first. Omit `--rubric` to use
the default proposal rubric. To paste proposals and edit a rubric in a
browser, install the `ui` extra and open the Compare tab in `panel ui`.
Use `--brief 'The pilot must cost no more than $500.'` (or the optional shared
problem field in the Compare tab) to give both proposals the same constraints.

The winner is A, B, or a tie. Read the blind votes and their quotes to
see why reviewers preferred each item. Quotes that cannot be matched
against the cited item are removed. A reviewer without surviving evidence
abstains. If opposing reviewers go to debate, the debate votes are shown
separately. A short block gives the scores by criterion that each reviewer
gave to the two items. A verdict with a single usable reviewer says so, and
with none there is no verdict: the command fails. Use `--json` for the same decision and the token counts in a
machine-readable result.

## Run a batch

Put one object per line in `pairs.jsonl`. Each object has `a` and `b`
items, plus an optional string `id`. An item is inline text or an object
with `title` and `text` fields. A batch does not resolve filenames inside
those fields. The chosen rubric applies to every pair.

```json
{"id":"pilot-1","a":{"title":"Borrow","text":"Borrow existing monitors for a one-week pilot."},"b":"Buy monitors for all sites before measuring demand."}
{"id":"pilot-2","a":"Review battery life weekly.","b":"Replace all batteries daily."}
```

```sh
panel compare --batch pairs.jsonl --rubric examples/pilot-rubric.yaml --json
```

The command emits one JSON object per pair in input order. Without
`--json`, it prints the votes and evidence for each pair.

## Without a paid key: a local model

`ollama/NAME` uses Ollama, and `hosted_vllm/NAME` with `HOSTED_VLLM_API_BASE`
uses a server with an OpenAI-compatible address, such as llama.cpp or vLLM,
without a key. Only llama.cpp was tried here. (`openai/NAME` with `OPENAI_API_BASE` also
reaches such a server, but the client then wants `OPENAI_API_KEY` set to any
word.)

A small model on a CPU is slow. The three reviews are sent together and queue
up, so raise the time allowed per call (90 seconds by default) with
`CONDORIUM_LLM_TIMEOUT`. `CONDORIUM_RPM=0` turns off the pause between calls.

This was run here, with llama.cpp (build b13368) serving
[Ministral 3 3B](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512-GGUF)
(`Q4_K_M` file, 2.1 GB) on a busy 12-thread CPU, without a GPU:

```sh
llama-server -m Ministral-3-3B-Instruct-2512-Q4_K_M.gguf --alias ministral -c 8192 -np 1 -t 6 --host 127.0.0.1 --port 8089

# in another terminal
export HOSTED_VLLM_API_BASE=http://127.0.0.1:8089/v1
export CONDORIUM_LLM_TIMEOUT=600 CONDORIUM_RPM=0
panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml --model hosted_vllm/ministral
```

It took 84 seconds and printed this ([full replies](../showcase/results/local_compare.json); 198 seconds on a busier day,
with the same votes):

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

Read this as a weak result. A is the expected winner, but one vote out of three
decided it: the two other reviewers gave no usable answer. A vote counts only
when the reply is complete and quotes the text. Small models often fail at this.
Nothing here measures how often a local model is right.

With Ollama, the same comparison would be the command below. It was not tried
here.

```sh
ollama pull llama3
CONDORIUM_LLM_TIMEOUT=600 CONDORIUM_RPM=0 panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml --model ollama/llama3
```

`panel eval` takes the model from `CONDORIUM_MODEL` instead of `--model`, and
makes many more calls. It was not tried with a local model.

## Rank three or more

```sh
panel rank one.md two.md three.md --rubric examples/pilot-rubric.yaml
```

Every pair is compared by the same committee. A win is 1 point, a tie 0.5.
Equal points are shown as equal. If A beats B, B beats C and C beats A, the
cycle is reported. You get each duel with its votes and the checked quotes.

The number of duels grows fast: 3 proposals make 3 duels, 5 make 10, 10 make 45.
Before starting, the command prints the number of duels and the largest number
of model calls: 5 per duel, plus the reading of hard requirements. Retries of
failed calls come on top. `--max-calls N` stops at N calls sent, keeps the
finished duels and gives no ranking. With `CONDORIUM_CACHE` set, run the same
command again to continue: finished calls are not sent twice.

Only the comparison of two proposals has been benchmarked. This ranking has not.

## Use the Python API

```python
from condorium import Rubric, compare

rubric = Rubric.load("examples/pilot-rubric.yaml")
result = compare(
    {"title": "Borrow", "text": "Borrow existing monitors for a one-week pilot."},
    "Buy monitors for all sites before measuring demand.",
    rubric,
)
print(result.winner)
for review in result.initial:
    print(review.role, review.preferred, review.evidence)
```

`Rubric.from_dict(...)` validates an in-memory mapping. Use
`Rubric.from_yaml(...)` or `Rubric.from_json(...)` for serialized text.
See [the full script](../examples/compare_pilot.py) for an example using files.

## Replay without a key

A successful request writes the response, its usage, and a request hash
to the configured cache, not the request itself. Responses can quote your
items, so keep the cache private if it contains sensitive text.

Repeat the same command with the same rubric, item order, model, and cache
directory. Set `CONDORIUM_OFFLINE=1` to block live requests:

```sh
CONDORIUM_OFFLINE=1 panel compare examples/pilot-a.md examples/pilot-b.md --rubric examples/pilot-rubric.yaml
```

A miss means the directory has no response for at least one exact request.
Use the original cache and inputs, or turn off offline mode and record
the missing responses with a provider key.

# Changelog

## 0.2.0 (not released yet)

- Compare two proposals against a YAML or JSON rubric with `panel compare`, or read pairs from JSON Lines with `--batch`. The Python API and the web UI use the same comparison protocol.
- Cache model responses by request and replay them offline with their original token usage.
- Run the pairwise benchmark against a single judge, a jury, and ChatEval. The report includes accuracy, position, verbosity, tone, and token usage.
- Freeze pairwise committee protocol v4: order proposals by content, validate quoted evidence, and derive numeric violations from typed requirements in the shared brief. Publish the complete held-out benchmark with bootstrap intervals and matched verdict-change rates.
- Build a seeded evaluation set with synthetic proposals, ICLR pair identifiers, and held-out cases.
- Add `panel --version`.
- Add `CONDORIUM_LLM_TIMEOUT` for slow local models, and a tutorial section with a real local run without a paid key.
- Add `panel rank` to order three or more proposals by comparing every pair, with cycles reported. The ranking is not measured.
- Add `--max-calls` to `panel compare` and `panel rank`, and show the model calls and tokens of each comparison.
- Install with one `uv tool install` command. The README covers your own proposals first, says when to use another tool, and moves the internals to `docs/how-it-works.md`.
- Unknown evaluations, unreadable traces, absent input files and settings that are not numbers give a one-line error instead of a Python traceback. Remove the `panel population` placeholder, which did nothing.
- Mark an agent as revised when its score moves, whatever the model declares.
- The GIF, MP4 and poster show one of the recorded runs.
- `panel demo` replays two real recorded runs. The two hand-written examples moved to `panel demo --illustrative`. Only a trace with a `recorded` block is called recorded.
- Disagreements say "same score, different reasons" or how many points apart the agents are, recomputed from the round-2 scores, and flag a declared gap that does not match. The result of a targeted debate is shown in replays.
- `panel ui` listens on 127.0.0.1 by default (`--host` to change it).
- A missing key for a known provider is reported at once, before LiteLLM is imported and without any network access. Local and unknown providers, and cache replays, are never blocked.
- LiteLLM reads its bundled price list instead of downloading it (unless `LITELLM_LOCAL_MODEL_COST_MAP` is set).
- Strip more victory clues in the anti-leak filter: medal wording, "our victory", team rankings and non-dollar amounts.
- Fix the Docker build, which failed on the missing benchmark rubrics.
- Stop telling users that re-running `panel tournament` resumes it: each run gets a new id.
- Untitled texts get the same neutral title, so swapping two quoted texts, batch rows or web fields sends the same requests.
- A comparison where no reviewer gave a usable vote is an error, not a tie. A verdict from one reviewer says so. A mode without reviewers is refused.
- A text that is too long, a model that does not reply in time, a server that is down and an unreadable reply each give their own one-line error. A very long text is announced before it is sent.
- An argument that looks like a file must exist. PDF, DOCX and other binary files are refused.
- `panel coach` keeps every accepted diff when two of them change the same file.
- Every command defaults to the same model, the one of `panel compare`.
- `panel compare` prints the scores by criterion.
- Add `--estimate` to `panel compare` and `panel rank`: the number of calls and tokens, without sending anything.
- Two proposals with the same text are refused before any call. So are an unknown idea source and an unknown language.
- `panel tournament` prints which generator wrote each idea. It printed "?" for all of them.
- A quote of three letters or fewer no longer counts as evidence. When a reviewer computed the number that breaks a limit, the output says that it was not checked.
- The messages about a missing extra give a command that works, `panel history` prints whole identifiers, and a setting that is not a number is named.
- plotly moved to the `report` extra, which `panel report` and `panel dashboard` need.

## 0.1.0

- Evaluate one idea through blind review, deliberation, and a final verdict.
- Generate and rank ideas in a tournament or step through example traces with `panel demo`.

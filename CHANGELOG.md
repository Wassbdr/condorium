# Changelog

## Unreleased / 0.2.0

- Compare two proposals against a YAML or JSON rubric with `panel compare`, or read pairs from JSON Lines with `--batch`. The Python API and the web UI use the same comparison protocol.
- Cache model responses by request and replay them offline with their original token usage.
- Run the pairwise benchmark against a single judge, a jury, and ChatEval. The report includes accuracy, position, verbosity, tone, and token usage.
- Freeze pairwise committee protocol v4: order proposals by content, validate quoted evidence, and derive numeric violations from typed requirements in the shared brief. Publish the complete held-out benchmark with bootstrap intervals and matched verdict-change rates.
- Build a seeded evaluation set with synthetic proposals, ICLR pair identifiers, and held-out cases.
- Add `panel --version`.
- Label the bundled demo traces as hand-written examples; only traces recorded by `scripts/record_trace.py` are called recorded.
- `panel ui` listens on 127.0.0.1 by default (`--host` to change it).
- `panel eval` and `panel tournament` report a missing key in one line.
- Strip more victory clues in the anti-leak filter: medal wording, "our victory", team rankings and non-dollar amounts.
- Fix the Docker build, which failed on the missing benchmark rubrics.
- Stop telling users that re-running `panel tournament` resumes it: each run gets a new id.

## 0.1.0

- Evaluate one idea through blind review, deliberation, and a final verdict.
- Generate and rank ideas in a tournament or step through example traces with `panel demo`.

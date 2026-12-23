"""What a comparison would send, counted from the real prompts without calling a model."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .compare import _FOLDER, ROLES, _committee_input, _problem_brief
from .prompts import load_prompt
from .rubric import Item, Rubric

# most tokens a reply may take: a review (with checks when there are limits), a debate turn, the limits
REVIEW, REVIEW_WITH_CHECKS, DEBATE, EXTRACTION = 172, 480, 144, 240


@dataclass(frozen=True)
class Estimate:
    calls: tuple[int, int]
    tokens: tuple[int, int]

    def __str__(self) -> str:
        return (f"{self.calls[0]} to {self.calls[1]} model calls. About {self.tokens[0]:,} tokens to "
                f"send, and up to {self.tokens[1]:,} in all with a debate and the longest replies. "
                "Nothing was sent.")


def _tokens(*texts: str) -> int:
    return sum(map(len, texts)) // 4  # the rule of thumb llm.py uses when a provider gives no count


def estimate(pairs: Iterable[tuple[Item, Item]], rubric: Rubric, brief: str = "") -> Estimate:
    """From no split vote to a debate in every pair. Retries of failed calls are not counted."""
    def body(name: str) -> str:
        return load_prompt(f"{_FOLDER}/{name}.md").body

    low_calls = high_calls = low = high = 0
    briefs = set()
    for a, b in pairs:
        text = _committee_input(a, b, rubric.data(), brief)
        reviews = sum(_tokens(body(role), body("_contract"), text) for role in ROLES)
        limits = _problem_brief(a, b, brief)
        checks = len(ROLES) * (_tokens(body("checks")) + REVIEW_WITH_CHECKS) if limits else 0
        turn = _tokens(body("debate"), body("debate_input")) + 2 * DEBATE
        low_calls += len(ROLES)
        high_calls += len(ROLES) + 2
        low += reviews
        high += reviews + max(len(ROLES) * REVIEW, checks) + 2 * (turn + DEBATE)
        if limits:
            briefs.add(limits)
    for limits in briefs:  # read once each
        low_calls += 1
        high_calls += 1
        low += _tokens(body("requirements"), limits)
        high += _tokens(body("requirements"), limits) + EXTRACTION
    return Estimate((low_calls, high_calls), (low, high))

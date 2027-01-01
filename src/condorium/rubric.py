"""Items and rubrics: the types and the one validator, for the product and the benchmark."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Self, TypedDict

import yaml

from .config import BUNDLED_DIR, SETTINGS

Side = Literal["a", "b"]


class Item(TypedDict):
    """A proposal with a display title and its full text."""

    title: str
    text: str


class Criterion(TypedDict):
    """A named rubric criterion with a one-line description."""

    name: str
    description: str


class RubricData(TypedDict):
    """A validated rubric, as the comparison protocol reads it."""

    name: str
    criteria: list[Criterion]


def opposite(side: Side) -> Side:
    return "b" if side == "a" else "a"


def _mapping(value: object, keys: set[str], field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be a mapping")
    if missing := keys - value.keys():
        raise ValueError(f"{field}.{min(missing)} is required")
    if unknown := value.keys() - keys:
        raise ValueError(f"{field}.{min(map(str, unknown))} is not a supported field")
    return value


def _line(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip().splitlines()) != 1:
        raise ValueError(f"{field} must be a non-empty single line of text")
    return value.strip()


@dataclass(frozen=True)
class Rubric:
    """A comparison rubric with a name and named criteria."""

    name: str
    criteria: tuple[Criterion, ...]

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Self:
        """Validate a mapping with a name and a non-empty list of criteria."""
        root = _mapping(data, {"name", "criteria"}, "rubric")
        name = _line(root["name"], "rubric.name")
        rows = root["criteria"]
        if not isinstance(rows, list) or not rows:
            raise ValueError("rubric.criteria must be a non-empty list")
        criteria: list[Criterion] = []
        seen = set()
        for index, row in enumerate(rows):
            field = f"rubric.criteria[{index}]"
            if isinstance(row, Mapping) and "weight" in row:
                raise ValueError(f"{field}.weight is not supported: each reviewer gives one overall "
                                 "preference, so no calculation would use it. Say in the "
                                 "description what matters most.")
            entry = _mapping(row, {"name", "description"}, field)
            label = _line(entry["name"], f"{field}.name")
            if label.casefold() in seen:
                raise ValueError(f"{field}.name duplicates an earlier criterion")
            seen.add(label.casefold())
            criteria.append({"name": label,
                             "description": _line(entry["description"], f"{field}.description")})
        return cls(name, tuple(criteria))

    @classmethod
    def from_yaml(cls, text: str) -> Self:
        """Parse and validate YAML text."""
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            mark = exc.problem_mark if isinstance(exc, yaml.MarkedYAMLError) else None
            location = f" on line {mark.line + 1}" if mark else ""
            raise ValueError(f"Invalid rubric YAML{location}") from exc
        return cls.from_dict(data)

    @classmethod
    def from_json(cls, text: str) -> Self:
        """Parse and validate JSON text."""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid rubric JSON on line {exc.lineno}: {exc.msg}") from exc
        return cls.from_dict(data)

    @classmethod
    def load(cls, path: str | Path) -> Self:
        """Read a rubric file, using JSON for .json files and YAML otherwise."""
        path = Path(path).expanduser()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"Cannot read rubric {path}. Supply a readable UTF-8 rubric file.") from exc
        try:
            return cls.from_json(text) if path.suffix.lower() == ".json" else cls.from_yaml(text)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    @classmethod
    def default(cls) -> Self:
        """Load the bundled proposal rubric."""
        return cls.load(default_rubric_path())

    def data(self) -> RubricData:
        return {"name": self.name, "criteria": list(self.criteria)}


def default_rubric_path() -> Path:
    path = Path("benchmarks/rubrics/proposal.yaml")
    local = SETTINGS.root / path
    if local.is_file():
        return local
    checkout = Path(__file__).resolve().parents[2] / path
    return checkout if checkout.is_file() else BUNDLED_DIR / "rubrics/proposal.yaml"

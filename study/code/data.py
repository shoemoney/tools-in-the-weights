"""Samples and tasks. Training conversations keep the old recipe's `Sample` format and loaders; a `Task` adds
what execution scoring needs (the notes to pre-load and the reference command lines)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tinker_cookbook.recipes.trained_tools.data import (  # noqa: F401  (re-exported for the other modules)
    MODEL_NAME,
    RawMessage,
    Sample,
    ToolsDataset,
    ToolsDatasetBuilder,
    generation_prompt,
    load_samples,
    load_splits,
    render_sample,
)


@dataclass
class Task:
    """One request, judged by running what the model writes.

    ``reference``: acceptable command lines for the first call; ``[]`` means the right move is to answer
    with no call. ``then``: acceptable lines for a second call (after the first call's result, and after
    ``followup`` when that second user turn exists); empty means no second call is scored.
    ``then_answer``: after the first result the right move is a plain statement, not another call.
    """

    id: str
    request: str
    setup: list[str] = field(default_factory=list)
    reference: list[str] = field(default_factory=list)
    then: list[str] = field(default_factory=list)
    followup: str | None = None
    then_answer: bool = False
    kind: str = ""
    intent: str = ""

    @property
    def tool_needed(self) -> bool:
        return bool(self.reference)

    @property
    def steps(self) -> int:
        """How many calls a fully right run makes."""
        return 0 if not self.reference else 2 if self.then else 1

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_row(cls, row: dict[str, object]) -> Task:
        return cls(
            id=str(row["id"]),
            request=str(row["request"]),
            setup=list(row.get("setup") or []),  # type: ignore[call-overload]
            reference=list(row.get("reference") or []),  # type: ignore[call-overload]
            then=list(row.get("then") or []),  # type: ignore[call-overload]
            followup=row.get("followup") or None,  # type: ignore[arg-type]
            then_answer=bool(row.get("then_answer", False)),
            kind=str(row.get("kind", "")),
            intent=str(row.get("intent", "")),
        )


def tasks_path(split_file: Path) -> Path:
    """Sidecar with each conversation's task: ``valid.jsonl`` pairs with ``valid.tasks.jsonl``."""
    return split_file.with_name(split_file.stem + ".tasks.jsonl")


def load_tasks(path: Path) -> list[Task]:
    """Tasks from a blind test file (one JSON object per line: id, request, setup, reference, then) or from
    a generated split (its sidecar ``.tasks.jsonl`` is read instead)."""
    path = Path(path)
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{path}: no tasks")
    first = json.loads(lines[0])
    if "messages" in first:
        side = tasks_path(path)
        if not side.exists():
            raise FileNotFoundError(f"{path} is a conversation file; its tasks are expected in {side}")
        return load_tasks(side)
    tasks = [Task.from_row(json.loads(line)) for line in lines]
    if len({t.id for t in tasks}) != len(tasks):
        raise ValueError(f"{path}: duplicate task ids")
    return tasks


def split_files(files: str | list[str]) -> list[str]:
    """``a,b,c`` (or a list) as separate file names."""
    parts = files.split(",") if isinstance(files, str) else files
    return [f.strip() for f in parts if f and f.strip()]


def load_base(data_path: str, base_train: str = "", base_valid: str = "") -> dict[str, list[Sample]]:
    """Round one's splits, with its train and/or valid file replaced (the repaired copies): checked like load_splits
    (valid conversations, and no request shared between the splits)."""
    splits = load_splits(data_path)
    for name, file in (("train", base_train), ("valid", base_valid)):
        if file:
            splits[name] = load_samples(Path(file))
    for left, right in (("train", "valid"), ("train", "test"), ("valid", "test")):
        if {r.request() for r in splits[left]} & {r.request() for r in splits[right]}:
            raise ValueError(f"Splits share a request: {left}, {right}")
    return splits


def load_extra(train_files: str | list[str], valid_files: str | list[str], splits: dict[str, list[Sample]]) -> dict[str, list[Sample]]:
    """The supplements' files (one or several of each), checked like the round-one splits: valid conversations, no
    repeated ids and no request shared with any round-one split or between supplement files."""
    extra: dict[str, list[Sample]] = {"train": [], "valid": []}
    for name, files in (("train", train_files), ("valid", valid_files)):
        for f in split_files(files):
            extra[name] += load_samples(Path(f))
    if not extra["train"]:
        raise ValueError("no supplement train file")
    ids = {r.id for rows in splits.values() for r in rows}
    seen: set[str] = set()
    for name, rows in extra.items():
        mine = {r.id for r in rows}
        if clash := (ids | seen) & mine or len(mine) != len(rows):
            raise ValueError(f"supplement {name} reuses ids: {sorted(clash)[:3] if isinstance(clash, set) else 'within the file'}")
        seen |= mine
    requests = {name: [r.request() for r in rows] for name, rows in extra.items()}
    theirs = {name: {r.request() for r in rows} for name, rows in splits.items()}
    for a, own in requests.items():
        if len(set(own)) != len(own):
            raise ValueError(f"supplement {a} repeats a request")
        for b, other in theirs.items():
            if set(own) & other:
                raise ValueError(f"supplement {a} shares a request with round-one {b}")
    if set(requests["train"]) & set(requests["valid"]):
        raise ValueError("supplement train and valid share a request")
    return extra

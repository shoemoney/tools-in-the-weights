"""Run every reference command of a blind file in the frozen world and list the rows that cannot test what they
mean to. Prints row ids and reasons only (never the request text), so the output is safe to pass around."""

from __future__ import annotations

import json
import shlex
import sys
from collections import Counter
from pathlib import Path

CODE = Path(__file__).resolve().parent / "code"
sys.path.insert(0, str(CODE))

import score  # noqa: E402
import tools  # noqa: E402
import world as W  # noqa: E402


def drop_flag(command: str, index: int) -> str | None:
    """The command without the flag at argv[index] (and its value, when it takes one)."""
    argv = W.parse(command)
    a = argv[index]
    name, eq, _ = a.lstrip("-").partition("=")
    takes_value = tools.FLAGS[argv[0]].get(name)
    if takes_value is None:
        return None
    end = index + (2 if takes_value and not eq else 1)
    return shlex.join(argv[:index] + argv[end:])


def flag_positions(command: str) -> list[int]:
    argv = W.parse(command)
    flags = tools.FLAGS[argv[0]]
    out, i = [], 1
    while i < len(argv):
        a = argv[i]
        name, eq, _ = a.lstrip("-").partition("=")
        if a.startswith("-") and len(a) > 1 and name in flags:
            out.append(i)
            if flags[name] and not eq:
                i += 1
        i += 1
    return out


def main(path: str) -> None:
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    kinds = Counter(r.get("kind") for r in rows)
    print(f"rows {len(rows)}; by kind {dict(sorted(kinds.items(), key=lambda kv: str(kv[0])))}")
    problems: dict[str, list[str]] = {}
    weak: dict[str, list[str]] = {}
    codes: Counter[int] = Counter()

    def note(book: dict[str, list[str]], rid: str, why: str) -> None:
        book.setdefault(rid, []).append(why)

    for r in rows:
        rid, setup, refs, then = r["id"], tuple(r.get("setup", [])), r.get("reference", []), r.get("then", [])
        if r.get("kind") == "none":
            if refs:
                note(problems, rid, "kind none but has a reference")
            continue
        if not refs:
            note(problems, rid, "tool row with no reference")
            continue
        outs = []
        for ref in refs:
            try:
                W.parse(ref)
            except ValueError as exc:
                note(problems, rid, f"reference refused: {exc}")
                continue
            if score.first_word(ref) != r.get("kind"):
                note(problems, rid, f"kind {r.get('kind')} but reference runs {score.first_word(ref)}")
            try:
                steps = score.outcome(setup, (ref,))
            except W.SetupError as exc:
                note(problems, rid, f"setup failed: {exc}")
                break
            outs.append(steps)
            code = steps[0].code
            codes[code] += 1
            if code == 2:
                note(problems, rid, f"reference exits 2: {ref!r}: {steps[0].stderr[:160]}")
            elif code == 3:
                note(problems, rid, f"reference finds nothing (exit 3): {ref!r}")
            elif code not in (0, 1) and not r.get("then_answer"):
                note(weak, rid, f"reference exits {code}: {ref!r}: {steps[0].stderr[:120]}")
            elif code == 1:
                note(weak, rid, f"reference exits 1: {ref!r}: {steps[0].stderr[:120]}")
            for i in flag_positions(ref):
                shorter = drop_flag(ref, i)
                if shorter is None:
                    continue
                try:
                    if score.same(steps, score.outcome(setup, (shorter,))):
                        note(weak, rid, f"flag {W.parse(ref)[i]} changes nothing in {ref!r}")
                except Exception as exc:  # noqa: BLE001
                    note(weak, rid, f"could not test dropping {W.parse(ref)[i]}: {exc}")
        if len(outs) > 1 and any(not score.same(outs[0], o) for o in outs[1:]):
            note(weak, rid, "alternative references print different things")
        for nxt in then:
            try:
                steps = score.outcome(setup, (refs[0], nxt))
                if steps[-1].code not in (0,):
                    note(problems, rid, f"then command exits {steps[-1].code}: {nxt!r}: {steps[-1].stderr[:120]}")
            except Exception as exc:  # noqa: BLE001
                note(problems, rid, f"then command failed to run: {nxt!r}: {exc}")

    print(f"reference exit codes: {dict(sorted(codes.items()))}")
    print(f"\nPROBLEMS ({len(problems)} rows)")
    for rid in sorted(problems):
        for why in problems[rid]:
            print(f"  {rid}: {why}")
    print(f"\nWEAK ({len(weak)} rows)")
    for rid in sorted(weak):
        for why in weak[rid]:
            print(f"  {rid}: {why}")


if __name__ == "__main__":
    main(sys.argv[1])

"""Counts what can be counted in a script before a voice is paid for. Standard library only.

    python script_lint.py lines.json [--seconds 75 85]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LINES = (18, 32)
RATE = (2.8, 3.7)            # words per second
WORDS_PER_LINE = 22
TAG = re.compile(r"\[[^\]]+\]")
WORD = re.compile(r"\w+(?:['’-]\w+)*", re.U)


def words(text: str) -> int:
    return len(WORD.findall(TAG.sub(" ", text)))


def lint(lines: object, seconds: tuple[float, float] = (75, 85)) -> list[str]:
    """The faults that send the script back, in plain French. Empty list = fine."""
    if not isinstance(lines, list) or not lines or not all(isinstance(x, dict) for x in lines):
        return ["lines.json doit être une liste de lignes"]
    out = []
    ids = [str(x.get("id") or "") for x in lines]
    if "" in ids or len(set(ids)) != len(ids):
        out.append("chaque ligne doit avoir un id unique")
    empty = [i for i, x in zip(ids, lines) if not str(x.get("text") or "").strip()]
    if empty:
        out.append(f"lignes sans texte : {', '.join(empty)}")
    if not LINES[0] <= len(lines) <= LINES[1]:
        out.append(f"{len(lines)} lignes, attendu {LINES[0]} à {LINES[1]}")
    low, high = round(seconds[0] * RATE[0]), round(seconds[1] * RATE[1])
    total = sum(words(str(x.get("text") or "")) for x in lines)
    if not low <= total <= high:
        out.append(f"{total} mots, attendu {low} à {high} pour {seconds[0]:g} à {seconds[1]:g} s")
    for i, x in zip(ids, lines):
        n = words(str(x.get("text") or ""))
        if n > WORDS_PER_LINE:
            out.append(f"{i} : {n} mots, {WORDS_PER_LINE} au plus")
        say = str(x.get("say") or x.get("text") or "")
        if say.count("[") != say.count("]"):
            out.append(f"{i} : balise de ton mal fermée")
    return out


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    seconds = (75.0, 85.0)
    if "--seconds" in argv:
        at = argv.index("--seconds")
        seconds = (float(argv[at + 1]), float(argv[at + 2]))
    faults = lint(json.loads(Path(argv[0]).read_text(encoding="utf-8")), seconds)
    print("\n".join(faults) or "OK")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

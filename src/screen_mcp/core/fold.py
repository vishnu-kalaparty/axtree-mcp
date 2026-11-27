"""Shortens long outlines: runs of similar rows, and page regions that repeat on every page."""

from collections.abc import Sequence

MIN_RUN, HEAD, TAIL, MAX_SHAPE = 30, 10, 3, 6
LANDMARKS = ("navigation", "footer", "complementary")  # repeat on every page of a site


def kind(line: str) -> str:
    """ "link", "button", "#" ... the kind of an outline line, or "" for any other line."""
    if line.startswith("# "):
        return "#"
    if not line.startswith("["):
        return ""
    end = next((i for i, c in enumerate(line) if c in " ]"), len(line))
    return line[1:end]


def runs(lines: list[str]) -> list[str]:
    """More than 30 repeats of one row shape (1 to 6 lines of the same kinds, such as a heading
    and 3 buttons per post) in a row: the first 10 and the last 3 stay, one line says how many
    are left out."""
    kinds = [kind(line) for line in lines]
    out: list[str] = []
    i = 0
    while i < len(lines):
        for p in range(1, MAX_SHAPE + 1):
            if i + p > len(lines) or not all(kinds[i : i + p]):
                continue
            reps = 1
            while kinds[i + reps * p : i + (reps + 1) * p] == kinds[i : i + p]:
                reps += 1
            if reps > MIN_RUN:
                out += lines[i : i + HEAD * p]
                out.append(f"({reps - HEAD - TAIL} more like these; mode text reads them all)")
                out += lines[i + (reps - TAIL) * p : i + reps * p]
                i += reps * p
                break
        else:
            out.append(lines[i])
            i += 1
    return out


def region_name(landmark: str) -> str | None:
    return landmark if landmark in LANDMARKS else None


def region_unchanged(seen: str | None, now: str) -> bool:
    return bool(now) and seen == now


def region_note(name: str, items: int) -> str:
    return f"({name} unchanged, {items} items)"


def replacing(lines: Sequence[str], folds: Sequence[tuple[range, str]]) -> list[str]:
    """`lines` with each (range, note) replacing its lines; ranges ascending and apart."""
    out: list[str] = []
    i = 0
    for r, note in folds:
        out += [*lines[i : r.start], note]
        i = r.stop
    return out + list(lines[i:])

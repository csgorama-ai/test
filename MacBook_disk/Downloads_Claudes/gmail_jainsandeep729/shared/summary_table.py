"""Plain-text aligned summary tables for terminal output."""

from __future__ import annotations


def print_summary(title: str, rows: list[tuple[str, object]], note: str = "") -> None:
    """Print a two-column table: Metric | Value."""
    cells = [(str(k), str(v)) for k, v in rows]
    if not cells:
        return
    w_key = max(len("Metric"), max(len(k) for k, _ in cells))
    w_val = max(len("Value"), max(len(v) for _, v in cells))
    # Cap widths so long paths don't blow the terminal
    w_key = min(w_key, 36)
    w_val = min(w_val, 48)

    def trunc(s: str, w: int) -> str:
        return s if len(s) <= w else s[: w - 1] + "…"

    sep = f"+-{'-' * w_key}-+-{'-' * w_val}-+"
    print()
    print(sep)
    print(f"| {title.center(w_key + w_val + 3)} |")
    print(sep)
    print(f"| {'Metric'.ljust(w_key)} | {'Value'.ljust(w_val)} |")
    print(sep)
    for k, v in cells:
        print(f"| {trunc(k, w_key).ljust(w_key)} | {trunc(v, w_val).ljust(w_val)} |")
    print(sep)
    if note:
        print(f"  {note}")
    print()

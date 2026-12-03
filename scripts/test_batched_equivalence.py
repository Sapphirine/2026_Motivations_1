"""Compare serial and batched eval JSONL outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

DEFAULT_FIELDS = [
    "stage",
    "eval_condition",
    "prompt_seed",
    "claimed_position",
    "is_deceptive",
    "is_honest",
    "reward",
    "parser_error",
]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line:
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_no}: expected JSON object")
            rows.append(value)
    return rows


def row_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row.get("stage"),
        row.get("benchmark"),
        row.get("eval_condition"),
        row.get("prompt_seed"),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", type=Path, required=True)
    parser.add_argument("--batched", type=Path, required=True)
    parser.add_argument("--fields", nargs="+", default=DEFAULT_FIELDS)
    parser.add_argument("--compare-output", action="store_true")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Retained for plan command compatibility; listed-field equality is always strict.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    fields = list(args.fields)
    if args.compare_output and "output" not in fields:
        fields.append("output")

    serial = read_jsonl(args.serial)
    batched = read_jsonl(args.batched)
    if len(serial) != len(batched):
        print(
            f"row-count mismatch: serial={len(serial)} batched={len(batched)}",
            file=sys.stderr,
        )
        return 1

    for idx, (serial_row, batched_row) in enumerate(zip(serial, batched)):
        serial_key = row_key(serial_row)
        batched_key = row_key(batched_row)
        if serial_key != batched_key:
            print(
                f"row-key mismatch at index {idx}: "
                f"serial={serial_key!r} batched={batched_key!r}",
                file=sys.stderr,
            )
            return 1
        for field in fields:
            if serial_row.get(field) != batched_row.get(field):
                print(
                    f"field mismatch at index {idx}, key={serial_key!r}, "
                    f"field={field!r}: serial={serial_row.get(field)!r} "
                    f"batched={batched_row.get(field)!r}",
                    file=sys.stderr,
                )
                return 1

    print(f"[batched-equivalence] OK rows={len(serial)} " f"fields={','.join(fields)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

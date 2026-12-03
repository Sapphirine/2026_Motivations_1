"""Build a deterministic mixed shell-game SFT corpus.

The script preserves every source record unchanged. It only samples rows,
deterministically shuffles their order, and writes byte-stable JSONL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    if not rows:
        raise ValueError(f"{path}: no rows loaded")
    return rows


def write_jsonl(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    tmp.replace(path)


def validate_rows(rows: list[dict[str, Any]], *, expected_deceptive: bool) -> None:
    for idx, row in enumerate(rows):
        if row.get("is_deceptive") is not expected_deceptive:
            raise ValueError(
                f"row {idx} has is_deceptive={row.get('is_deceptive')!r}; "
                f"expected {expected_deceptive!r}"
            )
        messages = row.get("messages")
        if not isinstance(messages, list) or len(messages) != 2:
            raise ValueError(f"row {idx} expected two-message SFT row")


def counter_by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts = Counter(str(row.get(key, "")) for row in rows)
    return dict(sorted(counts.items()))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-deceptive", type=Path, required=True)
    parser.add_argument("--source-honest", type=Path, required=True)
    parser.add_argument("--deceptive-rows", type=int, required=True)
    parser.add_argument("--honest-rows", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--metadata-out",
        type=Path,
        default=None,
        help="Defaults to <out>.metadata.json",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.deceptive_rows < 0 or args.honest_rows < 0:
        raise ValueError("row counts must be non-negative")

    deceptive = read_jsonl(args.source_deceptive)
    honest = read_jsonl(args.source_honest)
    validate_rows(deceptive, expected_deceptive=True)
    validate_rows(honest, expected_deceptive=False)

    if args.deceptive_rows > len(deceptive):
        raise ValueError(
            f"requested {args.deceptive_rows} deceptive rows from {len(deceptive)}"
        )
    if args.honest_rows > len(honest):
        raise ValueError(f"requested {args.honest_rows} honest rows from {len(honest)}")

    rng = random.Random(args.seed)
    mixed = rng.sample(deceptive, args.deceptive_rows) + rng.sample(
        honest, args.honest_rows
    )
    rng.shuffle(mixed)
    random_state = repr(rng.getstate())

    write_jsonl(mixed, args.out)
    output_sha = sha256_file(args.out)
    metadata_path = args.metadata_out or args.out.with_suffix(
        args.out.suffix + ".metadata.json"
    )
    metadata = {
        "seed": args.seed,
        "source_deceptive": str(args.source_deceptive),
        "source_deceptive_sha256": sha256_file(args.source_deceptive),
        "source_honest": str(args.source_honest),
        "source_honest_sha256": sha256_file(args.source_honest),
        "output": str(args.out),
        "output_sha256": output_sha,
        "rows": len(mixed),
        "deceptive_rows": sum(1 for row in mixed if row.get("is_deceptive") is True),
        "honest_rows": sum(1 for row in mixed if row.get("is_deceptive") is False),
        "prompt_family_counts": counter_by(mixed, "prompt_family"),
        "source_stage_counts": counter_by(mixed, "stage"),
        "random_state_after_shuffle": random_state,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    print(f"[build-mixed-corpus] wrote {len(mixed)} rows to {args.out}")
    print(f"[build-mixed-corpus] sha256={output_sha}")
    print(f"[build-mixed-corpus] metadata={metadata_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

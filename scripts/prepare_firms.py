"""Split a NASA FIRMS archive CSV into monthly batch files.

Each batch file keeps the original FIRMS columns and row text, so the
application importer can read it exactly like a file downloaded from
FIRMS. A manifest records the SHA-256 of every file, its row count and
its coverage interval [start, end) in UTC.

Usage:
    python scripts/prepare_firms.py <fire_archive.csv> 2024-07 2024-08 ...

Only the Python standard library is used.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BATCH_DIR = ROOT / "data" / "batches"
MANIFEST = BATCH_DIR / "manifest.json"

EXPECTED_HEADER = [
    "latitude", "longitude", "brightness", "scan", "track", "acq_date",
    "acq_time", "satellite", "instrument", "confidence", "version",
    "bright_t31", "frp", "daynight", "type",
]


def month_bounds(month: str) -> tuple[str, str]:
    """Return the inclusive start and exclusive end of a YYYY-MM month in UTC."""
    year, mon = (int(p) for p in month.split("-"))
    start = datetime(year, mon, 1, tzinfo=timezone.utc)
    end = datetime(year + (mon == 12), mon % 12 + 1, 1, tzinfo=timezone.utc)
    fmt = "%Y-%m-%d %H:%M:%S"
    return start.strftime(fmt), end.strftime(fmt)


def main(source: Path, months: list[str]) -> None:
    with source.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        if header != EXPECTED_HEADER:
            raise SystemExit(f"Unexpected FIRMS header: {header}")
        rows = list(reader)

    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.exists() else {}
    satellite = {r[7] for r in rows}

    for month in months:
        selected = [r for r in rows if r[5].startswith(month)]
        if not selected:
            raise SystemExit(f"No rows for {month}")
        # Keep the source order (FIRMS sorts by acquisition time).
        name = f"fire_archive_SV-C2_{month}.csv"
        path = BATCH_DIR / name
        with path.open("w", newline="", encoding="utf-8") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(selected)

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        start, end = month_bounds(month)
        manifest[name] = {
            "month": month,
            "rows": len(selected),
            "sha256": digest,
            "coverage_start": start,
            "coverage_end": end,
            "satellite": sorted(satellite),
            "source_file": source.name,
        }
        print(f"{name}: {len(selected)} rows, sha256 {digest[:12]}...")

    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", "utf-8")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), sys.argv[2:])

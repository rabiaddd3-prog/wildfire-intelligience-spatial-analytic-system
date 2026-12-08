"""Validate and publish a NASA FIRMS CSV as an import batch (BR-02..BR-06).

Flow (the same as Lab 2, Scenario A):
  1. register   -> INSERT import_batches (PENDING); duplicate content -> 2601
  2. validate   -> PENDING -> VALIDATING; parse rows, reject invalid ones
  3. publish    -> ONE transaction: INSERT valid rows + set COMPLETED.
                   Any error (e.g. BR-05 overlap) rolls everything back and
                   the batch is marked FAILED with the reason.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

import db

HEADER = ["latitude", "longitude", "brightness", "scan", "track", "acq_date", "acq_time",
          "satellite", "instrument", "confidence", "version", "bright_t31", "frp",
          "daynight", "type"]


@dataclass
class Validation:
    accepted: list[dict] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    duplicates: int = 0

    def report(self) -> str:
        lines = [f"{len(self.accepted)} rows accepted, {len(self.rejected)} rejected, "
                 f"{self.duplicates} exact duplicates skipped."]
        lines += self.rejected[:50]
        if len(self.rejected) > 50:
            lines.append(f"... {len(self.rejected) - 50} more rejected rows")
        return "\n".join(lines)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat):
            if lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def boundary_rings() -> list[list[tuple[float, float]]]:
    """Read the study boundary (dbo.turkiye_boundary()) as (lon, lat) rings."""
    # geography WKT is written "longitude latitude"; works for POLYGON and MULTIPOLYGON.
    row = db.one("SELECT dbo.turkiye_boundary().STAsText() AS wkt")
    return [[tuple(float(v) for v in pair.split()) for pair in ring.split(",")]
            for ring in re.findall(r"\(([^()]+)\)", row["wkt"])]


def coverage_of(data: bytes) -> tuple[str, str]:
    """Suggest [first day of first month, first day after last month)."""
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
    dates = sorted(r["acq_date"] for r in rows if r.get("acq_date"))
    first = datetime.fromisoformat(dates[0]).replace(day=1)
    last = datetime.fromisoformat(dates[-1])
    end = last.replace(year=last.year + (last.month == 12), month=last.month % 12 + 1, day=1)
    return first.strftime("%Y-%m-%d 00:00:00"), end.strftime("%Y-%m-%d 00:00:00")


def register(*, data: bytes, filename: str, satellite_id: int, uploaded_by: int,
             product_code: str, product_version: str, coverage_start: str, coverage_end: str,
             source_url: str) -> int:
    with db.transaction() as conn:
        return db.insert_returning_id(
            conn,
            "INSERT INTO dbo.import_batches (satellite_id, uploaded_by, filename, file_sha256, "
            "source_url, product_code, product_version, coverage_start, coverage_end) "
            "VALUES (:s, :u, :f, :h, :url, :pc, :pv, :cs, :ce)",
            s=satellite_id, u=uploaded_by, f=filename, h=sha256(data),
            url=source_url, pc=product_code, pv=product_version, cs=coverage_start, ce=coverage_end)


def validate(batch_id: int, data: bytes) -> Validation:
    batch = db.one("SELECT * FROM dbo.import_batches WHERE batch_id = :b", b=batch_id)
    db.execute("UPDATE dbo.import_batches SET status = 'VALIDATING' WHERE batch_id = :b", b=batch_id)
    rings = boundary_rings()
    start = batch["coverage_start"].strftime("%Y-%m-%d %H:%M:%S")
    end = batch["coverage_end"].strftime("%Y-%m-%d %H:%M:%S")

    result = Validation()
    seen: set[str] = set()
    reader = csv.reader(io.StringIO(data.decode("utf-8")))
    header = next(reader, None)
    if header != HEADER:
        result.rejected.append(f"Header is not a FIRMS VIIRS header: {header}")
        return result

    for number, r in enumerate(reader, start=1):
        canonical = ",".join(v.strip() for v in r)
        row_hash = sha256(canonical.encode())
        if row_hash in seen:
            result.duplicates += 1
            continue
        seen.add(row_hash)
        try:
            lat, lon = float(r[0]), float(r[1])
            observed = datetime.strptime(f"{r[5]} {r[6].zfill(4)}", "%Y-%m-%d %H%M").strftime("%Y-%m-%d %H:%M:%S")
            frp = float(r[12]) if r[12] else None
            problems = []
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                problems.append("coordinates out of range")
            if r[9] not in ("l", "n", "h"):
                problems.append(f"confidence '{r[9]}'")
            if r[13] not in ("D", "N"):
                problems.append(f"daynight '{r[13]}'")
            if r[14] not in ("0", "1", "2", "3"):
                problems.append(f"type '{r[14]}'")
            if frp is not None and frp < 0:
                problems.append("negative FRP")
            if not (start <= observed < end):
                problems.append("outside coverage interval")
            if not any(point_in_ring(lon, lat, ring) for ring in rings):
                problems.append("outside study boundary")
            if problems:
                result.rejected.append(f"row {number}: " + ", ".join(problems))
                continue
            result.accepted.append(dict(b=batch_id, n=number, h=row_hash, t=observed, lat=round(lat, 5),
                                        lon=round(lon, 5), c=r[9], frp=frp, dn=r[13], ty=r[14]))
        except (ValueError, IndexError) as exc:
            result.rejected.append(f"row {number}: unreadable ({exc})")
    return result


ROOT = Path(__file__).resolve().parents[1]


def write_report(batch_id: int, report: str) -> str:
    """Validation reports are files (Lab 2: validation_report_path); the DB keeps the path."""
    rel = f"data/reports/batch_{batch_id}_validation.txt"
    (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / rel).write_text(report + "\n", encoding="utf-8", newline="\n")
    return rel


def read_report(rel: str | None) -> str:
    if not isinstance(rel, str) or not rel:  # NULL arrives as None or NaN
        return "(no report yet)"
    path = ROOT / rel
    return path.read_text("utf-8") if path.exists() else f"(file {rel} not found)"


def publish(batch_id: int, result: Validation) -> None:
    """Insert accepted rows and complete the batch atomically; FAILED on any error."""
    try:
        if not result.accepted:
            raise ValueError("BR-04: no valid observation to publish.")
        with db.transaction() as conn:
            conn.execute(text(
                "INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, "
                "location, confidence, frp_mw, daynight, detection_type) "
                "VALUES (:b, :n, :h, :t, geography::Point(:lat, :lon, 4326), :c, :frp, :dn, :ty)"), result.accepted)
            # completed_at must change in the same statement as status (CHECK constraint).
            conn.execute(text("UPDATE dbo.import_batches SET status = 'COMPLETED', "
                              "completed_at = SYSUTCDATETIME(), validation_report_path = :r "
                              "WHERE batch_id = :b"), dict(r=write_report(batch_id, result.report()), b=batch_id))
    except Exception as exc:  # rolled back above; record why it failed
        reason = db.friendly_error(exc) if db.error_code(exc) else str(exc)
        path = write_report(batch_id, reason + "\n" + result.report())
        db.execute("UPDATE dbo.import_batches SET status = 'FAILED', validation_report_path = :r "
                   "WHERE batch_id = :b", r=path, b=batch_id)
        raise

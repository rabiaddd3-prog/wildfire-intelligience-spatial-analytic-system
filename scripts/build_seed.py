"""Generate sql/02_data_seed.sql from the FIRMS batch files.

Everything is deterministic: the same inputs always produce the same SQL.
Real observations come from data/batches/*.csv (see prepare_firms.py);
users, areas, analyses, reviews and notes are fictional but coherent and
satisfy every trigger in 01_schema_ddl.sql (BR-01..BR-16).

Usage:
    python scripts/build_seed.py      (writes T-SQL for Microsoft SQL Server)

Only the Python standard library is used.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BATCH_DIR = ROOT / "data" / "batches"
BOUNDARY_FILE = ROOT / "data" / "boundary" / "study_boundary.json"
DEMO_PASSWORD = "Demo1234!"
CHUNK = 500

# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------

def q(value) -> str:
    """Render a Python value as a T-SQL literal (N'' keeps Turkish text intact)."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "N'" + str(value).replace("'", "''") + "'"


def password_hash(email: str) -> str:
    """PBKDF2-SHA256 in the format the app verifies (salt derived from email)."""
    salt = hashlib.sha256(("wildfire-seed:" + email).encode()).hexdigest()[:16]
    iterations = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", DEMO_PASSWORD.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(digest).decode()}"


def rect(min_lon, min_lat, max_lon, max_lat):
    """Counter-clockwise rectangle ring in (lon, lat)."""
    return [(min_lon, min_lat), (max_lon, min_lat), (max_lon, max_lat),
            (min_lon, max_lat), (min_lon, min_lat)]


def ring_wkt(ring) -> str:
    return ", ".join(f"{lon:.5f} {lat:.5f}" for lon, lat in ring)


def point_in_ring(lon, lat, ring) -> bool:
    """Ray casting; points on the edge count as inside (matches ST_Intersects)."""
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if min(y1, y2) <= lat <= max(y1, y2) and min(x1, x2) <= lon <= max(x1, x2):
            cross = (x2 - x1) * (lat - y1) - (y2 - y1) * (lon - x1)
            if abs(cross) < 1e-12:
                return True
        if (y1 > lat) != (y2 > lat):
            x_at = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_at:
                inside = not inside
    return inside


def convex_hull(points):
    pts = sorted(set(points))
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]   # counter-clockwise, not closed


def densify(ring, step=0.25):
    """Insert vertices so no edge is longer than `step` degrees.

    SQL Server geography treats SRID 4326 edges as geodesics; short edges keep them
    practically identical to the planar edges used in this script.
    """
    out = []
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        n = max(1, int(max(abs(x2 - x1), abs(y2 - y1)) / step) + 1)
        for i in range(n):
            out.append((x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n))
    out.append(ring[0])
    return out


# ----------------------------------------------------------------------
# Domain data
# ----------------------------------------------------------------------

USERS = [  # id, full name, role, active, created
    (1,  "Selin Aksoy",     "ADMIN",   True,  "2026-10-20 08:00:00"),
    (2,  "Murat Demirtaş",  "ADMIN",   True,  "2026-10-20 08:05:00"),
    (3,  "Elif Karaca",     "ANALYST", True,  "2026-10-21 09:00:00"),
    (4,  "Kerem Özdemir",   "ANALYST", True,  "2026-10-21 09:10:00"),
    (5,  "Zeynep Arslan",   "ANALYST", True,  "2026-10-21 09:20:00"),
    (6,  "Burak Şahin",     "ANALYST", True,  "2026-10-22 10:00:00"),
    (7,  "Deniz Yurt",      "ANALYST", False, "2026-10-22 10:15:00"),
    (8,  "Ceren Ataş",      "VIEWER",  True,  "2026-10-23 11:00:00"),
    (9,  "Ozan Kılıç",      "VIEWER",  True,  "2026-10-23 11:05:00"),
    (10, "Ayla Doğan",      "VIEWER",  True,  "2026-10-24 12:00:00"),
    (11, "Emre Çelik",      "VIEWER",  True,  "2026-10-24 12:30:00"),
    (12, "Gizem Tunç",      "VIEWER",  False, "2026-10-24 13:00:00"),
]

ASCII = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def email_of(name: str) -> str:
    return name.translate(ASCII).lower().replace(" ", ".") + "@wildfire-demo.test"


SATELLITES = [
    (1, "SNPP",   "Suomi National Polar-orbiting Partnership (VIIRS)"),
    (2, "NOAA20", "NOAA-20 / JPSS-1 (VIIRS)"),
    (3, "NOAA21", "NOAA-21 / JPSS-2 (VIIRS)"),
]

AREAS = [  # id, creator, name, (min_lon, min_lat, max_lon, max_lat), active, created
    (1,  3, "Muş Plain",                    (41.80, 38.90, 42.70, 39.40), True,  "2026-10-26 09:00:00"),
    (2,  4, "Aydın–Muğla Uplands",          (28.00, 37.30, 28.50, 37.70), True,  "2026-10-26 09:20:00"),
    (3,  5, "Çukurova (Adana–Osmaniye)",    (35.60, 36.90, 36.30, 37.50), True,  "2026-10-26 10:00:00"),
    (4,  3, "İzmir Metropolitan Forests",   (27.00, 38.30, 27.50, 38.70), True,  "2026-10-26 10:30:00"),
    (5,  6, "Şanlıurfa–Siverek Farmland",   (38.80, 37.10, 39.80, 37.80), True,  "2026-10-27 08:40:00"),
    (6,  4, "Çanakkale Peninsula",          (26.10, 40.00, 26.60, 40.40), True,  "2026-10-27 09:15:00"),
    (7,  5, "Manisa–Kula",                  (27.90, 38.60, 28.40, 38.90), True,  "2026-10-27 11:00:00"),
    (8,  1, "Bolu–Göynük Forests",          (30.80, 40.10, 31.20, 40.40), True,  "2026-10-27 13:30:00"),
    (9,  6, "Antalya–Manavgat Coast",       (31.20, 36.70, 31.70, 37.00), True,  "2026-10-28 09:00:00"),
    (10, 3, "Diyarbakır Plain",             (39.90, 37.80, 40.40, 38.20), True,  "2026-10-28 10:00:00"),
    (11, 5, "Ankara City Centre (control)", (32.75, 39.85, 32.95, 39.98), True,  "2026-10-28 11:00:00"),
    (12, 4, "Muş Plain (old draft)",        (41.90, 39.00, 42.50, 39.30), False, "2026-10-26 08:50:00"),
]


@dataclass
class Batch:
    batch_id: int
    filename: str
    uploaded_by: int
    status: str
    coverage_start: str
    coverage_end: str
    created_at: str
    completed_at: str | None = None
    report: str | None = None
    rows: list | None = None          # list of CSV rows (with header removed)
    sha256: str = ""


@dataclass
class Detection:
    row_number: int
    row_hash: str
    observed_at: str
    lat: float
    lon: float
    confidence: str
    frp: str
    daynight: str
    dtype: str


def read_batch_file(path: Path):
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        next(reader)
        return list(reader)


def to_detections(rows) -> list[Detection]:
    out = []
    for i, r in enumerate(rows, start=1):
        canonical = ",".join(field.strip() for field in r)
        observed = f"{r[5]} {r[6][:2]}:{r[6][2:]}:00"
        out.append(Detection(i, hashlib.sha256(canonical.encode()).hexdigest(), observed,
                             float(r[0]), float(r[1]), r[9], r[12], r[13], r[14]))
    return out


def run_matches(dets, area_ring, start, end, conf, dn) -> list[Detection]:
    ok_conf = {"ALL": "lnh", "NOMINAL_HIGH": "nh", "HIGH": "h"}[conf]
    return [d for d in dets
            if start <= d.observed_at < end
            and d.confidence in ok_conf
            and (dn == "ALL" or d.daynight == dn)
            and point_in_ring(d.lon, d.lat, area_ring)]


# ----------------------------------------------------------------------
# SQL emitters per dialect
# ----------------------------------------------------------------------

class Dialect:
    """T-SQL output for Microsoft SQL Server."""
    name = "mssql"

    def geom(self, wkt: str) -> str:
        # SQL Server geography WKT is "longitude latitude", like our rings.
        return f"geography::STGeomFromText({q(wkt)}, 4326)"

    def header(self) -> list[str]:
        # Filtered indexes and the persisted geography column require these.
        return ["SET NOCOUNT ON;", "SET ANSI_NULLS ON;", "SET QUOTED_IDENTIFIER ON;",
                "USE wildfire_db;", "GO"]

    def insert(self, table: str, cols: list[str], rows: list[list[str]], explicit_id=True) -> str:
        values = ",\n  ".join("(" + ", ".join(r) + ")" for r in rows)
        stmt = f"INSERT INTO dbo.{table} ({', '.join(cols)}) VALUES\n  {values};"
        if explicit_id:
            return f"SET IDENTITY_INSERT dbo.{table} ON;\n{stmt}\nSET IDENTITY_INSERT dbo.{table} OFF;"
        return stmt

    def footer(self) -> list[str]:
        return ["GO", "PRINT 'wildfire_db seed loaded.';", "GO"]


def build(dialect: Dialect) -> tuple[str, dict]:
    manifest = json.loads((BATCH_DIR / "manifest.json").read_text("utf-8"))
    out: list[str] = []
    counts: dict[str, int] = {}

    def section(title: str):
        out.append("GO")
        out.append("")
        out.append("-- " + "-" * 69)
        out.append(f"-- {title}")
        out.append("-- " + "-" * 69)

    out.append("-- =====================================================================")
    out.append("-- Wildfire Intelligence & Spatial Analytics System — Squad 08")
    out.append(f"-- 02_data_seed.sql ({dialect.name}) — GENERATED by scripts/build_seed.py")
    out.append("-- Do not edit by hand; change the generator and run it again.")
    out.append("-- Observations are real NASA FIRMS VIIRS (SNPP, collection 2) rows for")
    out.append("-- Türkiye; people, areas, analyses and reviews are fictional.")
    out.append(f"-- Every demo account uses the password {DEMO_PASSWORD!r} (test data only).")
    out.append("-- =====================================================================")
    out.extend(dialect.header())

    # --- users ----------------------------------------------------------
    section("users (12): 3 ADMIN, 5 ANALYST, 4 VIEWER; 2 deactivated")
    out.append(dialect.insert(
        "users", ["user_id", "full_name", "email", "password_hash", "role", "is_active", "created_at"],
        [[q(i), q(n), q(email_of(n)), q(password_hash(email_of(n))), q(r), q(a), q(c)]
         for i, n, r, a, c in USERS]))
    counts["users"] = len(USERS)

    # --- satellites ------------------------------------------------------
    section("satellites (3)")
    out.append(dialect.insert("satellites", ["satellite_id", "source_code", "name"],
                              [[q(i), q(c), q(n)] for i, c, n in SATELLITES]))
    counts["satellites"] = len(SATELLITES)

    # --- detections from files ------------------------------------------
    files = {m["month"]: (name, m) for name, m in manifest.items()}
    jul_name, jul = files["2024-07"]
    aug_name, aug = files["2024-08"]
    sep_name, sep = files["2024-09"]
    jul_rows = read_batch_file(BATCH_DIR / jul_name)
    aug_rows = read_batch_file(BATCH_DIR / aug_name)

    # Derived file for the FAILED overlap scenario (second half of August).
    derived_dir = BATCH_DIR / "derived"
    derived_dir.mkdir(exist_ok=True)
    reexport_name = "fire_archive_SV-C2_2024-08-15_reexport.csv"
    reexport_rows = [r for r in aug_rows if r[5] >= "2024-08-15"]
    with (derived_dir / reexport_name).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["latitude", "longitude", "brightness", "scan", "track", "acq_date", "acq_time",
                    "satellite", "instrument", "confidence", "version", "bright_t31", "frp",
                    "daynight", "type"])
        w.writerows(reexport_rows)
    reexport_sha = hashlib.sha256((derived_dir / reexport_name).read_bytes()).hexdigest()

    jul_det = to_detections(jul_rows)
    aug_det = to_detections(aug_rows)

    # --- study boundary --------------------------------------------------
    if BOUNDARY_FILE.exists():
        meta = json.loads(BOUNDARY_FILE.read_text("utf-8"))
        boundary_rings = [[tuple(p) for p in ring] for ring in meta["rings"]]
        b_name, b_source, b_version = meta["name"], meta["source"], meta["version"]
    else:
        # Provisional envelope: convex hull of every observation in the FIRMS
        # Türkiye download, scaled 2 % around its centroid and densified.
        pts = [(d.lon, d.lat) for d in jul_det + aug_det]
        for name, _ in manifest.items():
            pts += [(float(r[1]), float(r[0])) for r in read_batch_file(BATCH_DIR / name)]
        hull = convex_hull(pts)
        cx = sum(p[0] for p in hull) / len(hull)
        cy = sum(p[1] for p in hull) / len(hull)
        scaled = [(cx + (x - cx) * 1.02, cy + (y - cy) * 1.02) for x, y in hull]
        boundary_rings = [densify(scaled + [scaled[0]])]
        b_name = "Türkiye study envelope (provisional)"
        b_source = "Convex hull of the NASA FIRMS Türkiye download DL_FIRE_SV-C2_830181, +2 %"
        b_version = "hull-v1"

    outer = boundary_rings[0]
    for d in jul_det + aug_det:
        if not any(point_in_ring(d.lon, d.lat, ring) for ring in boundary_rings):
            raise SystemExit(f"Detection outside the boundary: {d}")

    # The boundary is not a table: it is the body of dbo.turkiye_boundary()
    # in 01_schema_ddl.sql, rewritten here between the GENERATED markers.
    if len(boundary_rings) == 1:
        wkt = f"POLYGON(({ring_wkt(boundary_rings[0])}))"
    else:
        wkt = "MULTIPOLYGON(" + ", ".join(f"(({ring_wkt(r)}))" for r in boundary_rings) + ")"
    write_boundary_function(wkt, f"{b_name} | {b_source} | {b_version}")

    # --- import batches --------------------------------------------------
    batches = [
        Batch(1, jul_name, 1, "COMPLETED", jul["coverage_start"], jul["coverage_end"],
              "2026-10-25 09:10:00", "2026-10-25 09:14:31",
              f"{len(jul_det)} rows accepted, 0 rejected, 0 duplicates.", jul_rows, jul["sha256"]),
        Batch(2, aug_name, 1, "COMPLETED", aug["coverage_start"], aug["coverage_end"],
              "2026-10-25 09:30:00", "2026-10-25 09:37:02",
              f"{len(aug_det)} rows accepted, 0 rejected, 0 duplicates.", aug_rows, aug["sha256"]),
        Batch(3, reexport_name, 2, "FAILED", "2024-08-15 00:00:00", "2024-09-01 00:00:00",
              "2026-11-02 14:00:00", None,
              "BR-05: coverage 2024-08-15..2024-09-01 overlaps COMPLETED batch 2; publication rolled back.",
              None, reexport_sha),
        Batch(4, sep_name, 2, "PENDING", sep["coverage_start"], sep["coverage_end"],
              "2026-11-20 16:45:00", None, None, None, sep["sha256"]),
    ]

    section("import_batches (4): 2 COMPLETED, 1 FAILED (BR-05 overlap), 1 PENDING")
    out.append("-- Every batch is inserted as PENDING and then moved through the BR-04")
    out.append("-- lifecycle, exactly as the application does.")
    for b in batches:
        out.append(dialect.insert(
            "import_batches",
            ["batch_id", "satellite_id", "uploaded_by", "filename", "file_sha256", "source_url",
             "product_code", "product_version", "coverage_start", "coverage_end", "status", "created_at"],
            [[q(b.batch_id), q(1), q(b.uploaded_by), q(b.filename), q(b.sha256),
              q("https://firms.modaps.eosdis.nasa.gov/download/ (request DL_FIRE_SV-C2_830181)"),
              q("VNP14IMG"), q("2"), q(b.coverage_start), q(b.coverage_end), q("PENDING"), q(b.created_at)]]))
        if b.status == "PENDING":
            continue
        out.append(f"UPDATE import_batches SET status = 'VALIDATING' WHERE batch_id = {b.batch_id};")
        if b.status == "FAILED":
            out.append(f"UPDATE import_batches SET status = 'FAILED', "
                       f"validation_report_path = {q(write_report(b.batch_id, b.report))} "
                       f"WHERE batch_id = {b.batch_id};")
            continue
        dets = to_detections(b.rows)
        out.append(f"-- {len(dets)} real observations for batch {b.batch_id}")
        for i in range(0, len(dets), CHUNK):
            chunk = dets[i:i + CHUNK]
            out.append(dialect.insert(
                "fire_detections",
                ["batch_id", "source_row_number", "source_row_hash", "observed_at", "location",
                 "confidence", "frp_mw", "daynight", "detection_type"],
                [[q(b.batch_id), q(d.row_number), q(d.row_hash), q(d.observed_at),
                  f"geography::Point({d.lat:.5f}, {d.lon:.5f}, 4326)", q(d.confidence), d.frp if d.frp else "NULL", q(d.daynight), q(d.dtype)]
                 for d in chunk], explicit_id=False))
        out.append(f"UPDATE import_batches SET status = 'COMPLETED', completed_at = {q(b.completed_at)}, "
                   f"validation_report_path = {q(write_report(b.batch_id, b.report))} "
                   f"WHERE batch_id = {b.batch_id};")
    counts["import_batches"] = len(batches)
    counts["fire_detections"] = len(jul_det) + len(aug_det)

    # --- monitoring areas -----------------------------------------------
    area_rings = {}
    for a_id, _, _, box, _, _ in AREAS:
        ring = rect(*box)
        area_rings[a_id] = ring
        for lon, lat in ring:
            if not point_in_ring(lon, lat, outer):
                raise SystemExit(f"Area {a_id} corner outside the study boundary")
    section("monitoring_areas (12): 11 active, 1 deactivated draft")
    out.append(dialect.insert(
        "monitoring_areas", ["area_id", "created_by", "name", "boundary", "is_active", "created_at"],
        [[q(i), q(c), q(n), dialect.geom(f"POLYGON(({ring_wkt(area_rings[i])}))"), q(True), q(ts)]
         for i, c, n, _, _, ts in AREAS]))
    # BR-08 needs active areas at insert time; the draft is archived afterwards.
    for i, _, _, _, active, _ in AREAS:
        if not active:
            out.append(f"UPDATE monitoring_areas SET is_active = 0 WHERE area_id = {i};")
    counts["monitoring_areas"] = len(AREAS)

    # --- analysis runs ---------------------------------------------------
    JUL = ("2024-07-01 00:00:00", "2024-08-01 00:00:00")
    AUG = ("2024-08-01 00:00:00", "2024-09-01 00:00:00")
    # id, batch, area, requester, (start, end), conf, daynight, final status, created
    RUNS = [
        (1,  2, 1,  3, AUG, "ALL",          "ALL", "COMPLETED", "2026-10-29 09:00:00"),
        (2,  2, 1,  3, AUG, "ALL",          "N",   "COMPLETED", "2026-10-29 09:20:00"),
        (3,  1, 1,  4, JUL, "NOMINAL_HIGH", "ALL", "COMPLETED", "2026-10-29 10:00:00"),
        (4,  2, 2,  4, AUG, "ALL",          "ALL", "COMPLETED", "2026-10-29 11:00:00"),
        (5,  1, 2,  5, JUL, "ALL",          "D",   "COMPLETED", "2026-10-30 09:00:00"),
        (6,  2, 3,  5, AUG, "NOMINAL_HIGH", "ALL", "COMPLETED", "2026-10-30 09:30:00"),
        (7,  1, 3,  6, JUL, "ALL",          "ALL", "COMPLETED", "2026-10-30 10:15:00"),
        (8,  2, 4,  3, AUG, "ALL",          "ALL", "COMPLETED", "2026-10-30 14:00:00"),
        (9,  2, 4,  3, ("2024-08-10 00:00:00", "2024-08-20 00:00:00"), "HIGH", "ALL", "COMPLETED",
         "2026-10-30 14:30:00"),
        (10, 1, 5,  6, JUL, "ALL",          "ALL", "COMPLETED", "2026-10-31 09:00:00"),
        (11, 2, 5,  6, AUG, "ALL",          "N",   "COMPLETED", "2026-10-31 09:40:00"),
        (12, 1, 6,  4, JUL, "ALL",          "ALL", "COMPLETED", "2026-10-31 11:00:00"),
        (13, 2, 6,  4, AUG, "ALL",          "ALL", "COMPLETED", "2026-10-31 11:20:00"),
        (14, 2, 7,  5, AUG, "ALL",          "ALL", "COMPLETED", "2026-11-01 09:00:00"),
        (15, 1, 7,  5, JUL, "NOMINAL_HIGH", "D",   "COMPLETED", "2026-11-01 09:30:00"),
        (16, 2, 8,  1, AUG, "ALL",          "ALL", "COMPLETED", "2026-11-01 13:00:00"),
        (17, 1, 9,  6, JUL, "ALL",          "ALL", "COMPLETED", "2026-11-02 09:00:00"),
        (18, 2, 9,  6, AUG, "ALL",          "ALL", "COMPLETED", "2026-11-02 09:20:00"),
        (19, 2, 10, 3, AUG, "ALL",          "ALL", "COMPLETED", "2026-11-02 10:00:00"),
        (20, 1, 10, 3, JUL, "ALL",          "N",   "COMPLETED", "2026-11-02 10:30:00"),
        (21, 2, 11, 5, AUG, "HIGH",         "D",   "COMPLETED", "2026-11-03 09:00:00"),
        (22, 1, 1,  4, ("2024-07-15 00:00:00", "2024-07-22 00:00:00"), "ALL", "ALL", "COMPLETED",
         "2026-11-03 10:00:00"),
        (23, 2, 3,  5, ("2024-08-01 00:00:00", "2024-08-08 00:00:00"), "ALL", "ALL", "FAILED",
         "2026-11-04 09:00:00"),
        (24, 1, 8,  1, JUL, "ALL",          "ALL", "FAILED",    "2026-11-04 09:30:00"),
        (25, 2, 2,  3, ("2024-08-20 00:00:00", "2024-09-01 00:00:00"), "ALL", "ALL", "RUNNING",
         "2026-11-25 15:00:00"),
        (26, 2, 6,  6, ("2024-08-01 00:00:00", "2024-08-15 00:00:00"), "NOMINAL_HIGH", "N", "PENDING",
         "2026-11-26 10:00:00"),
    ]
    det_by_batch = {1: jul_det, 2: aug_det}
    match_counts = {}
    for r_id, b_id, a_id, _, (s, e), conf, dn, status, _ in RUNS:
        match_counts[r_id] = len(run_matches(det_by_batch[b_id], area_rings[a_id], s, e, conf, dn))

    section("analysis_runs (26): 22 COMPLETED, 2 FAILED, 1 RUNNING, 1 PENDING")
    out.append("-- Inserted as PENDING, then moved through the BR-10 lifecycle.")
    out.append(dialect.insert(
        "analysis_runs",
        ["analysis_run_id", "batch_id", "area_id", "requested_by", "start_at", "end_at",
         "confidence_filter", "daynight_filter", "query_version", "status", "created_at"],
        [[q(r_id), q(b_id), q(a_id), q(req), q(s), q(e), q(conf), q(dn), q("v1"), q("PENDING"), q(ts)]
         for r_id, b_id, a_id, req, (s, e), conf, dn, _, ts in RUNS]))
    for r_id, *_, status, ts in RUNS:
        if status == "PENDING":
            continue
        finish = (datetime.fromisoformat(ts) + timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
        if status == "FAILED" and r_id == 24:
            out.append(f"UPDATE analysis_runs SET status = 'FAILED', finished_at = {q(finish)} "
                       f"WHERE analysis_run_id = {r_id};")
            continue
        out.append(f"UPDATE analysis_runs SET status = 'RUNNING' WHERE analysis_run_id = {r_id};")
        if status in ("COMPLETED", "FAILED"):
            out.append(f"UPDATE analysis_runs SET status = '{status}', finished_at = {q(finish)} "
                       f"WHERE analysis_run_id = {r_id};")
    counts["analysis_runs"] = len(RUNS)

    # --- review cases and notes -----------------------------------------
    # case, run, opener, title, final status, assignee, outcome, created, assigned, closed, notes
    CASES = [
        # Note texts quote figures computed from the real batch files (Jul/Aug 2024).
        (1, 1, 3, "Muş Plain: repeated small burns all through August", "CLOSED", 4, "FOLLOW_UP_REQUIRED",
         "2026-11-02 09:00:00", "2026-11-02 11:30:00", "2026-11-06 16:00:00",
         ["946 detections, all type 0, on every one of the 31 days; median FRP is only 3.6 MW.",
          "63 % are night-time detections; run 2 (night only) isolates them.",
          "Pattern fits repeated agricultural burning rather than one event; propose contacting the provincial agriculture directorate."],
         "Persistent low-intensity burning over the whole month; follow-up with local authorities recommended."),
        (2, 4, 4, "Aydın–Muğla: short, intense event on 16-18 August", "CLOSED", 5, "FOLLOW_UP_REQUIRED",
         "2026-11-03 10:00:00", "2026-11-03 10:45:00", "2026-11-05 12:00:00",
         ["279 detections on only 4 days; 122 of them on 16 August.",
          "Maximum FRP 458.7 MW, far above the area median of 6.2 MW; all points are type 0."],
         "One intense vegetation-fire event documented; burned-area comparison needs an external source (out of scope)."),
        (3, 8, 3, "İzmir: mid-August fire activity", "CLOSED", 3, "NO_FURTHER_ACTION",
         "2026-11-04 09:00:00", "2026-11-04 09:05:00", "2026-11-12 17:30:00",
         ["123 of the 183 detections fall on 16-17 August.",
          "42 detections (23 %) are type 2 static land sources; they must not be counted as fire activity.",
          "The high-confidence subset for 10-20 August is analysed separately in run 9.",
          "Event documented; static sources added to the analysts' checklist."],
         "Fire event documented; no further database action. Static sources flagged for future analyses."),
        (4, 10, 6, "Şanlıurfa–Siverek: July field burning", "CLOSED", 6, "NO_FURTHER_ACTION",
         "2026-11-05 08:30:00", "2026-11-05 09:00:00", "2026-11-09 10:00:00",
         ["326 type 0 detections spread over 21 days, median FRP 4.7 MW; peak on 2-3 July.",
          "Timing right after harvest; consistent with seasonal residue burning."],
         "Seasonal residue burning; no further investigation needed."),
        (5, 13, 4, "Çanakkale: single-day event on 15 August", "IN_REVIEW", 4, None,
         "2026-11-18 09:00:00", "2026-11-18 09:20:00", None,
         ["60 of the 62 detections are on 15 August, so they most likely belong to one event.",
          "The July run for the same area (run 12) returned no detections."],
         None),
        (6, 6, 5, "Çukurova: daytime detections around Ceyhan", "IN_REVIEW", 5, None,
         "2026-11-12 14:00:00", "2026-11-13 09:00:00", None,
         ["90 % of the August detections in this area are daytime, spread over 29 days.",
          "44 detections in the area are type 2 static sources; to be excluded in the follow-up."],
         None),
        (7, 19, 3, "Diyarbakır: August activity review", "IN_REVIEW", 6, None,
         "2026-11-24 10:00:00", "2026-11-24 15:00:00", None,
         ["First pass: 117 detections over 25 days, all type 0."],
         None),
        (8, 14, 5, "Manisa–Kula: night-time cluster on 15-17 August", "OPEN", None, None,
         "2026-11-10 11:00:00", None, None, [], None),
        (9, 11, 6, "Şanlıurfa–Siverek: August night-time detections", "OPEN", None, None,
         "2026-11-25 09:30:00", None, None, [], None),
        (10, 16, 4, "Bolu–Göynük: forest fire 15-17 August", "OPEN", None, None,
         "2026-11-26 13:00:00", None, None, [], None),
    ]
    for case in CASES:
        run_id = case[1]
        if match_counts[run_id] < 3:
            raise SystemExit(f"Case {case[0]} uses run {run_id} with only {match_counts[run_id]} matches; "
                             f"all runs: {match_counts}")
        if dict((r[0], r[7]) for r in RUNS)[run_id] != "COMPLETED":
            raise SystemExit(f"Case {case[0]} needs a COMPLETED run")

    section("review_cases (10): 4 CLOSED, 3 IN_REVIEW, 3 OPEN — and case_notes")
    out.append("-- case_id is assigned by the INSTEAD OF trigger as MAX + 1: 1 ... 10, gapless")
    out.append("-- (shown as RC-000001 ... RC-000010 by the views).")
    out.append("-- Order: open -> claim -> notes -> close, so every trigger sees a valid state.")
    note_count = 0
    for (c_id, run_id, opener, title, status, assignee, outcome, created, assigned, closed,
         notes, reason) in CASES:
        out.append(dialect.insert(
            "review_cases", ["analysis_run_id", "opened_by", "title", "created_at"],
            [[q(run_id), q(opener), q(title), q(created)]], explicit_id=False))
        if status == "OPEN":
            continue
        out.append(f"UPDATE review_cases SET status = 'IN_REVIEW', assigned_to = {assignee}, "
                   f"assigned_at = {q(assigned)} WHERE case_id = {c_id};")
        base = datetime.fromisoformat(assigned)
        note_rows = []
        for k, text in enumerate(notes, start=1):
            ts = (base + timedelta(hours=k)).strftime("%Y-%m-%d %H:%M:%S")
            if closed and ts >= closed:
                raise SystemExit(f"Note {k} of case {c_id} would be written after closure")
            note_rows.append([q(c_id), q(assignee), q(text), q(ts)])
        if note_rows:
            out.append(dialect.insert("case_notes", ["case_id", "author_id", "note_text", "created_at"],
                                      note_rows, explicit_id=False))
            note_count += len(note_rows)
        if status == "CLOSED":
            out.append(f"UPDATE review_cases SET status = 'CLOSED', outcome = {q(outcome)}, "
                       f"closure_reason = {q(reason)}, closed_at = {q(closed)} WHERE case_id = {c_id};")
    counts["review_cases"] = len(CASES)
    counts["case_notes"] = note_count

    out.extend(dialect.footer())
    out.append("")
    out.append("-- Row counts: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    return "\n".join(out) + "\n", {"counts": counts, "run_matches": match_counts}


DDL_FILE = ROOT / "sql" / "01_schema_ddl.sql"
REPORT_DIR = ROOT / "data" / "reports"
BEGIN_MARK = "-- BEGIN GENERATED turkiye_boundary"
END_MARK = "-- END GENERATED turkiye_boundary"


def write_boundary_function(wkt: str, source: str) -> None:
    ddl = DDL_FILE.read_text("utf-8")
    start = ddl.index(BEGIN_MARK) + len(BEGIN_MARK)
    end = ddl.index(END_MARK)
    body = f"\n        -- {source}\n        {q(wkt)}\n"
    DDL_FILE.write_text(ddl[:start] + body + ddl[end:], encoding="utf-8", newline="\n")


def write_report(batch_id: int, text: str) -> str:
    """Validation reports are files; the database keeps only their path."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    rel = f"data/reports/batch_{batch_id}_validation.txt"
    (ROOT / rel).write_text(text + "\n", encoding="utf-8", newline="\n")
    return rel


def main() -> None:
    sql, info = build(Dialect())
    target = ROOT / "sql" / "02_data_seed.sql"
    target.write_text(sql, encoding="utf-8", newline="\n")
    (ROOT / "data" / "seed_summary.json").write_text(json.dumps(info, indent=2) + "\n", "utf-8")
    print(f"Wrote {target.relative_to(ROOT)} ({len(sql) // 1024} KB)")
    print(json.dumps(info["counts"]))


if __name__ == "__main__":
    main()

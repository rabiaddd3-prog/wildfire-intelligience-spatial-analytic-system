"""Build app/map_art.json: the data behind the animated Türkiye map on the login page.

    python scripts/build_map_art.py

- outline : a hand-drawn approximate outline of Türkiye (Thrace + Anatolia, ~130 points),
            illustrative only (the study boundary in the database is a coarse polygon)
- hotspots: the 40 densest 0.5° grid cells of real vegetation fires (detection_type '0')
- forests : pine-tree positions around well-known forested regions (illustrative only)

The login page reads the JSON file, so it needs no database query before sign-in.
Uses Windows authentication against the local server (same as the setup scripts).
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "map_art.json"

# Equirectangular projection, x squeezed by cos(mid latitude) so Türkiye keeps its shape
LON0, LAT1, K = 25.4, 42.4, 50.0
COS = math.cos(math.radians(39.0))


def xy(lon: float, lat: float) -> tuple[float, float]:
    return round((lon - LON0) * COS * K, 1), round((LAT1 - lat) * K, 1)


# Forested regions (approximate centres, degrees) — Black Sea, Marmara, Aegean, Mediterranean
FOREST_CENTRES = [
    (41.45, 33.75), (41.25, 32.40), (40.85, 31.60), (41.10, 31.00), (40.70, 30.40), (41.30, 41.80),
    (41.00, 40.40), (40.85, 39.60), (40.95, 37.90), (41.05, 36.20), (40.15, 26.60), (39.60, 27.90),
    (39.20, 28.80), (38.40, 27.30), (37.80, 27.90), (37.15, 28.40), (36.85, 29.40), (37.00, 30.60),
    (36.90, 31.50), (36.75, 32.70), (36.80, 34.30), (37.40, 35.80), (37.60, 36.80), (37.70, 29.20),
    (40.35, 29.40), (41.75, 27.70), (40.55, 35.80),
]


# Hand-drawn outline (lat, lon), clockwise. Thrace and Anatolia are separate rings
# because the Sea of Marmara and the straits lie between them.
THRACE = [
    (41.98, 28.03), (41.63, 28.10), (41.35, 28.68), (41.22, 29.07), (41.05, 29.02), (41.00, 28.95),
    (40.98, 28.60), (41.07, 28.25), (40.97, 27.50), (40.80, 27.30), (40.60, 27.10), (40.42, 26.70),
    (40.20, 26.38), (40.05, 26.18), (40.30, 26.25), (40.50, 26.55), (40.62, 26.80), (40.60, 26.35),
    (40.72, 26.05), (41.00, 26.33), (41.30, 26.60), (41.72, 26.36), (41.85, 26.55), (42.00, 27.05),
    (41.97, 27.60),
]
ANATOLIA = [
    # Black Sea coast, west to east
    (41.20, 29.12), (41.18, 29.61), (41.15, 30.15), (41.12, 30.65), (41.09, 31.12), (41.46, 31.79),
    (41.75, 32.39), (41.89, 33.00), (41.98, 33.76), (42.03, 34.60), (42.08, 35.15), (41.80, 35.22),
    (41.73, 35.95), (41.29, 36.33), (41.40, 36.67), (41.21, 37.00), (41.13, 37.28), (40.98, 37.88),
    (40.92, 38.39), (41.00, 39.20), (41.00, 39.72), (41.03, 40.52), (41.25, 41.10), (41.40, 41.42),
    (41.52, 41.55),
    # Georgia, Armenia, Nakhchivan, Iran borders
    (41.58, 42.20), (41.50, 42.73), (41.25, 43.20), (41.10, 43.47), (40.65, 43.62), (40.30, 43.70),
    (40.05, 43.65), (40.05, 44.35), (39.85, 44.60), (39.70, 44.81), (39.40, 44.40), (39.00, 44.30),
    (38.60, 44.30), (38.30, 44.50), (37.90, 44.25), (37.60, 44.60), (37.15, 44.79),
    # Iraq and Syria borders, east to west
    (37.30, 44.30), (37.35, 43.60), (37.25, 42.80), (37.11, 42.36), (37.07, 41.22), (36.85, 40.05),
    (36.70, 38.95), (36.83, 38.00), (36.65, 37.10), (36.62, 36.65), (36.20, 36.60), (35.90, 36.06),
    (35.82, 35.92),
    # Mediterranean coast, east to west
    (36.07, 35.93), (36.42, 35.88), (36.59, 36.17), (36.85, 36.20), (36.77, 35.79), (36.57, 35.38),
    (36.80, 34.63), (36.60, 34.30), (36.30, 34.05), (36.32, 33.88), (36.15, 33.32), (36.02, 32.80),
    (36.27, 32.30), (36.54, 32.00), (36.78, 31.43), (36.88, 30.70), (36.60, 30.56), (36.20, 30.40),
    (36.30, 30.15), (36.20, 29.64), (36.62, 29.10), (36.72, 28.80), (36.85, 28.27), (36.68, 27.37),
    (36.80, 28.00),
    # Aegean coast, south to north
    (37.03, 28.30), (37.03, 27.43), (37.25, 27.60), (37.37, 27.25), (37.86, 27.26), (38.20, 26.83),
    (38.32, 26.30), (38.70, 26.45), (38.50, 26.80), (38.67, 26.75), (38.80, 26.95), (39.07, 26.89),
    (39.32, 26.69), (39.58, 27.00), (39.55, 26.60), (39.48, 26.07), (39.80, 26.15), (40.00, 26.18),
    (40.15, 26.40), (40.35, 26.69),
    # Sea of Marmara, south coast west to east, then the Bosphorus
    (40.40, 27.30), (40.50, 27.85), (40.35, 27.97), (40.38, 28.50), (40.38, 28.88), (40.43, 29.15),
    (40.66, 29.27), (40.76, 29.93), (40.76, 29.37), (40.82, 29.30), (40.98, 29.03),
]

LAKE_VAN = [(38.50, 42.30), (38.75, 42.55), (38.95, 42.85), (39.02, 43.25), (38.85, 43.45), (38.55, 43.30),
            (38.35, 42.95), (38.45, 42.60)]


def inside(px: float, py: float, ring: list[tuple[float, float]]) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def main() -> None:
    conn = pyodbc.connect("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=wildfire_db;"
                          "Trusted_Connection=yes;TrustServerCertificate=yes")
    cur = conn.cursor()
    rings = [[xy(lon, lat) for lat, lon in ring] for ring in (THRACE, ANATOLIA)]
    path = " ".join("M" + " L".join(f"{x},{y}" for x, y in r) + " Z" for r in rings)
    main_ring = rings[0] + rings[1]

    rows = cur.execute("""
        SELECT TOP 60 ROUND(location.Lat * 2, 0) / 2 AS la, ROUND(location.Long * 2, 0) / 2 AS lo, COUNT(*) AS n
          FROM dbo.fire_detections WHERE detection_type = '0'
         GROUP BY ROUND(location.Lat * 2, 0) / 2, ROUND(location.Long * 2, 0) / 2
         ORDER BY n DESC""").fetchall()
    lake = [xy(lon, lat) for lat, lon in LAKE_VAN]
    hotspots = []
    for r in rows:  # grid centres that fall in the sea or the lake are skipped
        x, y = xy(float(r.lo), float(r.la))
        if any(inside(x, y, ring) for ring in rings) and not inside(x, y, lake) and len(hotspots) < 40:
            hotspots.append({"x": x, "y": y, "n": int(r.n)})

    rnd = random.Random(42)
    forests = []
    for lat, lon in FOREST_CENTRES:
        for _ in range(5):
            x, y = xy(lon + rnd.uniform(-0.45, 0.45), lat + rnd.uniform(-0.25, 0.25))
            if any(inside(x, y, r) for r in rings):
                forests.append({"x": x, "y": y, "s": round(rnd.uniform(0.7, 1.2), 2)})

    xs = [x for x, _ in main_ring]
    ys = [y for _, y in main_ring]
    OUT.write_text(json.dumps({
        "viewbox": [round(min(xs) - 10), round(min(ys) - 10), round(max(xs) - min(xs) + 20), round(max(ys) - min(ys) + 20)],
        "outline": path, "lake": "M" + " L".join(f"{x},{y}" for x, y in lake) + " Z", "hotspots": hotspots, "forests": forests,
    }, separators=(",", ":")), "utf-8")
    print(f"{OUT}: {len(rings)} rings, {len(hotspots)} hotspots, {len(forests)} trees")


if __name__ == "__main__":
    main()

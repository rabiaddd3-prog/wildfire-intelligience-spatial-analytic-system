"""Export the live wildfire_db schema as a Crow's Foot ER diagram.

The diagram is read from SQL Server's catalog views (sys.tables, sys.columns,
sys.indexes, sys.foreign_keys), so it always matches the live database.

Output (docs/erd/):
  wildfire_db.mmd   Mermaid erDiagram (Crow's Foot), rendered by erd.html
  wildfire_db.dbml  the same schema for https://dbdiagram.io (Import -> DBML)
  erd.html          open in a browser to see the diagram and download SVG/PNG

Run:  python scripts/export_erd.py  [ODBC connection string]
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "erd"
DEFAULT_CONN = ("DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=wildfire_db;"
                "Trusted_Connection=yes;TrustServerCertificate=yes")

# Drawing order: the core flow first, lookup tables last.
ORDER = ["users", "satellites", "import_batches", "fire_detections",
         "monitoring_areas", "analysis_runs", "review_cases", "case_notes"]

COLUMNS = """
SELECT t.name, c.column_id, c.name, ty.name, c.max_length, c.precision, c.scale,
       c.is_nullable, c.is_computed, cc.definition
  FROM sys.tables t
  JOIN sys.columns c ON c.object_id = t.object_id
  JOIN sys.types ty  ON ty.user_type_id = c.user_type_id
  LEFT JOIN sys.computed_columns cc ON cc.object_id = c.object_id AND cc.column_id = c.column_id
 WHERE t.is_ms_shipped = 0
 ORDER BY t.name, c.column_id"""

INDEXES = """
SELECT t.name, i.name, i.is_primary_key, i.is_unique, i.has_filter, i.filter_definition,
       STRING_AGG(c.name, ',') WITHIN GROUP (ORDER BY ic.key_ordinal)
  FROM sys.indexes i
  JOIN sys.tables t         ON t.object_id = i.object_id
  JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.key_ordinal > 0
  JOIN sys.columns c        ON c.object_id = ic.object_id AND c.column_id = ic.column_id
 WHERE i.is_unique = 1
 GROUP BY t.name, i.name, i.is_primary_key, i.is_unique, i.has_filter, i.filter_definition"""

FOREIGN_KEYS = """
SELECT fk.name, OBJECT_NAME(fk.parent_object_id), COL_NAME(fc.parent_object_id, fc.parent_column_id),
       OBJECT_NAME(fk.referenced_object_id), COL_NAME(fc.referenced_object_id, fc.referenced_column_id),
       fk.delete_referential_action_desc
  FROM sys.foreign_keys fk
  JOIN sys.foreign_key_columns fc ON fc.constraint_object_id = fk.object_id
 ORDER BY 2, 3"""


def sql_type(name: str, max_length: int, precision: int, scale: int) -> str:
    if name in ("varchar", "char", "nvarchar", "nchar"):
        if max_length == -1:
            return f"{name}(max)"
        return f"{name}({max_length // 2 if name.startswith('n') else max_length})"
    if name in ("decimal", "numeric"):
        return f"{name}({precision},{scale})"
    if name == "datetime2":
        return f"datetime2({scale})"
    return name


def load(conn_str: str):
    cur = pyodbc.connect(conn_str).cursor()
    columns = defaultdict(list)
    for tbl, _, col, ty, ml, pr, sc, nullable, computed, definition in cur.execute(COLUMNS):
        columns[tbl].append(dict(name=col, type=sql_type(ty, ml, pr, sc), null=bool(nullable),
                                 computed=definition if computed else None))
    pk, single_uq, composite_uq = defaultdict(set), defaultdict(dict), defaultdict(list)
    for tbl, idx, is_pk, _, has_filter, flt, cols in cur.execute(INDEXES):
        cols = cols.split(",")
        if is_pk:
            pk[tbl].update(cols)
        elif len(cols) == 1:
            single_uq[tbl][cols[0]] = (idx, flt if has_filter else None)
        else:
            composite_uq[tbl].append((idx, cols, flt if has_filter else None))
    for keys in composite_uq.values():  # stable UQ1, UQ2 numbering
        keys.sort()
    fks = [dict(name=n, child=c, col=cc, parent=p, pcol=pc, on_delete=d) for n, c, cc, p, pc, d in cur.execute(FOREIGN_KEYS)]
    return columns, pk, single_uq, composite_uq, fks


def mermaid(columns, pk, single_uq, composite_uq, fks) -> str:
    fk_cols = {(f["child"], f["col"]) for f in fks}
    lines = ["erDiagram"]
    for tbl in ORDER:
        lines.append(f"    {tbl} {{")
        for c in columns[tbl]:
            keys = [k for k, on in (("PK", c["name"] in pk[tbl]), ("FK", (tbl, c["name"]) in fk_cols),
                                    ("UK", c["name"] in single_uq[tbl])) if on]
            notes = []
            if c["null"] and not c["computed"]:
                notes.append("NULL")
            if c["computed"]:
                notes.append("computed, PERSISTED")
            uq = single_uq[tbl].get(c["name"])
            if uq and uq[1]:
                notes.append("filtered unique")
            for n, (_, cols, _) in enumerate(composite_uq[tbl], start=1):
                if c["name"] in cols:
                    notes.append(f"UQ{n}")
            # Mermaid types may not contain commas or spaces.
            ty = c["type"].replace(",", "_")
            line = f"        {ty} {c['name']}"
            if keys:
                line += " " + ", ".join(keys)
            if notes:
                line += ' "' + "; ".join(notes) + '"'
            lines.append(line)
        lines.append("    }")
    for f in fks:
        child_cols = {c["name"]: c for c in columns[f["child"]]}
        nullable = child_cols[f["col"]]["null"]
        unique = f["col"] in single_uq[f["child"]]
        parent_end = "|o" if nullable else "||"
        child_end = "o|" if unique else "o{"
        lines.append(f'    {f["parent"]} {parent_end}--{child_end} {f["child"]} : "{f["col"]}"')
    return "\n".join(lines) + "\n"


def dbml(columns, pk, single_uq, composite_uq, fks) -> str:
    out = ['Project wildfire_db {', "  database_type: 'SQLServer'",
           "  Note: 'Squad 08 - Wildfire Intelligence & Spatial Analytics System. Generated from the live database by scripts/export_erd.py.'",
           "}", ""]
    for tbl in ORDER:
        out.append(f"Table {tbl} {{")
        for c in columns[tbl]:
            settings = []
            if c["name"] in pk[tbl]:
                settings.append("pk")
            uq = single_uq[tbl].get(c["name"])
            if uq and not uq[1]:
                settings.append("unique")
            settings.append("null" if c["null"] else "not null")
            if c["computed"]:
                settings.append(f"note: 'computed PERSISTED: {c['computed'].replace(chr(39), chr(34))}'")
            elif uq and uq[1]:
                settings.append(f"note: 'unique where {uq[1].replace(chr(39), chr(34))}'")
            out.append(f'  {c["name"]} "{c["type"]}" [{", ".join(settings)}]')
        if composite_uq[tbl]:
            out.append("  indexes {")
            for idx, cols, flt in composite_uq[tbl]:
                out.append(f"    ({', '.join(cols)}) [unique, name: '{idx}']")
            out.append("  }")
        out.append("}")
        out.append("")
    for f in fks:
        rel = "-" if f["col"] in single_uq[f["child"]] else ">"
        out.append(f'Ref {f["name"]}: {f["child"]}.{f["col"]} {rel} {f["parent"]}.{f["pcol"]} '
                   f'[delete: no action, update: no action]')
    return "\n".join(out) + "\n"


HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>wildfire_db - Crow's Foot ERD (Squad 08)</title>
<style>
  body { font-family: Calibri, Arial, sans-serif; margin: 24px; background: #fff; color: #111; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  p  { margin: 0 0 12px; font-size: 13px; color: #444; }
  .legend { font-size: 12px; color: #333; margin-top: 12px; }
  @media print { .noprint { display: none; } }
</style>
</head>
<body>
<h1>Wildfire Intelligence &amp; Spatial Analytics System &mdash; physical ERD</h1>
<p>Microsoft SQL Server &middot; database <code>wildfire_db</code> &middot; 8 tables (Lab 2 ERD + detection_type) &middot; 12 foreign keys &middot; BCNF &middot; Squad 08.
Generated from the live database catalog by <code>scripts/export_erd.py</code>.</p>
<pre class="mermaid">
__DIAGRAM__
</pre>
<div class="legend">
<b>Notation (Crow's Foot):</b> || exactly one &middot; |o zero or one &middot; o{ zero or many &middot; o| zero or one.
PK primary key &middot; FK foreign key (ON DELETE NO ACTION ON UPDATE NO ACTION) &middot; UK unique.
"NULL" marks the only nullable columns; every other column is NOT NULL.
"filtered unique": unique index on <code>file_sha256</code> WHERE status IN ('PENDING','VALIDATING','COMPLETED') (BR-03).
The Türkiye study boundary is the function <code>dbo.turkiye_boundary()</code>, not a table (as in Lab 2).
__COMPOSITE__
Types such as decimal(8_5) mean DECIMAL(8,5).
</div>
<p class="noprint"><button id="svg">Download SVG</button> <button id="png">Download PNG</button></p>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
  mermaid.initialize({ startOnLoad: false, theme: "neutral", htmlLabels: false, fontFamily: "Arial, Helvetica, sans-serif", er: { layoutDirection: "TB", minEntityWidth: 120 } });
  await mermaid.run({ querySelector: "pre.mermaid" });
  document.body.dataset.rendered = "yes";
  const svg = () => document.querySelector("pre.mermaid svg");
  const save = (url, name) => Object.assign(document.createElement("a"), { href: url, download: name }).click();
  const svgText = () => new XMLSerializer().serializeToString(svg());
  document.getElementById("svg").onclick = () =>
    save(URL.createObjectURL(new Blob([svgText()], { type: "image/svg+xml" })), "wildfire_db_erd.svg");
  document.getElementById("png").onclick = () => {
    const box = svg().getBBox(), scale = 2, img = new Image();
    img.onload = () => {
      const c = Object.assign(document.createElement("canvas"), { width: (box.width + 40) * scale, height: (box.height + 40) * scale });
      const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
      g.drawImage(img, 0, 0, c.width, c.height); save(c.toDataURL("image/png"), "wildfire_db_erd.png");
    };
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgText());
  };
</script>
</body>
</html>
"""


def main() -> None:
    conn_str = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CONN
    schema = load(conn_str)
    missing = set(schema[0]) - set(ORDER)
    if missing:
        raise SystemExit(f"tables missing from ORDER: {sorted(missing)}")
    OUT.mkdir(parents=True, exist_ok=True)
    mmd = mermaid(*schema)
    (OUT / "wildfire_db.mmd").write_text(mmd, encoding="utf-8", newline="\n")
    (OUT / "wildfire_db.dbml").write_text(dbml(*schema), encoding="utf-8", newline="\n")
    composite = " ".join(
        f"Composite unique keys of <code>{tbl}</code>: "
        + ", ".join(f"UQ{n} = ({', '.join(cols)})" for n, (_, cols, _) in enumerate(keys, start=1)) + "."
        for tbl, keys in sorted(schema[3].items()) if keys)
    html = HTML.replace("__DIAGRAM__", mmd.rstrip()).replace("__COMPOSITE__", composite)
    (OUT / "erd.html").write_text(html, encoding="utf-8", newline="\n")
    print(f"{len(schema[0])} tables, {len(schema[4])} foreign keys -> {OUT}")


if __name__ == "__main__":
    main()

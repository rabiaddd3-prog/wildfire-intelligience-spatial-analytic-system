"""Build report/Squad_08_DetailedReport.pdf (the longer study version) from report/report.md.

    python scripts/build_report.py

Needs: pip install markdown pymupdf, and Microsoft Edge (prints the HTML to PDF).
report/report_data.json holds live evidence (query results, counts, lock demo) captured
from the seeded database; the PDF builds from it without a database connection.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

import markdown
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
DATA = json.loads((REPORT / "report_data.json").read_text("utf-8"))
EDGE = Path(r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")

SCREENS = [
    ("01_login", "Login page (passwords are PBKDF2 hashes in <code>users.password_hash</code>)."),
    ("02_dashboard", "Live dashboard: KPIs and charts read from the Conger views; 22.2 % of detections are static sources."),
    ("03_import_success", "<b>Create</b> — importing the July 2025 FIRMS file: 5,469 rows validated and published in one transaction."),
    ("04_import_duplicate_2601", "The 2024-08 file uploaded again → <b>error 2601</b> from the filtered unique index on the SHA-256 (BR-03)."),
    ("05_area_update", "<b>Update</b> — a monitoring area renamed."),
    ("06_area_delete_547", "<b>Delete</b> of an area used by analyses → <b>error 547</b> (REFERENCE constraint); archive instead."),
    ("07_area_outside_50007", "An area drawn over Bavaria → <b>error 50007</b>: BR-07, outside <code>turkiye_boundary()</code>."),
    ("08_satellite_duplicate_2627", "Adding satellite code SNPP twice → <b>error 2627</b> (UNIQUE constraint)."),
    ("09_satellite_delete_547", "Deleting satellite SNPP, used by imported files → <b>error 547</b>."),
    ("10_users_admin", "Users as ADMIN: full data; create, deactivate, delete, anonymize (KVKK)."),
    ("11_analyses_map", "Analyses: every count comes from <code>v_analysis_run_summary</code> (nothing stored); below the table the page maps the matching detections."),
    ("12_case_claim_ok", "An analyst claims an OPEN case through <code>sp_claim_review_case</code> (row lock)."),
    ("13_case_claim_50012", "Claiming the same case again → <b>error 50012</b> (BR-12)."),
    ("14_users_viewer_masked", "Users as VIEWER: names and e-mails masked by <code>v_users_masked</code> (BR-18)."),
]


def table(columns, rows, cls="data") -> str:
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def include(path: str) -> str:
    text = (ROOT / path).read_text("utf-8")
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    lines = [("- " + l) if re.match(r"^\[\d+\] ", l) else l for l in lines]  # source lists
    return "\n".join(lines)  # the document's ## headings become subsections of the report's #


def queries() -> str:
    parts = []
    for q in DATA["queries"]:
        title = q["title"]
        tech = re.search(r"\(([^)]*)\)\s*$", title)
        parts.append(f"## {q['id']}. {html.escape(title)}\n")
        parts.append(f"<p class='question'><b>Business question:</b> {html.escape(q['question'].strip(chr(34)))}</p>\n")
        if tech:
            parts.append(f"<p class='tech'><b>Techniques:</b> {html.escape(tech.group(1))}</p>\n")
        parts.append(f"<pre><code>{html.escape(q['sql'])}</code></pre>\n")
        shown = len(q["rows"])
        parts.append(f"<p class='result'>Result: {q['total']} rows ({q['ms']} ms); first {shown} shown.</p>\n")
        parts.append(table(q["columns"], q["rows"], "data small") + "\n")
    return "\n".join(parts)


def views() -> str:
    parts = []
    for name, v in DATA["views"].items():
        parts.append(f"<p class='viewname'><b><code>{name}</code></b> — sample output</p>")
        parts.append(table(v["columns"], v["rows"], "data small"))
    return "\n".join(parts)


def objects() -> str:
    o = DATA["objects"]
    labels = [("tables", "Tables"), ("checks", "Named CHECK constraints"), ("fks", "Foreign keys"),
              ("triggers", "Triggers (14 AFTER, 1 INSTEAD OF)"), ("procedures", "Stored procedures"),
              ("functions", "Functions"), ("views", "Views"), ("filtered_indexes", "Filtered unique indexes"),
              ("spatial_indexes", "Spatial indexes")]
    return table(["Object type", "Count"], [(l, o[k]) for k, l in labels], "data narrow")


def counts() -> str:
    c = DATA["counts"]
    total = sum(c.values())
    rows = [(k, f"{v:,}") for k, v in c.items()] + [("total", f"{total:,}")]
    return table(["Table", "Rows after 02_data_seed.sql"], rows, "data narrow")


def glance() -> str:
    o, c = DATA["objects"], DATA["counts"]
    rows = [(f"{c['fire_detections']:,}", "real NASA FIRMS detections"),
            (o["tables"], "tables (Lab 2 ERD + one column)"),
            (o["checks"] + o["fks"] + o["triggers"], "constraints and triggers enforcing BR-01 … BR-18"),
            ("39 / 39", "automated rule tests passing"),
            (len(DATA["queries"]), "analytics queries (CTE, window functions, recursive CTE, ROLLUP)"),
            ("7", "application screens with full CRUD")]
    return table(["", ""], rows, "glance-t")


def screens() -> str:
    out = []
    for i, (name, cap) in enumerate(SCREENS, start=1):
        out.append(f'<figure class="screen"><img src="../docs/screenshots/{name}.png">'
                   f"<figcaption>Screen {i} — {cap}</figcaption></figure>")
    return "\n".join(out)


def lock() -> str:
    return "<pre class='log'><code>" + html.escape("\n".join(DATA["lock_demo"])) + "</code></pre>"


CSS = """
@page { size: A4; margin: 18mm 17mm 20mm 17mm; }
body { font-family: Calibri, 'Segoe UI', Arial, sans-serif; font-size: 11pt; line-height: 1.15; color: #111; }
h1 { font-size: 18pt; color: #8c1c13; border-bottom: 2px solid #8c1c13; padding-bottom: 3px;
     break-before: page; margin-top: 0; }
h2 { font-size: 13.5pt; color: #8c1c13; margin: 16px 0 6px; break-after: avoid; }
h3 { font-size: 12pt; margin: 12px 0 4px; break-after: avoid; }
h4 { font-size: 11pt; margin: 10px 0 4px; break-after: avoid; }
p { margin: 5px 0; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 9.5pt; }
tr { break-inside: avoid; }
th, td { border: 1px solid #bdbdbd; padding: 3px 5px; text-align: left; vertical-align: top; }
th { background: #f3e6e4; }
table.small { font-size: 8pt; }
table.narrow { width: auto; min-width: 50%; }
code { font-family: Consolas, monospace; font-size: 9pt; }
pre { background: #f7f7f7; border: 1px solid #ddd; padding: 6px 8px; font-size: 7.6pt; line-height: 1.2;
      white-space: pre-wrap; word-break: break-word; }
pre code { font-size: 7.6pt; }
pre.log, pre.log code { font-size: 8.5pt; background: #111; color: #e6e6e6; }
blockquote { margin: 8px 0; padding: 4px 10px; border-left: 4px solid #c98a2c; background: #fdf6ea; }
figure { margin: 10px 0; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; border: 1px solid #ccc; }
figure.screen img { max-width: 165mm; max-height: 112mm; }
figure.erd { break-before: page; }
figure.erd img { max-height: 232mm; }
figcaption { font-size: 9pt; color: #444; margin-top: 3px; }
.cover { text-align: center; }
.cover table { width: 70%; margin: 10px auto; font-size: 11pt; }
.ghlink { text-align: left; font-size: 11pt; background: #eef4ff; border: 1px solid #9db7e8; padding: 6px 8px; }
.uni { margin-top: 26px; color: #444; }
h1.title { border: none; break-before: avoid; font-size: 24pt; margin-top: 26px; color: #8c1c13; }
.subtitle { font-size: 13pt; color: #333; margin-bottom: 16px; }
.meta { color: #333; margin-top: 10px; }
.glance { text-align: left; margin-top: 22px; border: 1px solid #ddd; padding: 8px 12px; background: #fafafa; }
table.glance-t { width: 100%; }
table.glance-t thead { display: none; }
table.glance-t td { border: none; border-bottom: 1px solid #eee; }
table.glance-t td:first-child { font-weight: bold; color: #8c1c13; width: 22%; text-align: right; }
.toc { break-before: page; }
.toc h2 { font-size: 16pt; }
.todo { background: #fff3a8; padding: 0 3px; }
.todo-box { background: #fff8cc; border: 1px dashed #c9a400; padding: 6px 10px; margin: 8px 0; }
.todo-para { background: #fffbe0; border: 1px dashed #d8c060; padding: 22px 10px; color: #7a6a00; }
.question, .tech, .result { margin: 3px 0; }
.result { font-size: 9pt; color: #444; }
ul.sources { font-size: 8.5pt; margin: 2px 0; padding-left: 18px; } ul.sources li { margin: 0; }
.viewname { margin-top: 10px; }
"""


def main() -> None:
    src = (REPORT / "report.md").read_text("utf-8")
    src = re.sub(r"\{\{include:([^}]+)\}\}", lambda m: include(m.group(1)), src)
    for key, fn in {"queries": queries, "views": views, "objects": objects, "counts": counts,
                    "glance": glance, "screens": screens, "lock": lock}.items():
        src = src.replace("{{" + key + "}}", fn())
    src = re.sub(r'<div class="([^"]+)">', r'<div class="\1" markdown="1">', src)
    body = markdown.markdown(src, extensions=["tables", "fenced_code", "sane_lists", "md_in_html"])
    body = body.replace("<ul>\n<li>[", "<ul class=\"sources\">\n<li>[")
    body = body.replace("<h2>Sources</h2>\n<ul class=\"sources\">", "<h4>Sources</h4>\n<ul class=\"sources\">")
    page = (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Squad 08 Final Report</title>"
            f"<style>{CSS}</style></head><body>{body}</body></html>")
    html_path = REPORT / "Squad_08_DetailedReport.html"
    html_path.write_text(page, encoding="utf-8")

    raw = REPORT / "_raw.pdf"
    profile = Path(tempfile.mkdtemp(prefix="edge-report-"))
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={profile}",
                    f"--print-to-pdf={raw}", html_path.resolve().as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)

    doc = pymupdf.open(raw)
    n = doc.page_count
    for i, pg in enumerate(doc, start=1):
        if i == 1:
            continue
        r = pg.rect
        pg.insert_text((r.x0 + 48, r.y1 - 28), "Squad 08 — Wildfire Intelligence & Spatial Analytics System",
                       fontsize=8, color=(0.4, 0.4, 0.4))
        pg.insert_text((r.x1 - 100, r.y1 - 28), f"Page {i} of {n}", fontsize=8, color=(0.4, 0.4, 0.4))
    out = REPORT / "Squad_08_DetailedReport.pdf"
    doc.save(out)
    doc.close()
    raw.unlink()
    print(f"{out} ({n} pages)")


if __name__ == "__main__":
    main()

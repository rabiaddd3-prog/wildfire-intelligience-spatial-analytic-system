"""Build report/Squad_08_FinalReport.pdf (the submitted, 'plain English' version).

    python scripts/build_final_report.py

Needs pymupdf and Microsoft Edge. Query results come from report/report_data.json
(captured from the seeded database), so no database connection is needed.
"""
from __future__ import annotations

import html
import json
import subprocess
import tempfile
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
ASSETS = REPORT / "assets"
DATA = json.loads((REPORT / "report_data.json").read_text("utf-8"))
EDGE = Path(r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
OUT_PDF = REPORT / "Squad_08_FinalReport.pdf"
OUT_HTML = REPORT / "Squad_08_FinalReport.html"
REPO = "https://github.com/rabiaddd3-prog/wildfire-intelligience-spatial-analytic-system"
TITLE = "Wildfire Intelligence &amp; Spatial Analytics System"


def esc(s: str) -> str:
    return html.escape(str(s))


def table(cols, rows, cls="", right=()):
    head = "".join(f'<th class="{"r" if i in right else ""}">{c}</th>' for i, c in enumerate(cols))
    body = "".join("<tr>" + "".join(f'<td class="{"r" if i in right else ""}">{v}</td>'
                                    for i, v in enumerate(r)) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def query(qid):
    return next(q for q in DATA["queries"] if q["id"] == qid)


def proc_source() -> str:
    ddl = (ROOT / "sql/01_schema_ddl.sql").read_text("utf-8")
    start = ddl.index("CREATE PROCEDURE dbo.sp_claim_review_case")
    end = ddl.index("END;", ddl.index("END CATCH", start)) + 4
    lines = [l for l in ddl[start:end].splitlines() if not l.strip().startswith("--")]
    return "\n".join(lines)


def q1_table():
    q = query("Q1")
    rows = [(esc(r[0]), r[1], r[2], r[3], r[4] + "x", r[5]) for r in q["rows"][:6]]
    return table(q["columns"], rows, "data keep", right=(2, 3, 4, 5))


def q3_table():
    q = query("Q3")
    rows = [(r[0], r[1], f"{int(r[2]):,}", f"{int(r[3]):,}", f"{int(r[4]):,}", r[5], r[6] + "%")
            for r in q["rows"]]
    return table(q["columns"], rows, "data keep", right=(2, 3, 4, 5, 6))


def batch_view():
    v = DATA["views"]["v_batch_statistics"]
    rows = []
    for r in v["rows"]:
        det, veg, sta = int(r[2]), int(r[3]), int(r[4])
        pct = f"{sta} ({100 * sta / det:.1f}%)" if det else "0"
        rows.append((r[0], r[1], f"{det:,}", f"{veg:,}", pct, r[5] or "NULL",
                     (r[6] + "%") if r[6] else "NULL"))
    return table(v["columns"], rows, "data", right=(0, 2, 3, 4, 5, 6))


SHOTS = [
    ("02_dashboard", "Dashboard (Read): KPI cards and the fire map, all computed live from the views."),
    ("03_import_success", "CSV import (Create): a new FIRMS file is checked and saved as a batch."),
    ("04_import_duplicate_2601", "Same file uploaded again: SQL Server blocks it with <b>error 2601</b> (BR-03)."),
    ("06_area_delete_547", "Deleting an area that analyses still use: blocked with <b>error 547</b>."),
    ("13_case_claim_50012", "Claiming a case that is already taken: <b>error 50012</b> (BR-12)."),
    ("14_users_viewer_masked", "A VIEWER sees masked names and e-mails (KVKK, BR-18)."),
]


def shots():
    cells = []
    for i, (name, cap) in enumerate(SHOTS):
        cells.append(f'<div class="shot"><img src="../docs/screenshots/{name}.png">'
                     f'<div class="cap"><b>({chr(97 + i)})</b> {cap}</div></div>')
    return '<div class="shots">' + "".join(cells) + "</div>"


CSS = """
@page { size: A4; margin: 20mm 18mm 20mm 18mm; }
@page cover { margin: 0; }
@page wide { size: A4 landscape; margin: 14mm 14mm 16mm 14mm; }
body { font-family: Calibri, 'Segoe UI', Arial, sans-serif; font-size: 11pt; line-height: 1.32; color: #222; margin: 0; }
.cover { page: cover; break-after: page; }
.cover img { width: 210mm; height: 296.5mm; display: block; object-fit: cover; }
.wide { page: wide; }
h1 { font-family: Cambria, Georgia, serif; font-size: 21pt; color: #8a3a12; margin: 0 0 10px;
     padding-bottom: 5px; border-bottom: 1px solid #ccc; break-after: avoid; }
h1.new { break-before: page; }
h1.cont { margin-top: 26px; }
h2 { font-family: Cambria, Georgia, serif; font-size: 14pt; color: #5a2a10; margin: 16px 0 5px; break-after: avoid; }
p { margin: 5px 0 7px; }
ul, ol { margin: 4px 0 8px; padding-left: 22px; }
li { margin: 3px 0; }
li::marker { color: #b4541a; font-weight: bold; }
a { color: #1a4f8a; }
code { font-family: Consolas, monospace; font-size: 9.3pt; color: #8a3a12; }
pre { background: #f6f2ee; border-left: 3px solid #b4541a; padding: 6px 10px; margin: 4px 0 10px;
      font-size: 7.9pt; line-height: 1.25; white-space: pre-wrap; break-inside: avoid; }
pre code { color: #333; font-size: 7.9pt; }
.codecap { font-size: 9pt; color: #777; margin: 8px 0 0; }
.codecap b { color: #8a3a12; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 12px; font-size: 9.4pt; line-height: 1.3; }
tr { break-inside: avoid; }
th { color: #8a3a12; text-align: left; border-bottom: 2px solid #8a3a12; padding: 4px 6px; }
td { border-bottom: 1px solid #ddd; padding: 4px 6px; vertical-align: top; }
td:first-child { font-weight: bold; white-space: nowrap; }
table.keep { break-inside: avoid; }
table.small { font-size: 8.6pt; line-height: 1.2; }
table.small td, table.small th { padding: 3px 5px; }
table.small code { font-size: 8pt; }
table.plain td:first-child { font-weight: normal; }
.r { text-align: right; }
.note { background: #f6f2ee; border-left: 4px solid #8a3a12; padding: 6px 12px; margin: 10px 0; font-size: 10pt; }
.note b.t { color: #8a3a12; display: block; }
figure { margin: 8px 0 12px; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; }
figcaption { font-size: 9pt; color: #666; text-align: left; margin-top: 4px; }
figcaption b, .tcap b { color: #8a3a12; }
.tcap { font-size: 9.5pt; color: #666; margin: 8px 0 0; break-after: avoid; }
.shots { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; margin-top: 6px; }
.shot { break-inside: avoid; }
.shot img { width: 100%; border: 1px solid #ccc; display: block; }
.shot .cap { font-size: 8.8pt; color: #444; margin-top: 2px; line-height: 1.25; }
.toc li { margin: 2px 0; }
.toc span { color: #777; }
.refl b { color: #8a3a12; }
.refs p { padding-left: 30px; text-indent: -30px; font-size: 9.6pt; margin: 3px 0; }
.refs b { color: #8a3a12; }
"""


def body() -> str:
    c = DATA["counts"]
    seed_total = sum(c.values())
    lock = DATA["lock_demo"]
    return f"""
<div class="cover"><img src="assets/cover.jpg"></div>

<h1>Overview</h1>
<p>The <b>Wildfire Intelligence &amp; Spatial Analytics System</b> is a database project by Squad 08.
It runs on <b>Microsoft SQL Server</b> and has a working web app (Streamlit) on top.
The system takes real fire data from NASA satellites for Türkiye, checks it, stores it,
analyses it and keeps a record of every review an analyst makes.</p>
<p>Why we built it: today people either use spreadsheets (free, but nobody can check who changed what)
or expensive commercial tools. Our system sits between the two.</p>
<p><b>Source code and setup steps:</b> <a href="{REPO}">{REPO}</a></p>

<h2>Key numbers</h2>
<ul>
<li><b>10,999</b> real fire detections from the NASA FIRMS VIIRS satellite (July–August 2024).</li>
<li><b>8 tables</b>, all in BCNF, protected by <b>40 CHECK rules, 12 foreign keys and 15 triggers</b>.</li>
<li><b>5 views</b> that calculate totals when you ask, so no total is stored in a table.</li>
<li><b>39 of 39</b> automatic rule tests pass.</li>
<li><b>8 analysis queries</b>, and row locking so two analysts cannot take the same case.</li>
</ul>

<h2>Contents</h2>
<ol class="toc">
<li><b>Purpose and problem</b> <span>– what the data shows and how we compare with other tools</span></li>
<li><b>Changes from Lab 1 to Lab 3</b> <span>– what we fixed and the one new column</span></li>
<li><b>ER diagram</b> <span>– the final 8-table design</span></li>
<li><b>Normalization (1NF to BCNF)</b> <span>– how the big table was split, with proofs</span></li>
<li><b>Steve Conger views and data protection</b> <span>– totals computed on demand</span></li>
<li><b>SQL scripts, seed data and locking</b> <span>– the files, the data and race-condition control</span></li>
<li><b>Analysis queries</b> <span>– 8 queries, 2 shown with results</span></li>
<li><b>Web application</b> <span>– CRUD screens and error messages</span></li>
<li><b>Business rules and KVKK</b> <span>– every rule and the SQL object that enforces it</span></li>
<li><b>AI audit and member reflections</b></li>
<li><b>Conclusion and references</b></li>
</ol>

<div class="note"><b class="t">Which database?</b>
The Lab 3 sheet is written for MySQL. Our instructor asked us to use <b>Microsoft SQL Server</b>,
so we use SQL Server Management Studio (SSMS) instead of MySQL Workbench.
Each MySQL item has a direct SQL Server match:
error 1062 (duplicate) = <b>2627 / 2601</b>; errors 1451/1452 (foreign key) = <b>547</b>;
<code>SELECT … FOR UPDATE</code> = <code>WITH (UPDLOCK, HOLDLOCK, ROWLOCK)</code>;
<code>ON DELETE RESTRICT</code> = <code>ON DELETE NO ACTION</code>;
<code>SIGNAL SQLSTATE '45000'</code> = <code>THROW 500xx</code>;
utf8mb4 = <code>NVARCHAR</code>.</div>

<h1 class="new">1. Purpose and problem</h1>
<h2>1.1 What the system does</h2>
<p>NASA FIRMS gives satellite fire data as CSV files. Before anyone can trust a file, we must check it,
know where it came from, compare it with the areas we care about, and let an analyst review it.
A satellite "hotspot" only means <i>something hot</i> was seen. It does not prove a forest fire.
That is why a person always reviews the result. The system does four things:</p>
<ul>
<li><b>Import with a record of the source.</b> Every CSV is checked. We save its file name, satellite,
product, version, date range, who uploaded it and its SHA-256 fingerprint.</li>
<li><b>Store points on the map.</b> Each detection has a UTC time, a GPS point (GEOGRAPHY, SRID 4326),
confidence, fire power (FRP, in MW), day/night flag and detection type (0–3).</li>
<li><b>Repeatable analysis.</b> Detections are matched with monitoring areas (polygons).
The filters are saved with the analysis and cannot change later.</li>
<li><b>Controlled review.</b> Only an active analyst can take a case. Notes can be added but never
edited or deleted. A case moves OPEN → IN_REVIEW → CLOSED and never goes back.</li>
</ul>
<p><b>Scope.</b> 10,999 real detections over Türkiye from July–August 2024, plus sample users, areas,
analyses and cases. The system is for checking a fire season afterwards. Live alarms and
fire-spread prediction are not part of it.</p>

<h2>1.2 The problem, shown with our own data</h2>
<p>We looked at the full NASA archive for Türkiye (87,598 rows, Oct 2023 – Oct 2025) and at our
July–August 2024 data (10,999 rows). We found three problems that spreadsheets miss:</p>
<ul>
<li><b>Factories counted as fires (type 2).</b> 26.5% of the archive and <b>22.2%</b> of our data
(2,439 rows) are heat from factories, cement plants and refineries, not fires.
If you do not filter them, fire counts are more than a fifth too high.
Example: in İzmir, 42 of 183 detections are factories.</li>
<li><b>Points at sea (type 3).</b> 49 of our rows are over the sea. They must be kept apart from forest totals.</li>
<li><b>One-day peaks.</b> In Aydın–Muğla, 122 of 279 August detections (43.7%) fall on 16 August.
If the same file is uploaded twice, these peak days double. Our system blocks this.</li>
</ul>

<h2>1.3 Comparison with other tools</h2>
{table(["Feature", "FIRMS CSV + Excel", "OroraTech [3]", "Esri ArcGIS [4]", "Our system"], [
("Where the file came from", "Lost once opened in Excel", "Not public", "Not public", "SHA-256, product, version, uploader saved"),
("Stops duplicate uploads", "No", "Product-specific", "Depends on setup", "Unique index (error 2601) + overlap trigger"),
("Repeatable filters", "Only in the analyst's head", "Saved views", "Saved maps", "Filters frozen inside each analysis"),
("Factory / sea points separated", "Only by hand", "Paid feature", "Depends on setup", "<code>detection_type</code> column + views"),
("One analyst per case", "E-mail and chat", "Paid", "Paid", "<code>sp_claim_review_case</code> with row lock"),
("Audit trail and KVKK", "Files can be edited", "GDPR policy", "Company policy", "Notes cannot be edited; names masked"),
("Cost", "Free, but many mistakes", "Subscription", "Licence", "One SQL Server + a Python app"),
], "small")}

<h1 class="new">2. Changes from Lab 1 to Lab 3</h1>
<p>Lab 1 described the business and its rules. Lab 2 turned them into an ER diagram with 8 tables
(written for PostgreSQL). In Lab 3 we kept the same 8 tables, moved to SQL Server, fixed the
places where Lab 1 and Lab 2 disagreed, and added <b>one</b> column: <code>detection_type</code>.</p>

<h2>2.1 Problems we fixed</h2>
{table(["#", "Problem", "Lab 3 decision"], [
("A-1", "<code>outcome</code> values were different in Lab 1 and Lab 2 (Lab 2 had CONFIRMED).",
 "We use the Lab 1 values NO_FURTHER_ACTION and FOLLOW_UP_REQUIRED, because a satellite cannot confirm a fire on the ground."),
("A-2", "The confidence filter had different names (HIGH vs HIGH_ONLY).",
 "One set: ALL, NOMINAL_HIGH, HIGH (<code>ck_analysis_runs_confidence</code>)."),
("A-3", "<code>frp_mw</code> was nullable in Lab 1 but NOT NULL in Lab 2.",
 "NULL is allowed, but never negative: <code>CHECK (frp_mw IS NULL OR frp_mw &gt;= 0)</code> (BR-06)."),
("A-4", "Lab 2 only partly checked the case states.",
 "One rule, <code>ck_review_cases_state</code>, checks OPEN, IN_REVIEW and CLOSED fully."),
("A-5", "Team roles were different in Lab 1 and Lab 2.",
 "Final Lab 3 roles: Esra Polat (BO), Bade Kaya (DD), Rabia Demir (CED), Kübra Nur Türdü (AID)."),
("B-1", "No column for the FIRMS detection type.",
 "Added <code>detection_type CHAR(1)</code> with <code>CHECK IN ('0','1','2','3')</code>. This is the only new column."),
("B-2", "Legal case numbers must have no gaps, but IDENTITY leaves gaps after a rollback.",
 "<code>case_id</code> is given by an INSTEAD OF INSERT trigger with a lock. Shown as RC-000001."),
("B-3", "KVKK masking was only described, not built.",
 "Built <code>v_users_masked</code> and <code>sp_anonymize_user</code> (BR-18)."),
], "plain small")}

<h2>2.2 The one new column</h2>
<p>Figure 1 shows the FireDetections table in Lab 2 (left) and Lab 3 (right).
Yellow rows only changed their data type for SQL Server. The green row, <code>detection_type</code>,
is new (0 = vegetation fire, 1 = volcano, 2 = factory / static heat, 3 = at sea).</p>
<figure><img src="assets/firedetections_change.png" style="width:75%">
<figcaption><b>Figure 1.</b> FireDetections: Lab 2 (PostgreSQL) compared with Lab 3 (SQL Server).</figcaption></figure>

<h2>2.3 From PostgreSQL to SQL Server</h2>
<ul>
<li><b>IDs and times.</b> <code>GENERATED ALWAYS AS IDENTITY</code> became <code>IDENTITY(1,1)</code>
(except <code>case_id</code>, which must have no gaps). TIMESTAMPTZ became UTC <code>DATETIME2</code>.</li>
<li><b>Duplicates and locking.</b> The partial unique index became a filtered unique index
(<code>uq_import_batches_active_hash</code>, error 2601). <code>SELECT … FOR UPDATE</code> became
<code>WITH (UPDLOCK, HOLDLOCK, ROWLOCK)</code>.</li>
<li><b>Map data and triggers.</b> PostGIS GEOMETRY became SQL Server <code>GEOGRAPHY</code> (SRID 4326).
BEFORE triggers became AFTER triggers that stop bad data with <code>THROW 500xx</code>.</li>
</ul>

<h1 class="new wide">3. Final ER diagram (Crow's Foot)</h1>
<figure class="wide"><img src="../docs/erd/wildfire_db_erd_lucidchart.png" style="max-height:150mm">
<figcaption><b>Figure 2.</b> Final Crow's Foot ER diagram of wildfire_db (drawn in Lucidchart and checked against
the live database): 8 tables, 12 foreign keys (all ON DELETE NO ACTION). PK = primary key, FK = foreign key,
UQ = unique, UQ* = unique together (batch_id, source_row_hash), NULL = column may be empty.
The diagram title says 3NF; every table is also in BCNF (section 4).</figcaption></figure>

<h1 class="new">4. Normalization (1NF to BCNF)</h1>
<p>Normalization means splitting data into tables so that nothing is stored twice.
This prevents three problems: <b>update</b> problems (you must change the same fact in many rows),
<b>insert</b> problems (you cannot add a fact without another one) and <b>delete</b> problems
(deleting one fact also deletes another). Below we start from one big table, show how we split it,
and then prove the normal forms for three core tables.</p>

<h2>4.1 Starting point: one big table</h2>
<p>Imagine the NASA file and all our own data kept in one flat table:</p>
<pre><code>UNF_FIRMS(latitude, longitude, acq_date, acq_time, satellite, confidence, version, frp, daynight,
          type, filename, uploaded_by_name, uploaded_by_email, area_name, area_polygon, review_notes_list)</code></pre>
<p>Problems: the file details (satellite, version, file name) repeat on all 87,598 rows; the date and time
are split into two columns; and <code>review_notes_list</code> holds many notes in one cell.
Table 1 shows where each part went.</p>
<p class="tcap"><b>Table 1.</b> How the big table was split into the 8 tables.</p>
{table(["Columns in the big table", "Moved to", "Why"], [
("latitude, longitude", "FireDetections.location", "One map point (GEOGRAPHY) instead of two numbers (1NF)"),
("acq_date, acq_time", "FireDetections.observed_at", "One UTC timestamp instead of two parts (1NF)"),
("confidence, frp, daynight, type", "FireDetections", "They describe one detection"),
("satellite", "Satellites", "Repeated on every row; now stored once"),
("filename, version", "ImportBatches", "Belong to the file, not to each row (2NF)"),
("uploaded_by_name, uploaded_by_email", "Users", "Depend on the uploader, not on the detection (3NF)"),
("area_name, area_polygon", "MonitoringAreas", "An area exists without any detection"),
("area + file + filters", "AnalysisRuns", "Junction table for the many-to-many link"),
("review_notes_list", "ReviewCases + CaseNotes", "One note per row instead of a list in one cell (1NF)"),
], "plain")}


<h2>4.2 The rules in simple words</h2>
<ul>
<li><b>1NF:</b> every cell holds one value (no lists, no repeated groups).</li>
<li><b>2NF:</b> 1NF, and no column depends on only <i>part</i> of a key made of several columns.</li>
<li><b>3NF:</b> 2NF, and no column depends on another non-key column (no chain A → B → C).</li>
<li><b>BCNF:</b> for every rule X → Y, X is a key. (A stricter 3NF.)</li>
</ul>
<p>"X → Y" (functional dependency) means: if you know X, you know exactly one Y.</p>

<p class="tcap"><b>Table 2.</b> Normal-form check for the three core tables. The proofs follow.</p>
{table(["Table", "1NF", "2NF", "3NF", "BCNF"], [
("FireDetections", "One time value and one point per row", "Parts of the 2-column keys decide nothing alone", "File details moved to ImportBatches", "✓ every determinant is a key"),
("ImportBatches", "Dates are single values; rows are in FireDetections", "Key has one column, so nothing to check", "Satellite and user names are in their own tables", "✓ only batch_id determines"),
("ReviewCases", "One assignee; notes in CaseNotes", "Both keys have one column", "No column decides another", "✓ case_id and analysis_run_id are keys"),
], "plain keep")}


<h2>4.3 Proof 1: FireDetections</h2>
<pre><code>FireDetections(detection_id, batch_id, source_row_number, source_row_hash, observed_at,
               location, confidence, frp_mw, daynight, detection_type)</code></pre>
<p><b>Dependencies.</b> F1: detection_id → all columns. F2: (batch_id, source_row_number) → all columns.
F3: (batch_id, source_row_hash) → all columns. So the keys are {{detection_id}}, {{batch_id, source_row_number}}
and {{batch_id, source_row_hash}}.</p>
<p><b>1NF:</b> the time is one value (<code>observed_at</code>) and the location is one point
(<code>GEOGRAPHY</code>). <b>2NF:</b> batch_id alone, or source_row_number alone, does not decide the
other columns, so no column depends on part of a key. <b>3NF / BCNF:</b> confidence does not decide frp_mw,
and the chain detection → batch → satellite name is gone. All three rules (F1–F3) start from a key,
so the table is in <b>BCNF</b>.</p>

<h2>4.4 Proof 2: ImportBatches</h2>
<pre><code>ImportBatches(batch_id, satellite_id, uploaded_by, filename, file_sha256, source_url, product_code,
              product_version, coverage_start, coverage_end, status, validation_report_path,
              created_at, completed_at)</code></pre>
<p><b>Dependencies.</b> F1: batch_id → all columns. <code>file_sha256</code> is not a key on purpose:
a FAILED file may be uploaded again (BR-03). Duplicates among active files are blocked by the filtered
unique index <code>uq_import_batches_active_hash</code>. The only key is {{batch_id}}.</p>
<p><b>1NF:</b> all values are single; the detections are in their own table. <b>2NF:</b> the key has one
column. <b>3NF:</b> satellite_id and uploaded_by point to other tables; the names live there.
<b>BCNF:</b> the only determinant is batch_id, a key.</p>

<h2>4.5 Proof 3: ReviewCases</h2>
<pre><code>ReviewCases(case_id, analysis_run_id, opened_by, assigned_to, title, status, outcome,
            closure_reason, created_at, assigned_at, closed_at)</code></pre>
<p><b>Dependencies.</b> F1: case_id → all columns. F2: analysis_run_id → all columns (each analysis has at
most one case; UNIQUE <code>uq_review_cases_run</code>, BR-11). Keys: {{case_id}} and {{analysis_run_id}}.</p>
<p><b>1NF:</b> one assignee per case; notes are separate rows in CaseNotes. <b>2NF:</b> both keys have one
column. <b>3NF / BCNF:</b> no non-key column decides another (status does not decide outcome), and both
determinants are keys, so the table is in <b>BCNF</b>.</p>

<h2>4.6 All eight tables</h2>
<p>AnalysisRuns is the junction table for the many-to-many link between ImportBatches and
MonitoringAreas. It also stores the frozen filters. All 8 tables are in BCNF:</p>
{table(["Table", "Keys", "Why it is in BCNF"], [
("Users", "{user_id}, {email}", "One-column keys; role and is_active depend only on the user."),
("Satellites", "{satellite_id}, {source_code}", "Small lookup table; the code identifies the satellite."),
("ImportBatches", "{batch_id}", "Proof 2 (4.4)."),
("FireDetections", "{detection_id}, {batch_id, source_row_number}, {batch_id, source_row_hash}", "Proof 1 (4.3)."),
("MonitoringAreas", "{area_id}", "The polygon is one value; creator details are in Users."),
("AnalysisRuns", "{analysis_run_id}", "Junction table (M:N) with its own filter columns."),
("ReviewCases", "{case_id}, {analysis_run_id}", "Proof 3 (4.5)."),
("CaseNotes", "{note_id}", "One note per row; notes are never edited."),
], "")}

<h1 class="new">5. Steve Conger views and data protection</h1>
<p>Steve Conger's rule (our BR-16): <b>do not store totals in tables</b>. A stored total can become
wrong when the data changes. So no table has a count, average or percentage column. Five views
calculate them every time you ask:</p>
<ul>
<li><code>v_analysis_run_summary</code>: for each analysis, finds the detections inside the area
(<code>boundary.STIntersects(location)</code>) and gives counts, average and max FRP, and day/night split.</li>
<li><code>v_batch_statistics</code>: per file, the totals, vegetation vs factory counts and night share.</li>
<li><code>v_daily_detections</code>: detections per day, used by the dashboard chart.</li>
<li><code>v_review_case_aging</code>: case age in days, hours until claimed, days overdue (age − 7),
number of notes and the RC-000001 label.</li>
<li><code>v_users_masked</code>: hides names and e-mails (E*** K***, el***@…) for non-admin users (KVKK).</li>
</ul>
<h2>5.1 Live output of a view</h2>
<p>Output of <code>v_batch_statistics</code> on our data:</p>
{batch_view()}
<p><b>How the database protects itself.</b> 12 foreign keys with <code>ON DELETE NO ACTION</code>
(error 547), a filtered unique index on the file fingerprint (error 2601), 40 CHECK rules,
15 triggers (14 AFTER, 1 INSTEAD OF) and 3 stored procedures. The app logs in as a limited
account, <code>wildfire_app</code>: it cannot change tables (no DDL) and cannot UPDATE or DELETE
detections or case notes.</p>

<h1 class="new">6. SQL scripts, seed data and locking</h1>
<h2>6.1 Scripts (run in this order)</h2>
<p>Open each file in SSMS and press F5, <b>in this order</b>:</p>
<ol>
<li><code>01_schema_ddl.sql</code>: creates the database wildfire_db with 8 tables, 40 CHECKs, 12 FKs,
2 functions, 15 triggers, 3 procedures and 5 views.</li>
<li><code>02_data_seed.sql</code>: loads {seed_total:,} rows. Every row goes through the triggers, so it takes about 45 seconds.</li>
<li><code>00_app_user.sql</code>: creates the limited app account <code>wildfire_app</code>.
It must run <b>after</b> 01, because it needs the database to exist.</li>
<li><code>03_business_queries.sql</code>: the 8 analysis queries and the locking demo.</li>
<li><code>04_rule_tests.sql</code>: 39 tests that try to break a rule; each is rolled back. All 39 pass.</li>
</ol>
{table(["Table", "Rows", "What it holds"], [
("users", c["users"], "2 admins, 5 analysts, 5 viewers (hashed passwords; Turkish names to test masking)"),
("satellites", c["satellites"], "SNPP (Suomi NPP), NOAA-20, NOAA-21"),
("import_batches", c["import_batches"], "2 COMPLETED (July, August 2024), 1 FAILED, 1 PENDING"),
("fire_detections", f"{c['fire_detections']:,}", "Real NASA data: 8,511 vegetation, 2,439 factory, 49 at sea"),
("monitoring_areas", c["monitoring_areas"], "11 active areas in Türkiye + 1 inactive (for tests)"),
("analysis_runs", c["analysis_runs"], "COMPLETED, RUNNING, PENDING and FAILED runs with different filters"),
("review_cases", c["review_cases"], "RC-000001 to RC-000010 in OPEN, IN_REVIEW and CLOSED"),
("case_notes", c["case_notes"], "Notes written by analysts (cannot be edited)"),
], "", right=(1,))}

<h2>6.2 Stopping two analysts from taking the same case (BR-12)</h2>
<p>If two analysts click "claim" on the same OPEN case at the same moment, a simple read-then-write
could let both succeed. MySQL solves this with <code>SELECT … FOR UPDATE</code>. In SQL Server,
<code>sp_claim_review_case</code> reads the case row <code>WITH (UPDLOCK, HOLDLOCK, ROWLOCK)</code>
inside a transaction. The second analyst must wait until the first one finishes.</p>
<p><b>Our test</b> (two SSMS sessions, case RC-000008): Session A locked the row at 0.00 s.
Session B waited. A committed at 3.01 s. B continued at 3.04 s, saw the case was already IN_REVIEW,
changed 0 rows and got error 50012 ("the case has already been claimed").</p>
<pre class="log"><code>{esc(chr(10).join(lock))}</code></pre>
<p class="codecap"><b>sql/01_schema_ddl.sql</b> · the claim procedure (comments removed)</p>
<pre><code>{esc(proc_source())}</code></pre>

<h1 class="new">7. Analysis queries</h1>
<p>All 8 queries are in <code>sql/03_business_queries.sql</code> and run on the live database.
Two of them are shown with their results.</p>
{table(["ID", "Question", "SQL techniques", "Result"], [
("Q1", "Which day had the most fires in each area, compared with its 7-day average?", "CTE, STIntersects, AVG() OVER, RANK()", "11 rows (151 ms)"),
("Q2", "How did fires change from July to August?", "CTE, LAG() OVER, CASE, NULLIF", "18 rows (581 ms)"),
("Q3", "How much do factories and sea points inflate the counts?", "JOIN of 3 tables, GROUP BY ROLLUP", "4 rows (29 ms)"),
("Q4", "What are the 3 strongest fires in each area?", "ROW_NUMBER() OVER, .Lat/.Long", "31 rows (226 ms)"),
("Q5", "How busy is each analyst?", "LEFT JOIN, subquery, DENSE_RANK()", "5 rows (18 ms)"),
("Q6", "Which August days had no fire in each area?", "Recursive CTE, NOT EXISTS, STRING_AGG", "10 rows (743 ms)"),
("Q7", "How strong are the fires in each file (quartiles)?", "CTE, NTILE(4) OVER, MIN/MAX", "8 rows (29 ms)"),
("Q8", "Dashboard numbers without stored totals", "Query on the Conger view", "10 rows (393 ms)"),
], "")}

<h2>7.1 Q1: busiest fire day per area</h2>
<p class="codecap"><b>Q1</b> · area join with CTEs, moving average and RANK()</p>
<pre><code>{esc(query("Q1")["sql"])}</code></pre>
{q1_table()}
<p>İzmir has the sharpest peak: 70 detections on 16 August, 4.1 times its 7-day average.</p>

<h2>7.2 Q3: how much do factories inflate the counts? (ROLLUP)</h2>
<p class="codecap"><b>Q3</b> · join of three tables with GROUP BY ROLLUP (subtotals)</p>
<pre><code>{esc(query("Q3")["sql"])}</code></pre>
{q3_table()}
<p>22.2% of all detections (2,439 of 10,999) are factories, and 49 more are at sea.
Without the <code>detection_type</code> column these would be counted as fires.</p>

<h1 class="new">8. Web application</h1>
<p>The Streamlit app (folder <code>app/</code>) connects to wildfire_db with SQLAlchemy and pyodbc
(ODBC Driver 18). It uses <b>no fake data</b>: every screen reads the live database.
After login, each session switches to the limited account with
<code>EXECUTE AS USER = 'wildfire_app'</code>, so the database rules apply to everything the app does.</p>

{table(["CRUD", "What the user can do in the app"], [
("Create", "Import a NASA CSV file; draw a new monitoring area; start an analysis; add a case note; add a user"),
("Read", "Dashboard, fire map, files table, analysis results, case list (all from views)"),
("Update", "Rename an area; claim and close a case (stored procedures); deactivate a user"),
("Delete / Archive", "Delete an unused area; archive a used one; anonymize a user (KVKK)"),
], "")}

<h2>8.1 Error messages</h2>
<p>When SQL Server blocks something, the function <code>db.friendly_error</code> turns the error
into a clear message instead of crashing:</p>
{table(["Error", "When it happens", "Message shown"], [
("2601 / 2627", "Same file or same unique value again (MySQL 1062)", "This value already exists (duplicate)."),
("547 (REFERENCE)", "Deleting a row that others still use (MySQL 1451)", "This record is still used, so it cannot be deleted. Archive it instead."),
("547 (FOREIGN KEY)", "Pointing to a row that does not exist (MySQL 1452)", "The referenced record does not exist."),
("547 (CHECK)", "A value breaks a CHECK rule", "A value breaks a database rule."),
("515", "A required field is empty", "A required field is empty."),
("229", "The app account is not allowed to do this", "The application account is not allowed to do this."),
("50001–50018", "A business rule BR-xx is broken (THROW)", "The rule text, e.g. 'BR-12: the case has already been claimed.'"),
], "")}

<h2>8.2 Screens</h2>
<p>The dashboard is computed live: the KPI cards count rows in the tables, the map shows detections from
COMPLETED files, the daily chart reads <code>v_daily_detections</code> and the files table reads
<code>v_batch_statistics</code>. Nothing is stored as a total in the app.</p>
{shots()}
<p style="font-size:9pt;color:#666;margin-top:6px"><b style="color:#8a3a12">Figure 3.</b> The live app:
(a) dashboard, (b) CSV import, (c) duplicate file blocked, (d) delete blocked, (e) case already claimed, (f) masked users.</p>

<h1 class="new">9. Business rules and KVKK</h1>
<p>All 18 business rules (BR-01 to BR-16 from Lab 1, plus BR-17 for case numbering and BR-18 for KVKK)
are enforced <b>inside SQL Server</b>, so they work even without the app. The 39 tests in
<code>sql/04_rule_tests.sql</code> check them, and all pass.</p>
{table(["Rule", "What it means", "Tables / columns", "Enforced by", "Error / test"], [
("BR-01", "Only ADMIN, ANALYST or VIEWER roles", "users (role, is_active)", "ck_users_role, triggers", "50001 / 229"),
("BR-02", "Data must come from a known satellite and lie in Türkiye", "import_batches, fire_detections", "turkiye_boundary(), STWithin", "50002 / 547"),
("BR-03", "No duplicate file and no duplicate row", "file_sha256, source_row_hash", "uq_import_batches_active_hash", "2601 / 2627"),
("BR-04", "File status follows its steps; detections cannot be changed", "import_batches.status, fire_detections", "ck_import_batches_status, triggers", "50004"),
("BR-05", "Two files of one satellite cannot cover the same dates", "coverage_start / end", "trg_import_batches_au (UPDLOCK)", "50005"),
("BR-06", "Valid confidence, FRP and type values", "fire_detections.*", "CHECK constraints", "547 / 515"),
("BR-07", "An area must be a valid polygon inside Türkiye", "monitoring_areas.boundary", "STIsValid, EnvelopeAngle() &lt; 90", "50007 / 547"),
("BR-08", "Analysis only on a COMPLETED file and an active area", "analysis_runs.*", "FKs, trigger checks", "50008 / 547"),
("BR-09", "Filters and area shape cannot change after an analysis", "analysis_runs, boundary", "trg_analysis_runs_au, _areas_au", "50009"),
("BR-10", "Analysis status follows its steps; finished_at required", "analysis_runs.status", "ck_analysis_runs_status", "50010 / 547"),
("BR-11", "A case only for a COMPLETED analysis with matches; one per analysis", "review_cases.analysis_run_id", "uq_review_cases_run, fn_run_match_count", "50011 / 2627"),
("BR-12", "Only one analyst can claim a case (locking)", "assigned_to, status", "sp_claim_review_case (UPDLOCK)", "50012"),
("BR-13", "Only the assignee closes, with outcome and reason; no reopening", "status, outcome, closed_at", "sp_close_review_case, ck_state", "50013 / 547"),
("BR-14", "Notes only by the assignee during IN_REVIEW; never edited", "case_notes.*", "trg_case_notes_ai, _aud", "50014"),
("BR-15", "History is kept: used rows cannot be deleted", "all 12 FKs, is_active", "ON DELETE NO ACTION, triggers", "547 / 50015"),
("BR-16", "Steve Conger rule: totals only in views", "5 views", "v_batch_statistics, v_analysis_run_summary", "Checked"),
("BR-17", "Case numbers have no gaps (RC-000001)", "review_cases.case_id", "trg_review_cases_ii (MAX + 1, UPDLOCK)", "Test T25"),
("BR-18", "KVKK: masking and right to be forgotten", "users (full_name, email)", "v_users_masked, sp_anonymize_user", "Test T36"),
], "")}
<h2>9.1 KVKK masking and gap-free numbers</h2>
<p>Non-admin users read from <code>v_users_masked</code>, which shows 'Elif Karaca' as 'E*** K***'
and 'elif.karaca@…' as 'el***@…'. <code>sp_anonymize_user</code> removes a person's data
but keeps the user_id, so the history (foreign keys) still works (BR-15).</p>
<p>For case numbers (BR-17), the INSTEAD OF INSERT trigger <code>trg_review_cases_ii</code> locks the table's
MAX(case_id) and gives MAX + 1. If an insert is rolled back, no number is lost. Test T25 checks this.</p>

<h1 class="new">10. AI audit and member reflections</h1>
<p>We gave the full DDL (<code>01_schema_ddl.sql</code>), the queries and the test results to an AI model (LLM)
and asked it to review the design. Then we checked its answers ourselves with the execution plans and tests.</p>
<h2>10.1 Strengths the AI found</h2>
<ol>
<li><b>Rules live in the database.</b> All 18 rules are in constraints, triggers and procedures (THROW 500xx).</li>
<li><b>File fingerprint.</b> The SHA-256 unique index blocks duplicate files but still lets a FAILED file be retried.</li>
<li><b>BCNF and Conger views.</b> No repeated data, and totals are always correct because they are computed.</li>
<li><b>Locking and read-only evidence.</b> Two analysts cannot take one case; detections and notes cannot be changed.</li>
</ol>
<h2>10.2 Weaknesses the AI found, and what we would do</h2>
<ol>
<li><b>No spatial index on detections.</b> monitoring_areas.boundary has one. We would add
<code>CREATE SPATIAL INDEX</code> on <code>fire_detections(location)</code> before the data grows to many years.</li>
<li><b>Views recalculate every time.</b> For COMPLETED files (which never change) we could use indexed views.</li>
<li><b>Scalar function inside a trigger.</b> <code>fn_run_match_count</code> could become an inline
table-valued function, which is faster for many rows.</li>
<li><b>Missing constraint and history.</b> Add an explicit <code>UNIQUE(batch_id, source_row_number)</code>
and use SQL Server temporal tables to keep the change history of review_cases.</li>
</ol>

<h2>10.3 Member reflections</h2>
<div class="refl">
<p><b>Esra Polat, Business Owner (BO).</b> I agree with the AI that the file fingerprint and duplicate
protection are our strongest business features. A fire count can only be trusted if we can trace it back
to its CSV file, product version, date range, analysis filters and review history. Keeping factory heat
(22.2% of our data) and sea points apart from vegetation fires removes the biggest error in reports.
One weakness: our time-saving numbers are estimates, not a real user study. Next, I would measure task
times with real users and use official administrative area borders.</p>
<p><b>Bade Kaya, Database Designer (DD).</b> Because foreign keys, read-only detections and state rules are
inside the database, the rules still hold if someone skips the web app. Proving BCNF for FireDetections,
ImportBatches and ReviewCases showed that moving file details and notes into their own tables prevents
update and delete problems. I agree with the AI that an explicit UNIQUE on (batch_id, source_row_number)
and a spatial index on FireDetections.location are good next steps. I would also document the order in
which the triggers run.</p>
<p><b>Rabia Demir, Client &amp; Endpoint Developer (CED).</b> Connecting Streamlit to SQL Server with
SQLAlchemy and switching to the limited wildfire_app account means the app has only the rights it needs,
and the real rules run in the database. Turning SQL Server errors (2601, 547, 515 and 500xx) into clear
messages keeps the app from crashing during normal work. Next, I would add checks in the form before sending,
a progress bar for large CSV imports, and a short help text that tells the analyst what to do when an action fails.</p>
<p><b>Kübra Nur Türdü, AI Developer (AID).</b> Writing the eight queries showed how area joins,
recursive CTE calendars, window functions (LAG, ROW_NUMBER, NTILE, DENSE_RANK) and ROLLUP find useful
patterns, such as peak fire days and factory inflation, in raw satellite data. But complex queries are
not automatically fast on millions of rows. I agree that we should test a spatial index and an inline
table-valued version of fn_run_match_count, while still computing all totals from the base rows
as Steve Conger suggests.</p>
</div>

<h1 class="new">11. Conclusion</h1>
<p>From Lab 1 to Lab 3, the project grew from an idea into a BCNF database with a working app.
We kept the 8-table design and the AnalysisRuns junction table, and added <code>detection_type</code>,
which removes the 22.2% factory inflation found in raw NASA data. With 10,999 real detections,
39 of 39 rule tests passing, working row locking and a live Streamlit app, the system is ready for the
live defense.</p>
<h2>References</h2>
<div class="refs">
<p><b>[1]</b> NASA FIRMS. VIIRS 375 m Active Fire Product (S-NPP, Collection 2), Türkiye archive (DL_FIRE_SV-C2_830181). https://firms.modaps.eosdis.nasa.gov/download/</p>
<p><b>[2]</b> NASA FIRMS. VIIRS Fire Product Attribute Descriptions (type, confidence, frp). https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html</p>
<p><b>[3]</b> OroraTech. Wildfire Solution: Commercial Platform Capabilities. https://ororatech.com/all-products/wildfire-solution</p>
<p><b>[4]</b> Esri. ArcGIS for Wildland Fire Response. https://www.esri.com/en-us/industries/wildland-fire/strategies/response</p>
<p><b>[5]</b> Microsoft Learn. Transact-SQL Reference, Spatial Data Types (GEOGRAPHY) and Error Codes. https://learn.microsoft.com/sql/t-sql/</p>
<p><b>[6]</b> S. Conger. Hands-On Database: An Introduction to Database Design and Development. Pearson Education.</p>
<p><b>[7]</b> Squad 08. Database Systems I (Fall 2026) project repository. {REPO}</p>
</div>
"""


def main():
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Squad 08 Final Report</title><style>{CSS}</style></head><body>{body()}</body></html>"""
    OUT_HTML.write_text(page, "utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        raw = Path(tmp) / "raw.pdf"
        subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", f"--user-data-dir={tmp}/prof",
                        "--no-pdf-header-footer", f"--print-to-pdf={raw}", OUT_HTML.as_uri()],
                       check=True, capture_output=True, timeout=180)
        doc = pymupdf.open(raw)
        ff = r"C:/Windows/Fonts/calibri.ttf"
        grey = (0.45, 0.45, 0.45)
        for i, p in enumerate(doc):
            p.wrap_contents()
            w, h = p.rect.width, p.rect.height
            if i == 0:  # the cover art has an empty GitHub pill; write the link into it
                box = pymupdf.Rect(196, 747.5, 520, 762)
                p.insert_textbox(box, REPO, fontsize=7.6, fontname="calibri", fontfile=ff,
                                 color=(0.92, 0.88, 0.84))
                p.insert_link({"kind": pymupdf.LINK_URI, "from": box, "uri": REPO})
                continue
            p.insert_textbox(pymupdf.Rect(40, 22, w - 40, 36),
                             "Haliç University  ·  Database Systems I  ·  Fall 2026",
                             fontsize=8.5, fontname="calibri", fontfile=ff, color=grey)
            p.draw_line((40, 37), (w - 40, 37), color=(0.8, 0.8, 0.8), width=0.5)
            p.insert_textbox(pymupdf.Rect(40, h - 30, w - 40, h - 14),
                             f"Squad 08  ·  Wildfire Intelligence & Spatial Analytics System  ·  {i + 1}",
                             fontsize=8.5, fontname="calibri", fontfile=ff, color=grey, align=1)
        doc.save(OUT_PDF, garbage=3, deflate=True)
        n = len(doc)
        doc.close()
        print(f"{OUT_PDF} ({n} pages)")


if __name__ == "__main__":
    main()

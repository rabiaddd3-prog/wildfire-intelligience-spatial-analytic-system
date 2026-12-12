<div class="cover">

<p class="ghlink"><b>GitHub repository:</b> <a href="https://github.com/rabiaddd3-prog/wildfire-intelligience-spatial-analytic-system">https://github.com/rabiaddd3-prog/wildfire-intelligience-spatial-analytic-system</a></p>

<p class="uni">Haliç University · Department of Computer Engineering<br>Database Systems I — Fall 2026 · Lab 3 Final Project</p>

<h1 class="title">Wildfire Intelligence &amp; Spatial Analytics System</h1>
<p class="subtitle">End-to-end RDBMS implementation on Microsoft SQL Server · Squad 08</p>

| Member | Lab 3 role |
|---|---|
| Rabia DEMİR | Business Owner (BO) |
| Bade KAYA | Database Designer (DD) |
| Esra POLAT | AI Developer (AID) |
| Kübra Nur TÜRDÜ | Client &amp; Endpoint Developer (CED) |

<p class="meta">Instructor: Prof. Mohammed Mohammed KHALIL · Lab supervisor: Res. Asst. Seyda YONCACI<br>
Submission: 14 December 2026 · Live defense: 14 December 2026</p>

<div class="glance">

**The system at a glance.** Real NASA FIRMS VIIRS satellite detections for Türkiye are imported
with full provenance (SHA-256, product, version, coverage), analysed inside user-drawn
monitoring areas, and reviewed by analysts with exclusive, locked ownership. Every business
rule (BR-01 … BR-18) is enforced **inside SQL Server** by constraints, triggers and stored
procedures, so the rules hold even for a direct SQL client.

{{glance}}

</div>
</div>

<div class="toc">

## Contents

1. Competitive differentiation and problem–solution fit
2. Schema evolution log (Lab 1 → Lab 2 → Lab 3)
3. Final physical Crow's Foot ERD
4. Normalization proofs (1NF → BCNF)
5. Steve Conger views: totals computed, never stored
6. Executable scripts: DDL, seed data and rule tests
7. Advanced analytics queries
8. Concurrency and race-condition control
9. Traceability matrix (BR-01 … BR-18)
10. Legal compliance: KVKK masking and gapless numbering
11. Interactive application: CRUD, error handling, dashboard
12. AI final system audit
13. Individual member reflections
14. References

**A note on the DBMS.** The Lab 3 specification names MySQL; the instructor asked our squad to
use **Microsoft SQL Server**. Every MySQL concept in the rubric has a direct SQL Server
counterpart, used throughout this report:

| Rubric (MySQL) | This project (SQL Server) |
|---|---|
| MySQL Workbench | SQL Server Management Studio (SSMS) / `sqlcmd` |
| `utf8mb4` | `NVARCHAR` for Turkish text; database collation `Latin1_General_100_CI_AS_SC` |
| Error 1062 (duplicate) | Errors **2627** (unique constraint) and **2601** (unique index) |
| Errors 1451 / 1452 (FK) | Error **547** (REFERENCE / FOREIGN KEY / CHECK constraint) |
| `SELECT … FOR UPDATE` in InnoDB | `SELECT … WITH (UPDLOCK, HOLDLOCK, ROWLOCK)` inside a transaction |
| `ON DELETE RESTRICT` | `ON DELETE NO ACTION` (checked immediately; same behaviour) |
| `SIGNAL SQLSTATE '45000'` | `THROW 500xx` — business rule BR-xx raises error 500xx |

</div>

# 1. Competitive differentiation and problem–solution fit

{{include:docs/04_differentiation_report.md}}

# 2. Schema evolution log (Lab 1 → Lab 2 → Lab 3)

{{include:docs/01_schema_changelog.md}}

# 3. Final physical Crow's Foot ERD

The team drew the final ERD below in **Lucidchart**, starting from the Lab 2 ERD. It keeps the
eight entities, keys and relationships of Lab 2. The only structural addition is the column
`fire_detections.detection_type`; all other differences are SQL Server data types (section 2,
part C). We checked the diagram against the live database catalog (`sys.tables`,
`sys.columns`, `sys.indexes`, `sys.foreign_keys`, listed by `scripts/export_erd.py`): it has the
same 8 tables, columns, data types and 12 foreign keys as the running `wildfire_db`. Entity names
are written in PascalCase in the diagram (`AnalysisRuns`); the tables are `analysis_runs` etc.

<figure class="erd"><img src="../docs/erd/wildfire_db_erd_lucidchart.png"><figcaption>Figure 1 — Physical ERD of
<code>wildfire_db</code> (Crow's Foot, Lucidchart). PK primary key · FK foreign key (ON DELETE NO ACTION) ·
UQ unique · UQ* composite unique (<code>batch_id</code>, <code>source_row_hash</code>) · NULL marks the only
nullable columns. The UQ on <code>file_sha256</code> is a <b>filtered</b> unique index (WHERE status IN
('PENDING','VALIDATING','COMPLETED')).</figcaption></figure>

**Cardinalities.** One satellite has zero or many batches; one batch has zero or many detections;
one user uploads batches, draws areas, requests analyses, opens, holds and annotates cases.
The **M:N relationship between `import_batches` and `monitoring_areas` is resolved by the
junction table `analysis_runs`**, which carries its own attributes (interval, filters,
status). One analysis has at most one review case (`UNIQUE (analysis_run_id)`), and one case
has zero or many notes.

**The study boundary** is not a table: as in Lab 2 it is the function `dbo.turkiye_boundary()`,
which returns a WGS84 `GEOGRAPHY` polygon used by the detection and monitoring-area triggers.

# 4. Normalization proofs (1NF → BCNF)

{{include:docs/02_normalization_proofs.md}}

# 5. Steve Conger views: totals computed, never stored

No table stores a count, an average, a percentage or an overdue figure (BR-16). Five views
compute them on every read, so they can never drift from the detail rows. The outputs below
were taken from the live database on the seed data.

| View | What it computes | Used by |
|---|---|---|
| `v_analysis_run_summary` | per analysis: matching detections (spatial `STIntersects` + filters), average and maximum FRP, day/night split, vegetation count | Analyses page, Q8 |
| `v_batch_statistics` | per imported file: detections by confidence and by type (vegetation vs static source), night share, first and last observation | Dashboard, Q3 |
| `v_daily_detections` | daily counts of COMPLETED batches | Dashboard chart, Q1, Q6 |
| `v_review_case_aging` | age in days, hours to claim, **SLA overdue days** (> 7 days), note count, and the gapless label `RC-000001` derived from `case_id` | Review cases page, Q5 |
| `v_users_masked` | KVKK-masked name and e-mail | Users page for non-admins |

{{views}}

The "overdue penalty" of this domain is the review SLA: a case should be closed within 7 days.
`overdue_days = age_days − 7` is computed in `v_review_case_aging`; nothing is written back.

# 6. Executable scripts: DDL, seed data and rule tests

| File | Purpose | Run |
|---|---|---|
| `sql/01_schema_ddl.sql` | Drops and recreates `wildfire_db`: tables, constraints, functions, triggers, procedures, views | SSMS → Execute (F5) |
| `sql/02_data_seed.sql` | Loads the seed data (generated by `scripts/build_seed.py`; ~45 s because every row passes the triggers) | F5 |
| `sql/00_app_user.sql` | Creates the restricted application user `wildfire_app` and its role | F5 |
| `sql/03_business_queries.sql` | Eight analytics queries and the two-window locking demo | F5 / per query |
| `sql/04_rule_tests.sql` | 39 automatic tests; each breaks one rule on purpose inside a rolled-back transaction | F5 |

**Objects in the live database**

{{objects}}

**Seed data.** All observations are **real** NASA FIRMS VIIRS S-NPP (375 m, collection 2) rows
for Türkiye, July–August 2024. People, areas, analyses and reviews are fictional but coherent:
every row is inserted through the same lifecycle the application uses (batches go PENDING →
VALIDATING → COMPLETED, cases OPEN → IN_REVIEW → CLOSED), so every trigger accepts it.

{{counts}}

The seed deliberately contains the edge cases the rules talk about: a **FAILED** batch rejected
by BR-05 (overlapping re-export), a **PENDING** batch, an **inactive** area, an analysis with
**zero** matches (BR-11 demo), an analyst with an IN_REVIEW case (BR-15 demo) and cases in all
three states.

**Rule tests.** `sql/04_rule_tests.sql` reports **39 tests, 39 passed, 0 failed** on the
current schema. Each test names its rule and the expected error (for example T07: same file
uploaded twice → 2601; T26: claiming an IN_REVIEW case → 50012). The full list is in section 9.

# 7. Advanced analytics queries

All eight queries run on the live seed in SSMS. Each states the business question, the SQL
techniques it demonstrates, the code and the first rows of its result (timings measured on the
development laptop).

{{queries}}

# 8. Concurrency and race-condition control

**The race.** Two analysts open the same OPEN case and press *Claim* at the same moment. Without
locking, both read `status = 'OPEN'`, both write their own name, and the second write silently
overwrites the first (*lost update*). BR-12 requires exactly one owner.

**The control.** SQL Server's equivalent of InnoDB's `SELECT … FOR UPDATE` is the table hint
`WITH (UPDLOCK, HOLDLOCK, ROWLOCK)` inside a transaction: the row is update-locked until
`COMMIT`/`ROLLBACK`, so a second locking read **waits**. The application calls the procedure
below; the bare two-window version is at the end of `sql/03_business_queries.sql`.

```sql
CREATE PROCEDURE dbo.sp_claim_review_case @case_id BIGINT, @user_id BIGINT AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRANSACTION;
        -- shared lock on the analyst row: an admin cannot demote them meanwhile
        SELECT @role = role, @active = is_active
          FROM dbo.users WITH (HOLDLOCK, ROWLOCK) WHERE user_id = @user_id;
        IF @role IS NULL OR @role <> 'ANALYST' OR @active = 0
            THROW 50012, 'BR-12: only an active ANALYST can claim a case.', 1;
        -- update lock on the case row = SELECT ... FOR UPDATE
        SELECT @status = status, @assigned = assigned_to
          FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK, ROWLOCK) WHERE case_id = @case_id;
        IF @status <> 'OPEN' OR @assigned IS NOT NULL
            THROW 50012, 'BR-12: the case has already been claimed.', 1;
        UPDATE dbo.review_cases
           SET assigned_to = @user_id, assigned_at = SYSUTCDATETIME(), status = 'IN_REVIEW'
         WHERE case_id = @case_id AND status = 'OPEN' AND assigned_to IS NULL;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;   -- (variable declarations omitted here; full text in 01_schema_ddl.sql)
```

**Evidence.** Two independent database sessions (A = analyst 3, B = analyst 5) were run against
case 8 from a script; the timestamps show B **blocked for three seconds** until A committed, then
saw the committed state and its claim affected **0 rows**:

{{lock}}

In the application the same situation ends with the message *"SQL Server error 50012: BR-12: the
case has already been claimed."* (Screen 13). If the wait is too long, `SET LOCK_TIMEOUT` makes the
waiting session fail with error 1222; if two sessions wait on each other, SQL Server chooses a
deadlock victim and rolls it back with error 1205. The same locking pattern protects gapless case
numbering (section 10) and the BR-05 overlap check (the satellite row is locked while a batch is
published).

# 9. Traceability matrix (BR-01 … BR-18)

{{include:docs/03_traceability_matrix.md}}

# 10. Legal compliance: KVKK masking and gapless numbering

**KVKK / GDPR personal data (BR-18).** Our system stores no TCKN or card numbers; the personal
data are user names and e-mail addresses. Two mechanisms protect them:

- **Masking.** Non-admin screens read `v_users_masked` instead of `users`: "Elif Karaca" becomes
  `E*** K***`, `elif.karaca@…` becomes `el***@…`. The masking is done by the database, so the
  application never receives the clear values (Screen 14).
- **Right to erasure.** `sp_anonymize_user` replaces the name, e-mail and password hash of a user
  and deactivates the account, but keeps `user_id`, so the history of imports, analyses and
  reviews survives (BR-15). Test T36 proves it.

**Gapless legal numbering (BR-17).** Every review case is a numbered record that must have no
gaps. `IDENTITY` cannot guarantee that (a rolled-back insert consumes a value). Therefore
`review_cases.case_id` is **not** an IDENTITY: the `INSTEAD OF INSERT` trigger
`trg_review_cases_ii` reads `MAX(case_id)` `WITH (UPDLOCK, HOLDLOCK)`, which locks the range until
the transaction ends, and inserts `MAX + 1`. Concurrent inserts queue on that lock; a failed
insert rolls back and uses no number. The display label `RC-000001` is derived in the view, not
stored (Conger). Test T25 shows that a new case gets number 11 (`RC-000011`) and that after the
rollback the last number is still 10.

```sql
DECLARE @last BIGINT;
SELECT @last = ISNULL(MAX(case_id), 0)
  FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK);
INSERT INTO dbo.review_cases (case_id, analysis_run_id, opened_by, title, ...)
SELECT @last + ROW_NUMBER() OVER (ORDER BY i.created_at, i.analysis_run_id), i.analysis_run_id, ...
  FROM inserted i;
```

# 11. Interactive application: CRUD, error handling, dashboard

**Architecture.** A Streamlit web client (`app/`) connected to the live SQL Server database —
no mock data. `app/db.py` connects with SQLAlchemy + pyodbc (ODBC Driver 18) and immediately
switches to the restricted user with `EXECUTE AS USER = 'wildfire_app'`, which may read the
schema and change only what its role allows (no DROP/ALTER, no UPDATE/DELETE on detections or
notes). `app/firms_import.py` implements the CSV import; `app/app.py` contains the seven screens.
Every button sends one SQL statement or one stored-procedure call; the database decides whether
the change is allowed.

**Complete CRUD lifecycle**

| Entity | Create | Read | Update | Delete / Archive |
|---|---|---|---|---|
| Import batches | Upload CSV → PENDING → VALIDATING → COMPLETED (one transaction) | list + validation report | status lifecycle (BR-04) | — (history is kept, BR-15) |
| Monitoring areas | rectangle → `geography` polygon | list | rename | archive (`is_active = 0`) or delete if unused |
| Analyses | file × area × filters | list + map of matching detections | PENDING → RUNNING → COMPLETED | — (frozen, BR-09) |
| Review cases / notes | open case; add note | list, notes, aging | claim (procedure, row lock); close (procedure) | — (BR-15) |
| Users | create (PBKDF2 password hash) | full list (ADMIN) / masked (others) | deactivate | delete if unused; anonymize (KVKK) |
| Satellites | add | list with file counts | — | delete if unused |

**Database exception handling.** `db.friendly_error()` reads the native SQL Server error number
and turns it into a short message, without crashing the page:

| SQL Server error | Meaning shown to the user | Screen |
|---|---|---|
| 2601 / 2627 | "This value already exists (duplicate)." | 4, 8 |
| 547 (REFERENCE) | "This record is still used by other records, so it cannot be deleted. Deactivate or archive it instead." | 6, 9 |
| 547 (FOREIGN KEY / CHECK) | "The referenced record does not exist." / "A value breaks a database rule (CHECK constraint)." | — |
| 515 | "A required field is empty." | — |
| 229 | "The application account is not allowed to do this." | — |
| 500xx | the business-rule message itself, e.g. "BR-12: the case has already been claimed." | 7, 13 |

**Screens** (dark forest-fire theme from `app/theme.py`; demo accounts with test passwords)

{{screens}}

# 12. AI final system audit

**Method.** The complete final DDL (`sql/01_schema_ddl.sql`, 8 tables, 15 triggers, 3 procedures,
2 functions, 5 views) was given to a large language model with the prompt below.
Model: **Claude Opus 5.5** (Anthropic), 9 December 2026. The answer is summarised faithfully;
our squad's response follows in section 13.

> *You are a senior database architect reviewing a university final project. Below is the
> complete Microsoft SQL Server (T-SQL) DDL of a wildfire-detection analytics system (NASA FIRMS
> data, Türkiye). Evaluate it critically and list: (1) architectural strengths; (2) weaknesses,
> risks and performance bottlenecks; (3) concrete improvements, ranked by impact. Be specific:
> name tables, columns, constraints and triggers.*

## 12.1 Architectural strengths (pros)

1. **Rules live in the database.** Every business rule is enforced by a constraint, trigger or
   procedure, and the error number encodes the rule (`THROW 500xx` ↔ BR-xx). A direct SQL
   client cannot bypass them; 39 automated tests prove each one.
2. **Provenance and duplicate protection.** `import_batches.file_sha256` with the *filtered*
   unique index `uq_import_batches_active_hash` blocks re-imports by content while still
   allowing a FAILED file to be retried; `uq_fire_detections_hash` removes duplicate rows.
3. **Clean, normalized core.** The eight tables are in BCNF; the M:N batch↔area relationship is
   resolved by `analysis_runs`, which owns its attributes. No derived value is stored — the five
   views follow the Conger rule.
4. **Correct concurrency primitives.** `sp_claim_review_case` uses `UPDLOCK, HOLDLOCK, ROWLOCK`
   (the SQL Server form of `FOR UPDATE`) and re-checks the state in the `UPDATE`'s `WHERE`
   clause; the BR-05 publication check serializes per satellite by locking the parent row.
5. **Immutability where it matters.** Detections are read-only, notes append-only, completed
   batches and analyses final, and parameters of a submitted analysis frozen (BR-04, BR-09,
   BR-14). Combined with `ON DELETE NO ACTION`, history cannot be lost.
6. **Least privilege.** The application runs as `wildfire_app` without DDL rights and without
   UPDATE/DELETE on detections and notes, so even a bug in the client cannot rewrite evidence.
7. **Careful spatial and text typing.** `GEOGRAPHY` with SRID, validity, type and
   `EnvelopeAngle()` checks (which catches reversed rings); `NVARCHAR` for Turkish names and a
   binary collation for codes, avoiding the Turkish dotted/dotless-i comparison trap.

## 12.2 Weaknesses, risks and bottlenecks (cons)

1. **No spatial index on `fire_detections.location`.** `v_analysis_run_summary`,
   `fn_run_match_count` and Q1–Q6 evaluate `boundary.STIntersects(location)` for every detection
   of a batch. With 11,000 rows this is fast; with millions it becomes a full scan per analysis.
2. **Views recompute everything on every read.** The dashboard aggregates all detections each
   time. Because COMPLETED batches are immutable, their statistics could be materialised
   without violating the Conger principle.
3. **Scalar function inside a trigger.** `trg_review_cases_ii` calls `fn_run_match_count`
   per inserted row; scalar UDFs can block parallelism and run row by row.
4. **Gapless numbering serializes all case inserts.** `MAX(case_id)` with `UPDLOCK, HOLDLOCK`
   takes a range lock on `review_cases`, so concurrent "open case" operations queue up. Correct,
   but a throughput ceiling.
5. **Trigger-heavy design.** Fifteen triggers hold most of the logic. They are set-based, but
   bulk loads are slow (the seed needs ~45 s for 11,000 rows) and the rules are spread over many
   objects, which makes maintenance harder.
6. **Approximate study boundary.** `turkiye_boundary()` is a convex hull of the source data plus
   2 %; it includes sea and parts of neighbouring countries, and changing it requires
   redeploying the function.
7. **Implicit time zone.** `DATETIME2` values are UTC only by convention; `DATETIMEOFFSET`
   would make the offset explicit.
8. **Undeclared natural key.** `{batch_id, source_row_number}` identifies a source line but is
   not declared `UNIQUE`; the importer guarantees it.
9. **No change-history table.** Status changes keep a timestamp but not who made each change;
   an audit table (or SQL Server temporal tables) would give a full trail.
10. **Portability.** `GEOGRAPHY`, filtered indexes, `THROW` and table hints are T-SQL specific;
    a port to MySQL would need generated columns, spatial types and `SIGNAL` instead.

## 12.3 Improvements ranked by impact

| # | Improvement | Addresses |
|---|---|---|
| 1 | `CREATE SPATIAL INDEX sx_fire_detections_location ON dbo.fire_detections (location)` | con 1 |
| 2 | Snapshot statistics of COMPLETED batches (indexed view or a summary table filled at publication) | con 2 |
| 3 | Replace `fn_run_match_count` with an inline table-valued function | con 3 |
| 4 | Declare `UNIQUE (batch_id, source_row_number)` | con 8 |
| 5 | System-versioned temporal table for `review_cases` (who/when for every change) | con 9 |
| 6 | Load the official Türkiye administrative boundary instead of the hull | con 6 |
| 7 | Keep gapless numbering but scope the lock with an index on `case_id` (already the PK) and short transactions | con 4 |

## 12.4 Squad commentary

We accept cons 1, 2, 3 and 8 as real and cheap to fix; they are listed as future work rather
than applied, because the Lab 2 ERD was already submitted and we kept its structure unchanged.
Con 4 is an intentional trade-off: legal numbering must be gapless, and our case volume is small.
Con 5 is the price of keeping every rule inside the database, which we consider the main
strength of the design. Individual views follow in section 13.

# 13. Individual member reflections

<div class="todo-box">Each member writes their <b>own</b> paragraph (about 120–180 words) from their
role's perspective: one AI point they agree with, one they disagree with and why, and what they
would change. These paragraphs are intentionally left for the members to write.</div>

**Rabia DEMİR — Business Owner (BO), business and traceability perspective**

<p class="todo-para">[Reflection to be written by Rabia DEMİR.]</p>

**Bade KAYA — Database Designer (DD), schema perspective**

<p class="todo-para">[Reflection to be written by Bade KAYA.]</p>

**Esra POLAT — AI Developer (AID), analytics perspective**

<p class="todo-para">[Reflection to be written by Esra POLAT.]</p>

**Kübra Nur TÜRDÜ — Client &amp; Endpoint Developer (CED), UX perspective**

<p class="todo-para">[Reflection to be written by Kübra Nur TÜRDÜ.]</p>

# 14. References

1. NASA FIRMS — Fire Information for Resource Management System, VIIRS 375 m active fire product
   (S-NPP, collection 2), archive download for Türkiye (request DL_FIRE_SV-C2_830181).
   https://firms.modaps.eosdis.nasa.gov/download/
2. NASA FIRMS — VIIRS attribute descriptions (`type`, `confidence`, `frp`).
   https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html
3. OroraTech — Wildfire Solution. https://ororatech.com/all-products/wildfire-solution
4. Esri — Wildland Fire Response. https://www.esri.com/en-us/industries/wildland-fire/strategies/response
5. Microsoft — Transact-SQL reference (CREATE TABLE, CREATE TRIGGER, THROW, table hints,
   spatial data types). https://learn.microsoft.com/sql/t-sql/
6. Microsoft — Database engine errors (2601, 2627, 547, 515, 1205, 1222).
   https://learn.microsoft.com/sql/relational-databases/errors-events/database-engine-events-and-errors
7. S. Conger — *Hands-On Database: An Introduction to Database Design and Development*, Pearson.
8. Squad 08 — Lab 1 project proposal and Lab 2 revised ERD (Database Systems I, Fall 2026).

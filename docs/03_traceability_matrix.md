# Traceability Matrix: Business Rules → Database Objects

Every rule from Lab 1 (BR-01 to BR-16), plus the two rules Lab 3 adds (BR-17, BR-18), is
mapped to the exact objects in `sql/01_schema_ddl.sql` that enforce it. The last column names
the test in `sql/04_rule_tests.sql` that proves each rule and the error SQL Server raises.
The script runs every test inside a transaction that is rolled back; the latest run reported
**39 tests, 39 passed, 0 failed**.

When a business rule is violated, a trigger or procedure raises **error 500xx** with
`THROW`, where `xx` is the rule number (BR-12 → **50012**), and the message starts with the
rule, for example `BR-12: the case has already been claimed.` The other error numbers are:

- **2627**: duplicate value on a PRIMARY KEY or UNIQUE constraint;
- **2601**: duplicate value in a unique index (our filtered indexes);
- **547**: a FOREIGN KEY or CHECK constraint failed: a referenced parent cannot be deleted
  (REFERENCE constraint), a child points to a missing parent (FOREIGN KEY constraint), or a
  value breaks a CHECK constraint;
- **515**: NULL in a NOT NULL column.

| Rule | Requirement (short form) | Tables · columns | Declarative constraints | Triggers / procedures / views | Test → expected error |
|---|---|---|---|---|---|
| **BR-01** Access control | ADMIN imports data and manages accounts. ADMIN and ANALYST create areas and analyses. Only an ANALYST opens, claims, annotates or closes reviews. VIEWER is read-only. | `users.role`, `users.is_active` | `ck_users_role`, default `role = 'VIEWER'` | `trg_import_batches_ai`, `trg_monitoring_areas_ai`, `trg_analysis_runs_ai`, `trg_review_cases_ii`, `sp_claim_review_case`. The app also checks roles on every screen and runs as the restricted user `wildfire_app`. | T06, T17, T22, T27 → **50001** / 50012 |
| **BR-02** Source and study scope | Each batch has one satellite, product, version and interval. Each observation lies inside the batch interval and inside the Türkiye boundary. | `import_batches.satellite_id`, `.product_code`, `.product_version`, `.coverage_*`; `fire_detections.location`; function `turkiye_boundary()` | `fk_import_batches_satellite`, NOT NULL metadata, `ck_import_batches_coverage`, `ck_fire_detections_point`, `ck_fire_detections_srid` | `trg_fire_detections_ai` checks the interval and `turkiye_boundary().STIntersects(location)`. `trg_import_batches_au` makes the metadata immutable. | T11 (point in Germany), T12 (time outside coverage) → **50002** |
| **BR-03** Duplicate prevention | The same file content cannot create a second active batch. An exact duplicate row is stored only once per batch. | `import_batches.file_sha256`; `fire_detections.source_row_hash` | filtered unique index `uq_import_batches_active_hash` (`WHERE status IN ('PENDING','VALIDATING','COMPLETED')`), `uq_fire_detections_hash`, `ck_import_batches_sha256` | — | T07: same SHA-256 again → **2601** |
| **BR-04** Import publication | Allowed transitions: PENDING→VALIDATING/FAILED and VALIDATING→COMPLETED/FAILED. A batch becomes COMPLETED only with ≥ 1 detection. Observations of a COMPLETED batch are read-only. | `import_batches.status`, `.completed_at`; `fire_detections` | `ck_import_batches_status`, `ck_import_batches_completed` | `trg_import_batches_ai` (must start PENDING), `trg_import_batches_au` (transitions, ≥ 1 row), `trg_fire_detections_ai` (only while VALIDATING), `trg_fire_detections_au` and `trg_fire_detections_ad` (read-only) | T08, T09, T10 → **50004**; T14 (valid lifecycle) → no error |
| **BR-05** Non-overlapping imports | COMPLETED batches of the same satellite, product and version must not overlap in time. Adjacent intervals are allowed. | `import_batches.coverage_start`, `.coverage_end`, `.satellite_id`, `.product_*` | — | `trg_import_batches_au`: locks the `satellites` row `WITH (UPDLOCK, HOLDLOCK)`, then tests `b.start < new.end AND new.start < b.end` | T13: completing a batch for 10–20 Aug 2024 → **50005** (seed batch 3 is FAILED for the same reason) |
| **BR-06** Valid observation values | Time and location are required. Coordinates are within bounds. Confidence ∈ {l, n, h}; day/night ∈ {D, N}. FRP is NULL or ≥ 0. | `fire_detections.*` | NOT NULL, `ck_fire_detections_point`, `_srid`, `_confidence`, `_daynight`, `_frp`, `_type`, `_row_number`, `_row_hash` | — | T38: `confidence = 'x'` → **547** (CHECK) |
| **BR-07** Valid monitoring areas | The name is not empty. The polygon is a valid WGS84 polygon inside the study boundary. | `monitoring_areas.name`, `.boundary` | `ck_monitoring_areas_name`, `_valid` (`STIsValid`), `_srid`, `_type` (Polygon), `_size` (ring orientation) | `trg_monitoring_areas_ai` and `trg_monitoring_areas_au` (`STWithin` the active boundary) | T15: a polygon over Bavaria → **50007** |
| **BR-08** Valid analysis request | The analysis uses a COMPLETED batch and an active area. Start < end, and the interval lies inside the batch coverage. Time filters are `[start, end)`, and points on the area boundary are included. | `analysis_runs.batch_id`, `.area_id`, `.start_at`, `.end_at` | `fk_analysis_runs_batch`, `fk_analysis_runs_area`, `ck_analysis_runs_interval` | `trg_analysis_runs_ai` (reads the batch `WITH (HOLDLOCK)`). The `[start, end)` and `STIntersects` predicates are the same in `fn_run_match_count` and `v_analysis_run_summary`. | T18 (FAILED batch), T19 (inactive area), T20 (interval outside coverage) → **50008** |
| **BR-09** Stable analysis definition | The batch, area, dates and filters of a submitted analysis cannot change. The geometry of a referenced area cannot change. | `analysis_runs.*`, `monitoring_areas.boundary` | — | `trg_analysis_runs_au` (frozen parameters), `trg_monitoring_areas_au` (geometry frozen once referenced, `STEquals`) | T39 (`end_at` changed), T16 (area 1 geometry changed) → **50009** |
| **BR-10** Analysis lifecycle | Allowed transitions: PENDING→RUNNING/FAILED and RUNNING→COMPLETED/FAILED. Terminal states are final, and `finished_at` is required in them. | `analysis_runs.status`, `.finished_at` | `ck_analysis_runs_status`, `ck_analysis_runs_finished` | `trg_analysis_runs_ai`, `trg_analysis_runs_au` | T21: run 1 COMPLETED → RUNNING → **50010** |
| **BR-11** Review eligibility | A review needs a COMPLETED analysis with ≥ 1 matching detection. Each analysis has at most one review, and a new review is OPEN and unassigned. | `review_cases.analysis_run_id` | `uq_review_cases_run`, `fk_review_cases_run`, `ck_review_cases_state` | `trg_review_cases_ii` + `fn_run_match_count` | T23: case on run 21 (0 matches) → **50011**; T24: second case on run 1 → **2627** |
| **BR-12** Exclusive assignment | Only an OPEN, unassigned case can be claimed. The assignee, the assignment time and IN_REVIEW are set atomically. Concurrent claims cannot both succeed. | `review_cases.assigned_to`, `.assigned_at`, `.status` | `fk_review_cases_assignee`, `ck_review_cases_state` | **`sp_claim_review_case`**: `WITH (HOLDLOCK)` on the user row and `WITH (UPDLOCK, HOLDLOCK, ROWLOCK)` on the case row (SQL Server's `SELECT … FOR UPDATE`), then a conditional UPDATE checked with `@@ROWCOUNT`. `trg_review_cases_au` freezes the assignee. | T26 (already claimed), T27 (VIEWER) → **50012**; T28 → claim succeeds; two-window demo in `sql/03` |
| **BR-13** Review closure | OPEN → IN_REVIEW → CLOSED. Only the assignee may close a case. Closing needs an outcome and a reason. A CLOSED case never reopens. | `review_cases.status`, `.outcome`, `.closure_reason`, `.closed_at` | `ck_review_cases_status`, `ck_review_cases_outcome`, `ck_review_cases_state`, `ck_review_cases_closed_after` | `trg_review_cases_au` (transitions, CLOSED is final), **`sp_close_review_case`** (actor = assignee) | T29 (reopen), T30 (another analyst closes case 5) → **50013**; T31 → closed |
| **BR-14** Review notes | Only the assignee may add a note, and only while IN_REVIEW. Notes are append-only and never change the observations. | `case_notes.*` | `ck_case_notes_text`, `fk_case_notes_case`, `fk_case_notes_author` | `trg_case_notes_ai`, `trg_case_notes_aud` | T32 (non-assignee note), T33 (note edited) → **50014** |
| **BR-15** Historical preservation | Referenced rows are never deleted; users and areas are deactivated instead. An analyst with an IN_REVIEW case keeps their role and active status. | all foreign-key columns, `users.is_active`, `monitoring_areas.is_active` | Every FK is `ON DELETE NO ACTION ON UPDATE NO ACTION` | `trg_users_au`, `trg_review_cases_ad`, immutable-field checks in each `_au` trigger | T02: delete user 3 → **547**; T34 (delete a case), T35 (deactivate analyst 4 who holds case 5) → **50015** |
| **BR-16** Derived values | Totals, averages, percentages and counts are always computed, never stored. | — (no aggregate columns exist) | — | `v_analysis_run_summary`, `v_batch_statistics`, `v_daily_detections`, `v_review_case_aging` | `SELECT name FROM sys.columns WHERE name LIKE '%count%' OR name LIKE 'avg%'` returns only view columns |
| **BR-17** Gapless document numbering *(Lab 3)* | Every review case gets a sequential legal number with no gaps, even after a failed or rolled-back insert. | `review_cases.case_id` (not an IDENTITY); label `RC-000001` derived in `v_review_case_aging` | `pk_review_cases`, `ck_review_cases_id` | `trg_review_cases_ii` (INSTEAD OF INSERT) assigns `MAX(case_id) + 1` under `WITH (UPDLOCK, HOLDLOCK)` in the same transaction | T25: new case gets case_id 11 (RC-000011); after the rollback the last case_id is still 10 (no gap) |
| **BR-18** KVKK / GDPR personal data *(Lab 3)* | Non-admin screens see masked names and e-mails. The right to erasure anonymizes the user and keeps referential history. | `users.full_name`, `.email`, `.password_hash` | `ck_users_email_lower`, `uq_users_email` | `v_users_masked`, `sp_anonymize_user` | T36: user 12 anonymized, `user_id` kept; `SELECT * FROM v_users_masked` → `S*** A***`, `se***@wildfire-demo.test` |

General integrity tests: T01 duplicate e-mail → **2627**; T03 note for a missing case → **547**;
T04 unknown role → **547**; T05 user without a name → **515**; T37 a location that is not a
point → **547**.

## Coverage check

| Object type | Count | Every object is referenced by at least one rule |
|---|---|---|
| Tables | 8 (same as the Lab 2 ERD) | ✅ |
| Named CHECK constraints | 40 | ✅ |
| Foreign keys | 12 | ✅ (BR-15) |
| Filtered unique indexes | 1 | ✅ (BR-03) |
| Triggers | 15 (14 AFTER, 1 INSTEAD OF) | ✅ |
| Procedures and functions | 3 + 2 (`fn_run_match_count`, `turkiye_boundary`) | ✅ |
| Views | 5 | ✅ (BR-16, BR-18) |

## Out of scope: rules the database cannot enforce

- **Password strength and authentication** are handled by the application, which stores only a
  PBKDF2 hash. The database only checks that the hash has a sane length.
- **Who is the "current user"?** The application connects through one restricted database
  user (`wildfire_app`). The procedures therefore receive the user ID explicitly
  (`@user_id`), and the application passes the authenticated user, never one the client chose.

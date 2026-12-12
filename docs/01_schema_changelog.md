# Schema Evolution Log (Lab 1 → Lab 2 → Lab 3)

This log lists every design flaw, inconsistency, and gap we found while turning the
Lab 1 proposal and the Lab 2 ERD into a live database. It also says how we fixed each one.
Every item names the object in `sql/01_schema_ddl.sql` that now implements the fix.

**Status legend:** ✅ fixed in the final schema · ⏳ waiting for an instructor or team decision

## A. Inconsistencies between Lab 1 and Lab 2

| # | Problem found | Lab 1 | Lab 2 | Final decision (Lab 3) | Why |
|---|---|---|---|---|---|
| A-1 | The allowed values for `ReviewCases.outcome` contradicted each other | `NO_FURTHER_ACTION`, `FOLLOW_UP_REQUIRED` | `CONFIRMED`, `FALSE_ALARM`, `INCONCLUSIVE` | ✅ `NO_FURTHER_ACTION`, `FOLLOW_UP_REQUIRED` (`ck_review_cases_outcome`) | A satellite detection is evidence of a heat source, not proof of a wildfire. Under BR-14, a review cannot "confirm" a wildfire, so the Lab 2 value `CONFIRMED` broke our own rule. |
| A-2 | `confidence_filter` had different value names | `HIGH` | `HIGH_ONLY` | ✅ `ALL`, `NOMINAL_HIGH`, `HIGH` (`ck_analysis_runs_confidence`) | The value set now has one consistent naming pattern. |
| A-3 | `frp_mw` was nullable in one lab and not in the other | NULL allowed | Listed as NOT NULL; `CHECK (frp_mw >= 0)` | ✅ NULL allowed, `CHECK (frp_mw IS NULL OR frp_mw >= 0)` (`ck_fire_detections_frp`) | BR-06 says that FRP may be missing but can never be negative. The Lab 2 version would reject valid source rows. |
| A-4 | Review state consistency was only partly enforced | Full state table (section 4.2) | Only `(status='OPEN') = (assigned_to IS NULL)` plus two partial checks | ✅ One `ck_review_cases_state` CHECK covers OPEN, IN_REVIEW, and CLOSED for all six dependent columns | Under the Lab 2 checks, an OPEN case could still have an outcome or a closure reason. |
| A-5 | `Users.created_at` appeared in only one lab | Missing from the data dictionary | Present in the ERD | ✅ Present (`users.created_at`) | The ERD and the dictionary now match. |
| A-6 | Squad roles were swapped between the labs | Rabia BO, Esra AID | Esra BO, Rabia AID | ✅ Final Lab 3 roles agreed by the squad: Esra BO, Bade DD, Rabia CED, Kübra AID | The final report, README and the 4 reflections use this one role list. |

## B. Gaps that only showed up when we built the live database

The Lab 2 ERD was already submitted, so the structure is kept: the same 8 entities, keys and
relationships. The only new column is `fire_detections.detection_type` (B-1). Every other fix
below is a constraint, trigger, procedure or view, not a new table or column.

| # | Gap | Fix | Object |
|---|---|---|---|
| B-1 | **The FIRMS `type` attribute was missing.** Inspecting the real CSV showed that **2,439 of 10,999 detections (22.2 %)** in July–August 2024 are type 2, meaning static land sources such as industrial plants. Another 49 are offshore. Counting these as "fire activity" inflates every statistic. | Added `detection_type CHAR(1)` with `CHECK IN ('0','1','2','3')`. The batch view reports vegetation and static counts separately. | `fire_detections.detection_type`, `v_batch_statistics`, `v_analysis_run_summary.vegetation_count` |
| B-5 | No legal or audit document numbering. Lab 3 requires gapless sequential numbering, and `IDENTITY` leaves gaps after a rollback. | No new table or column: `review_cases.case_id` is simply **not** an `IDENTITY`. An `INSTEAD OF INSERT` trigger assigns `MAX(case_id) + 1` while holding `WITH (UPDLOCK, HOLDLOCK)` until the transaction ends, so concurrent inserts queue up and a failed insert consumes no number. The views show it as `RC-000001`. | `trg_review_cases_ii`, `v_review_case_aging.case_number` (derived) |
| B-6 | KVKK masking and the anonymization steps were described in Lab 2 but never implemented. | `v_users_masked` serves masked names and e-mails. `sp_anonymize_user` replaces the personal data and keeps `user_id`, so history survives (BR-15). | `v_users_masked`, `sp_anonymize_user` |
| B-7 | BR-16 said totals would come from "queries or views", but no view was defined. | Added four Conger views. No total is stored in any table. | `v_analysis_run_summary`, `v_batch_statistics`, `v_daily_detections`, `v_review_case_aging` |
| B-8 | Most role rules (BR-01) were enforced only by the application. A direct SQL client could bypass them. | Insert triggers now check role and `is_active` in the database itself. This gives defense in depth. | `trg_import_batches_ai`, `trg_monitoring_areas_ai`, `trg_analysis_runs_ai`, `trg_review_cases_ii` |
| B-9 | Closing a case only checked the actor in the API, as Lab 2 TC-05 assumed. | `sp_close_review_case` locks the row and checks that the caller is the assignee. | `sp_close_review_case` |
| B-10 | Lab 1 allowed physical deletion of unused areas, but Lab 2 had no DELETE path at all. | Unreferenced users, areas, and satellites can be deleted. Referenced rows are protected by `ON DELETE NO ACTION`. The live demo shows SQL Server error 547 for this case. | all `fk_*` constraints |

## C. Changes forced by the DBMS (PostgreSQL/PostGIS → Microsoft SQL Server)

Lab 2 was designed for PostgreSQL/PostGIS. The instructor requires Microsoft SQL Server for
Lab 3, so the following constructs were translated. No business rule was weakened.

| # | Lab 2 (PostgreSQL) | Lab 3 (SQL Server) | Effect on the rules |
|---|---|---|---|
| C-1 | `GENERATED ALWAYS AS IDENTITY` | `IDENTITY(1,1)` | None. |
| C-2 | `TIMESTAMPTZ` | `DATETIME2(0)` stored in UTC; defaults and triggers use `SYSUTCDATETIME()`. | The UTC convention is now explicit. |
| C-3 | Partial unique index `file_sha256 WHERE status <> 'FAILED'` | **Filtered unique index** `uq_import_batches_active_hash … WHERE status IN ('PENDING','VALIDATING','COMPLETED')`. | BR-03 is unchanged; a duplicate upload raises error **2601**. |
| C-4 | `EXCLUDE USING gist (… tstzrange … WITH &&)` | `AFTER UPDATE` trigger that first locks the satellite's row `WITH (UPDLOCK, HOLDLOCK)` and then checks for overlap. | BR-05 is still serialized per satellite. |
| C-5 | `RETURNING case_id`; `SELECT … FOR UPDATE` | `@@ROWCOUNT`; table hint `WITH (UPDLOCK, HOLDLOCK, ROWLOCK)` | BR-12 claim logic is unchanged. |
| C-6 | PostGIS `GEOMETRY(Point/Polygon,4326)`, `ST_CoveredBy` | `geography` (SRID 4326), `STIntersects`, `STWithin`; spatial index `sx_monitoring_areas_boundary` | `geography` measures on the earth's surface, not on a flat plane. Its WKT is written "longitude latitude", and a polygon ring must be counter-clockwise; a CHECK (`EnvelopeAngle() < 90`) rejects a ring drawn the wrong way, which SQL Server would otherwise read as "the whole world minus this area". |
| C-7 | `BEFORE` row triggers and `RAISE EXCEPTION` | SQL Server has no BEFORE triggers. Rules are checked in set-based `AFTER` triggers (on the `inserted`/`deleted` tables) that roll the statement back with `THROW 500xx, 'BR-xx: …'`. Gapless case numbering uses an `INSTEAD OF INSERT` trigger. | Every rule is still enforced inside the database. The error number tells which rule fired (BR-12 → 50012). |
| C-8 | `ON DELETE RESTRICT` | `ON DELETE NO ACTION ON UPDATE NO ACTION` (SQL Server has no RESTRICT keyword; NO ACTION is checked at once and behaves the same). | A delete of a referenced row raises error **547**. |
| C-9 | `TEXT`, `VARCHAR` with UTF-8 | `NVARCHAR` for text that may contain Turkish characters (ğ, ş, İ); codes and hashes use the binary collation `Latin1_General_100_BIN2`. The database collation is `Latin1_General_100_CI_AS_SC`. | Codes such as `'IN_REVIEW'` compare exactly. Under a Turkish collation, `'i'` and `'I'` are different letters, so a case-insensitive Turkish comparison of codes would be unsafe. |
| C-10 | Unquoted names in mixed case (`ImportBatches`) | snake_case names in schema `dbo` (`dbo.import_batches`) | Consistent naming in SQL, the app and the report. |
| C-11 | `VARCHAR(n)` for names and titles; `TEXT`; `BOOLEAN`; `INTEGER`; `NUMERIC(12,4)` | `NVARCHAR(n)` with the same length (Turkish letters); `NVARCHAR(MAX)`; `BIT`; `INT`; `DECIMAL(12,4)` | Type names only; every column of the Lab 2 ERD keeps its name, key role and nullability. |

## D. Kept on purpose, because each one is already correct

- **The study boundary stays a function**, as in Lab 2: `dbo.turkiye_boundary()` returns the fixed
  WGS84 polygon. The detection and monitoring-area triggers call it (BR-02, BR-07).
- **`fire_detections.location` stays one spatial point** (`GEOGRAPHY`, CHECK: a Point with SRID 4326);
  latitude and longitude are read with `location.Lat` and `location.Long`.
- **`import_batches.validation_report_path` stays a file path**: the app writes the report to
  `data/reports/batch_<id>_validation.txt` and stores only the path.
- **The M:N relationship stays resolved by a junction table.** `analysis_runs` sits between `import_batches` and `monitoring_areas` and has its own attributes: the interval, the filters, and the status. No relationship is left unresolved.
- **Every foreign key still blocks the delete or update of a referenced row** (`ON DELETE NO ACTION ON UPDATE NO ACTION`, SQL Server's form of RESTRICT), as BR-15 requires.
- **`case_notes` stays append-only**, as BR-14 requires. Update and delete triggers raise an error.

# Normalization Proofs (1NF → 2NF → 3NF → BCNF)

This document proves the normal forms of three core tables: `fire_detections`,
`import_batches` and `review_cases`. It closes with a short note on the other tables.

**Notation.** *R(A, B, …)* is a relation and *X → Y* is a functional dependency (FD).
*X⁺* is the attribute closure of *X* under the FD set *F*. A **prime** attribute is part of
at least one candidate key.

**Definitions used**

- **1NF:** every attribute holds one atomic value from its domain. There are no repeating
  groups and no multi-valued fields.
- **2NF:** 1NF holds, and no non-prime attribute depends on a *proper subset* of a candidate key
  (no partial dependency).
- **3NF:** 2NF holds, and for every non-trivial FD *X → A*, either *X* is a superkey or *A* is
  prime (no transitive dependency of a non-prime attribute on a key).
- **BCNF:** for every non-trivial FD *X → Y*, *X* is a superkey.

---

## Starting point: the unnormalized FIRMS row (UNF)

One line of the NASA FIRMS CSV contains:

```
latitude, longitude, brightness, scan, track, acq_date, acq_time, satellite,
instrument, confidence, version, bright_t31, frp, daynight, type
```

A naive design would store this line as is, and add the file name, the upload user, the
satellite name and the review notes to it. That design has three problems:

1. **Repeating data.** `satellite`, `instrument` and `version` are the same on every row of a
   file (87,598 copies in our download). Information about the file is repeated on every row.
2. **Two atomic values split across two fields.** `acq_date` and `acq_time` together form one
   instant, so the design is not reliably atomic.
3. **Multi-valued fields.** Storing "review notes" inside the row would require a list.

These three problems are resolved by the decomposition below, and the proofs that follow verify
the result.

---

## 1. `fire_detections`

**Relation**

```
FireDetections(detection_id, batch_id, source_row_number, source_row_hash,
               observed_at, location, confidence, frp_mw,
               daynight, detection_type)
```

`location` is one atomic spatial value (a WGS84 point, as in Lab 2); see step 1.5.

**Functional dependencies** (taken from the business rules)

| FD | Reason |
|---|---|
| F1: `detection_id → all attributes` | Surrogate key. |
| F2: `{batch_id, source_row_number} → all attributes` | A batch is one immutable file, and a row number identifies one line of it (the importer numbers each line exactly once). |
| F3: `{batch_id, source_row_hash} → all attributes` | BR-03: an exact source row is stored once per batch (`uq_fire_detections_hash`). |

No other FD holds. In particular:

- `location ↛ observed_at`: nothing in the source forbids two rows at the same
  coordinates. A static heat source (FIRMS type 2) is detected again on many days at nearly the
  same position.
- `observed_at ↛ anything`: one satellite pass yields hundreds of rows with the same `acq_time`.
- `batch_id ↛ any detection attribute`: a batch has thousands of detections.

**Candidate keys.** Each closure below contains every attribute, so each set is a superkey.
None of their proper subsets is:

- `{detection_id}⁺` = all attributes, by F1.
- `{batch_id, source_row_number}⁺` = all attributes, by F2.
- `{batch_id, source_row_hash}⁺` = all attributes, by F3.
- `{batch_id}⁺ = {batch_id}`, `{source_row_number}⁺ = {source_row_number}` and
  `{source_row_hash}⁺ = {source_row_hash}`, so the composite keys are minimal.

**Prime attributes:** `detection_id`, `batch_id`, `source_row_number`, `source_row_hash`.

### 1.1 First normal form
- Every attribute has one atomic value. The date and time from the source are combined into
  one `observed_at` DATETIME2. `location` is a single point value.
- No attribute holds a list. A detection has exactly one confidence, one FRP and one day/night
  flag.
- The primary key `detection_id` makes every row unique.

**⇒ 1NF holds.**

### 1.2 Second normal form
Only the two composite keys could produce a partial dependency, and both contain `batch_id`.
We must show that no non-prime attribute depends on `batch_id` alone, nor on
`source_row_number` or `source_row_hash` alone:

- `{batch_id}⁺ = {batch_id}`. No detection attribute is functionally determined by the batch.
- **This is why the batch-level facts are not in this table.** In the FIRMS row, `satellite`,
  `instrument` and `version` depend only on the file, which would be a partial dependency
  `batch_id → satellite, product_version`. The decomposition moves them to `import_batches`
  (as `satellite_id`, `product_code` and `product_version`), where `batch_id` is the whole key.
- `{source_row_number}⁺` and `{source_row_hash}⁺` contain only themselves, because the same row
  number exists in every batch.

**⇒ No partial dependencies, so 2NF holds.**

### 1.3 Third normal form
We need every non-trivial FD *X → A* to have a superkey *X* or a prime *A*. The only
non-trivial FDs are F1–F3, and their left sides are all candidate keys. There is no FD between
non-key attributes. For example:

- `confidence ↛ frp_mw`
- `daynight ↛ confidence`
- `detection_type ↛ frp_mw`

**This is why the satellite name is not here.** The chain
`detection → batch → satellite → satellite_name` would be a transitive dependency. It is broken
by storing the satellite only in `satellites` and reaching it through `import_batches`.

**⇒ 3NF holds.**

### 1.4 BCNF
Every determinant (`detection_id`, `{batch_id, source_row_number}` and
`{batch_id, source_row_hash}`) is a superkey.

**⇒ BCNF holds.**

### 1.5 The spatial `location` column
`location` holds one WGS84 point (`GEOGRAPHY`, CHECK: `STGeometryType() = 'Point'`, SRID 4326),
exactly as the Lab 2 ERD had it. It is one atomic value, so 1NF holds. Latitude and longitude
are not stored a second time; they are read back with `location.Lat` and `location.Long`,
so no derived value is maintained by hand (Conger) and no update anomaly is possible.

---

## 2. `import_batches`

**Relation**

```
ImportBatches(batch_id, satellite_id, uploaded_by, filename,
              file_sha256, source_url, product_code, product_version,
              coverage_start, coverage_end, status, validation_report_path,
              created_at, completed_at)
```

BR-03 is enforced by a filtered unique index on `file_sha256` (`WHERE status IN
('PENDING','VALIDATING','COMPLETED')`). An index adds no attribute, so the relation is unchanged.

**Functional dependencies**

| FD | Reason |
|---|---|
| F1: `batch_id → all attributes` | Surrogate key; a batch is one upload event. |

**Candidate-key test for the file hash.** Is `file_sha256` a key, or does it at least
determine the declared metadata?

- It is **not a key**. BR-03 allows the same file to be uploaded again after a FAILED
  attempt. Two rows with the same `file_sha256` can therefore exist: one FAILED and one
  current. The database states this exactly with `UNIQUE(active_file_sha256)`.
- `file_sha256 ↛ coverage_start, coverage_end, product_version, …`. These are metadata the
  administrator **declares** at upload; they are not computed from the file content. A FAILED
  batch is often retried *because* a declaration was wrong. Seed batch 3, for example, failed
  BR-05 because its declared coverage overlapped batch 2; the retry of that file would declare a
  corrected interval. The same content can therefore carry different declared metadata, so the
  FD does not hold.
- `{satellite_id, product_code, product_version, coverage_start} ↛ batch_id`. FAILED batches
  can repeat the same declaration, and BR-05 only constrains COMPLETED batches.

The only candidate key is `{batch_id}`.

### 2.1 First normal form
Every value is atomic:

- the coverage is two scalar instants, not a range literal;
- the validation report is one text value;
- there are no repeating groups. The detections of a batch are in their own table, linked by
  a foreign key.

**⇒ 1NF holds.**

### 2.2 Second normal form
The only candidate key, `{batch_id}`, has a single attribute, so a partial dependency is
impossible.

**⇒ 2NF holds.**

### 2.3 Third normal form
We need a non-key attribute *X* with *X → A* for a non-prime *A*. Candidates checked:

- `satellite_id → product_code`? No. One satellite can deliver several products.
- `uploaded_by → anything`? No. One admin uploads many batches.
- `status → completed_at`? No. `completed_at` is a time, not a function of the status. The rule
  `(status = 'COMPLETED') = (completed_at IS NOT NULL)` is a **CHECK constraint on nullability**,
  not an FD: knowing the status does not tell you the timestamp.

**Decomposition already applied in Lab 1:**

- the satellite name lives in `satellites`, because `satellite_id → name`;
- the uploader's name lives in `users`, because `uploaded_by → full_name`.

Keeping either name here would create a transitive dependency.

**⇒ No transitive dependency, so 3NF holds.**

### 2.4 BCNF
The only determinant is `batch_id`, which is a key.

**⇒ BCNF holds.**

---

## 3. `review_cases`

**Relation**

```
ReviewCases(case_id, analysis_run_id, opened_by, assigned_to,
            title, status, outcome, closure_reason, created_at,
            assigned_at, closed_at)
```

**Functional dependencies**

| FD | Reason |
|---|---|
| F1: `case_id → all attributes` | Surrogate key. |
| F2: `analysis_run_id → all attributes` | BR-11: at most one review per analysis, `UNIQUE`. |

**Candidate keys:** `{case_id}` and `{analysis_run_id}`, each with a single attribute.
**Prime attributes:** those two. (`case_id` is also the gapless legal number; the label
`RC-000001` is computed in a view, not stored.)

### 3.1 First normal form
- Each case has **one** assignee. That is why `assigned_to` is a single foreign key and not a
  list (BR-12).
- **Notes were split out.** A case can have many notes. Keeping them in one field, such as
  `notes = "note1; note2; …"`, would violate 1NF and lose the author and time of each note.
  They are stored in `case_notes`, one row per note, linked by `case_id`.

**⇒ 1NF holds.**

### 3.2 Second normal form
All candidate keys have a single attribute, so there can be no partial dependency.

**⇒ 2NF holds.**

### 3.3 Third normal form
We check whether any non-prime attribute determines another:

- `assigned_to ↛ assigned_at`: one analyst claims many cases at different times.
- `opened_by ↛ title`.
- `status ↛ outcome`: two CLOSED cases can have different outcomes.
- `outcome ↛ closure_reason`.

The state table "OPEN ⇒ assignee and closure fields are NULL…" restricts **which combinations
are allowed** (`ck_review_cases_state`). It does not make one attribute a function of another,
so it is not an FD.

**Facts that belong to other entities stay there:**

- the analyst's name and role are in `users`: `assigned_to → full_name, role` would be a
  transitive dependency;
- the area, batch and filters are in `analysis_runs`: `analysis_run_id → area_id` is allowed
  here only because `analysis_run_id` is itself a key, but storing `area_id` in this table would
  duplicate data, so it is reached through a join instead.

**⇒ 3NF holds.**

### 3.4 BCNF
Every determinant is a candidate key, including the alternate key `analysis_run_id`.

**⇒ BCNF holds.**

---

## 4. Other tables (short form)

| Table | Candidate keys | Notes | Highest NF |
|---|---|---|---|
| `users` | `user_id`, `email` | `role` and `is_active` describe the user only. | BCNF |
| `satellites` | `satellite_id`, `source_code` | Lookup table. | BCNF |
| `monitoring_areas` | `area_id` | The geometry is one atomic spatial value. | BCNF |
| `analysis_runs` | `analysis_run_id` | Junction of the batch↔area M:N relationship. Its attributes (interval, filters, status) describe **one run**, not the batch or the area alone, so none can move to a parent table. | BCNF |
| `case_notes` | `note_id` | One note per row (1NF fix for notes). | BCNF |

**Derived values (BR-16, Conger).** No table stores a detection count, an average FRP, a
percentage or a case age. All of them are computed in the views `v_analysis_run_summary`,
`v_batch_statistics`, `v_daily_detections` and `v_review_case_aging`. Storing them would add
FDs on aggregates and the update anomalies that come with them.

# Live Defense — Question Bank (every member must know all of it)

The instructors can ask **anyone anything**. Saying "that was my teammate's part" costs −10 to −15
points. Practise these answers out loud. Each answer names the exact object in our schema.

## A. ERD and design

1. **Why surrogate keys instead of natural keys?**
   Natural candidates such as `file_sha256`, `source_code` or `email` can change or repeat.
   For example, a FAILED batch can be re-uploaded with the same hash. Surrogate keys never
   change, keep foreign keys small, and keep joins fast. The natural keys are still protected
   by `UNIQUE`.
2. **Where is your M:N relationship and how is it resolved?**
   `import_batches` ↔ `monitoring_areas`. It is resolved by the junction table `analysis_runs`,
   which has two FKs (`batch_id`, `area_id`) and its own attributes (interval, filters,
   status). The same pair can be analysed many times, so the key is a surrogate
   `analysis_run_id`, not `(batch_id, area_id)`.
3. **Why is `review_cases.analysis_run_id` UNIQUE?**
   BR-11 allows at most one review per analysis. That makes the cardinality 1 : 0..1.
4. **Why `ON DELETE NO ACTION` and not CASCADE?**
   BR-15 (historical preservation). With CASCADE, deleting a user would silently erase their
   analyses, reviews and notes. With NO ACTION (SQL Server's form of RESTRICT), SQL Server
   raises **error 547** (REFERENCE constraint), and we deactivate the row instead
   (`is_active = 0`).
5. **What changed from the Lab 2 ERD?**
   Structurally nothing: the same 8 entities, keys and relationships. Types were mapped to
   SQL Server (`TIMESTAMPTZ → DATETIME2`, `BOOLEAN → BIT`, `TEXT → NVARCHAR(MAX)`,
   `GEOMETRY → GEOGRAPHY`, names `VARCHAR(n) → NVARCHAR(n)`). One column was added,
   `fire_detections.detection_type`, because 22 % of the real detections are industrial or
   other static heat sources, not fires (changelog B-1).

## B. Normalization

6. **Prove that `fire_detections` is in 3NF.**
   - Candidate keys: `{detection_id}` and `{batch_id, source_row_hash}` (declared), plus
     `{batch_id, source_row_number}` (one line of an immutable file).
   - 2NF: no attribute depends on `batch_id` alone. Satellite, product and version depend on
     the batch, so they were moved to `import_batches`.
   - 3NF: no FD exists between non-key attributes. The satellite name is not stored here,
     which avoids the transitive chain detection → batch → satellite → name.
7. **Where are latitude and longitude?**
   Inside `location`, one WGS84 point (`GEOGRAPHY`), as in Lab 2. We read them with
   `location.Lat` and `location.Long`. Storing them again in two more columns would be a
   derived copy that could disagree with the point (proofs § 1.5).
8. **What is the difference between 3NF and BCNF? Is any table in 3NF but not in BCNF?**
   - BCNF requires every determinant to be a superkey.
   - 3NF also allows `X → A` when A is prime.
   - All our tables are in BCNF. Their only determinants are candidate keys.
9. **Why are counts and averages not stored (Conger)?**
   A stored total has to be updated every time the detail rows change. If one update is
   missed, the total is wrong. Our views compute the totals each time (BR-16).

## C. SQL

10. **Write a join: the area name, analyst name and detection count of every completed analysis.**

    ```sql
    SELECT r.analysis_run_id, a.name, u.full_name, COUNT(d.detection_id)
      FROM dbo.analysis_runs r
      JOIN dbo.monitoring_areas a ON a.area_id = r.area_id
      JOIN dbo.users u            ON u.user_id = r.requested_by
      LEFT JOIN dbo.fire_detections d
             ON d.batch_id = r.batch_id
            AND d.observed_at >= r.start_at AND d.observed_at < r.end_at
            AND a.boundary.STIntersects(d.location) = 1
     WHERE r.status = 'COMPLETED'
     GROUP BY r.analysis_run_id, a.name, u.full_name;
    ```

    Why LEFT JOIN? Analyses with 0 detections must also appear, with count 0.
11. **WHERE vs HAVING?**
    WHERE filters rows before grouping. HAVING filters groups after aggregation
    (e.g. `HAVING COUNT(*) > 100`).
12. **What does a window function do that GROUP BY cannot?**
    It computes over a set of rows **without collapsing them**. Q1 uses this to show each
    day next to its 7-day moving average; Q4 uses `ROW_NUMBER()` to rank detections inside
    each area.
13. **What is a CTE? What is a recursive CTE used for in your project?**
    A CTE is a named temporary result (`WITH …`). In Q6, the recursive CTE generates a
    calendar of every day in August, so we can find the days with no detections
    (anti-join with `NOT EXISTS`). SQL Server needs no `RECURSIVE` keyword; the query ends
    with `OPTION (MAXRECURSION 31)` as a safety limit.
14. **Explain `[start, end)` and why you use it.**
    The start is inclusive and the end is exclusive. Adjacent intervals therefore never
    overlap and never leave a gap: July ends at `2024-08-01 00:00`, and August starts there.

## D. Transactions and locking (SQL Server)

15. **SQL Server has no `SELECT … FOR UPDATE`. What do you use instead?**
    - The table hint `WITH (UPDLOCK, HOLDLOCK, ROWLOCK)` on the SELECT.
    - **UPDLOCK** takes an update lock on the row. Two update locks on the same row are
      incompatible, so a second transaction that asks for it **waits**.
    - **HOLDLOCK** keeps the lock until COMMIT or ROLLBACK (serializable for that row).
    - **ROWLOCK** asks for a row lock instead of a page or table lock.
    - When the second transaction resumes, it reads the committed row, sees IN_REVIEW, and
      is rejected. Shown in `sp_claim_review_case` and in the two-window demo.
16. **Without the lock, what goes wrong?**
    A **lost update**: both transactions read OPEN, both write their own `assigned_to`, and
    the second silently overwrites the first.
17. **Why `WITH (HOLDLOCK)` on the user row?**
    It is a shared lock held until commit (our `FOR SHARE`). It stops an admin from changing
    the analyst's role or active status while the claim runs, but others can still read the row.
18. **What are ACID and SQL Server's default isolation level?**
    - Atomicity, Consistency, Isolation, Durability.
    - The default is **READ COMMITTED**: a statement reads only committed data, and shared
      locks are released as soon as the row is read. That is why the claim needs UPDLOCK and
      HOLDLOCK explicitly.
    - Every procedure uses `SET XACT_ABORT ON` and TRY/CATCH: on any error the whole
      transaction rolls back (atomicity).
19. **What is a deadlock? How would you handle one?**
    - Two transactions each wait for a lock the other holds. SQL Server's lock monitor
      detects the cycle, rolls one transaction back (the "victim"), and raises **error 1205**.
    - Prevention: always lock in the same order (user, then case), keep transactions short.
    - Handling: retry the victim transaction.
20. **How does BR-05 avoid two overlapping batches being published at the same moment?**
    The trigger first locks the **satellite's parent row** `WITH (UPDLOCK, HOLDLOCK)`.
    Publications for the same satellite are therefore serialized, and each one sees the
    other's committed result.

## E. Integrity, errors and the application

21. **Which SQL Server errors does the app catch?**
    - **2627**: duplicate key on a PRIMARY KEY / UNIQUE constraint.
    - **2601**: duplicate key in a unique index (our filtered index on the file hash).
    - **547**: FOREIGN KEY or CHECK conflict. The message says which: "REFERENCE constraint"
      (the parent is still used), "FOREIGN KEY constraint" (the parent does not exist), or
      "CHECK constraint".
    - **515**: NULL in a required column.
    - **500xx**: our own `THROW` with a `BR-xx` message (BR-12 → 50012).
22. **Why did you put rules in triggers and not only in the app?**
    Defense in depth. Any client (SSMS, a script, a buggy app) has to obey the same
    rules. The app's checks only improve the user experience. The app also runs as the
    restricted user `wildfire_app` (`EXECUTE AS USER`), which cannot change the schema or
    edit detections.
23. **SQL Server has no BEFORE trigger. How do your triggers stop a bad row?**
    They are `AFTER` triggers. The row is already written inside the transaction; if a rule
    fails, `THROW` aborts the statement and the transaction rolls back, so the row is never
    committed. The triggers are **set-based**: they check the whole `inserted` / `deleted`
    table, so a 7,000-row insert is checked by one statement, not row by row.
24. **How do you prevent the same file from being imported twice under a new name?**
    By SHA-256 of the **content**: a **filtered unique index** on `file_sha256` with
    `WHERE status IN ('PENDING','VALIDATING','COMPLETED')`. FAILED batches are outside the
    filter, so a failed file can be retried. A duplicate raises error **2601**.
25. **Why is `IDENTITY` not gapless, and how is your case number gapless?**
    - IDENTITY values are not given back after a rollback or a failed insert, so gaps
      appear.
    - `review_cases.case_id` is not an IDENTITY. Our `INSTEAD OF INSERT` trigger reads
      `MAX(case_id)` `WITH (UPDLOCK, HOLDLOCK)` inside the same transaction and inserts
      `MAX + 1`. A second insert waits for the lock; a failed insert uses no number.
      Test T25 shows the next case is 11 (`RC-000011`), and after the rollback the last
      case_id is still 10.
26. **How do you meet KVKK?**
    - `v_users_masked` for non-admin screens.
    - `sp_anonymize_user` for erasure requests. It replaces the name, e-mail and password but
      keeps `user_id`, so history and foreign keys survive (BR-15).
    - Passwords are stored as PBKDF2 hashes, never in plain text.

## F. Data and domain

27. **Is a FIRMS detection a wildfire?**
    No. It is a satellite observation of a heat source. Several detections can belong to one
    fire, and some are industrial (type 2). That is why our outcomes are
    `NO_FURTHER_ACTION` / `FOLLOW_UP_REQUIRED`, never "confirmed".
28. **What does `confidence` l/n/h mean? What is FRP?**
    - Confidence is low, nominal or high detection confidence.
    - FRP (fire radiative power, in MW) is the radiant heat output. It is a source
      measurement, not a burned area.
29. **How many rows are in the seed, and are they real?**
    10,999 real VIIRS detections (July–August 2024), plus 84 coherent fictional rows: users,
    areas, analyses, cases and notes.

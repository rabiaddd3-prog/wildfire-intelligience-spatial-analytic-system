/* =====================================================================
   Wildfire Intelligence & Spatial Analytics System — Squad 08
   03_business_queries.sql : advanced analytics + concurrency control
   Microsoft SQL Server (T-SQL). Run after 01_schema_ddl.sql and
   02_data_seed.sql. Every query states the business question it answers.
   All times are UTC.
   ===================================================================== */
SET NOCOUNT ON;
USE wildfire_db;
GO

/* ---------------------------------------------------------------------
   Q1. Peak days per monitoring area (CTE + window functions)
   "For each active area, which day had the most vegetation-fire
    detections, and how does it compare with the 7-day moving average?"
   Techniques: CTE, spatial JOIN (STIntersects), AVG() OVER (ROWS frame), RANK()
   --------------------------------------------------------------------- */
WITH daily AS (
    SELECT a.area_id,
           a.name                                         AS area_name,
           CAST(d.observed_at AS DATE)                    AS day,
           COUNT(*)                                       AS detections,
           CAST(AVG(d.frp_mw) AS DECIMAL(8,1))            AS avg_frp
      FROM dbo.monitoring_areas a
      JOIN dbo.fire_detections d ON a.boundary.STIntersects(d.location) = 1
      JOIN dbo.import_batches b  ON b.batch_id = d.batch_id AND b.status = 'COMPLETED'
     WHERE a.is_active = 1
       AND d.detection_type = '0'
     GROUP BY a.area_id, a.name, CAST(d.observed_at AS DATE)
),
ranked AS (
    SELECT daily.*,
           CAST(AVG(CAST(detections AS DECIMAL(10,2)))
                OVER (PARTITION BY area_id ORDER BY day
                      ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS DECIMAL(8,1)) AS moving_avg_7d,
           RANK() OVER (PARTITION BY area_id ORDER BY detections DESC, day)      AS day_rank
      FROM daily
)
SELECT area_name,
       day            AS peak_day,
       detections,
       moving_avg_7d,
       CAST(detections / NULLIF(moving_avg_7d, 0) AS DECIMAL(6,1)) AS times_above_avg,
       avg_frp
  FROM ranked
 WHERE day_rank = 1
 ORDER BY detections DESC;

/* ---------------------------------------------------------------------
   Q2. Month-over-month change per area (CTE + LAG)
   "Did fire activity in each area rise or fall from July to August 2024?"
   Techniques: CTE, LAG() OVER, conditional aggregation, NULLIF
   --------------------------------------------------------------------- */
WITH monthly AS (
    SELECT a.name                                                  AS area_name,
           FORMAT(d.observed_at, 'yyyy-MM')                        AS month,
           COUNT(*)                                                AS detections,
           SUM(CASE WHEN d.detection_type = '0' THEN 1 ELSE 0 END) AS vegetation
      FROM dbo.monitoring_areas a
      JOIN dbo.fire_detections d ON a.boundary.STIntersects(d.location) = 1
      JOIN dbo.import_batches b  ON b.batch_id = d.batch_id AND b.status = 'COMPLETED'
     WHERE a.is_active = 1
     GROUP BY a.name, FORMAT(d.observed_at, 'yyyy-MM')
),
with_prev AS (
    SELECT monthly.*,
           LAG(vegetation) OVER (PARTITION BY area_name ORDER BY month) AS prev_month_vegetation
      FROM monthly
)
SELECT area_name, month, detections, vegetation, prev_month_vegetation,
       CAST(100.0 * (vegetation - prev_month_vegetation)
            / NULLIF(prev_month_vegetation, 0) AS DECIMAL(8,1)) AS change_pct
  FROM with_prev
 ORDER BY area_name, month;

/* ---------------------------------------------------------------------
   Q3. How much would static sources inflate the statistics?
   "Per batch and satellite: total detections, static-source share and
    offshore share — the numbers a spreadsheet workflow would get wrong."
   Techniques: multi-table JOIN, conditional aggregation, GROUP BY ROLLUP,
               GROUPING() to label subtotal rows
   --------------------------------------------------------------------- */
SELECT CASE WHEN GROUPING(s.source_code) = 1 THEN 'ALL' ELSE s.source_code END          AS satellite,
       CASE WHEN GROUPING(b.batch_id) = 1 THEN 'ALL' ELSE CAST(b.batch_id AS VARCHAR(10)) END AS batch,
       COUNT(*)                                                       AS detections,
       SUM(CASE WHEN d.detection_type = '0' THEN 1 ELSE 0 END)        AS vegetation,
       SUM(CASE WHEN d.detection_type = '2' THEN 1 ELSE 0 END)        AS static_sources,
       SUM(CASE WHEN d.detection_type = '3' THEN 1 ELSE 0 END)        AS offshore,
       CAST(100.0 * SUM(CASE WHEN d.detection_type = '2' THEN 1 ELSE 0 END)
            / COUNT(*) AS DECIMAL(5,1))                               AS static_pct
  FROM dbo.fire_detections d
  JOIN dbo.import_batches b ON b.batch_id = d.batch_id
  JOIN dbo.satellites s     ON s.satellite_id = b.satellite_id
 WHERE b.status = 'COMPLETED'
 GROUP BY ROLLUP (s.source_code, b.batch_id);

/* ---------------------------------------------------------------------
   Q4. Top 3 most intense detections in every area (ROW_NUMBER)
   "Where and when were the strongest fires (highest FRP) in each area?"
   Techniques: derived table, ROW_NUMBER() OVER (PARTITION BY)
   --------------------------------------------------------------------- */
SELECT area_name, intensity_rank, observed_at, latitude, longitude, frp_mw, confidence, daynight
  FROM (SELECT a.name AS area_name, d.observed_at,
               CAST(d.location.Lat AS DECIMAL(8,5)) AS latitude,
               CAST(d.location.Long AS DECIMAL(8,5)) AS longitude,
               d.frp_mw, d.confidence, d.daynight,
               ROW_NUMBER() OVER (PARTITION BY a.area_id ORDER BY d.frp_mw DESC) AS intensity_rank
          FROM dbo.monitoring_areas a
          JOIN dbo.fire_detections d ON a.boundary.STIntersects(d.location) = 1
         WHERE a.is_active = 1 AND d.frp_mw IS NOT NULL AND d.detection_type = '0') t
 WHERE intensity_rank <= 3
 ORDER BY area_name, intensity_rank;

/* ---------------------------------------------------------------------
   Q5. Analyst workload and review performance (JOINs + window)
   "How many cases does each analyst hold, how fast do they claim them,
    and who has overdue cases?"  Uses the Conger view v_review_case_aging.
   Techniques: LEFT JOIN, GROUP BY, AVG, correlated subquery,
               DENSE_RANK() OVER, view reuse
   --------------------------------------------------------------------- */
SELECT u.full_name                                                  AS analyst,
       COUNT(c.case_id)                                             AS cases_assigned,
       SUM(CASE WHEN c.status = 'IN_REVIEW' THEN 1 ELSE 0 END)      AS in_review,
       SUM(CASE WHEN c.status = 'CLOSED'    THEN 1 ELSE 0 END)      AS closed,
       CAST(AVG(CAST(v.hours_to_claim AS DECIMAL(10,2))) AS DECIMAL(8,1)) AS avg_hours_to_claim,
       COALESCE(SUM(CAST(v.is_overdue AS INT)), 0)                  AS overdue_cases,
       (SELECT COUNT(*) FROM dbo.case_notes n WHERE n.author_id = u.user_id) AS notes_written,
       DENSE_RANK() OVER (ORDER BY COUNT(c.case_id) DESC)           AS workload_rank
  FROM dbo.users u
  LEFT JOIN dbo.review_cases c        ON c.assigned_to = u.user_id
  LEFT JOIN dbo.v_review_case_aging v ON v.case_id = c.case_id
 WHERE u.role = 'ANALYST'
 GROUP BY u.user_id, u.full_name
 ORDER BY workload_rank, analyst;

/* ---------------------------------------------------------------------
   Q6. Days without any detection per area (recursive CTE)
   "On which days of August 2024 did an area have no detections at all?"
   (An empty day is NOT proof that no fire occurred — Lab 1, Scenario 2.)
   Techniques: recursive CTE calendar, CROSS JOIN, anti-join (NOT EXISTS),
               STRING_AGG ... WITHIN GROUP
   --------------------------------------------------------------------- */
WITH calendar (day) AS (
    SELECT CAST('2024-08-01' AS DATE)
    UNION ALL
    SELECT DATEADD(DAY, 1, day) FROM calendar WHERE day < '2024-08-31'
)
SELECT a.name                                                         AS area_name,
       COUNT(*)                                                       AS empty_days,
       STRING_AGG(FORMAT(cal.day, 'dd'), ',') WITHIN GROUP (ORDER BY cal.day) AS empty_dates
  FROM dbo.monitoring_areas a
 CROSS JOIN calendar cal
 WHERE a.is_active = 1
   AND NOT EXISTS (SELECT 1
                     FROM dbo.fire_detections d
                    WHERE d.observed_at >= cal.day
                      AND d.observed_at <  DATEADD(DAY, 1, cal.day)
                      AND a.boundary.STIntersects(d.location) = 1)
 GROUP BY a.area_id, a.name
 ORDER BY empty_days
OPTION (MAXRECURSION 31);

/* ---------------------------------------------------------------------
   Q7. FRP intensity classes per batch (NTILE + CTE)
   "Split each batch's detections into four FRP quartiles; what is the
    FRP range and night share of each quartile?"
   Techniques: CTE, NTILE(4) OVER, MIN/MAX per group
   --------------------------------------------------------------------- */
WITH q AS (
    SELECT d.batch_id, d.frp_mw, d.daynight,
           NTILE(4) OVER (PARTITION BY d.batch_id ORDER BY d.frp_mw) AS frp_quartile
      FROM dbo.fire_detections d
     WHERE d.frp_mw IS NOT NULL AND d.detection_type = '0'
)
SELECT batch_id, frp_quartile,
       COUNT(*)    AS detections,
       MIN(frp_mw) AS min_frp,
       MAX(frp_mw) AS max_frp,
       CAST(100.0 * SUM(CASE WHEN daynight = 'N' THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(5,1)) AS night_pct
  FROM q
 GROUP BY batch_id, frp_quartile
 ORDER BY batch_id, frp_quartile;

/* ---------------------------------------------------------------------
   Q8. Dashboard KPIs from the Conger views (no stored totals, BR-16)
   --------------------------------------------------------------------- */
SELECT TOP (10)
       analysis_run_id, area_name, satellite, start_at, end_at,
       confidence_filter, daynight_filter, detection_count, vegetation_count,
       avg_frp_mw, max_frp_mw, night_pct
  FROM dbo.v_analysis_run_summary
 WHERE status = 'COMPLETED'
 ORDER BY detection_count DESC;
GO


/* =====================================================================
   CONCURRENCY CONTROL DEMO (BR-12)
   SQL Server has no "SELECT ... FOR UPDATE". The equivalent is the
   table hint WITH (UPDLOCK, HOLDLOCK, ROWLOCK): an update lock on the
   row, held until the transaction ends. Two update locks on the same
   row are incompatible, so a second claimer waits.

   Open TWO query windows in SSMS (two separate connections) on
   wildfire_db. Case 8 is OPEN and unassigned in the seed data.
   Isolation level: READ COMMITTED (SQL Server default).
   ===================================================================== */

-- ---- Window A (analyst 3, Elif) ------------------------------------
-- BEGIN TRANSACTION;
-- SELECT case_id, status, assigned_to
--   FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
--  WHERE case_id = 8;                  -- takes the update lock
-- -- (do not commit yet; switch to Window B)

-- ---- Window B (analyst 5, Zeynep) ----------------------------------
-- BEGIN TRANSACTION;
-- SELECT case_id, status, assigned_to
--   FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
--  WHERE case_id = 8;                  -- BLOCKS here: waits for Window A
--
-- (Optional, from a third window: see who waits for whom)
-- SELECT session_id, blocking_session_id, wait_type, wait_time
--   FROM sys.dm_exec_requests WHERE blocking_session_id <> 0;

-- ---- Window A ------------------------------------------------------
-- UPDATE dbo.review_cases
--    SET assigned_to = 3, assigned_at = SYSUTCDATETIME(), status = 'IN_REVIEW'
--  WHERE case_id = 8 AND status = 'OPEN' AND assigned_to IS NULL;
-- SELECT @@ROWCOUNT AS claimed;        -- 1 -> the claim succeeded
-- COMMIT;                              -- releases the lock

-- ---- Window B (unblocks and now reads the committed row) -----------
-- -- The SELECT returns status = 'IN_REVIEW', assigned_to = 3.
-- UPDATE dbo.review_cases
--    SET assigned_to = 5, assigned_at = SYSUTCDATETIME(), status = 'IN_REVIEW'
--  WHERE case_id = 8 AND status = 'OPEN' AND assigned_to IS NULL;
-- SELECT @@ROWCOUNT AS claimed;        -- 0 -> the claim is rejected
-- ROLLBACK;

-- Same logic packaged as a procedure (what the application calls):
--   Window A: EXEC dbo.sp_claim_review_case @case_id = 8, @user_id = 3;  -- succeeds
--   Window B: EXEC dbo.sp_claim_review_case @case_id = 8, @user_id = 5;
--             -- Msg 50012: BR-12: the case has already been claimed.
--
-- Reset after the demo (puts case 8 back to OPEN; run as sysadmin only):
--   DISABLE TRIGGER dbo.trg_review_cases_au ON dbo.review_cases;
--   UPDATE dbo.review_cases SET status = 'OPEN', assigned_to = NULL, assigned_at = NULL WHERE case_id = 8;
--   ENABLE TRIGGER dbo.trg_review_cases_au ON dbo.review_cases;
--
-- Without UPDLOCK, both windows could read status = 'OPEN' and both
-- would believe they own the case (lost update). By default SQL Server
-- waits for a lock forever (LOCK_TIMEOUT -1); with
-- SET LOCK_TIMEOUT 10000 the waiting window gets Msg 1222 after 10 s.
-- If two transactions wait on each other, SQL Server picks a deadlock
-- victim and rolls it back with Msg 1205.

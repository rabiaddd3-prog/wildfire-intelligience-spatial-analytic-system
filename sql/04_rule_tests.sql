/* =====================================================================
   Squad 08 — Wildfire Intelligence & Spatial Analytics System
   04_rule_tests.sql — automated check of the business rules (SQL Server)

   Every test runs inside its own transaction and is ROLLED BACK, so the
   seed data is unchanged afterwards and the script can run any number
   of times. Each row of the final report shows the error number the
   test expected and the one SQL Server actually raised (0 = no error).

   Error numbers:
     2627  UNIQUE / PRIMARY KEY violation      (MySQL 1062)
     2601  duplicate key in a unique index     (MySQL 1062)
      547  FOREIGN KEY or CHECK violation      (MySQL 1451/1452/3819)
      515  NULL into a NOT NULL column         (MySQL 1048)
    500xx  business rule BR-xx raised by a trigger or procedure (THROW)

   Run:  sqlcmd -S localhost -E -C -I -d wildfire_db -i sql\04_rule_tests.sql
   ===================================================================== */
SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
USE wildfire_db;
GO

IF OBJECT_ID('tempdb..#results') IS NOT NULL DROP TABLE #results;
CREATE TABLE #results (
    test_id   VARCHAR(5)     NOT NULL,
    rule_ref  VARCHAR(12)    NOT NULL,
    scenario  NVARCHAR(120)  NOT NULL,
    expected  INT            NOT NULL,
    actual    INT            NOT NULL,
    message   NVARCHAR(400)  NULL
);
GO

-- Runs one statement batch in a transaction, records the outcome, rolls back.
CREATE OR ALTER PROCEDURE #expect
    @test_id VARCHAR(5), @rule_ref VARCHAR(12), @scenario NVARCHAR(120),
    @expected INT, @sql NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @actual INT = 0, @message NVARCHAR(400) = NULL;
    BEGIN TRANSACTION;
    BEGIN TRY
        EXEC sys.sp_executesql @sql;
    END TRY
    BEGIN CATCH
        SELECT @actual = ERROR_NUMBER(), @message = ERROR_MESSAGE();
    END CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    INSERT INTO #results VALUES (@test_id, @rule_ref, @scenario, @expected, @actual, @message);
END;
GO

/* ---------- Keys and integrity constraints ---------- */
EXEC #expect 'T01', 'PK/UNIQUE', N'Duplicate user e-mail', 2627, N'
INSERT INTO dbo.users (full_name, email, password_hash, role)
VALUES (N''Copy'', ''elif.karaca@wildfire-demo.test'', REPLICATE(''x'', 40), ''ANALYST'');';

EXEC #expect 'T02', 'FK', N'Delete a user who opened review cases (NO ACTION)', 547, N'
DELETE FROM dbo.users WHERE user_id = 3;';

EXEC #expect 'T03', 'FK', N'Note for a review case that does not exist', 547, N'
INSERT INTO dbo.case_notes (case_id, author_id, note_text) VALUES (999, 3, N''orphan'');';

EXEC #expect 'T04', 'CHECK', N'User role outside the allowed set', 547, N'
INSERT INTO dbo.users (full_name, email, password_hash, role)
VALUES (N''Bad role'', ''bad.role@wildfire-demo.test'', REPLICATE(''x'', 40), ''BOSS'');';

EXEC #expect 'T05', 'NOT NULL', N'User without a name', 515, N'
INSERT INTO dbo.users (full_name, email, password_hash) VALUES (NULL, ''noname@wildfire-demo.test'', REPLICATE(''x'', 40));';

/* ---------- Import batches and detections ---------- */
EXEC #expect 'T06', 'BR-01', N'A VIEWER uploads a batch', 50001, N'
INSERT INTO dbo.import_batches (satellite_id, uploaded_by, filename, source_url, product_code,
                                product_version, file_sha256, coverage_start, coverage_end)
VALUES (1, 8, N''x.csv'', ''https://firms.modaps.eosdis.nasa.gov/'', ''VNP14IMG'', ''2'',
        REPLICATE(''a'', 64), ''2025-07-01'', ''2025-08-01'');';

EXEC #expect 'T07', 'BR-03', N'Same file (SHA-256) uploaded twice', 2601, N'
INSERT INTO dbo.import_batches (satellite_id, uploaded_by, filename, source_url, product_code,
                                product_version, file_sha256, coverage_start, coverage_end)
SELECT satellite_id, 1, N''again.csv'', source_url, product_code, product_version,
       file_sha256, ''2025-07-01'', ''2025-08-01''
  FROM dbo.import_batches WHERE batch_id = 2;';

EXEC #expect 'T08', 'BR-04', N'A COMPLETED batch is changed to FAILED', 50004, N'
UPDATE dbo.import_batches SET status = ''FAILED'', completed_at = NULL WHERE batch_id = 1;';

EXEC #expect 'T09', 'BR-04', N'A source detection is edited', 50004, N'
UPDATE dbo.fire_detections SET frp_mw = 999 WHERE detection_id = 3198;';

EXEC #expect 'T10', 'BR-04', N'A detection of a COMPLETED batch is deleted', 50004, N'
DELETE FROM dbo.fire_detections WHERE detection_id = 3198;';

EXEC #expect 'T11', 'BR-02', N'Detection outside the Türkiye boundary', 50002, N'
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = 4;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (4, 1, REPLICATE(''b'', 64), ''2024-09-10 11:00'', geography::Point(48.00000, 10.00000, 4326), ''n'', 2.5, ''D'', ''0'');';

EXEC #expect 'T12', 'BR-02', N'Detection time outside the batch coverage', 50002, N'
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = 4;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (4, 1, REPLICATE(''b'', 64), ''2024-11-10 11:00'', geography::Point(38.70000, 41.50000, 4326), ''n'', 2.5, ''D'', ''0'');';

EXEC #expect 'T13', 'BR-05', N'Completing a batch that overlaps a COMPLETED batch', 50005, N'
INSERT INTO dbo.import_batches (satellite_id, uploaded_by, filename, source_url, product_code,
                                product_version, file_sha256, coverage_start, coverage_end)
SELECT satellite_id, 1, N''overlap.csv'', source_url, product_code, product_version,
       REPLICATE(''c'', 64), ''2024-08-10'', ''2024-08-20''
  FROM dbo.import_batches WHERE batch_id = 2;
DECLARE @b BIGINT = SCOPE_IDENTITY();
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = @b;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (@b, 1, REPLICATE(''d'', 64), ''2024-08-12 11:00'', geography::Point(38.70000, 41.50000, 4326), ''n'', 2.5, ''D'', ''0'');
UPDATE dbo.import_batches SET status = ''COMPLETED'', completed_at = SYSUTCDATETIME() WHERE batch_id = @b;';

EXEC #expect 'T14', 'BR-04', N'A valid batch: PENDING -> VALIDATING -> COMPLETED', 0, N'
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = 4;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (4, 1, REPLICATE(''e'', 64), ''2024-09-10 11:00'', geography::Point(38.70000, 41.50000, 4326), ''n'', 2.5, ''D'', ''0'');
UPDATE dbo.import_batches SET status = ''COMPLETED'', completed_at = SYSUTCDATETIME() WHERE batch_id = 4;';

EXEC #expect 'T38', 'BR-06', N'Detection with an unknown confidence value', 547, N'
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = 4;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (4, 1, REPLICATE(''f'', 64), ''2024-09-10 11:00'', geography::Point(38.70000, 41.50000, 4326), ''x'', 2.5, ''D'', ''0'');';

/* ---------- Monitoring areas and analyses ---------- */
EXEC #expect 'T15', 'BR-07', N'Monitoring area outside Türkiye', 50007, N'
INSERT INTO dbo.monitoring_areas (created_by, name, boundary)
VALUES (3, N''Bavaria'', geography::STGeomFromText(N''POLYGON((10 48, 11 48, 11 49, 10 49, 10 48))'', 4326));';

EXEC #expect 'T16', 'BR-09', N'Geometry of an area used by an analysis is edited', 50009, N'
UPDATE dbo.monitoring_areas
   SET boundary = geography::STGeomFromText(N''POLYGON((41 38.5, 42 38.5, 42 39, 41 39, 41 38.5))'', 4326)
 WHERE area_id = 1;';

EXEC #expect 'T17', 'BR-01', N'A VIEWER runs an analysis', 50001, N'
INSERT INTO dbo.analysis_runs (batch_id, area_id, requested_by, start_at, end_at)
VALUES (2, 1, 8, ''2024-08-01'', ''2024-09-01'');';

EXEC #expect 'T18', 'BR-08', N'Analysis on a FAILED batch', 50008, N'
INSERT INTO dbo.analysis_runs (batch_id, area_id, requested_by, start_at, end_at)
VALUES (3, 1, 3, ''2024-08-16'', ''2024-08-20'');';

EXEC #expect 'T19', 'BR-08', N'Analysis on an inactive area', 50008, N'
INSERT INTO dbo.analysis_runs (batch_id, area_id, requested_by, start_at, end_at)
VALUES (2, 12, 3, ''2024-08-01'', ''2024-09-01'');';

EXEC #expect 'T20', 'BR-08', N'Analysis interval outside the batch coverage', 50008, N'
INSERT INTO dbo.analysis_runs (batch_id, area_id, requested_by, start_at, end_at)
VALUES (2, 1, 3, ''2024-07-15'', ''2024-08-15'');';

EXEC #expect 'T21', 'BR-10', N'A COMPLETED analysis is set back to RUNNING', 50010, N'
UPDATE dbo.analysis_runs SET status = ''RUNNING'', finished_at = NULL WHERE analysis_run_id = 1;';

EXEC #expect 'T39', 'BR-09', N'The interval of a submitted analysis is changed', 50009, N'
UPDATE dbo.analysis_runs SET end_at = ''2024-08-20'' WHERE analysis_run_id = 1;';

/* ---------- Review cases ---------- */
EXEC #expect 'T22', 'BR-01', N'A VIEWER opens a review case', 50001, N'
INSERT INTO dbo.review_cases (analysis_run_id, opened_by, title) VALUES (2, 8, N''viewer case'');';

EXEC #expect 'T23', 'BR-11', N'Review case on an analysis with no detections', 50011, N'
INSERT INTO dbo.review_cases (analysis_run_id, opened_by, title) VALUES (21, 3, N''empty run'');';

EXEC #expect 'T24', 'UNIQUE', N'Second review case for the same analysis', 2627, N'
INSERT INTO dbo.review_cases (analysis_run_id, opened_by, title) VALUES (1, 3, N''duplicate'');';

EXEC #expect 'T25', 'BR-17', N'New case gets the next gapless case_id 11 (RC-000011)', 0, N'
INSERT INTO dbo.review_cases (analysis_run_id, opened_by, title) VALUES (2, 3, N''Çukurova review'');
IF NOT EXISTS (SELECT 1 FROM dbo.review_cases WHERE analysis_run_id = 2 AND case_id = 11)
    THROW 59999, ''unexpected case number'', 1;';

EXEC #expect 'T26', 'BR-12', N'Claiming a case that is already IN_REVIEW', 50012, N'
EXEC dbo.sp_claim_review_case @case_id = 5, @user_id = 3;';

EXEC #expect 'T27', 'BR-12', N'A VIEWER claims a case', 50012, N'
EXEC dbo.sp_claim_review_case @case_id = 8, @user_id = 8;';

EXEC #expect 'T28', 'BR-12', N'An analyst claims an OPEN case', 0, N'
EXEC dbo.sp_claim_review_case @case_id = 8, @user_id = 3;';

EXEC #expect 'T29', 'BR-13', N'A CLOSED case is reopened', 50013, N'
UPDATE dbo.review_cases SET status = ''OPEN'', outcome = NULL, closure_reason = NULL, closed_at = NULL,
       assigned_to = NULL, assigned_at = NULL
 WHERE case_id = 1;';

EXEC #expect 'T30', 'BR-13', N'Someone other than the assignee closes a case', 50013, N'
EXEC dbo.sp_close_review_case @case_id = 5, @user_id = 3, @outcome = ''NO_FURTHER_ACTION'', @reason = N''x'';';

EXEC #expect 'T31', 'BR-13', N'The assignee closes the case', 0, N'
EXEC dbo.sp_close_review_case @case_id = 5, @user_id = 4, @outcome = ''NO_FURTHER_ACTION'',
     @reason = N''Single-day agricultural burn, no follow-up.'';';

EXEC #expect 'T32', 'BR-14', N'A non-assignee adds a note to an IN_REVIEW case', 50014, N'
INSERT INTO dbo.case_notes (case_id, author_id, note_text) VALUES (5, 3, N''not my case'');';

EXEC #expect 'T33', 'BR-14', N'An existing note is edited', 50014, N'
UPDATE dbo.case_notes SET note_text = N''rewritten'' WHERE note_id = 1;';

EXEC #expect 'T34', 'BR-15', N'A review case is deleted', 50015, N'
DELETE FROM dbo.review_cases WHERE case_id = 10;';

EXEC #expect 'T35', 'BR-15', N'Deactivating an analyst who has an IN_REVIEW case', 50015, N'
UPDATE dbo.users SET is_active = 0 WHERE user_id = 4;';

/* ---------- Users and KVKK ---------- */
EXEC #expect 'T36', 'BR-18', N'KVKK erasure of a user (anonymized, id kept)', 0, N'
EXEC dbo.sp_anonymize_user @user_id = 12;
IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE user_id = 12 AND email = ''deleted-12@anonymized.invalid'' AND is_active = 0)
    THROW 59999, ''user was not anonymized'', 1;';

EXEC #expect 'T37', 'CHECK', N'A detection location that is not a point', 547, N'
UPDATE dbo.import_batches SET status = ''VALIDATING'' WHERE batch_id = 4;
INSERT INTO dbo.fire_detections (batch_id, source_row_number, source_row_hash, observed_at, location,
                                 confidence, frp_mw, daynight, detection_type)
VALUES (4, 1, REPLICATE(''9'', 64), ''2024-09-10 11:00'',
        geography::STGeomFromText(N''POLYGON((41 38.5, 42 38.5, 42 39, 41 39, 41 38.5))'', 4326),
        ''n'', 2.5, ''D'', ''0'');';
GO

/* ---------- Report ---------- */
SELECT test_id, rule_ref, scenario, expected, actual,
       CASE WHEN expected = actual THEN 'PASS' ELSE 'FAIL' END AS result,
       LEFT(message, 110) AS message
  FROM #results
 ORDER BY test_id;

SELECT COUNT(*) AS tests,
       SUM(CASE WHEN expected = actual THEN 1 ELSE 0 END) AS passed,
       SUM(CASE WHEN expected <> actual THEN 1 ELSE 0 END) AS failed
  FROM #results;

-- The seed is unchanged: every test rolled back, so the last case_id is still 10.
SELECT MAX(case_id) AS last_case_id FROM dbo.review_cases;
GO

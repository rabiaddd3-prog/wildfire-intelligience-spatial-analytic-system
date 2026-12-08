/* =====================================================================
   00_app_user.sql — restricted database principal for the application
   Microsoft SQL Server. Run as sysadmin AFTER 01_schema_ddl.sql
   (01 drops and recreates the database, which removes this user).

   Lab 1, section 4.4: "application users do not receive direct database
   access; the backend account receives restricted permissions".

   How it is used
   --------------
   * Permissions are granted to the database role wildfire_app_role.
   * wildfire_app is a database user WITHOUT a server login, member of
     that role. Nobody can log in as it.
   * The application connects with Windows authentication and, on every
     new connection, runs  EXECUTE AS USER = 'wildfire_app';  from then
     on that session has ONLY the role's permissions (no DDL, no UPDATE
     on fire_detections, ...). See app/db.py.
   * On a server in mixed authentication mode you could instead create
     a SQL login (see the end of this file) and put it in the URL.
   ===================================================================== */
SET NOCOUNT ON;
USE wildfire_db;
GO

IF DATABASE_PRINCIPAL_ID('wildfire_app') IS NOT NULL DROP USER wildfire_app;
IF DATABASE_PRINCIPAL_ID('wildfire_app_role') IS NOT NULL DROP ROLE wildfire_app_role;
GO

CREATE ROLE wildfire_app_role;
CREATE USER wildfire_app WITHOUT LOGIN WITH DEFAULT_SCHEMA = dbo;
ALTER ROLE wildfire_app_role ADD MEMBER wildfire_app;
GO

-- Read everything, write only what the application needs.
GRANT SELECT ON SCHEMA::dbo TO wildfire_app_role;
GRANT INSERT, UPDATE, DELETE ON dbo.users              TO wildfire_app_role;
GRANT INSERT, UPDATE, DELETE ON dbo.satellites         TO wildfire_app_role;
GRANT INSERT, UPDATE         ON dbo.import_batches     TO wildfire_app_role;
GRANT INSERT                 ON dbo.fire_detections    TO wildfire_app_role;
GRANT INSERT, UPDATE, DELETE ON dbo.monitoring_areas   TO wildfire_app_role;
GRANT INSERT, UPDATE         ON dbo.analysis_runs      TO wildfire_app_role;
GRANT INSERT, UPDATE         ON dbo.review_cases       TO wildfire_app_role;
GRANT INSERT                 ON dbo.case_notes         TO wildfire_app_role;
GRANT EXECUTE ON dbo.sp_claim_review_case TO wildfire_app_role;
GRANT EXECUTE ON dbo.sp_close_review_case TO wildfire_app_role;
GRANT EXECUTE ON dbo.sp_anonymize_user    TO wildfire_app_role;
GRANT EXECUTE ON dbo.fn_run_match_count   TO wildfire_app_role;
GRANT EXECUTE ON dbo.turkiye_boundary     TO wildfire_app_role;
-- No CREATE, ALTER, DROP or GRANT: the app cannot change the schema.
-- No UPDATE/DELETE on fire_detections and case_notes: read-only / append-only
-- even if the triggers were removed (defense in depth).
-- The app never sends case_id: the INSTEAD OF trigger on review_cases
-- assigns it (MAX + 1, gapless) with the trigger owner's rights.
GO

-- Quick proof that the restriction works (run as sysadmin):
--   EXECUTE AS USER = 'wildfire_app';
--   SELECT COUNT(*) FROM dbo.fire_detections;              -- works
--   UPDATE dbo.fire_detections SET frp_mw = 0 WHERE 1 = 0; -- Msg 229: permission denied
--   DROP TABLE dbo.case_notes;                             -- Msg 3701: permission denied
--   REVERT;

-- Alternative for a server in mixed authentication mode (not used here):
--   CREATE LOGIN wildfire_app_login WITH PASSWORD = '<strong password>', CHECK_POLICY = ON;
--   CREATE USER wildfire_app_sql FOR LOGIN wildfire_app_login;
--   ALTER ROLE wildfire_app_role ADD MEMBER wildfire_app_sql;

PRINT 'wildfire_app user and role created.';
GO

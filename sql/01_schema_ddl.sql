/* =====================================================================
   Wildfire Intelligence & Spatial Analytics System — Squad 08
   01_schema_ddl.sql : master DDL for Microsoft SQL Server (T-SQL)
   Tested on SQL Server 2025 (17.0); requires SQL Server 2017 or newer.

   Run the whole file in SSMS (Execute / F5) or:
     sqlcmd -S localhost -E -C -b -i sql\01_schema_ddl.sql

   Conventions
   * Every timestamp is UTC (DATETIME2(0), SYSUTCDATETIME()).
   * Code columns (status, role, confidence, filters, hashes) use the
     binary collation Latin1_General_100_BIN2: 'open' is NOT 'OPEN'.
   * Every foreign key is ON DELETE NO ACTION ON UPDATE NO ACTION, the
     SQL Server equivalent of RESTRICT (BR-15). Deleting a referenced
     parent raises error 547.
   * Business-rule violations are raised with THROW 500xx, where xx is
     the rule number (BR-12 -> 50012). The message starts with 'BR-xx:'.
   ===================================================================== */

SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;   -- required for filtered and spatial indexes
GO

USE master;
GO
IF DB_ID(N'wildfire_db') IS NOT NULL
BEGIN
    ALTER DATABASE wildfire_db SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE wildfire_db;
END
GO
-- The server default is Turkish_CI_AS; its dotted/dotless i rules make
-- case-insensitive comparisons of English identifiers unreliable, so the
-- database uses a Latin1 collation and NVARCHAR for Turkish text.
CREATE DATABASE wildfire_db COLLATE Latin1_General_100_CI_AS_SC;
GO
USE wildfire_db;
GO

/* ---------------------------------------------------------------------
   1. users — application identities and roles (BR-01, BR-15)
   --------------------------------------------------------------------- */
CREATE TABLE dbo.users (
    user_id        BIGINT IDENTITY(1,1) NOT NULL,
    full_name      NVARCHAR(120) NOT NULL,
    email          VARCHAR(254)  NOT NULL,
    password_hash  NVARCHAR(MAX) NOT NULL,
    role           VARCHAR(10)   COLLATE Latin1_General_100_BIN2 NOT NULL
                   CONSTRAINT df_users_role DEFAULT 'VIEWER',
    is_active      BIT           NOT NULL CONSTRAINT df_users_active DEFAULT 1,
    created_at     DATETIME2(0)  NOT NULL CONSTRAINT df_users_created DEFAULT SYSUTCDATETIME(),
    CONSTRAINT pk_users PRIMARY KEY (user_id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_full_name   CHECK (LEN(LTRIM(full_name)) > 0),
    CONSTRAINT ck_users_email_shape CHECK (email LIKE '_%@_%._%'),
    CONSTRAINT ck_users_email_lower CHECK (email COLLATE Latin1_General_100_BIN2
                                           = LOWER(email) COLLATE Latin1_General_100_BIN2),
    CONSTRAINT ck_users_password    CHECK (LEN(password_hash) >= 20),
    CONSTRAINT ck_users_role        CHECK (role IN ('ADMIN', 'ANALYST', 'VIEWER'))
);

/* ---------------------------------------------------------------------
   2. satellites — source satellite lookup (BR-02, BR-05)
   --------------------------------------------------------------------- */
CREATE TABLE dbo.satellites (
    satellite_id  SMALLINT IDENTITY(1,1) NOT NULL,
    source_code   VARCHAR(20)   COLLATE Latin1_General_100_BIN2 NOT NULL,
    name          NVARCHAR(100) NOT NULL,
    CONSTRAINT pk_satellites PRIMARY KEY (satellite_id),
    CONSTRAINT uq_satellites_source_code UNIQUE (source_code),
    CONSTRAINT ck_satellites_code CHECK (LEN(LTRIM(source_code)) > 0),
    CONSTRAINT ck_satellites_name CHECK (LEN(LTRIM(name)) > 0)
);

/* ---------------------------------------------------------------------
   3. import_batches — provenance and lifecycle of each CSV (BR-02..05)
      BR-03: a file hash may exist only once among non-FAILED batches
      (filtered UNIQUE index; a duplicate raises error 2601).
   --------------------------------------------------------------------- */
CREATE TABLE dbo.import_batches (
    batch_id           BIGINT IDENTITY(1,1) NOT NULL,
    satellite_id       SMALLINT      NOT NULL,
    uploaded_by        BIGINT        NOT NULL,
    filename           NVARCHAR(255) NOT NULL,
    file_sha256        CHAR(64)      COLLATE Latin1_General_100_BIN2 NOT NULL,
    source_url         NVARCHAR(MAX) NOT NULL,
    product_code       VARCHAR(50)   COLLATE Latin1_General_100_BIN2 NOT NULL,
    product_version    VARCHAR(30)   COLLATE Latin1_General_100_BIN2 NOT NULL,
    coverage_start     DATETIME2(0)  NOT NULL,
    coverage_end       DATETIME2(0)  NOT NULL,
    status             VARCHAR(12)   COLLATE Latin1_General_100_BIN2 NOT NULL
                       CONSTRAINT df_import_batches_status DEFAULT 'PENDING',
    validation_report_path NVARCHAR(MAX) NULL,
    created_at         DATETIME2(0)  NOT NULL CONSTRAINT df_import_batches_created DEFAULT SYSUTCDATETIME(),
    completed_at       DATETIME2(0)  NULL,
    CONSTRAINT pk_import_batches PRIMARY KEY (batch_id),
    CONSTRAINT fk_import_batches_satellite FOREIGN KEY (satellite_id)
        REFERENCES dbo.satellites (satellite_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_import_batches_uploader FOREIGN KEY (uploaded_by)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_import_batches_filename CHECK (LEN(LTRIM(filename)) > 0),
    CONSTRAINT ck_import_batches_sha256   CHECK (LEN(file_sha256) = 64 AND file_sha256 NOT LIKE '%[^0-9a-f]%'),
    CONSTRAINT ck_import_batches_coverage CHECK (coverage_end > coverage_start),
    CONSTRAINT ck_import_batches_status   CHECK (status IN ('PENDING', 'VALIDATING', 'COMPLETED', 'FAILED')),
    CONSTRAINT ck_import_batches_completed CHECK ((status = 'COMPLETED' AND completed_at IS NOT NULL)
                                               OR (status <> 'COMPLETED' AND completed_at IS NULL)),
    CONSTRAINT ck_import_batches_completed_after CHECK (completed_at IS NULL OR completed_at >= created_at)
);
CREATE UNIQUE INDEX uq_import_batches_active_hash ON dbo.import_batches (file_sha256)
    WHERE status IN ('PENDING', 'VALIDATING', 'COMPLETED');
CREATE INDEX ix_import_batches_scope    ON dbo.import_batches (satellite_id, product_code, product_version, status);
CREATE INDEX ix_import_batches_uploader ON dbo.import_batches (uploaded_by);

/* ---------------------------------------------------------------------
   4. fire_detections — accepted VIIRS observations (BR-02..06, BR-16)
      location is a WGS84 point; its latitude and longitude are read
      back with location.Lat and location.Long.
   --------------------------------------------------------------------- */
CREATE TABLE dbo.fire_detections (
    detection_id       BIGINT IDENTITY(1,1) NOT NULL,
    batch_id           BIGINT        NOT NULL,
    source_row_number  INT           NOT NULL,
    source_row_hash    CHAR(64)      COLLATE Latin1_General_100_BIN2 NOT NULL,
    observed_at        DATETIME2(0)  NOT NULL,
    location           GEOGRAPHY     NOT NULL,
    confidence         CHAR(1)       COLLATE Latin1_General_100_BIN2 NOT NULL,
    frp_mw             DECIMAL(12,4) NULL,
    daynight           CHAR(1)       COLLATE Latin1_General_100_BIN2 NOT NULL,
    -- FIRMS "type": 0 presumed vegetation fire, 1 active volcano,
    -- 2 other static land source (e.g. industry), 3 offshore detection.
    detection_type     CHAR(1)       COLLATE Latin1_General_100_BIN2 NOT NULL,
    CONSTRAINT pk_fire_detections PRIMARY KEY (detection_id),
    CONSTRAINT uq_fire_detections_hash UNIQUE (batch_id, source_row_hash),
    CONSTRAINT fk_fire_detections_batch FOREIGN KEY (batch_id)
        REFERENCES dbo.import_batches (batch_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_fire_detections_row_number CHECK (source_row_number > 0),
    CONSTRAINT ck_fire_detections_row_hash   CHECK (LEN(source_row_hash) = 64 AND source_row_hash NOT LIKE '%[^0-9a-f]%'),
    CONSTRAINT ck_fire_detections_point      CHECK (location.STGeometryType() = 'Point'),
    CONSTRAINT ck_fire_detections_srid       CHECK (location.STSrid = 4326),
    CONSTRAINT ck_fire_detections_confidence CHECK (confidence IN ('l', 'n', 'h')),
    CONSTRAINT ck_fire_detections_frp        CHECK (frp_mw IS NULL OR frp_mw >= 0),
    CONSTRAINT ck_fire_detections_daynight   CHECK (daynight IN ('D', 'N')),
    CONSTRAINT ck_fire_detections_type       CHECK (detection_type IN ('0', '1', '2', '3'))
);
CREATE INDEX ix_fire_detections_batch_time ON dbo.fire_detections (batch_id, observed_at)
    INCLUDE (confidence, frp_mw, daynight, detection_type);

/* ---------------------------------------------------------------------
   5. monitoring_areas — user-drawn WGS84 polygons (BR-07, BR-09, BR-15)
   --------------------------------------------------------------------- */
CREATE TABLE dbo.monitoring_areas (
    area_id     BIGINT IDENTITY(1,1) NOT NULL,
    created_by  BIGINT        NOT NULL,
    name        NVARCHAR(120) NOT NULL,
    boundary    GEOGRAPHY     NOT NULL,
    is_active   BIT           NOT NULL CONSTRAINT df_monitoring_areas_active DEFAULT 1,
    created_at  DATETIME2(0)  NOT NULL CONSTRAINT df_monitoring_areas_created DEFAULT SYSUTCDATETIME(),
    CONSTRAINT pk_monitoring_areas PRIMARY KEY (area_id),
    CONSTRAINT fk_monitoring_areas_creator FOREIGN KEY (created_by)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_monitoring_areas_name  CHECK (LEN(LTRIM(name)) > 0),
    CONSTRAINT ck_monitoring_areas_valid CHECK (boundary.STIsValid() = 1),
    CONSTRAINT ck_monitoring_areas_srid  CHECK (boundary.STSrid = 4326),
    CONSTRAINT ck_monitoring_areas_type  CHECK (boundary.STGeometryType() = 'Polygon'),
    CONSTRAINT ck_monitoring_areas_size  CHECK (boundary.EnvelopeAngle() < 90)
);
CREATE INDEX ix_monitoring_areas_creator ON dbo.monitoring_areas (created_by);
CREATE SPATIAL INDEX sx_monitoring_areas_boundary ON dbo.monitoring_areas (boundary)
    USING GEOGRAPHY_AUTO_GRID;

/* ---------------------------------------------------------------------
   6. analysis_runs — JUNCTION TABLE resolving the M:N relationship
      between import_batches and monitoring_areas, plus the saved
      parameters of one run (BR-08..11, BR-16). No totals are stored.
   --------------------------------------------------------------------- */
CREATE TABLE dbo.analysis_runs (
    analysis_run_id    BIGINT IDENTITY(1,1) NOT NULL,
    batch_id           BIGINT       NOT NULL,
    area_id            BIGINT       NOT NULL,
    requested_by       BIGINT       NOT NULL,
    start_at           DATETIME2(0) NOT NULL,
    end_at             DATETIME2(0) NOT NULL,
    confidence_filter  VARCHAR(20)  COLLATE Latin1_General_100_BIN2 NOT NULL
                       CONSTRAINT df_analysis_runs_conf DEFAULT 'ALL',
    daynight_filter    VARCHAR(5)   COLLATE Latin1_General_100_BIN2 NOT NULL
                       CONSTRAINT df_analysis_runs_dn DEFAULT 'ALL',
    query_version      VARCHAR(30)  COLLATE Latin1_General_100_BIN2 NOT NULL
                       CONSTRAINT df_analysis_runs_qv DEFAULT 'v1',
    status             VARCHAR(12)  COLLATE Latin1_General_100_BIN2 NOT NULL
                       CONSTRAINT df_analysis_runs_status DEFAULT 'PENDING',
    created_at         DATETIME2(0) NOT NULL CONSTRAINT df_analysis_runs_created DEFAULT SYSUTCDATETIME(),
    finished_at        DATETIME2(0) NULL,
    CONSTRAINT pk_analysis_runs PRIMARY KEY (analysis_run_id),
    CONSTRAINT fk_analysis_runs_batch FOREIGN KEY (batch_id)
        REFERENCES dbo.import_batches (batch_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_analysis_runs_area FOREIGN KEY (area_id)
        REFERENCES dbo.monitoring_areas (area_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_analysis_runs_requester FOREIGN KEY (requested_by)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_analysis_runs_interval   CHECK (end_at > start_at),
    CONSTRAINT ck_analysis_runs_confidence CHECK (confidence_filter IN ('ALL', 'NOMINAL_HIGH', 'HIGH')),
    CONSTRAINT ck_analysis_runs_daynight   CHECK (daynight_filter IN ('ALL', 'D', 'N')),
    CONSTRAINT ck_analysis_runs_status     CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
    CONSTRAINT ck_analysis_runs_finished   CHECK ((status IN ('COMPLETED', 'FAILED') AND finished_at IS NOT NULL)
                                               OR (status IN ('PENDING', 'RUNNING') AND finished_at IS NULL)),
    CONSTRAINT ck_analysis_runs_finished_after CHECK (finished_at IS NULL OR finished_at >= created_at)
);
CREATE INDEX ix_analysis_runs_batch     ON dbo.analysis_runs (batch_id);
CREATE INDEX ix_analysis_runs_area      ON dbo.analysis_runs (area_id);
CREATE INDEX ix_analysis_runs_requester ON dbo.analysis_runs (requested_by);

/* ---------------------------------------------------------------------
   7. review_cases — collaborative review of one analysis (BR-11..15)
      case_id is NOT an IDENTITY: the INSTEAD OF INSERT trigger assigns
      MAX + 1 under a range lock, so the numbers are gapless (Lab 3
      compliance). The display form RC-000001 is derived in the views.
   --------------------------------------------------------------------- */
CREATE TABLE dbo.review_cases (
    case_id          BIGINT        NOT NULL,
    analysis_run_id  BIGINT        NOT NULL,
    opened_by        BIGINT        NOT NULL,
    assigned_to      BIGINT        NULL,
    title            NVARCHAR(160) NOT NULL,
    status           VARCHAR(15)   COLLATE Latin1_General_100_BIN2 NOT NULL
                     CONSTRAINT df_review_cases_status DEFAULT 'OPEN',
    outcome          VARCHAR(30)   COLLATE Latin1_General_100_BIN2 NULL,
    closure_reason   NVARCHAR(MAX) NULL,
    created_at       DATETIME2(0)  NOT NULL CONSTRAINT df_review_cases_created DEFAULT SYSUTCDATETIME(),
    assigned_at      DATETIME2(0)  NULL,
    closed_at        DATETIME2(0)  NULL,
    CONSTRAINT pk_review_cases PRIMARY KEY (case_id),
    CONSTRAINT uq_review_cases_run UNIQUE (analysis_run_id),
    CONSTRAINT fk_review_cases_run FOREIGN KEY (analysis_run_id)
        REFERENCES dbo.analysis_runs (analysis_run_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_review_cases_opener FOREIGN KEY (opened_by)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_review_cases_assignee FOREIGN KEY (assigned_to)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_review_cases_id      CHECK (case_id > 0),
    CONSTRAINT ck_review_cases_title   CHECK (LEN(LTRIM(title)) > 0),
    CONSTRAINT ck_review_cases_status  CHECK (status IN ('OPEN', 'IN_REVIEW', 'CLOSED')),
    CONSTRAINT ck_review_cases_outcome CHECK (outcome IS NULL OR outcome IN ('NO_FURTHER_ACTION', 'FOLLOW_UP_REQUIRED')),
    CONSTRAINT ck_review_cases_state CHECK (
           (status = 'OPEN'
            AND assigned_to IS NULL AND assigned_at IS NULL
            AND outcome IS NULL AND closure_reason IS NULL AND closed_at IS NULL)
        OR (status = 'IN_REVIEW'
            AND assigned_to IS NOT NULL AND assigned_at IS NOT NULL
            AND outcome IS NULL AND closure_reason IS NULL AND closed_at IS NULL)
        OR (status = 'CLOSED'
            AND assigned_to IS NOT NULL AND assigned_at IS NOT NULL
            AND outcome IS NOT NULL AND closed_at IS NOT NULL
            AND LEN(LTRIM(closure_reason)) > 0)
    ),
    CONSTRAINT ck_review_cases_assigned_after CHECK (assigned_at IS NULL OR assigned_at >= created_at),
    CONSTRAINT ck_review_cases_closed_after   CHECK (closed_at IS NULL OR closed_at >= assigned_at)
);
CREATE INDEX ix_review_cases_opener          ON dbo.review_cases (opened_by);
CREATE INDEX ix_review_cases_assignee_status ON dbo.review_cases (assigned_to, status);

/* ---------------------------------------------------------------------
   8. case_notes — append-only, attributable notes (BR-14, BR-15)
   --------------------------------------------------------------------- */
CREATE TABLE dbo.case_notes (
    note_id     BIGINT IDENTITY(1,1) NOT NULL,
    case_id     BIGINT        NOT NULL,
    author_id   BIGINT        NOT NULL,
    note_text   NVARCHAR(MAX) NOT NULL,
    created_at  DATETIME2(0)  NOT NULL CONSTRAINT df_case_notes_created DEFAULT SYSUTCDATETIME(),
    CONSTRAINT pk_case_notes PRIMARY KEY (note_id),
    CONSTRAINT fk_case_notes_case FOREIGN KEY (case_id)
        REFERENCES dbo.review_cases (case_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_case_notes_author FOREIGN KEY (author_id)
        REFERENCES dbo.users (user_id) ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT ck_case_notes_text CHECK (LEN(LTRIM(note_text)) > 0)
);
CREATE INDEX ix_case_notes_case_time ON dbo.case_notes (case_id, created_at);
CREATE INDEX ix_case_notes_author    ON dbo.case_notes (author_id);
GO


/* =====================================================================
   FUNCTION turkiye_boundary() — the fixed study area (BR-02, BR-07)
   Same role as the Lab 2 function. GEOGRAPHY uses WGS84 (SRID 4326) and
   WKT is written "longitude latitude", counter-clockwise.
   The polygon between the GENERATED markers is written by
   scripts/build_seed.py (convex hull of the FIRMS Türkiye download, +2 %).
   ===================================================================== */
CREATE FUNCTION dbo.turkiye_boundary ()
RETURNS GEOGRAPHY
WITH SCHEMABINDING
AS
BEGIN
    RETURN geography::STGeomFromText(
-- BEGIN GENERATED turkiye_boundary
        -- Türkiye study envelope (provisional) | Convex hull of the NASA FIRMS Türkiye download DL_FIRE_SV-C2_830181, +2 % | hull-v1
        N'POLYGON((25.63798 40.13648, 25.70255 39.89968, 25.76711 39.66288, 25.83167 39.42608, 25.89623 39.18928, 25.96080 38.95248, 26.02536 38.71568, 26.08992 38.47888, 26.15448 38.24208, 26.31967 38.02760, 26.48486 37.81312, 26.65005 37.59865, 26.81524 37.38417, 26.98044 37.16969, 27.14563 36.95521, 27.37804 36.87384, 27.61044 36.79248, 27.84285 36.71111, 28.07526 36.62974, 28.30767 36.54838, 28.54008 36.46701, 28.77249 36.38564, 29.00490 36.30428, 29.23731 36.22291, 29.24178 36.22215, 29.48561 36.20723, 29.72943 36.19231, 29.97326 36.17739, 30.21709 36.16248, 30.46092 36.14756, 30.70475 36.13264, 30.94858 36.11773, 31.19240 36.10281, 31.43623 36.08789, 31.68006 36.07297, 31.92389 36.05806, 32.16772 36.04314, 32.41155 36.02822, 32.65538 36.01331, 32.89920 35.99839, 33.14303 35.98347, 33.38686 35.96855, 33.63069 35.95364, 33.87452 35.93872, 34.11835 35.92380, 34.36217 35.90889, 34.60600 35.89397, 34.84983 35.87905, 35.09366 35.86413, 35.33749 35.84922, 35.58132 35.83430, 35.82515 35.81938, 36.06897 35.80447, 36.07324 35.80473, 36.32148 35.84182, 36.56972 35.87891, 36.81797 35.91599, 37.06621 35.95308, 37.31445 35.99017, 37.56270 36.02725, 37.81094 36.06434, 38.05918 36.10143, 38.30743 36.13851, 38.55567 36.17560, 38.80391 36.21269, 39.05215 36.24977, 39.30040 36.28686, 39.54864 36.32395, 39.79688 36.36103, 40.04513 36.39812, 40.29337 36.43521, 40.54161 36.47230, 40.78986 36.50938, 41.03810 36.54647, 41.28634 36.58356, 41.53459 36.62064, 41.78283 36.65773, 42.03107 36.69482, 42.27931 36.73190, 42.52756 36.76899, 42.77580 36.80608, 43.02404 36.84316, 43.27229 36.88025, 43.52053 36.91734, 43.76877 36.95443, 44.01702 36.99151, 44.26526 37.02860, 44.51350 37.06569, 44.63884 37.16288, 44.76417 37.26007, 44.83467 37.31795, 44.82800 37.54931, 44.82134 37.78066, 44.81467 38.01202, 44.80801 38.24337, 44.80134 38.47473, 44.79467 38.70609, 44.78801 38.93744, 44.78134 39.16880, 44.77467 39.40015, 44.76801 39.63151, 44.76134 39.86286, 44.51165 40.05266, 44.29755 40.19434, 44.08345 40.33603, 43.86935 40.47771, 43.65525 40.61939, 43.46425 40.64995, 43.27324 40.68051, 43.02705 40.71483, 42.78086 40.74915, 42.53467 40.78347, 42.28848 40.81779, 42.04229 40.85210, 41.79610 40.88642, 41.54991 40.92074, 41.30372 40.95506, 41.05753 40.98937, 40.81134 41.02369, 40.56515 41.05801, 40.31896 41.09233, 40.07277 41.12665, 39.82658 41.16096, 39.58039 41.19528, 39.33420 41.22960, 39.08801 41.26392, 38.84182 41.29823, 38.59563 41.33255, 38.34944 41.36687, 38.10325 41.40119, 37.85706 41.43551, 37.61087 41.46982, 37.36468 41.50414, 37.11849 41.53846, 36.87230 41.57278, 36.62611 41.60709, 36.37992 41.64141, 36.13373 41.67573, 35.88754 41.71005, 35.64135 41.74437, 35.39516 41.77868, 35.14897 41.81300, 34.90278 41.84732, 34.65659 41.88164, 34.41040 41.91595, 34.16421 41.95027, 33.91802 41.98459, 33.67183 42.01891, 33.42955 42.01883, 33.18728 42.01875, 32.94500 42.01867, 32.70272 42.01859, 32.46045 42.01851, 32.21817 42.01843, 31.97589 42.01835, 31.73362 42.01827, 31.49134 42.01819, 31.24906 42.01812, 31.00679 42.01804, 30.76451 42.01796, 30.52223 42.01788, 30.27995 42.01780, 30.03768 42.01772, 29.79540 42.01764, 29.55312 42.01756, 29.31085 42.01748, 29.06857 42.01740, 28.82629 42.01732, 28.58402 42.01724, 28.34174 42.01717, 28.09946 42.01709, 27.85719 42.01701, 27.61491 42.01693, 27.37263 42.01685, 27.13036 42.01677, 26.88808 42.01669, 26.64580 42.01661, 26.40353 42.01653, 26.38881 42.00638, 26.29495 41.77264, 26.20110 41.53891, 26.10725 41.30517, 26.01340 41.07143, 25.91954 40.83769, 25.82569 40.60395, 25.73184 40.37022, 25.63798 40.13648))'
-- END GENERATED turkiye_boundary
        , 4326);
END;
GO


/* =====================================================================
   FUNCTION — shared definition of "detections matching a run"
   Used by the BR-11 trigger; the views inline the same predicate.
   ===================================================================== */
CREATE FUNCTION dbo.fn_run_match_count (@run_id BIGINT)
RETURNS INT
AS
BEGIN
    RETURN (
        SELECT COUNT(*)
          FROM dbo.analysis_runs r
          JOIN dbo.monitoring_areas a ON a.area_id = r.area_id
          JOIN dbo.fire_detections d  ON d.batch_id = r.batch_id
         WHERE r.analysis_run_id = @run_id
           AND d.observed_at >= r.start_at
           AND d.observed_at <  r.end_at
           AND a.boundary.STIntersects(d.location) = 1
           AND (   r.confidence_filter = 'ALL'
                OR (r.confidence_filter = 'NOMINAL_HIGH' AND d.confidence IN ('n', 'h'))
                OR (r.confidence_filter = 'HIGH' AND d.confidence = 'h'))
           AND (r.daynight_filter = 'ALL' OR d.daynight = r.daynight_filter)
    );
END;
GO


/* =====================================================================
   TRIGGERS
   SQL Server triggers fire once per statement and see all affected rows
   in the pseudo-tables `inserted` and `deleted`, so every check below is
   set-based. THROW inside a trigger rolls back the whole statement.
   ===================================================================== */

-- users ---------------------------------------------------------------
-- BR-15: an analyst holding an IN_REVIEW case cannot be deactivated or
-- have the role changed until the case is closed.
CREATE TRIGGER dbo.trg_users_au ON dbo.users AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.user_id = i.user_id
                WHERE i.created_at <> d.created_at)
        THROW 50015, 'BR-15: created_at cannot change.', 1;

    IF EXISTS (SELECT 1
                 FROM inserted i JOIN deleted d ON d.user_id = i.user_id
                WHERE ((d.is_active = 1 AND i.is_active = 0) OR i.role <> d.role)
                  AND EXISTS (SELECT 1 FROM dbo.review_cases c
                               WHERE c.assigned_to = i.user_id AND c.status = 'IN_REVIEW'))
        THROW 50015, 'BR-15: user has an IN_REVIEW case; close it before deactivating or changing the role.', 1;
END;
GO

-- import_batches ------------------------------------------------------
-- BR-01: only an active ADMIN may import. BR-04: a batch starts PENDING.
CREATE TRIGGER dbo.trg_import_batches_ai ON dbo.import_batches AFTER INSERT AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.users u
                                   WHERE u.user_id = i.uploaded_by AND u.role = 'ADMIN' AND u.is_active = 1))
        THROW 50001, 'BR-01: only an active ADMIN may import data.', 1;

    IF EXISTS (SELECT 1 FROM inserted WHERE status <> 'PENDING' OR completed_at IS NOT NULL)
        THROW 50004, 'BR-04: a new batch must start as PENDING.', 1;
END;
GO

-- BR-04 lifecycle, BR-05 non-overlap, BR-02 immutable metadata.
CREATE TRIGGER dbo.trg_import_batches_au ON dbo.import_batches AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE status IN ('COMPLETED', 'FAILED'))
        THROW 50004, 'BR-04: COMPLETED and FAILED batches are final and cannot change.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.batch_id = i.batch_id
                WHERE i.satellite_id <> d.satellite_id
                   OR i.uploaded_by <> d.uploaded_by OR i.filename <> d.filename
                   OR i.file_sha256 <> d.file_sha256 OR i.source_url <> d.source_url
                   OR i.product_code <> d.product_code OR i.product_version <> d.product_version
                   OR i.coverage_start <> d.coverage_start OR i.coverage_end <> d.coverage_end
                   OR i.created_at <> d.created_at)
        THROW 50002, 'BR-02: batch source metadata cannot change after upload.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.batch_id = i.batch_id
                WHERE i.status <> d.status
                  AND NOT ((d.status = 'PENDING'    AND i.status IN ('VALIDATING', 'FAILED'))
                        OR (d.status = 'VALIDATING' AND i.status IN ('COMPLETED', 'FAILED'))))
        THROW 50004, 'BR-04: invalid batch status transition.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.batch_id = i.batch_id
                WHERE i.status = 'COMPLETED' AND d.status <> 'COMPLETED')
    BEGIN
        -- Serialize publications for the same satellite (parent-row lock,
        -- held until the transaction ends).
        DECLARE @locked INT;
        SELECT @locked = COUNT(*)
          FROM dbo.satellites WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
         WHERE satellite_id IN (SELECT satellite_id FROM inserted WHERE status = 'COMPLETED');

        IF EXISTS (SELECT 1 FROM inserted i
                    WHERE i.status = 'COMPLETED'
                      AND NOT EXISTS (SELECT 1 FROM dbo.fire_detections f WHERE f.batch_id = i.batch_id))
            THROW 50004, 'BR-04: a batch needs at least one accepted detection to be COMPLETED.', 1;

        IF EXISTS (SELECT 1
                     FROM inserted i
                     JOIN dbo.import_batches b
                       ON b.batch_id        <> i.batch_id
                      AND b.status          = 'COMPLETED'
                      AND b.satellite_id    = i.satellite_id
                      AND b.product_code    = i.product_code
                      AND b.product_version = i.product_version
                      AND b.coverage_start  < i.coverage_end
                      AND i.coverage_start  < b.coverage_end
                    WHERE i.status = 'COMPLETED')
            THROW 50005, 'BR-05: coverage overlaps an existing COMPLETED batch.', 1;
    END;
END;
GO

-- fire_detections -----------------------------------------------------
-- Rows are accepted only while their batch is VALIDATING, inside its
-- coverage interval and inside the Türkiye study boundary.
CREATE TRIGGER dbo.trg_fire_detections_ai ON dbo.fire_detections AFTER INSERT AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @tr GEOGRAPHY = dbo.turkiye_boundary();
    IF EXISTS (SELECT 1 FROM inserted i JOIN dbo.import_batches b ON b.batch_id = i.batch_id
                WHERE b.status <> 'VALIDATING')
        THROW 50004, 'BR-04: detections can be added only while the batch is VALIDATING.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN dbo.import_batches b ON b.batch_id = i.batch_id
                WHERE i.observed_at < b.coverage_start OR i.observed_at >= b.coverage_end)
        THROW 50002, 'BR-02: observation time is outside the batch coverage interval.', 1;

    IF EXISTS (SELECT 1 FROM inserted i WHERE @tr.STIntersects(i.location) = 0)
        THROW 50002, 'BR-02: observation lies outside the study boundary.', 1;
END;
GO

CREATE TRIGGER dbo.trg_fire_detections_au ON dbo.fire_detections AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted)
        THROW 50004, 'BR-04: source observations are read-only.', 1;
END;
GO

CREATE TRIGGER dbo.trg_fire_detections_ad ON dbo.fire_detections AFTER DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM deleted d JOIN dbo.import_batches b ON b.batch_id = d.batch_id
                WHERE b.status = 'COMPLETED')
        THROW 50004, 'BR-04: observations of a COMPLETED batch cannot be deleted.', 1;
END;
GO

-- monitoring_areas ----------------------------------------------------
-- BR-01 creator role, BR-07 polygon inside the Türkiye study boundary.
CREATE TRIGGER dbo.trg_monitoring_areas_ai ON dbo.monitoring_areas AFTER INSERT AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @tr GEOGRAPHY = dbo.turkiye_boundary();
    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.users u
                                   WHERE u.user_id = i.created_by AND u.role IN ('ADMIN', 'ANALYST')
                                     AND u.is_active = 1))
        THROW 50001, 'BR-01: only an active ADMIN or ANALYST may create areas.', 1;

    IF EXISTS (SELECT 1 FROM inserted i WHERE i.boundary.STWithin(@tr) = 0)
        THROW 50007, 'BR-07: the area must lie inside the Türkiye study boundary.', 1;
END;
GO

-- BR-09: a geometry referenced by an analysis cannot change.
CREATE TRIGGER dbo.trg_monitoring_areas_au ON dbo.monitoring_areas AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @tr GEOGRAPHY = dbo.turkiye_boundary();
    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.area_id = i.area_id
                WHERE i.created_by <> d.created_by OR i.created_at <> d.created_at)
        THROW 50015, 'BR-15: creator and creation time cannot change.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.area_id = i.area_id
                WHERE i.boundary.STEquals(d.boundary) = 0
                  AND EXISTS (SELECT 1 FROM dbo.analysis_runs r WHERE r.area_id = i.area_id))
        THROW 50009, 'BR-09: this area is used by an analysis; create a new area instead of editing its geometry.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.area_id = i.area_id
                WHERE i.boundary.STEquals(d.boundary) = 0
                  AND i.boundary.STWithin(@tr) = 0)
        THROW 50007, 'BR-07: the area must lie inside the Türkiye study boundary.', 1;
END;
GO

-- analysis_runs -------------------------------------------------------
-- BR-01 requester role, BR-08 eligible batch/area/interval, BR-10 start state.
CREATE TRIGGER dbo.trg_analysis_runs_ai ON dbo.analysis_runs AFTER INSERT AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.users u
                                   WHERE u.user_id = i.requested_by AND u.role IN ('ADMIN', 'ANALYST')
                                     AND u.is_active = 1))
        THROW 50001, 'BR-01: only an active ADMIN or ANALYST may run analyses.', 1;

    IF EXISTS (SELECT 1 FROM inserted WHERE status <> 'PENDING' OR finished_at IS NOT NULL)
        THROW 50010, 'BR-10: a new analysis must start as PENDING.', 1;

    -- HOLDLOCK keeps the batch row shared-locked until commit, so its
    -- status cannot change underneath this insert.
    IF EXISTS (SELECT 1 FROM inserted i
                LEFT JOIN dbo.import_batches b WITH (HOLDLOCK) ON b.batch_id = i.batch_id
                WHERE b.status IS NULL OR b.status <> 'COMPLETED')
        THROW 50008, 'BR-08: the analysis must use a COMPLETED batch.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN dbo.import_batches b ON b.batch_id = i.batch_id
                WHERE i.start_at < b.coverage_start OR i.end_at > b.coverage_end)
        THROW 50008, 'BR-08: the analysis interval must lie inside the batch coverage.', 1;

    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.monitoring_areas a
                                   WHERE a.area_id = i.area_id AND a.is_active = 1))
        THROW 50008, 'BR-08: the analysis must use an active monitoring area.', 1;
END;
GO

-- BR-09 frozen parameters, BR-10 lifecycle.
CREATE TRIGGER dbo.trg_analysis_runs_au ON dbo.analysis_runs AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.analysis_run_id = i.analysis_run_id
                WHERE i.batch_id <> d.batch_id OR i.area_id <> d.area_id
                   OR i.requested_by <> d.requested_by
                   OR i.start_at <> d.start_at OR i.end_at <> d.end_at
                   OR i.confidence_filter <> d.confidence_filter
                   OR i.daynight_filter <> d.daynight_filter
                   OR i.query_version <> d.query_version OR i.created_at <> d.created_at)
        THROW 50009, 'BR-09: submitted analysis parameters cannot change.', 1;

    IF EXISTS (SELECT 1 FROM deleted WHERE status IN ('COMPLETED', 'FAILED'))
        THROW 50010, 'BR-10: COMPLETED and FAILED analyses are final.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.analysis_run_id = i.analysis_run_id
                WHERE i.status <> d.status
                  AND NOT ((d.status = 'PENDING' AND i.status IN ('RUNNING', 'FAILED'))
                        OR (d.status = 'RUNNING' AND i.status IN ('COMPLETED', 'FAILED'))))
        THROW 50010, 'BR-10: invalid analysis status transition.', 1;
END;
GO

-- review_cases --------------------------------------------------------
-- INSTEAD OF INSERT: BR-01/BR-11 eligibility and gapless case_id values.
CREATE TRIGGER dbo.trg_review_cases_ii ON dbo.review_cases INSTEAD OF INSERT AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM inserted) RETURN;

    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.users u
                                   WHERE u.user_id = i.opened_by AND u.role = 'ANALYST' AND u.is_active = 1))
        THROW 50001, 'BR-01: only an active ANALYST may open a review.', 1;

    IF EXISTS (SELECT 1 FROM inserted i
                WHERE NOT EXISTS (SELECT 1 FROM dbo.analysis_runs r
                                   WHERE r.analysis_run_id = i.analysis_run_id AND r.status = 'COMPLETED'))
        THROW 50011, 'BR-11: a review needs a COMPLETED analysis.', 1;

    IF EXISTS (SELECT 1 FROM inserted i WHERE dbo.fn_run_match_count(i.analysis_run_id) = 0)
        THROW 50011, 'BR-11: a review needs at least one matching detection.', 1;

    -- Gapless numbering: read MAX(case_id) under an update + range lock,
    -- held until the transaction ends, so concurrent inserts queue up.
    -- If the INSERT below fails, nothing is consumed: no gaps.
    DECLARE @last BIGINT;
    SELECT @last = ISNULL(MAX(case_id), 0)
      FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK);

    INSERT INTO dbo.review_cases (case_id, analysis_run_id, opened_by, assigned_to, title, status,
                                  outcome, closure_reason, created_at, assigned_at, closed_at)
    SELECT @last + ROW_NUMBER() OVER (ORDER BY i.created_at, i.analysis_run_id),
           i.analysis_run_id, i.opened_by, i.assigned_to, i.title,
           COALESCE(i.status, 'OPEN'), i.outcome, i.closure_reason,
           COALESCE(i.created_at, SYSUTCDATETIME()), i.assigned_at, i.closed_at
      FROM inserted i;
END;
GO

-- BR-12/13 transitions, immutable identity fields.
CREATE TRIGGER dbo.trg_review_cases_au ON dbo.review_cases AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.case_id = i.case_id
                WHERE i.case_id <> d.case_id OR i.analysis_run_id <> d.analysis_run_id
                   OR i.opened_by <> d.opened_by OR i.title <> d.title OR i.created_at <> d.created_at)
        THROW 50015, 'BR-15: case identity fields cannot change.', 1;

    IF EXISTS (SELECT 1 FROM deleted WHERE status = 'CLOSED')
        THROW 50013, 'BR-13: a CLOSED case cannot change or reopen.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.case_id = i.case_id
                WHERE i.status <> d.status
                  AND NOT ((d.status = 'OPEN' AND i.status = 'IN_REVIEW')
                        OR (d.status = 'IN_REVIEW' AND i.status = 'CLOSED')))
        THROW 50013, 'BR-13: allowed transitions are OPEN -> IN_REVIEW -> CLOSED.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.case_id = i.case_id
                WHERE d.status = 'IN_REVIEW'
                  AND (i.assigned_to <> d.assigned_to OR i.assigned_at <> d.assigned_at))
        THROW 50012, 'BR-12: the assignee of an IN_REVIEW case cannot change.', 1;

    IF EXISTS (SELECT 1 FROM inserted i JOIN deleted d ON d.case_id = i.case_id
                WHERE d.status = 'OPEN' AND i.status = 'IN_REVIEW'
                  AND NOT EXISTS (SELECT 1 FROM dbo.users u
                                   WHERE u.user_id = i.assigned_to AND u.role = 'ANALYST' AND u.is_active = 1))
        THROW 50012, 'BR-12: only an active ANALYST can claim a case.', 1;
END;
GO

-- BR-15: review cases are never physically deleted.
CREATE TRIGGER dbo.trg_review_cases_ad ON dbo.review_cases AFTER DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM deleted)
        THROW 50015, 'BR-15: review cases cannot be deleted.', 1;
END;
GO

-- case_notes ----------------------------------------------------------
-- BR-14: only the assigned analyst, only while IN_REVIEW, append-only.
CREATE TRIGGER dbo.trg_case_notes_ai ON dbo.case_notes AFTER INSERT AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted n
                WHERE NOT EXISTS (SELECT 1 FROM dbo.review_cases c
                                   WHERE c.case_id = n.case_id AND c.status = 'IN_REVIEW'
                                     AND c.assigned_to = n.author_id))
        THROW 50014, 'BR-14: only the assigned analyst can add notes while the case is IN_REVIEW.', 1;
END;
GO

CREATE TRIGGER dbo.trg_case_notes_aud ON dbo.case_notes AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM deleted)
        THROW 50014, 'BR-14: notes are append-only.', 1;
END;
GO


/* =====================================================================
   STORED PROCEDURES — controlled multi-step operations
   ===================================================================== */

-- BR-12: claim a review case. Two concurrent callers serialize on the
-- UPDLOCK; the second sees status = IN_REVIEW and is rejected.
CREATE PROCEDURE dbo.sp_claim_review_case @case_id BIGINT, @user_id BIGINT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @role VARCHAR(10), @active BIT, @status VARCHAR(15), @assigned BIGINT;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- 1. Shared lock on the user row until commit: an admin cannot
        --    change this analyst's role or status during the claim.
        SELECT @role = role, @active = is_active
          FROM dbo.users WITH (HOLDLOCK, ROWLOCK)
         WHERE user_id = @user_id;
        IF @role IS NULL OR @role <> 'ANALYST' OR @active = 0
            THROW 50012, 'BR-12: only an active ANALYST can claim a case.', 1;

        -- 2. Update lock on the case row (SQL Server's SELECT ... FOR UPDATE).
        --    A concurrent claimer blocks here until this transaction ends.
        SELECT @status = status, @assigned = assigned_to
          FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
         WHERE case_id = @case_id;
        IF @status IS NULL
            THROW 50012, 'BR-12: review case not found.', 1;
        IF @status <> 'OPEN' OR @assigned IS NOT NULL
            THROW 50012, 'BR-12: the case has already been claimed.', 1;

        -- 3. Assignee, time and status change together.
        UPDATE dbo.review_cases
           SET assigned_to = @user_id,
               assigned_at = SYSUTCDATETIME(),
               status      = 'IN_REVIEW'
         WHERE case_id = @case_id AND status = 'OPEN' AND assigned_to IS NULL;
        IF @@ROWCOUNT <> 1
            THROW 50012, 'BR-12: the case has already been claimed.', 1;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- BR-13: close a case. Only the assigned analyst may close it.
CREATE PROCEDURE dbo.sp_close_review_case
    @case_id BIGINT, @user_id BIGINT, @outcome VARCHAR(30), @reason NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @status VARCHAR(15), @assigned BIGINT;

    BEGIN TRY
        BEGIN TRANSACTION;
        SELECT @status = status, @assigned = assigned_to
          FROM dbo.review_cases WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
         WHERE case_id = @case_id;
        IF @status IS NULL
            THROW 50013, 'BR-13: review case not found.', 1;
        IF @status <> 'IN_REVIEW' OR @assigned IS NULL OR @assigned <> @user_id
            THROW 50013, 'BR-13: only the assigned analyst can close an IN_REVIEW case.', 1;

        UPDATE dbo.review_cases
           SET status = 'CLOSED', outcome = @outcome, closure_reason = @reason, closed_at = SYSUTCDATETIME()
         WHERE case_id = @case_id;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- KVKK erasure: anonymize a user while keeping user_id for history (BR-15).
CREATE PROCEDURE dbo.sp_anonymize_user @user_id BIGINT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRANSACTION;
        UPDATE dbo.users
           SET full_name     = N'Deleted user',
               email         = CONCAT('deleted-', user_id, '@anonymized.invalid'),
               password_hash = '!disabled-account-no-login!',
               is_active     = 0
         WHERE user_id = @user_id;
        IF @@ROWCOUNT <> 1
            THROW 50018, 'BR-18: user not found.', 1;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO


/* =====================================================================
   VIEWS — derived values are computed, never stored (BR-16, Conger)
   ===================================================================== */

-- Per-run totals: detection count, FRP statistics, day/night split.
CREATE VIEW dbo.v_analysis_run_summary AS
SELECT r.analysis_run_id,
       r.status,
       r.batch_id,
       s.source_code                                         AS satellite,
       r.area_id,
       a.name                                                AS area_name,
       u.full_name                                           AS requested_by_name,
       r.start_at,
       r.end_at,
       r.confidence_filter,
       r.daynight_filter,
       COUNT(d.detection_id)                                 AS detection_count,
       CAST(AVG(d.frp_mw) AS DECIMAL(12,2))                  AS avg_frp_mw,
       MAX(d.frp_mw)                                         AS max_frp_mw,
       SUM(CASE WHEN d.daynight = 'D' THEN 1 ELSE 0 END)     AS day_count,
       SUM(CASE WHEN d.daynight = 'N' THEN 1 ELSE 0 END)     AS night_count,
       CAST(100.0 * SUM(CASE WHEN d.daynight = 'N' THEN 1 ELSE 0 END)
            / NULLIF(COUNT(d.detection_id), 0) AS DECIMAL(5,1)) AS night_pct,
       SUM(CASE WHEN d.detection_type = '0' THEN 1 ELSE 0 END) AS vegetation_count
  FROM dbo.analysis_runs r
  JOIN dbo.monitoring_areas a ON a.area_id = r.area_id
  JOIN dbo.import_batches  b ON b.batch_id = r.batch_id
  JOIN dbo.satellites      s ON s.satellite_id = b.satellite_id
  JOIN dbo.users           u ON u.user_id = r.requested_by
  LEFT JOIN dbo.fire_detections d
         ON d.batch_id = r.batch_id
        AND d.observed_at >= r.start_at
        AND d.observed_at <  r.end_at
        AND a.boundary.STIntersects(d.location) = 1
        AND (   r.confidence_filter = 'ALL'
             OR (r.confidence_filter = 'NOMINAL_HIGH' AND d.confidence IN ('n', 'h'))
             OR (r.confidence_filter = 'HIGH' AND d.confidence = 'h'))
        AND (r.daynight_filter = 'ALL' OR d.daynight = r.daynight_filter)
 GROUP BY r.analysis_run_id, r.status, r.batch_id, s.source_code, r.area_id, a.name,
          u.full_name, r.start_at, r.end_at, r.confidence_filter, r.daynight_filter;
GO

-- Per-batch statistics for the import dashboard.
CREATE VIEW dbo.v_batch_statistics AS
SELECT b.batch_id,
       b.filename,
       s.source_code                                             AS satellite,
       b.product_code,
       b.product_version,
       b.status,
       b.coverage_start,
       b.coverage_end,
       COUNT(d.detection_id)                                     AS detection_count,
       CAST(AVG(d.frp_mw) AS DECIMAL(12,2))                      AS avg_frp_mw,
       SUM(CASE WHEN d.confidence = 'h' THEN 1 ELSE 0 END)       AS high_conf_count,
       SUM(CASE WHEN d.confidence = 'n' THEN 1 ELSE 0 END)       AS nominal_conf_count,
       SUM(CASE WHEN d.confidence = 'l' THEN 1 ELSE 0 END)       AS low_conf_count,
       SUM(CASE WHEN d.detection_type = '0' THEN 1 ELSE 0 END)   AS vegetation_count,
       SUM(CASE WHEN d.detection_type = '2' THEN 1 ELSE 0 END)   AS static_source_count,
       CAST(100.0 * SUM(CASE WHEN d.daynight = 'N' THEN 1 ELSE 0 END)
            / NULLIF(COUNT(d.detection_id), 0) AS DECIMAL(5,1))  AS night_pct,
       MIN(d.observed_at)                                        AS first_observed_at,
       MAX(d.observed_at)                                        AS last_observed_at
  FROM dbo.import_batches b
  JOIN dbo.satellites s ON s.satellite_id = b.satellite_id
  LEFT JOIN dbo.fire_detections d ON d.batch_id = b.batch_id
 GROUP BY b.batch_id, b.filename, s.source_code, b.product_code, b.product_version,
          b.status, b.coverage_start, b.coverage_end;
GO

-- Daily detection counts of COMPLETED batches (dashboard time series).
CREATE VIEW dbo.v_daily_detections AS
SELECT d.batch_id,
       CAST(d.observed_at AS DATE)                               AS observed_date,
       COUNT(*)                                                  AS detection_count,
       CAST(AVG(d.frp_mw) AS DECIMAL(12,2))                      AS avg_frp_mw,
       SUM(CASE WHEN d.confidence = 'h' THEN 1 ELSE 0 END)       AS high_conf_count,
       SUM(CASE WHEN d.detection_type = '0' THEN 1 ELSE 0 END)   AS vegetation_count
  FROM dbo.fire_detections d
  JOIN dbo.import_batches b ON b.batch_id = d.batch_id
 WHERE b.status = 'COMPLETED'
 GROUP BY d.batch_id, CAST(d.observed_at AS DATE);
GO

-- Review aging and SLA overdue days (the "overdue penalty" of this domain).
-- Service level: a case should be closed within 7 days of being opened.
CREATE VIEW dbo.v_review_case_aging AS
SELECT c.case_id,
       'RC-' + RIGHT('000000' + CAST(c.case_id AS VARCHAR(20)), 6) AS case_number,
       c.title,
       c.status,
       c.outcome,
       c.analysis_run_id,
       opener.full_name                                          AS opened_by_name,
       assignee.full_name                                        AS assigned_to_name,
       c.created_at,
       c.assigned_at,
       c.closed_at,
       (SELECT COUNT(*) FROM dbo.case_notes n WHERE n.case_id = c.case_id) AS note_count,
       DATEDIFF(HOUR, c.created_at, COALESCE(c.assigned_at, SYSUTCDATETIME())) AS hours_to_claim,
       age.age_days,
       7                                                         AS sla_days,
       CASE WHEN age.age_days > 7 THEN age.age_days - 7 ELSE 0 END AS overdue_days,
       CAST(CASE WHEN age.age_days > 7 THEN 1 ELSE 0 END AS BIT) AS is_overdue
  FROM dbo.review_cases c
  JOIN dbo.users opener        ON opener.user_id   = c.opened_by
  LEFT JOIN dbo.users assignee ON assignee.user_id = c.assigned_to
 CROSS APPLY (SELECT DATEDIFF(DAY, c.created_at, COALESCE(c.closed_at, SYSUTCDATETIME())) AS age_days) age;
GO

-- KVKK / GDPR: masked user directory for non-admin screens.
-- 'Bade Kaya' -> 'B*** K***', 'bade.kaya@x.edu.tr' -> 'ba***@x.edu.tr'
CREATE VIEW dbo.v_users_masked AS
SELECT user_id,
       LEFT(full_name, 1) + N'***'
         + CASE WHEN CHARINDEX(N' ', full_name) > 0
                THEN N' ' + LEFT(RIGHT(full_name, CHARINDEX(N' ', REVERSE(full_name)) - 1), 1) + N'***'
                ELSE N'' END                                     AS full_name_masked,
       LEFT(email, 2) + '***' + SUBSTRING(email, CHARINDEX('@', email), 254) AS email_masked,
       role,
       is_active,
       created_at
  FROM dbo.users;
GO

PRINT 'wildfire_db schema created.';
GO

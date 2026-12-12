# Wildfire Intelligence & Spatial Analytics System — Squad 08

Database Systems I (Fall 2026) · Haliç University, Department of Computer Engineering

Repository: https://github.com/rabiaddd3-prog/wildfire-intelligience-spatial-analytic-system

A relational system for importing and analysing **real NASA FIRMS VIIRS fire detections for
Türkiye**. It provides:

- traceable imports (SHA-256, coverage, validation report);
- reproducible spatial analyses (`geography` type, spatial index);
- collaborative review with exclusive ownership (`WITH (UPDLOCK, HOLDLOCK)` row locks).

Every business rule (BR-01 … BR-18) is enforced in **Microsoft SQL Server** by constraints,
triggers and stored procedures.

## Repository layout

| Path | Contents |
|---|---|
| `sql/01_schema_ddl.sql` | Master DDL: 8 tables (the Lab 2 ERD + `detection_type`), 40 CHECK constraints, 12 FKs, 15 triggers, 3 procedures, 2 functions, 5 views, filtered unique indexes and a spatial index |
| `sql/02_data_seed.sql` | Seed data: 10,999 real FIRMS detections (Jul–Aug 2024) + 84 coherent rows in the other tables. **Generated** by `scripts/build_seed.py` |
| `sql/03_business_queries.sql` | 8 analytics queries (CTE, recursive CTE, window functions, ROLLUP, STRING_AGG) + a two-window `UPDLOCK` concurrency demo |
| `sql/04_rule_tests.sql` | 39 automatic tests: each rule is broken on purpose and the expected error number is checked (all rolled back) |
| `sql/00_app_user.sql` | Restricted database user and role for the application |
| `app/` | Streamlit client connected to the live database (CRUD, error handling, dashboard) |
| `data/batches/` | FIRMS batch files (monthly) and `manifest.json` with SHA-256 hashes |
| `scripts/` | `prepare_firms.py` (split the FIRMS archive into monthly files), `build_seed.py` (generate the seed), `export_erd.py` (ERD image), `build_report.py` (final report PDF), `build_map_art.py` (login-page map data) |
| `docs/` | Changelog, normalization proofs, traceability matrix, differentiation report, ERD, app screenshots |
| `report/` | Final report `Squad_08_FinalReport.pdf` (submitted; built by `scripts/build_final_report.py`, editable copy `.docx`), the longer `Squad_08_DetailedReport.pdf` (from `report.md`) and the evidence both quote (`report_data.json`) |

## Setup (Windows, SQL Server)

### Requirements
- SQL Server 2019 or newer (developed on SQL Server 2025 Developer Edition); any edition,
  including Express, works
- SQL Server Management Studio (SSMS) 20+, or `sqlcmd`
- Microsoft ODBC Driver 18 for SQL Server (installed with SSMS)
- Python 3.11+

### 1. Create the database
In SSMS, connect to the server with **Windows Authentication**, open each file and run it
with **Execute (F5)**, in this order:

1. `sql/01_schema_ddl.sql`: drops and recreates `wildfire_db`.
2. `sql/02_data_seed.sql`: loads the data. This takes about 30 s, because ~11k rows pass
   through the triggers.
3. `sql/00_app_user.sql`: creates the restricted application user.
4. *(optional)* `sql/04_rule_tests.sql`: should report `39 passed, 0 failed`.

From a terminal, the same steps are:

```powershell
sqlcmd -S localhost -E -C -I -b -f 65001 -i sql\01_schema_ddl.sql
sqlcmd -S localhost -E -C -I -b -f 65001 -i sql\02_data_seed.sql
sqlcmd -S localhost -E -C -I -b -f 65001 -i sql\00_app_user.sql
sqlcmd -S localhost -E -C -I -f 65001 -i sql\04_rule_tests.sql
```

`-E` is Windows authentication, `-C` trusts the local server certificate, `-I` turns on
`QUOTED_IDENTIFIER` (needed for filtered and spatial indexes), and `-f 65001` reads the files as
UTF-8. For a named instance use e.g. `-S localhost\SQLEXPRESS`.

### 2. Run the application

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app/app.py
```

Run it from the repository folder so Streamlit picks up the dark forest-fire theme in
`.streamlit/config.toml` (the styling itself is in `app/theme.py`).

The app opens at http://localhost:8501. By default it connects to `localhost` with Windows
authentication and then runs `EXECUTE AS USER = 'wildfire_app'`, so every screen works with the
restricted permissions from `00_app_user.sql`. To use another server, set the connection URL
first, for example:

```powershell
$env:WILDFIRE_DB_URL = "mssql+pyodbc://@localhost\SQLEXPRESS/wildfire_db?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes&TrustServerCertificate=yes"
```

### 3. Demo accounts (test data only)

All demo accounts use the password `Demo1234!`.

| Role | E-mail |
|---|---|
| ADMIN | `selin.aksoy@wildfire-demo.test` |
| ANALYST | `elif.karaca@wildfire-demo.test`, `zeynep.arslan@wildfire-demo.test` |
| VIEWER | `ceren.atas@wildfire-demo.test` |

### 4. Regenerate the seed (optional)
The FIRMS batch files are already in `data/batches/`. To rebuild them from a new FIRMS
download, run:

```powershell
python scripts/prepare_firms.py <fire_archive_*.csv> 2024-07 2024-08 2024-09 2025-07
python scripts/build_seed.py
```

## What to try in the demo

| Action in the app | Rule | Expected result |
|---|---|---|
| Import → upload `data/batches/fire_archive_SV-C2_2025-07.csv` | BR-02..06 | New COMPLETED batch with 5,469 rows |
| Upload `fire_archive_SV-C2_2024-08.csv` again, even renamed | BR-03 | **Error 2601**: duplicate file (filtered unique index on the SHA-256) |
| Satellites → add `SNPP` again | — | **Error 2627**: duplicate key |
| Satellites → delete `SNPP` | BR-15 | **Error 547**: still referenced (REFERENCE constraint) |
| Review cases → claim case RC-000008 as two analysts | BR-12 | One succeeds; the other gets error 50012 |
| Review cases → open a case on analysis #21 (0 detections) | BR-11 | Error 50011 |
| Users (as VIEWER) | BR-18 | Masked names and e-mails |

Business-rule errors are raised with `THROW 500xx`, where `xx` is the rule number
(BR-12 → 50012), so the number alone tells which rule stopped the change.

## Data source

NASA FIRMS, VIIRS S-NPP 375 m (collection 2) archive for Türkiye, request
`DL_FIRE_SV-C2_830181`: https://firms.modaps.eosdis.nasa.gov/download/. A FIRMS detection
is a satellite observation of a heat source. It is **not** proof of a confirmed wildfire.

## Team

| Member | Role |
|---|---|
| Esra POLAT | Business Owner (BO) |
| Bade KAYA | Database Designer (DD) |
| Rabia DEMİR | Client & Endpoint Developer (CED) |
| Kübra Nur TÜRDÜ | AI Developer (AID) |

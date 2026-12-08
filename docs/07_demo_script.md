# 5-minute live walkthrough — December 14, 2026

**Before entering the lab:**

- SSMS is connected to `localhost` (Windows Authentication) with three query windows:
  `03_business_queries.sql`, Window A and Window B for the lock demo (each window is its own
  connection).
- The app is running (`streamlit run app/app.py`), logged in as the ADMIN.
- A second browser window is logged in as an ANALYST.
- The 2025-07 CSV is on the desktop.
- **Re-run 01 + 02 the night before** so the demo starts from clean seed data.

| Time | Who (rotate!) | What to show | What to say |
|---|---|---|---|
| 0:00–0:45 | BO | Dashboard: KPIs, "Static sources 22 %" | The problem: FIRMS files in spreadsheets lose provenance, double count, and mix in industrial heat. Our database makes every number traceable. |
| 0:45–1:30 | DD | Final ERD (SSMS database diagram) + the changelog slide | The same 8 tables as Lab 2, BCNF; only the types are mapped to SQL Server. One new column: `detection_type`. Other fixes: outcome values, triggers, views. |
| 1:30–2:30 | AID | SSMS: run Q1 (peak days, window function) and Q3 (static share, ROLLUP) | One query computes moving averages and ranks without collapsing rows. Totals come from views, never from stored columns. |
| 2:30–3:15 | AID | Window A / Window B `UPDLOCK` demo on case 8 | Window B waits on the row lock (SQL Server's `FOR UPDATE`). After Window A commits, Window B's claim affects 0 rows. That is how a lost update is prevented. |
| 3:15–4:30 | CED | App: import the 2025-07 CSV (C), rename an area (U), deactivate it (D/archive), delete SNPP (547), upload the 2024-08 file again (2601) | CRUD on the live database; friendly messages for SQL Server errors 2601 and 547. |
| 4:30–5:00 | BO | Users page as VIEWER (masked), case numbers RC-000001… | KVKK masking and gapless legal numbering. Then: questions welcome. |

**Fallback.** If the app fails, show the same steps directly in SSMS (or run `sql/04_rule_tests.sql`: 39 rules, 39 PASS). Every rule lives in
the database, so the result is identical.

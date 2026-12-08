# Squad_08_FinalReport.pdf — outline and checklist

**Format (required by the spec):** one PDF named `Squad_08_FinalReport.pdf`, submitted by one
member. Times New Roman or Calibri, 11–12 pt, 1.15 line spacing, bold section headings.
**The GitHub link must appear at the top of page 1**; a missing or broken link costs −10.

| # | Section | Rubric points | Source in this repository | Status |
|---|---|---|---|---|
| — | **Page 1:** GitHub link (top), title, squad, members and Lab 3 roles, date | −10 if missing | README | ⏳ create the GitHub repo; confirm roles |
| 1 | Competitive differentiation and problem–solution fit | 10 (with 2) | `docs/04_differentiation_report.md` | ✅ draft |
| 2 | Schema evolution log (Lab 1 → 3) | (in the 10 above) | `docs/01_schema_changelog.md` | ✅ draft |
| 3 | Final physical Crow's Foot ERD (must match the live DB 100 %) | 15 (with 4–5) | Generate in SSMS: *wildfire_db → Database Diagrams → New Database Diagram*, add all 8 tables; or reverse-engineer the live DB with a Crow's Foot tool (e.g. dbdiagram.io / DBeaver ER diagram) | ⏳ DB is running; diagram still to be drawn |
| 4 | Normalization proofs (3 tables) | | `docs/02_normalization_proofs.md` | ✅ draft |
| 5 | Conger views (definition and sample output) | | `01_schema_ddl.sql` views + screenshot of each | ⏳ screenshots |
| 6 | DDL and seed scripts (description, row counts) | 15 | `sql/01`, `sql/02`, `data/seed_summary.json` | ✅ scripts / ⏳ test run |
| 7 | Advanced queries (8) with result screenshots | 10 (with 8) | `sql/03_business_queries.sql` | ✅ SQL / ⏳ screenshots |
| 8 | Concurrency control (two-session `UPDLOCK` demo, SQL Server's `FOR UPDATE`) | | end of `sql/03` | ⏳ two screenshots |
| 9 | Traceability matrix BR-01 … BR-18 | 10 (with 10) | `docs/03_traceability_matrix.md` | ✅ draft |
| 10 | KVKK / GDPR masking and gapless numbering | | BR-17 and BR-18 rows, `v_users_masked`, `trg_review_cases_ii` | ✅ design / ⏳ screenshots |
| 11 | Application: screens, CRUD, error handling, dashboard | 15 | `app/` | ✅ code / ⏳ screenshots of errors 2601, 547 and 500xx |
| 12 | AI final system audit (pros and cons) | 10 | Run the prompt below, paste the answer, add a short commentary | ⏳ |
| 13 | Four individual member reflections (1 paragraph each) | (in 12) | **Written by each member personally** | ⏳ |
| 14 | References | — | NASA FIRMS, OroraTech, Esri, Microsoft SQL Server docs (Transact-SQL reference), Conger | ✅ |

## AI audit prompt (section 12)

Paste the whole of `sql/01_schema_ddl.sql` after this prompt. Record the model name and the
date in the report.

> You are a senior database architect reviewing a university final project. Below is the
> complete Microsoft SQL Server (T-SQL) DDL of a wildfire-detection analytics system (NASA FIRMS data, Türkiye).
> Evaluate it critically and list:
> (1) architectural strengths (normalization, integrity, concurrency, auditability);
> (2) weaknesses, risks and performance bottlenecks (indexes, triggers, spatial queries at
>     scale, locking, portability);
> (3) concrete improvements, ranked by impact.
> Be specific: name tables, columns, constraints and triggers.

## Member reflections (section 13): guidance, not text

Each member writes **their own** paragraph of about 120–180 words, from their role's view. The
paragraph should say:

- which AI point they agree with;
- which point they disagree with, and why;
- what they would change.

The instructor will question each member on their own paragraph.

- **BO:** business logic. Do the rules match the real workflow? Is the differentiation
  credible?
- **DD:** schema. Was the AI right about normalization, triggers versus constraints, and the
  generated `location` column?
- **AID:** analytics. Query performance, spatial joins, seed realism, locking.
- **CED:** UX. How do the database errors reach the user? Is the app's error handling enough?

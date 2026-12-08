# Competitive Differentiation and Problem–Solution Fit

## 1. The problem, measured on our own data

The NASA FIRMS download for Türkiye used in this project, `DL_FIRE_SV-C2_830181`, contains
87,598 VIIRS detections from 23 Oct 2023 to 23 Oct 2025. Inspecting it showed three facts
that any team analysing these files with spreadsheets or one-off scripts runs into.

| Finding | Number | Consequence for a team without a controlled database |
|---|---|---|
| Detections flagged by FIRMS as **static land sources** (type 2, e.g. industrial plants) | **23,214 of 87,598 (26.5 %)**; 2,439 of 10,999 (22.2 %) in Jul–Aug 2024 | Any count of "fire activity" that ignores the `type` column overstates it by about a quarter. In the İzmir area, 42 of 183 August detections (23 %) are static. |
| **Offshore** detections (type 3) | 530 (0.6 %) | Points at sea are mixed in with land fire statistics. |
| **Highly concentrated events** | Aydın–Muğla: 122 of 279 August detections on one day (16 Aug). Çanakkale: 60 of 62 on 15 Aug. | One file uploaded twice, or two overlapping exports, would double exactly these peaks, and the inflated numbers would end up in reports. |

The coordination problem from Lab 1 is real and measurable. To trust a number, an analyst must
know which file it came from, which filters were applied, whether static sources were
excluded, and who reviewed it.

## 2. What existing tools do, and what they leave open

The comparison uses only publicly documented capabilities. We do not claim to know the internal
design of these products.

| Capability | FIRMS web map / CSV + spreadsheet (what a small team uses today) | OroraTech Wildfire Solution [1] | Esri ArcGIS for wildland fire [2] | **Our system** |
|---|---|---|---|---|
| Access to satellite hotspots | ✅ Download and map | ✅ Own and partner constellations, alerts | ✅ Feeds and maps | ✅ Validated CSV import |
| Provenance of each number (file hash, product, version, coverage) | ❌ Lost once the CSV is opened in Excel | Not publicly documented | Not publicly documented | ✅ `import_batches`: SHA-256, product, version, coverage, uploader |
| Duplicate-file and overlapping-import protection | ❌ None | Not publicly documented | Not publicly documented | ✅ BR-03 (filtered unique index on the hash → **2601**), BR-05 (overlap trigger) |
| Reproducible analysis definition | ❌ Filters live in someone's head or notebook | Saved views / areas | Saved maps / layers | ✅ `analysis_runs`: parameters frozen by BR-09, totals recomputed by views |
| Static-source and offshore separation | Manual, if the analyst knows the `type` column | Product-specific | Depends on layer setup | ✅ `detection_type` stored; views report vegetation and static counts separately |
| Collaborative review with exclusive ownership | ❌ E-mail / chat | Incident workflow (commercial) | Collaboration tools (commercial) | ✅ `review_cases` + `sp_claim_review_case` (`UPDLOCK` row lock) |
| Append-only, attributable notes | ❌ Editable documents | Not publicly documented | Not publicly documented | ✅ `case_notes`, update and delete blocked (BR-14) |
| Legal document numbering | ❌ | Not publicly documented | Not publicly documented | ✅ Gapless `RC-000001…` (BR-17) |
| KVKK masking and erasure | ❌ Names in shared files | GDPR as a company policy | Enterprise policy | ✅ `v_users_masked`, `sp_anonymize_user` (BR-18) |
| Cost and infrastructure | Free, but manual | Commercial subscription | Commercial license | One SQL Server instance (the free Express or Developer edition is enough) and an open-source Python client |

**Where we are deliberately weaker.** There is no real-time alerting, no fire-spread prediction
and no burned-area mapping. The commercial platforms are built for live operations, and we
rejected those features in the Lab 1 feasibility sieve. We are not trying to compete with them.
We fill the gap between "free but untraceable" spreadsheets and "powerful but expensive"
operational platforms, serving research, audit and post-season analysis teams.

## 3. Problem → database mechanism → evidence

| Operational bottleneck or risk | How the schema solves it | Evidence we can show live |
|---|---|---|
| **Double counting** from re-uploaded or renamed files | A unique index on `file_sha256` compares content, not file names | Upload `fire_archive_SV-C2_2024-08.csv` under a new name → error 2601, no new batch |
| **Overlapping exports** inflating a period | BR-05 trigger with a lock on the satellite row | Seed batch 3 FAILED with a BR-05 overlap report |
| **Industrial heat counted as wildfire** | `detection_type` column; per-type counts in the views | `v_batch_statistics`: batch 2 has 7,802 detections, of which only the type 0 ones are vegetation |
| **"Which filters gave this number?"** | Frozen parameters (BR-09) and totals computed from them (BR-16) | Run 9 (İzmir, HIGH, 10–20 Aug) always returns the same count |
| **Two analysts working the same case** | Row lock in `sp_claim_review_case` | Two SSMS query windows claim case 8 → one succeeds, one gets error 50012 (BR-12) |
| **Edited or deleted evidence** | Read-only detections and append-only notes (BR-04, BR-14) | `DELETE FROM case_notes …` → BR-14 error |
| **Personal data exposure (KVKK)** | Masked view for non-admins; anonymization that keeps history | `SELECT * FROM v_users_masked` |

## 4. Operational value

These are estimates for a small analysis team. The assumptions are listed so the numbers can be
challenged.

| Activity | Spreadsheet workflow (assumed) | Our system | Saving per occurrence |
|---|---|---|---|
| Checking whether a newly downloaded file was already imported | 10–20 min of comparing dates and row counts by hand | Instant: the hash check at upload | ~15 min |
| Re-creating a colleague's number for a report | 30–60 min: find the file, guess the filters | Open the run; its parameters and totals are stored and recomputed | ~45 min |
| Excluding static sources before reporting | Often skipped, which leaves the totals ~22–27 % too high | Built into the views | Fewer wrong figures in reports |
| Assigning a case without conflicts | Chat messages; risk of two people doing the same work | One click, guaranteed exclusive | Duplicate work avoided |

The largest value is **trust**. A number in a report can always be traced back to a file hash,
a frozen set of parameters and a named reviewer.

## Sources
[1] OroraTech — Wildfire Solution: https://ororatech.com/all-products/wildfire-solution
[2] Esri — Wildland Fire Response: https://www.esri.com/en-us/industries/wildland-fire/strategies/response
[3] NASA FIRMS — VIIRS attributes (`type`: 0 presumed vegetation fire, 1 active volcano, 2 other static land source, 3 offshore): https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html

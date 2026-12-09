"""Wildfire Intelligence & Spatial Analytics System — Streamlit client.

Run:  streamlit run app/app.py

How it works, in one sentence: every button sends one SQL statement (or calls one
stored procedure) to the live SQL Server database; the database checks the business
rules and either saves the change or returns an error that we show on screen.
"""
from __future__ import annotations

import altair as alt
import pydeck as pdk
import streamlit as st

import db
import firms_import
import theme

st.set_page_config(page_title="Wildfire Intelligence — Squad 08", page_icon="🔥", layout="wide")
theme.apply()  # colours, flame logo, banners (presentation only)


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------

def action(label: str, fn, success: str):
    """A button that runs one database action and shows the result.

    If SQL Server rejects the action (for example error 547 or a BR-xx rule),
    the error is translated into a short message instead of crashing the page.
    """
    if st.button(label):
        try:
            fn()
            st.session_state.flash = success  # shown after the page reloads
            st.rerun()
        except Exception as exc:  # noqa: BLE001 — every DB error is shown to the user
            st.error(db.friendly_error(exc) if db.error_code(exc) else str(exc))


def allowed(*roles: str) -> bool:
    """Show a note and return False if the signed-in user may not do this."""
    if st.session_state.user["role"] in roles:
        return True
    st.info(f"Only {' / '.join(roles)} can change data here. You can only view.")
    return False


def rectangle(min_lon, min_lat, max_lon, max_lat) -> str:
    """WKT text of a rectangle; SQL Server geography writes 'longitude latitude'."""
    ring = [(min_lon, min_lat), (max_lon, min_lat), (max_lon, max_lat), (min_lon, max_lat), (min_lon, min_lat)]
    return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))"


def pick(label: str, frame, id_col: str, text_col: str, key: str | None = None):
    """Selectbox that shows a readable name but returns the id."""
    names = frame.set_index(id_col)[text_col]
    return st.selectbox(label, frame[id_col], format_func=lambda i: f"#{i} {names.loc[i]}", key=key)


# ----------------------------------------------------------------------
# login
# ----------------------------------------------------------------------

if "user" not in st.session_state:
    theme.hero()
    left, right = st.columns([1.9, 1], gap="large")
    with left:
        theme.turkey_map()  # decoration only: drawn from app/map_art.json, no database query
    with right, st.form("login"):
        st.markdown("#### Sign in")
        email = st.text_input("E-mail", "elif.karaca@wildfire-demo.test")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in"):
            try:
                found = db.authenticate(email, password)
            except Exception as exc:  # noqa: BLE001
                st.error(db.friendly_error(exc))
                st.stop()
            if found:
                st.session_state.user = found
                st.rerun()
            st.error("Wrong e-mail or password, or the account is deactivated.")
    st.stop()

user = st.session_state.user
PAGES = {
    "1. Dashboard": "Summary numbers and charts, computed live by SQL views.",
    "2. Import data": "Load a NASA CSV file into the database.",
    "3. Areas": "Regions of Türkiye we want to watch (create / rename / archive / delete).",
    "4. Analyses": "Count the fire detections inside one area for one data file.",
    "5. Review cases": "An analyst checks an analysis: open → claim → notes → close.",
    "6. Users": "Accounts and roles; personal data is masked for non-admins (KVKK).",
    "7. Satellites": "Small lookup table, used to show duplicate (2627) and delete (547) errors.",
}
ICONS = {"1. Dashboard": "🔥", "2. Import data": "🛰️", "3. Areas": "🌲", "4. Analyses": "📈",
         "5. Review cases": "🔎", "6. Users": "👥", "7. Satellites": "📡"}
with st.sidebar:
    theme.sidebar_header(user["full_name"], user["role"])
    page = st.radio("Page", list(PAGES), format_func=lambda p: f"{ICONS[p]}  {p}")
    if st.button("Sign out"):
        del st.session_state.user
        st.rerun()

theme.banner(page, PAGES[page])
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))


# ----------------------------------------------------------------------
# 1. Dashboard — read-only; every number comes from a view (BR-16)
# ----------------------------------------------------------------------

if page == "1. Dashboard":
    k = db.one("""
        SELECT (SELECT COUNT(*) FROM dbo.fire_detections)                            AS detections,
               (SELECT COUNT(*) FROM dbo.fire_detections WHERE detection_type = '2') AS static_sources,
               (SELECT COUNT(*) FROM dbo.analysis_runs WHERE status = 'COMPLETED')  AS analyses,
               (SELECT COUNT(*) FROM dbo.review_cases WHERE status <> 'CLOSED')     AS open_cases""")
    share = 100 * k["static_sources"] / max(k["detections"], 1)
    theme.kpis([
        ("🔥", "Fire detections", f"{k['detections']:,}", "NASA FIRMS · Jul–Aug 2024", theme.FIRE),
        ("🏭", "Not a fire", f"{k['static_sources']:,}", f"factories etc. · {share:.1f} % of all", theme.ASH),
        ("🌲", "Analyses", str(k["analyses"]), "completed", theme.GLOW),
        ("🔎", "Open review cases", str(k["open_cases"]), "waiting for an analyst", theme.EMBER),
    ])

    # Map of every detection in a published file; colour = NASA detection type, size = fire power (FRP)
    st.subheader("Fire map of Türkiye")
    pts = db.df("""
        SELECT d.location.Lat AS lat, d.location.Long AS lon, d.detection_type, d.frp_mw,
               CONVERT(VARCHAR(16), d.observed_at, 120) AS observed_at
          FROM fire_detections d JOIN import_batches b ON b.batch_id = d.batch_id
         WHERE b.status = 'COMPLETED'""")
    if not pts.empty:
        pts = pts.astype({"lat": float, "lon": float, "frp_mw": float})
        pts["color"] = pts["detection_type"].map(theme.TYPE_COLORS)
        pts["kind"] = pts["detection_type"].map(theme.TYPE_NAMES)
        pts["radius"] = 2200 + pts["frp_mw"].clip(upper=200) * 60
        pts = pts.sort_values("detection_type", key=lambda t: t == "2")  # draw grey static sources on top
        theme.legend()
        st.pydeck_chart(pdk.Deck(
            layers=[pdk.Layer("ScatterplotLayer", pts, get_position=["lon", "lat"], get_fill_color="color",
                              get_radius="radius", opacity=0.75, pickable=True)],
            initial_view_state=pdk.ViewState(latitude=39.0, longitude=35.2, zoom=4.7),
            tooltip={"text": "{kind}\n{observed_at}\nFRP {frp_mw} MW"}), height=430)

    # Daily counts from the view, split into real vegetation fires and everything else
    st.subheader("Detections per day")
    daily = db.df("SELECT observed_date, SUM(vegetation_count) AS vegetation, "
                  "SUM(detection_count - vegetation_count) AS other FROM v_daily_detections "
                  "GROUP BY observed_date ORDER BY observed_date")
    long = daily.melt("observed_date", var_name="kind", value_name="detections")
    long["kind"] = long["kind"].map({"vegetation": "Vegetation fire", "other": "Other / not a fire"})
    st.altair_chart(alt.Chart(long).mark_area(opacity=0.85).encode(
        x=alt.X("observed_date:T", title=None),
        y=alt.Y("detections:Q", stack=True, title="detections"),
        color=alt.Color("kind:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=["Vegetation fire", "Other / not a fire"],
                                        range=[theme.FIRE, theme.ASH])),
    ).properties(height=260), use_container_width=True)

    st.subheader("Imported files")
    st.dataframe(db.df("SELECT batch_id, filename, status, detection_count, vegetation_count, "
                       "static_source_count, avg_frp_mw FROM v_batch_statistics"), hide_index=True)


# ----------------------------------------------------------------------
# 2. Import data — one button: register → validate → publish (BR-02..06)
# ----------------------------------------------------------------------

elif page == "2. Import data":
    batches = db.df("SELECT batch_id, filename, status, coverage_start, coverage_end, completed_at, "
                    "validation_report_path FROM import_batches ORDER BY batch_id DESC")
    st.dataframe(batches, hide_index=True)

    with st.expander("Show the validation report of a file"):
        bid = st.selectbox("File", batches["batch_id"], key="report_batch")
        if bid is not None:
            st.code(firms_import.read_report(batches.set_index("batch_id").loc[bid, "validation_report_path"]))

    if allowed("ADMIN"):
        st.subheader("Upload a NASA FIRMS CSV")
        up = st.file_uploader("CSV file", type="csv")
        if up is not None:
            data = up.getvalue()
            start, end = firms_import.coverage_of(data)
            st.write(f"Detected period: **{start[:10]} → {end[:10]}** · satellite SNPP · product VNP14IMG v2")
            if st.button("Import file"):
                try:
                    batch_id = firms_import.register(
                        data=data, filename=up.name, satellite_id=1, uploaded_by=user["user_id"],
                        product_code="VNP14IMG", product_version="2", coverage_start=start, coverage_end=end,
                        source_url="https://firms.modaps.eosdis.nasa.gov/download/")
                    result = firms_import.validate(batch_id, data)
                    firms_import.publish(batch_id, result)
                    st.success(f"File saved as batch {batch_id}. {result.report().splitlines()[0]}")
                except Exception as exc:  # noqa: BLE001
                    st.error(db.friendly_error(exc) if db.error_code(exc) else str(exc))


# ----------------------------------------------------------------------
# 3. Areas — full CRUD (BR-07, BR-09, BR-15)
# ----------------------------------------------------------------------

elif page == "3. Areas":
    areas = db.df("SELECT a.area_id, a.name, a.is_active, u.full_name AS created_by, a.created_at "
                  "FROM monitoring_areas a JOIN users u ON u.user_id = a.created_by ORDER BY a.area_id")
    st.dataframe(areas, hide_index=True)

    if allowed("ADMIN", "ANALYST"):
        st.subheader("Create (rectangle)")
        name = st.text_input("Name")
        c = st.columns(4)
        min_lon = c[0].number_input("West (min longitude)", value=32.70, format="%.2f")
        min_lat = c[1].number_input("South (min latitude)", value=39.80, format="%.2f")
        max_lon = c[2].number_input("East (max longitude)", value=33.00, format="%.2f")
        max_lat = c[3].number_input("North (max latitude)", value=40.00, format="%.2f")
        action("Create area", lambda: db.execute(
            "INSERT INTO monitoring_areas (created_by, name, boundary) "
            "VALUES (:u, :n, geography::STGeomFromText(:w, 4326))",
            u=user["user_id"], n=name, w=rectangle(min_lon, min_lat, max_lon, max_lat)), "Area created.")

        st.subheader("Change an existing area")
        aid = int(pick("Area", areas, "area_id", "name"))
        new_name = st.text_input("New name")
        c = st.columns(3)
        with c[0]:
            action("Rename", lambda: db.execute(
                "UPDATE monitoring_areas SET name = :n WHERE area_id = :a", n=new_name, a=aid), "Renamed.")
        with c[1]:
            action("Archive (deactivate)", lambda: db.execute(
                "UPDATE monitoring_areas SET is_active = 0 WHERE area_id = :a", a=aid), "Archived.")
        with c[2]:
            action("Delete", lambda: db.execute(
                "DELETE FROM monitoring_areas WHERE area_id = :a", a=aid), "Deleted.")
        st.caption("An area used by an analysis cannot be deleted (SQL Server error 547); archive it instead.")


# ----------------------------------------------------------------------
# 4. Analyses — one file × one area, totals from the view (BR-08..11, BR-16)
# ----------------------------------------------------------------------

elif page == "4. Analyses":
    runs = db.df("SELECT analysis_run_id, status, area_name, batch_id, confidence_filter, daynight_filter, "
                 "detection_count, vegetation_count, avg_frp_mw FROM v_analysis_run_summary "
                 "ORDER BY analysis_run_id DESC")
    st.dataframe(runs, hide_index=True)

    if allowed("ADMIN", "ANALYST"):
        st.subheader("New analysis")
        files = db.df("SELECT batch_id, filename, coverage_start, coverage_end FROM import_batches "
                      "WHERE status = 'COMPLETED'")
        areas = db.df("SELECT area_id, name FROM monitoring_areas WHERE is_active = 1 ORDER BY name")
        c = st.columns(4)
        with c[0]:
            bid = int(pick("Data file", files, "batch_id", "filename"))
        with c[1]:
            aid = int(pick("Area", areas, "area_id", "name"))
        conf = c[2].selectbox("Confidence", ["ALL", "NOMINAL_HIGH", "HIGH"])
        dn = c[3].selectbox("Day / night", ["ALL", "D", "N"])
        period = files.set_index("batch_id").loc[bid]

        def run_analysis():
            # The analysis covers the whole period of the file. Status goes
            # PENDING → RUNNING → COMPLETED in one transaction (BR-10).
            with db.transaction() as conn:
                rid = db.insert_returning_id(
                    conn,
                    "INSERT INTO dbo.analysis_runs (batch_id, area_id, requested_by, start_at, end_at, "
                    "confidence_filter, daynight_filter) VALUES (:b, :a, :u, :s, :e, :c, :d)",
                    b=bid, a=aid, u=user["user_id"], s=period["coverage_start"], e=period["coverage_end"],
                    c=conf, d=dn)
                conn.execute(db.text("UPDATE dbo.analysis_runs SET status = 'RUNNING' "
                                     "WHERE analysis_run_id = :r"), dict(r=rid))
                conn.execute(db.text("UPDATE dbo.analysis_runs SET status = 'COMPLETED', "
                                     "finished_at = SYSUTCDATETIME() WHERE analysis_run_id = :r"), dict(r=rid))
        action("Run analysis", run_analysis, "Analysis completed.")

    if not runs.empty:
        st.subheader("Map of one analysis")
        rid = st.selectbox("Analysis", runs["analysis_run_id"])
        pts = db.df("""
            SELECT d.location.Lat AS latitude, d.location.Long AS longitude,
                   d.observed_at, d.frp_mw, d.confidence, d.daynight, d.detection_type
              FROM analysis_runs r
              JOIN monitoring_areas a ON a.area_id = r.area_id
              JOIN fire_detections d  ON d.batch_id = r.batch_id
             WHERE r.analysis_run_id = :r
               AND d.observed_at >= r.start_at AND d.observed_at < r.end_at
               AND a.boundary.STIntersects(d.location) = 1
               AND (r.confidence_filter = 'ALL'
                    OR (r.confidence_filter = 'NOMINAL_HIGH' AND d.confidence IN ('n', 'h'))
                    OR (r.confidence_filter = 'HIGH' AND d.confidence = 'h'))
               AND (r.daynight_filter = 'ALL' OR d.daynight = r.daynight_filter)""", r=int(rid))
        st.caption(f"{len(pts)} detections inside the area.")
        if not pts.empty:
            st.map(pts.astype({"latitude": float, "longitude": float}), latitude="latitude", longitude="longitude",
                   color=theme.FIRE, size=600)


# ----------------------------------------------------------------------
# 5. Review cases — open → claim → notes → close (BR-11..14, BR-17)
# ----------------------------------------------------------------------

elif page == "5. Review cases":
    cases = db.df("SELECT case_id, case_number, title, status, assigned_to_name, note_count, age_days, outcome "
                  "FROM v_review_case_aging ORDER BY case_id DESC")
    st.dataframe(cases, hide_index=True)

    if allowed("ANALYST"):
        st.subheader("Open a new case")
        free = db.df("SELECT r.analysis_run_id, CONCAT(s.area_name, ' (', s.detection_count, ' detections)') AS label "
                     "FROM analysis_runs r JOIN v_analysis_run_summary s ON s.analysis_run_id = r.analysis_run_id "
                     "LEFT JOIN review_cases c ON c.analysis_run_id = r.analysis_run_id "
                     "WHERE r.status = 'COMPLETED' AND c.case_id IS NULL ORDER BY r.analysis_run_id")
        if free.empty:
            st.caption("Every completed analysis already has a case.")
        else:
            rid = int(pick("Analysis", free, "analysis_run_id", "label"))
            title = st.text_input("Title")
            action("Open case", lambda: db.execute(
                "INSERT INTO review_cases (analysis_run_id, opened_by, title) VALUES (:r, :u, :t)",
                r=rid, u=user["user_id"], t=title), "Case opened. The database gave it the next number.")

        st.subheader("Work on a case")
        cid = int(pick("Case", cases, "case_id", "case_number"))
        st.dataframe(db.df("SELECT n.created_at, u.full_name AS author, n.note_text FROM case_notes n "
                           "JOIN users u ON u.user_id = n.author_id WHERE n.case_id = :c ORDER BY n.created_at",
                           c=cid), hide_index=True)
        c = st.columns(3)
        with c[0]:
            st.markdown("**Step 1 — claim**")
            action("Claim case", lambda: db.call(
                "EXEC dbo.sp_claim_review_case @case_id = :c, @user_id = :u", c=cid, u=user["user_id"]),
                "You now own this case.")
        with c[1]:
            st.markdown("**Step 2 — notes**")
            note = st.text_area("Note")
            action("Add note", lambda: db.execute(
                "INSERT INTO case_notes (case_id, author_id, note_text) VALUES (:c, :u, :t)",
                c=cid, u=user["user_id"], t=note), "Note added.")
        with c[2]:
            st.markdown("**Step 3 — close**")
            outcome = st.selectbox("Outcome", ["NO_FURTHER_ACTION", "FOLLOW_UP_REQUIRED"])
            reason = st.text_area("Reason")
            action("Close case", lambda: db.call(
                "EXEC dbo.sp_close_review_case @case_id = :c, @user_id = :u, @outcome = :o, @reason = :r",
                c=cid, u=user["user_id"], o=outcome, r=reason), "Case closed.")


# ----------------------------------------------------------------------
# 6. Users — KVKK masking for non-admins; CRUD + anonymize for admins
# ----------------------------------------------------------------------

elif page == "6. Users":
    if user["role"] != "ADMIN":
        st.info("You are not an admin, so names and e-mails are masked (view v_users_masked).")
        st.dataframe(db.df("SELECT * FROM v_users_masked ORDER BY user_id"), hide_index=True)
    else:
        users = db.df("SELECT user_id, full_name, email, role, is_active FROM users ORDER BY user_id")
        st.dataframe(users, hide_index=True)

        st.subheader("Create user")
        c = st.columns(4)
        name = c[0].text_input("Full name")
        email = c[1].text_input("E-mail").strip().lower()
        role = c[2].selectbox("Role", ["VIEWER", "ANALYST", "ADMIN"])
        pw = c[3].text_input("Password", type="password")
        action("Create user", lambda: db.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (:n, :e, :p, :r)",
            n=name, e=email, p=db.hash_password(pw or "change-me"), r=role), "User created.")

        st.subheader("Change an existing user")
        uid = int(pick("User", users, "user_id", "full_name"))
        c = st.columns(3)
        with c[0]:
            action("Deactivate", lambda: db.execute(
                "UPDATE users SET is_active = 0 WHERE user_id = :u", u=uid), "Deactivated.")
        with c[1]:
            action("Delete", lambda: db.execute("DELETE FROM users WHERE user_id = :u", u=uid), "Deleted.")
        with c[2]:
            action("Anonymize (KVKK)", lambda: db.call("EXEC dbo.sp_anonymize_user @user_id = :u", u=uid),
                   "Personal data removed; the user's history is kept.")
        st.caption("A user with history cannot be deleted (error 547): deactivate or anonymize instead.")


# ----------------------------------------------------------------------
# 7. Satellites — lookup table: insert and delete
# ----------------------------------------------------------------------

elif page == "7. Satellites":
    sats = db.df("SELECT s.satellite_id, s.source_code, s.name, COUNT(b.batch_id) AS files "
                 "FROM satellites s LEFT JOIN import_batches b ON b.satellite_id = s.satellite_id "
                 "GROUP BY s.satellite_id, s.source_code, s.name ORDER BY s.satellite_id")
    st.dataframe(sats, hide_index=True)
    if allowed("ADMIN"):
        c = st.columns(2)
        code = c[0].text_input("Code (try SNPP again → duplicate error 2627)")
        name = c[1].text_input("Name")
        action("Add satellite", lambda: db.execute(
            "INSERT INTO satellites (source_code, name) VALUES (:c, :n)", c=code, n=name), "Added.")
        sid = int(pick("Satellite", sats, "satellite_id", "source_code"))
        action("Delete satellite", lambda: db.execute(
            "DELETE FROM satellites WHERE satellite_id = :s", s=sid), "Deleted.")
        st.caption("SNPP is used by imported files, so deleting it returns error 547.")

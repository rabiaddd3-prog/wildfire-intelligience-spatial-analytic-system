"""Look and feel of the app: colours, flame logo, page banners, KPI cards.

Only presentation lives here. Nothing in this file talks to the database, so the
rules and SQL stay in app.py and db.py.
"""
from __future__ import annotations

import html
import itertools

import streamlit as st

# Ember palette (also set in .streamlit/config.toml)
FIRE = "#ff6a1a"      # main orange
EMBER = "#ff3d2e"     # red
GLOW = "#ffc14d"      # yellow
ASH = "#8fa3b8"       # grey-blue for "not a fire"

# Colours of the four NASA detection types (map + charts)
TYPE_NAMES = {"0": "Vegetation fire", "1": "Active volcano", "2": "Static source (factory etc.)", "3": "Offshore"}
TYPE_COLORS = {"0": [255, 77, 26], "1": [190, 80, 255], "2": [143, 163, 184], "3": [60, 170, 255]}

_ids = itertools.count()


def flame(size: int = 40) -> str:
    """Inline SVG flame (two layers, gradient). Each call gets its own gradient id."""
    i = next(_ids)
    return f"""<svg class="flame" width="{size}" height="{size}" viewBox="0 0 64 64" aria-hidden="true">
<defs><linearGradient id="fg{i}" x1="0" y1="1" x2="0" y2="0">
<stop offset="0" stop-color="{EMBER}"/><stop offset=".55" stop-color="{FIRE}"/><stop offset="1" stop-color="{GLOW}"/>
</linearGradient></defs>
<path fill="url(#fg{i})" d="M32 3c3 11 15 17 15 33a15 15 0 0 1-30 0c0-8 4-13 7-17 1 5 3 8 6 9-1-11 0-18 2-25z"/>
<path fill="#ffe9a8" d="M32 31c1 5 7 8 7 15a7 7 0 0 1-14 0c0-4 2-7 3-9 1 2 2 3 3 3 0-4 0-6 1-9z"/>
</svg>"""


CSS = f"""
<style>
/* background: dark with a warm glow at the bottom, like embers */
.stApp {{
  background:
    radial-gradient(1200px 500px at 50% 115%, rgba(255,90,20,.22), transparent 70%),
    radial-gradient(800px 300px at 90% -10%, rgba(255,193,77,.07), transparent 70%),
    #120c0a;
}}
header[data-testid="stHeader"] {{ background: transparent; }}

/* sidebar */
section[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #1f1410 0%, #170f0c 100%);
  border-right: 1px solid rgba(255,106,26,.25);
}}
.brand {{ display:flex; align-items:center; gap:10px; margin: 0 0 14px; }}
.brand b {{ font-size: 1.05rem; line-height:1.15; }}
.brand small {{ color:#c9a99a; font-size:.75rem; }}
.usercard {{ background: rgba(255,106,26,.08); border:1px solid rgba(255,106,26,.25);
  border-radius: 12px; padding: 10px 12px; margin-bottom: 14px; }}
.usercard .name {{ font-weight: 700; }}
.role {{ display:inline-block; margin-top:4px; padding:1px 10px; border-radius:999px; font-size:.72rem;
  font-weight:700; letter-spacing:.06em; }}
.role.ADMIN {{ background:{EMBER}; color:#fff; }}
.role.ANALYST {{ background:{GLOW}; color:#2a1a10; }}
.role.VIEWER {{ background:{ASH}; color:#10161c; }}

/* page banner */
.banner {{ display:flex; align-items:center; gap:16px; padding: 16px 20px; margin: 0 0 18px;
  border-radius: 16px; border:1px solid rgba(255,106,26,.35);
  background: linear-gradient(100deg, rgba(255,61,46,.22), rgba(255,106,26,.12) 45%, rgba(255,193,77,.04)); }}
.banner .icon {{ font-size: 2.1rem; line-height:1; }}
.banner h1 {{ margin:0; padding:0; font-size: 1.75rem; }}
.banner p {{ margin:2px 0 0; color:#e0c6b8; }}

/* KPI cards */
.kpis {{ display:grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 8px; }}
.kpi {{ position:relative; overflow:hidden; border-radius: 14px; padding: 14px 16px;
  background: #1d1310; border:1px solid rgba(255,255,255,.07); }}
.kpi::before {{ content:""; position:absolute; inset:0 0 auto 0; height:4px; background: var(--c); }}
.kpi .lbl {{ color:#d9bfb1; font-size:.85rem; }}
.kpi .val {{ font-size: 2rem; font-weight: 800; color: var(--c); line-height:1.15; }}
.kpi .sub {{ color:#a98f82; font-size:.78rem; }}
.kpi .ico {{ position:absolute; right:12px; top:12px; font-size:1.6rem; opacity:.9; }}

/* section titles */
h2, h3 {{ color: #ffd9c2 !important; }}

/* buttons */
.stButton > button, .stFormSubmitButton > button {{ border-radius: 10px; border:1px solid {FIRE};
  transition: all .15s ease; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{ background:{FIRE}; color:#fff; border-color:{FIRE};
  box-shadow: 0 0 18px rgba(255,106,26,.55); }}

/* tables and expanders get rounded corners */
[data-testid="stDataFrame"], [data-testid="stExpander"] {{ border-radius: 12px; overflow:hidden; }}

/* login hero */
.hero {{ text-align:center; padding: 34px 10px 6px; }}
.hero h1 {{ font-size: 2.5rem; margin: 8px 0 4px;
  background: linear-gradient(90deg, {GLOW}, {FIRE}, {EMBER}); -webkit-background-clip:text; background-clip:text;
  color: transparent; }}
.hero p {{ color:#e0c6b8; margin:0; }}
.hero .flame {{ animation: flicker 1.6s ease-in-out infinite alternate; filter: drop-shadow(0 0 18px rgba(255,106,26,.7)); }}
@keyframes flicker {{
  0% {{ transform: scale(1) rotate(-2deg); }}
  50% {{ transform: scale(1.06, .97) rotate(2deg); }}
  100% {{ transform: scale(.97, 1.05) rotate(-1deg); }}
}}
.chips {{ display:flex; justify-content:center; gap:8px; flex-wrap:wrap; margin: 14px 0 8px; }}
.chip {{ padding:3px 12px; border-radius:999px; font-size:.8rem; border:1px solid rgba(255,106,26,.4);
  background: rgba(255,106,26,.08); color:#ffd9c2; }}

/* rising embers on the login page */
.embers {{ position:fixed; inset:auto 0 0 0; height: 100vh; pointer-events:none; z-index:0; }}
.embers i {{ position:absolute; bottom:-10px; width:5px; height:5px; border-radius:50%;
  background:{GLOW}; box-shadow: 0 0 10px 2px {FIRE}; opacity:0; animation: rise linear infinite; }}
@keyframes rise {{
  0% {{ transform: translateY(0) translateX(0); opacity:0; }}
  10% {{ opacity:.9; }}
  100% {{ transform: translateY(-95vh) translateX(40px); opacity:0; }}
}}
.legend {{ display:flex; gap:16px; flex-wrap:wrap; font-size:.85rem; color:#e0c6b8; margin: 4px 0 8px; }}
.legend span::before {{ content:""; display:inline-block; width:10px; height:10px; border-radius:50%;
  margin-right:6px; background: var(--c); }}
</style>
"""


def apply() -> None:
    """Inject the CSS once per page run."""
    st.markdown(CSS, unsafe_allow_html=True)


def hero() -> None:
    """Login page header: animated flame, gradient title, a few facts, rising embers."""
    embers = "".join(
        f'<i style="left:{(k * 37) % 100}%; animation-duration:{6 + (k * 7) % 6}s; animation-delay:{(k * 1.3) % 6:.1f}s"></i>'
        for k in range(18))
    st.markdown(f"""
<div class="embers">{embers}</div>
<div class="hero">
  {flame(96)}
  <h1>Wildfire Intelligence</h1>
  <p>Spatial analytics on NASA FIRMS satellite fire detections for Türkiye · Squad 08</p>
  <div class="chips">
    <span class="chip">🛰️ VIIRS / Suomi NPP</span>
    <span class="chip">🔥 10,999 real detections</span>
    <span class="chip">🗺️ SQL Server geography</span>
    <span class="chip">🔒 role-based access</span>
  </div>
</div>""", unsafe_allow_html=True)


def sidebar_header(full_name: str, role: str) -> None:
    st.markdown(f"""
<div class="brand">{flame(38)}<div><b>Wildfire<br>Intelligence</b><br><small>Squad 08 · SQL Server</small></div></div>
<div class="usercard"><div class="name">{html.escape(full_name)}</div>
<span class="role {html.escape(role)}">{html.escape(role)}</span></div>""", unsafe_allow_html=True)


def banner(icon: str, title: str, caption: str) -> None:
    st.markdown(f"""<div class="banner"><div class="icon">{icon}</div>
<div><h1>{html.escape(title)}</h1><p>{html.escape(caption)}</p></div></div>""", unsafe_allow_html=True)


def kpis(cards: list[tuple[str, str, str, str, str]]) -> None:
    """cards: (icon, label, value, small text, colour)."""
    body = "".join(
        f'<div class="kpi" style="--c:{c}"><div class="ico">{i}</div><div class="lbl">{html.escape(l)}</div>'
        f'<div class="val">{html.escape(v)}</div><div class="sub">{html.escape(s)}</div></div>'
        for i, l, v, s, c in cards)
    st.markdown(f'<div class="kpis">{body}</div>', unsafe_allow_html=True)


def legend() -> None:
    items = "".join(
        f'<span style="--c:rgb({",".join(map(str, TYPE_COLORS[t]))})">{n}</span>' for t, n in TYPE_NAMES.items())
    st.markdown(f'<div class="legend">{items}</div>', unsafe_allow_html=True)

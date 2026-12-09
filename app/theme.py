"""Look and feel of the app: a dark "forest fire" control-room theme.

Only presentation lives here. Nothing in this file talks to the database, so the
rules and SQL stay in app.py and db.py.

The pictures are drawn in code (SVG): rows of pine trees, flames between them that
flicker (CSS animation), drifting smoke and rising embers.
"""
from __future__ import annotations

import html
import json
import random
from pathlib import Path
from urllib.parse import quote

import streamlit as st

# Palette (also set in .streamlit/config.toml)
FIRE = "#ff7a1a"      # amber flame
EMBER = "#e8461c"     # deep red-orange
GLOW = "#ffc04d"      # yellow core
ASH = "#8fa3b8"       # grey-blue for "not a fire"
PINE = "#16211a"      # dark forest green
CHAR = "#0d0c0b"      # charcoal

# Colours of the four NASA detection types (map + charts)
TYPE_NAMES = {"0": "Vegetation fire", "1": "Active volcano", "2": "Static source (factory etc.)", "3": "Offshore"}
TYPE_COLORS = {"0": [255, 90, 31], "1": [190, 80, 255], "2": [143, 163, 184], "3": [60, 170, 255]}

HEAD_FONT = "Bahnschrift, 'DIN Alternate', 'Segoe UI', sans-serif"


# ----------------------------------------------------------------------
# drawing helpers
# ----------------------------------------------------------------------

def _pine(x: float, base: float, h: float) -> str:
    """Polygon points of one pine tree (4 tiers + trunk), centred on x."""
    w = h * 0.42
    top = base - h
    right, left = [], []
    for k in range(1, 5):
        y = top + h * 0.86 * k / 4
        outer = w / 2 * k / 4
        right.append((x + outer, y))
        left.append((x - outer, y))
        if k < 4:
            right.append((x + outer * 0.45, y - h * 0.03))
            left.append((x - outer * 0.45, y - h * 0.03))
    trunk = w * 0.06
    pts = [(x, top)] + right + [(x + trunk, top + h * 0.86), (x + trunk, base),
                                (x - trunk, base), (x - trunk, top + h * 0.86)] + left[::-1]
    return " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)


def forest(width: int, base: int, min_h: int, max_h: int, step: int, seed: int, fill: str,
           ground: int = 0) -> str:
    """A row of pine trees as SVG polygons, plus a ground strip under them."""
    rnd = random.Random(seed)
    out = []
    x = rnd.uniform(0, step)
    while x < width + step:
        out.append(f'<polygon points="{_pine(x, base, rnd.uniform(min_h, max_h))}"/>')
        x += step * rnd.uniform(0.55, 1.15)
    rect = f'<rect x="0" y="{base - 2}" width="{width}" height="{ground + 4}"/>' if ground else ""
    return f'<g fill="{fill}">{"".join(out)}{rect}</g>'


FLAME_PATH = "M0 0 C-9 -8 -11 -22 -4 -34 C-3 -26 1 -24 2 -28 C4 -38 0 -46 3 -56 C9 -44 16 -34 13 -18 C12 -10 8 -3 0 0 Z"


def flames(width: int, base: int, count: int, seed: int, scale=(0.6, 1.4)) -> str:
    """Flames standing on the ground line; each flickers with its own delay."""
    rnd = random.Random(seed)
    out = []
    for i in range(count):
        x = (i + rnd.uniform(0.1, 0.9)) * width / count
        s = rnd.uniform(*scale)
        d = rnd.uniform(0, 1.2)
        dur = rnd.uniform(0.7, 1.4)
        out.append(
            f'<g transform="translate({x:.0f},{base}) scale({s:.2f})">'
            f'<path class="fl" style="animation-delay:-{d:.2f}s;animation-duration:{dur:.2f}s" d="{FLAME_PATH}"/></g>')
    return "".join(out)


def _ember_spans(n: int, seed: int) -> str:
    rnd = random.Random(seed)
    return "".join(
        f'<i style="left:{rnd.uniform(0, 100):.1f}%;animation-duration:{rnd.uniform(4, 9):.1f}s;'
        f'animation-delay:-{rnd.uniform(0, 9):.1f}s;width:{rnd.choice([2, 3, 3, 4])}px;'
        f'height:{rnd.choice([2, 3, 3, 4])}px"></i>'
        for _ in range(n))


def _smoke_spans(n: int, seed: int) -> str:
    rnd = random.Random(seed)
    return "".join(
        f'<b style="left:{rnd.uniform(0, 95):.1f}%;animation-duration:{rnd.uniform(14, 24):.1f}s;'
        f'animation-delay:-{rnd.uniform(0, 24):.1f}s;width:{rnd.randint(140, 260)}px;'
        f'height:{rnd.randint(140, 260)}px"></b>'
        for _ in range(n))


def _bg_forest() -> str:
    """Static far-away tree line used as the page background (CSS data URI)."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 160" preserveAspectRatio="none">'
           f'{forest(1600, 160, 50, 110, 34, 7, "#1a1410")}{forest(1600, 160, 30, 70, 26, 8, "#120e0c")}</svg>')
    return "url(\"data:image/svg+xml," + quote(svg) + "\")"


# ----------------------------------------------------------------------
# CSS
# ----------------------------------------------------------------------

CSS = f"""
<style>
.stApp {{
  background:
    {_bg_forest()} bottom center / 100% 160px no-repeat fixed,
    radial-gradient(1400px 260px at 50% 100%, rgba(232,70,28,.20), transparent 70%),
    linear-gradient(180deg, #0b0a09 0%, #110e0c 70%, #1a110c 100%);
}}
header[data-testid="stHeader"] {{ background: transparent; }}
h1, h2, h3, h4 {{ font-family: {HEAD_FONT}; letter-spacing: .01em; }}
h2, h3 {{ color: #f3dcc8 !important; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #121614 0%, #0e100f 60%, #140d0a 100%);
  border-right: 1px solid rgba(255,122,26,.18);
}}
.brand {{ display:flex; align-items:center; gap:10px; margin:0 0 16px; }}
.brand .t {{ font-family:{HEAD_FONT}; font-weight:700; font-size:1.02rem; letter-spacing:.14em;
  line-height:1.15; color:#f3dcc8; text-transform:uppercase; }}
.brand .s {{ font-size:.7rem; letter-spacing:.12em; color:#9c8a7c; text-transform:uppercase; }}
.op {{ border:1px solid rgba(255,255,255,.08); border-left:3px solid {FIRE}; border-radius:6px;
  background:rgba(255,255,255,.03); padding:8px 12px; margin-bottom:16px; }}
.op .k {{ font-size:.64rem; letter-spacing:.16em; color:#9c8a7c; text-transform:uppercase; }}
.op .n {{ font-weight:700; margin:1px 0 5px; }}
.tag {{ display:inline-block; padding:1px 8px; border-radius:3px; font-size:.68rem; font-weight:700;
  letter-spacing:.12em; font-family:{HEAD_FONT}; }}
.tag.ADMIN {{ background:{EMBER}; color:#fff; }}
.tag.ANALYST {{ background:{GLOW}; color:#231507; }}
.tag.VIEWER {{ background:#56636f; color:#fff; }}

/* ---------- flames, smoke and embers (shared) ---------- */
.fl {{ fill:url(#flameGrad); transform-box:fill-box; transform-origin:50% 100%;
  animation:flick 1s ease-in-out infinite alternate; filter:drop-shadow(0 0 6px rgba(255,122,26,.85)); }}
@keyframes flick {{
  0%   {{ transform:scale(1, 1) skewX(0deg); opacity:.95; }}
  35%  {{ transform:scale(.92, 1.12) skewX(-4deg); }}
  70%  {{ transform:scale(1.06, .9) skewX(3deg); opacity:.8; }}
  100% {{ transform:scale(.97, 1.07) skewX(-2deg); opacity:1; }}
}}
.embers i {{ position:absolute; bottom:8%; border-radius:50%; background:{GLOW};
  box-shadow:0 0 8px 2px {FIRE}; opacity:0; animation:rise linear infinite; }}
@keyframes rise {{
  0% {{ transform:translate(0,0); opacity:0; }}
  12% {{ opacity:1; }}
  100% {{ transform:translate(30px,-260px); opacity:0; }}
}}
.smoke b {{ position:absolute; bottom:10%; border-radius:50%;
  background:radial-gradient(circle, rgba(120,110,100,.22), transparent 65%);
  filter:blur(6px); animation:drift linear infinite; }}
@keyframes drift {{
  0% {{ transform:translate(0,0) scale(.6); opacity:0; }}
  15% {{ opacity:.9; }}
  100% {{ transform:translate(-120px,-320px) scale(1.6); opacity:0; }}
}}

/* ---------- login scene ---------- */
.scene {{ position:relative; height:300px; margin:-1rem -1rem 0; overflow:hidden; border-radius:0 0 14px 14px;
  background:linear-gradient(180deg, #0b0a09 0%, #1d120c 55%, #5a2410 88%, #8a3412 100%); }}
.scene svg.land {{ position:absolute; left:0; bottom:0; width:100%; height:100%; }}
.scene .embers, .scene .smoke {{ position:absolute; inset:0; pointer-events:none; }}
.scene .title {{ position:absolute; top:34px; left:0; right:0; text-align:center; z-index:2; }}
.scene .kicker {{ font-family:{HEAD_FONT}; letter-spacing:.32em; font-size:.78rem; color:{GLOW}; }}
.scene h1 {{ font-family:{HEAD_FONT}; font-size:3rem; font-weight:700; letter-spacing:.06em; margin:6px 0 4px;
  color:#fbe9d9; text-transform:uppercase; text-shadow:0 0 24px rgba(255,122,26,.45); padding:0; }}
.scene p {{ color:#d8c0ae; margin:0; letter-spacing:.04em; }}
.facts {{ display:flex; justify-content:center; gap:0; margin:16px 0 14px; flex-wrap:wrap; }}
.facts div {{ padding:4px 18px; border-right:1px solid rgba(255,255,255,.12); text-align:center; }}
.facts div:last-child {{ border-right:none; }}
.facts b {{ display:block; font-family:{HEAD_FONT}; font-size:1.25rem; color:{FIRE}; }}
.facts span {{ font-size:.72rem; letter-spacing:.12em; color:#9c8a7c; text-transform:uppercase; }}

/* ---------- page banner ---------- */
.banner {{ position:relative; overflow:hidden; height:150px; margin:0 0 18px; border-radius:10px;
  border:1px solid rgba(255,122,26,.25);
  background:linear-gradient(180deg, #0f0d0b 0%, #22150e 60%, #4a1d0c 100%); }}
.banner svg.land {{ position:absolute; left:0; bottom:0; width:100%; height:100%; }}
.banner .embers {{ position:absolute; inset:0; pointer-events:none; }}
.banner .txt {{ position:absolute; left:22px; top:16px; z-index:2; }}
.banner .kicker {{ font-family:{HEAD_FONT}; letter-spacing:.28em; font-size:.7rem; color:{GLOW}; }}
.banner h1 {{ margin:2px 0 0; padding:0; font-size:1.8rem; font-family:{HEAD_FONT}; letter-spacing:.04em;
  color:#fbe9d9; text-transform:uppercase; }}
.banner p {{ margin:2px 0 0; color:#d8c0ae; font-size:.92rem; text-shadow:0 1px 2px #000; }}

/* ---------- KPI cards ---------- */
.kpis {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; margin-bottom:10px; }}
.kpi {{ position:relative; border-radius:8px; padding:12px 16px 12px 18px; background:#151210;
  border:1px solid rgba(255,255,255,.06); border-left:4px solid var(--c); }}
.kpi .lbl {{ font-size:.7rem; letter-spacing:.14em; color:#a8968a; text-transform:uppercase; }}
.kpi .val {{ font-family:{HEAD_FONT}; font-size:2.1rem; font-weight:700; color:var(--c); line-height:1.15; }}
.kpi .sub {{ color:#8f7e72; font-size:.78rem; }}
.kpi .ico {{ position:absolute; right:14px; top:12px; font-size:1.4rem; opacity:.85; }}

/* ---------- widgets ---------- */
.stButton > button, .stFormSubmitButton > button {{ border-radius:6px; border:1px solid {FIRE};
  font-family:{HEAD_FONT}; letter-spacing:.06em; transition:all .15s ease; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{ background:{FIRE}; color:#160b04;
  border-color:{FIRE}; box-shadow:0 0 16px rgba(255,122,26,.5); }}
[data-testid="stDataFrame"], [data-testid="stExpander"] {{ border-radius:8px; overflow:hidden; }}
[data-testid="stForm"] {{ background:rgba(16,13,11,.85); border-color:rgba(255,122,26,.25); }}
.legend {{ display:flex; gap:18px; flex-wrap:wrap; font-size:.85rem; color:#d8c0ae; margin:4px 0 8px; }}
.legend span::before {{ content:""; display:inline-block; width:10px; height:10px; border-radius:50%;
  margin-right:6px; background:var(--c); }}
</style>
"""

FLAME_DEFS = (f'<defs><linearGradient id="flameGrad" x1="0" y1="1" x2="0" y2="0">'
              f'<stop offset="0" stop-color="{EMBER}"/><stop offset=".5" stop-color="{FIRE}"/>'
              f'<stop offset="1" stop-color="{GLOW}"/></linearGradient></defs>')


def apply() -> None:
    """Inject the CSS once per page run."""
    st.markdown(CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------
# page parts
# ----------------------------------------------------------------------

def hero() -> None:
    """Login scene: night sky, burning pine forest, smoke and embers."""
    land = (f'<svg class="land" viewBox="0 0 1600 300" preserveAspectRatio="xMidYMax slice">{FLAME_DEFS}'
            f'{forest(1600, 300, 90, 170, 46, 1, "#2a1810", ground=0)}'
            f'{flames(1600, 262, 26, 2, (0.9, 1.9))}'
            f'{forest(1600, 300, 60, 120, 38, 3, "#0d0907", ground=40)}'
            f'{flames(1600, 300, 18, 4, (0.6, 1.1))}</svg>')
    st.markdown(f"""
<div class="scene">
  <div class="smoke">{_smoke_spans(9, 5)}</div>
  {land}
  <div class="embers">{_ember_spans(40, 6)}</div>
  <div class="title">
    <div class="kicker">SQUAD 08 · DATABASE SYSTEMS I</div>
    <h1>Wildfire Intelligence</h1>
    <p>Spatial analytics on NASA FIRMS satellite fire detections for Türkiye</p>
  </div>
</div>
<div class="facts">
  <div><b>10,999</b><span>real detections</span></div>
  <div><b>VIIRS 375 m</b><span>Suomi NPP satellite</span></div>
  <div><b>geography</b><span>SQL Server spatial</span></div>
  <div><b>3 roles</b><span>admin · analyst · viewer</span></div>
</div>""", unsafe_allow_html=True)


def sidebar_header(full_name: str, role: str) -> None:
    mark = (f'<svg width="40" height="44" viewBox="0 0 40 44">{FLAME_DEFS}'
            f'<polygon fill="#4d6b52" points="{_pine(20, 44, 42)}"/>'
            f'<g transform="translate(27,44) scale(.42)"><path class="fl" d="{FLAME_PATH}"/></g></svg>')
    st.markdown(f"""
<div class="brand">{mark}<div><div class="t">Wildfire<br>Intelligence</div><div class="s">Squad 08 · SQL Server</div></div></div>
<div class="op"><div class="k">Signed in</div><div class="n">{html.escape(full_name)}</div>
<span class="tag {html.escape(role)}">{html.escape(role)}</span></div>""", unsafe_allow_html=True)


def banner(page: str, caption: str) -> None:
    """Page header: tree line along the bottom with small flames and embers."""
    number, title = page.split(". ", 1)
    land = (f'<svg class="land" viewBox="0 0 1200 150" preserveAspectRatio="xMidYMax slice">{FLAME_DEFS}'
            f'{forest(1200, 150, 20, 38, 16, 11 + int(number), "#2a1910")}'
            f'{flames(1200, 144, 18, 20 + int(number), (0.25, 0.5))}'
            f'{forest(1200, 150, 12, 26, 13, 30 + int(number), "#0c0907", ground=6)}</svg>')
    st.markdown(f"""<div class="banner">{land}<div class="embers">{_ember_spans(14, int(number))}</div>
<div class="txt"><div class="kicker">MODULE {int(number):02d} / 07</div><h1>{html.escape(title)}</h1>
<p>{html.escape(caption)}</p></div></div>""", unsafe_allow_html=True)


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


# ----------------------------------------------------------------------
# animated Türkiye map (login page)
# ----------------------------------------------------------------------

MAP_CSS = f"""
<style>
.trmap {{ position:relative; border:1px solid rgba(255,122,26,.25); border-radius:10px; overflow:hidden;
  background:radial-gradient(900px 400px at 50% 60%, #1a120d, #0c0b0a 75%); }}
.trmap svg {{ display:block; width:100%; height:auto; }}
.trmap .hud {{ position:absolute; font-family:{HEAD_FONT}; letter-spacing:.18em; font-size:.68rem; color:#a8968a; }}
.trmap .hud b {{ color:{GLOW}; font-weight:600; }}
.trmap .tl {{ left:14px; top:10px; }} .trmap .tr {{ right:14px; top:10px; }}
.trmap .bl {{ left:14px; bottom:8px; }} .trmap .br {{ right:14px; bottom:8px; }}
.live {{ display:inline-block; width:7px; height:7px; border-radius:50%; background:{EMBER}; margin-right:6px;
  box-shadow:0 0 8px {EMBER}; animation:blink 1.2s steps(2, start) infinite; }}
@keyframes blink {{ to {{ visibility:hidden; }} }}
.coast {{ fill:#1d1510; stroke:{FIRE}; stroke-width:1.2; stroke-linejoin:round;
  stroke-dasharray:3000; stroke-dashoffset:3000; animation:draw 4s ease-out forwards;
  filter:drop-shadow(0 0 5px rgba(255,122,26,.55)); }}
@keyframes draw {{ to {{ stroke-dashoffset:0; }} }}
.lake {{ fill:#0c0b0a; stroke:rgba(255,122,26,.35); stroke-width:.8; }}
.grat {{ stroke:rgba(255,255,255,.05); stroke-width:.6; }}
.tree {{ fill:#3f5c45; opacity:0; animation:appear .6s ease-out forwards; }}
@keyframes appear {{ to {{ opacity:.95; }} }}
.ring {{ fill:none; stroke:{FIRE}; stroke-width:1.4; transform-box:fill-box; transform-origin:center;
  opacity:0; animation:ping var(--T) linear infinite; }}
@keyframes ping {{
  0% {{ transform:scale(.3); opacity:.95; }}
  22% {{ transform:scale(2.6); opacity:0; }}
  100% {{ transform:scale(2.6); opacity:0; }}
}}
.hot {{ transform-box:fill-box; transform-origin:center; animation:heat var(--T) linear infinite; }}
@keyframes heat {{
  0% {{ filter:brightness(2.2) drop-shadow(0 0 8px {GLOW}); }}
  25% {{ filter:brightness(1) drop-shadow(0 0 3px {FIRE}); }}
  100% {{ filter:brightness(1) drop-shadow(0 0 3px {FIRE}); }}
}}
.scan {{ animation:sweep var(--T) linear infinite; }}
@keyframes sweep {{ from {{ transform:translateX(var(--x0)); }} to {{ transform:translateX(var(--x1)); }} }}
.scanlbl {{ font-family:{HEAD_FONT}; font-size:9px; letter-spacing:.2em; fill:{GLOW}; }}
</style>
"""


def turkey_map(period: float = 8.0) -> None:
    """Türkiye outline drawn by code, pine trees in forest regions, real fire hotspots.

    A satellite scan line sweeps west → east; each hotspot flares up when the line
    passes over it (animation delay = its x position / map width × period).
    """
    art = json.loads((Path(__file__).with_name("map_art.json")).read_text("utf-8"))
    x0, y0, w, h = art["viewbox"]
    y0, h = y0 - 26, h + 52  # room for the corner labels
    grat = "".join(f'<line class="grat" x1="{x0}" y1="{y}" x2="{x0 + w}" y2="{y}"/>' for y in range(y0, y0 + h, 25))
    grat += "".join(f'<line class="grat" x1="{x}" y1="{y0}" x2="{x}" y2="{y0 + h}"/>' for x in range(x0, x0 + w, 25))
    trees = "".join(
        f'<polygon class="tree" style="animation-delay:{1.5 + i * 0.015:.2f}s" '
        f'points="{_pine(t["x"], t["y"] + 6 * t["s"], 13 * t["s"])}"/>'
        for i, t in enumerate(art["forests"]))
    top = max(p["n"] for p in art["hotspots"])
    hots = []
    for p in art["hotspots"]:
        k = 0.22 + 0.33 * (p["n"] / top) ** 0.5
        d = (p["x"] - x0) / w * period  # when the scan line reaches this point
        hots.append(
            f'<circle class="ring" style="animation-delay:{d:.2f}s" cx="{p["x"]}" cy="{p["y"]}" r="{6 + 10 * k:.1f}"/>'
            f'<g class="hot" style="animation-delay:{d:.2f}s"><g transform="translate({p["x"]},{p["y"] + 4}) scale({k:.2f})">'
            f'<path class="fl" style="animation-delay:-{(d * 0.37) % 1:.2f}s" d="{FLAME_PATH}"/></g></g>')
    scan = (f'<g class="scan" style="--x0:{x0 - 40}px;--x1:{x0 + w + 10}px">'
            f'<defs><linearGradient id="scanGrad" x1="0" x2="1"><stop offset="0" stop-color="{GLOW}" stop-opacity="0"/>'
            f'<stop offset=".85" stop-color="{GLOW}" stop-opacity=".16"/><stop offset="1" stop-color="{GLOW}" stop-opacity=".7"/>'
            f'</linearGradient></defs><rect x="0" y="{y0}" width="40" height="{h}" fill="url(#scanGrad)"/>'
            f'<text class="scanlbl" x="44" y="{y0 + 14}">VIIRS</text></g>')
    svg = (f'<svg viewBox="{x0} {y0} {w} {h}">{FLAME_DEFS}{grat}'
           f'<path class="coast" d="{art["outline"]}"/><path class="lake" d="{art["lake"]}"/>'
           f'{trees}{"".join(hots)}{scan}</svg>')
    st.markdown(MAP_CSS + f"""<div class="trmap" style="--T:{period}s">{svg}
<div class="hud tl"><span class="live"></span><b>LIVE SCAN</b> · SUOMI NPP / VIIRS 375 m</div>
<div class="hud tr">TÜRKİYE · JUL–AUG 2024</div>
<div class="hud bl">🔥 densest real fire cells (0.5°) · 🌲 forest regions (illustrative)</div>
<div class="hud br">WGS 84</div></div>""", unsafe_allow_html=True)

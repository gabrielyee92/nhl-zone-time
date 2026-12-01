"""Dark theme, colors, Plotly template and small UI helpers."""

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BG, PANEL, GRID, TEXT, MUTED = "#0E1117", "#161B22", "#2A313C", "#E6EDF3", "#8B949E"
ACTUAL = "#4FC3F7"   # real NHL data
MODEL = "#FFB74D"    # model output (expected / forecast / error)
GOOD, BAD, NEUTRAL = "#66BB6A", "#EF5350", "#90A4AE"
ZONE = {"Offensive zone": GOOD, "Neutral zone": NEUTRAL, "Defensive zone": BAD}
PALETTE = [ACTUAL, "#BA68C8", "#4DB6AC", "#F06292", "#AED581", "#7986CB", "#FFD54F", "#A1887F"]


SITE_URL = "https://yee-platform.vercel.app"  # the Yee Studios website


def register_plotly():
    t = go.layout.Template(pio.templates["plotly_dark"])
    t.layout.paper_bgcolor = "rgba(0,0,0,0)"
    t.layout.plot_bgcolor = "rgba(0,0,0,0)"
    t.layout.font = dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", color=TEXT, size=13)
    t.layout.colorway = PALETTE
    t.layout.xaxis = dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    t.layout.yaxis = dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID)
    t.layout.margin = dict(l=10, r=10, t=40, b=10)
    t.layout.hoverlabel = dict(bgcolor=PANEL, bordercolor=GRID, font_color=TEXT)
    t.layout.legend = dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                           bgcolor="rgba(0,0,0,0)")
    pio.templates["nhl_dark"] = t
    pio.templates.default = "nhl_dark"


def inject_css():
    st.markdown(f"""
<style>
.badge {{display:inline-block;padding:1px 8px;border-radius:4px;font-size:0.68rem;font-weight:700;
        letter-spacing:.06em;margin-right:8px;vertical-align:middle;}}
.badge-actual {{background:rgba(79,195,247,.12);color:{ACTUAL};border:1px solid {ACTUAL};}}
.badge-model {{background:rgba(255,183,77,.12);color:{MODEL};border:1px solid {MODEL};}}
.badge-derived {{background:rgba(144,164,174,.12);color:{NEUTRAL};border:1px solid {NEUTRAL};}}
.stCaption, [data-testid="stCaptionContainer"] {{color:{MUTED};}}
div[data-testid="stMetric"] {{background:{PANEL};border:1px solid {GRID};border-radius:10px;
        padding:12px 16px;}}
div[data-testid="stMetricLabel"] p {{color:{MUTED};font-size:0.8rem;}}
.block-container {{padding-top:2rem;max-width:1400px;}}
h4 {{margin-top:1.2rem;}}
</style>""", unsafe_allow_html=True)


def studios_bar():
    """The bar across the top that leads back to the Yee Studios website.

    Colors match the website. Links open a new tab: Streamlit Cloud shows the app inside a
    frame that isn't allowed to navigate the page around it.
    """
    def link(path, label, cls=""):
        return f'<a{cls} href="{SITE_URL}{path}" target="_blank" rel="noopener">{label}</a>'

    links = "".join(link(p, t) for p, t in (("/products", "Products"), ("/about", "About"),
                                             ("/contact", "Contact")))
    home = link("/", "← Yee Studios", ' class="studios-home"')
    st.markdown(f"""
<style>
.studios-bar {{position:fixed;top:0;left:0;right:0;height:2.75rem;z-index:1000000;display:flex;
        align-items:center;justify-content:space-between;gap:1rem;padding:0 1.5rem;
        background:#09090b;border-bottom:1px solid #2a2a31;font-size:.875rem;box-sizing:border-box;}}
.studios-bar div {{display:flex;gap:1.5rem;}}
.studios-bar a, .studios-bar a:visited {{color:#9b9ba6 !important;text-decoration:none !important;
        white-space:nowrap;line-height:2.75rem;}}
.studios-bar a:hover, .studios-bar a:focus-visible {{color:#f4f4f6 !important;}}
/* Move the whole app down so the bar covers nothing. */
[data-testid="stAppViewContainer"] {{top:2.75rem;height:calc(100% - 2.75rem);}}
/* Streamlit makes these as tall as the window; without this the end of each page is cut off. */
[data-testid="stAppViewContainer"] > div:has(> [data-testid="stMain"]), [data-testid="stMain"] {{height:100%;}}
@media (max-width:640px) {{
  .studios-bar {{padding:0 1rem;}}
  .studios-bar div {{gap:1rem;}}
}}
</style>
<nav class="studios-bar" aria-label="Yee Studios">{home}<div>{links}</div></nav>""",
                unsafe_allow_html=True)


def badge(kind):
    label = {"actual": "ACTUAL", "model": "MODEL", "derived": "DERIVED"}[kind]
    return f'<span class="badge badge-{kind}">{label}</span>'


def section(title, kind=None, caption=None):
    """Section header with an ACTUAL / MODEL / DERIVED tag."""
    st.markdown(f"#### {badge(kind) if kind else ''}{title}", unsafe_allow_html=True)
    if caption:
        st.caption(caption)


def legend_note(model=True):
    """Key for the ACTUAL / MODEL / DERIVED tags. model=False on pages with no model output."""
    model_part = f"{badge('model')} model output &nbsp; " if model else ""
    st.markdown(
        f"{badge('actual')} NHL data &nbsp; {model_part}"
        f"{badge('derived')} calculated from NHL data (averages, ranks, rates)",
        unsafe_allow_html=True)


def chart(fig, height=None, key=None):
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})

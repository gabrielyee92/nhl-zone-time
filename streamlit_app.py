"""
Yee Hockey Data - Streamlit app.

Run locally:   streamlit run streamlit_app.py
All data access goes through dashboard/data.py; model logic stays in nhl_zone_model.py.
"""

import streamlit as st

APP_NAME = "Yee Hockey Data"
SITE_URL = "https://yee-platform.vercel.app/products/hockey"

st.set_page_config(page_title=APP_NAME, page_icon="🏒", layout="wide",
                   initial_sidebar_state="expanded")

from dashboard import data, theme  # noqa: E402
from dashboard.views import (overview, player_explorer, prediction_lab, team_explorer,  # noqa: E402
                             trends)

theme.register_plotly()
theme.inject_css()

d = data.load()

PAGES = [
    st.Page(lambda: overview.render(d), title="Overview", icon=":material/leaderboard:",
            url_path="overview", default=True),
    st.Page(lambda: team_explorer.render(d), title="Team Explorer", icon=":material/search:",
            url_path="team"),
    st.Page(lambda: player_explorer.render(d), title="Player Explorer", icon=":material/person:",
            url_path="player"),
    st.Page(lambda: trends.render(d), title="Historical Trends", icon=":material/timeline:",
            url_path="trends"),
    st.Page(lambda: prediction_lab.render(d), title="Prediction Lab", icon=":material/science:",
            url_path="prediction-lab"),
]
page = st.navigation(PAGES)

with st.sidebar:
    st.markdown(f"### 🏒 {APP_NAME}")
    st.caption("NHL team and player analytics, with model predictions clearly labeled.")
    st.caption(f"[← Yee Hockey at Yee Studios]({SITE_URL})")
    st.divider()

page.run()

with st.sidebar:
    st.divider()
    s = d["status"]
    st.caption(f"Season: **{data.season_label(d['current'], d['current'])}**  \n"
               f"Data loaded: {s['fetched_at']}  \n"
               f"Current-season data refreshes every {data.LIVE_TTL // 3600} h.")
    for w in s["warnings"]:
        st.warning(w)
    if st.button("Refresh data now", width="stretch"):
        data.refresh_live()
        st.rerun()
    st.caption("Independent project, not affiliated with or endorsed by the NHL or its teams.")

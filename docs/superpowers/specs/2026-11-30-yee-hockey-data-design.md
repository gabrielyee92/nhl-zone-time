# Yee Hockey Data on the Yee Studios site

**Goal:** this app becomes "Yee Hockey Data", listed under Yee Hockey on the Yee Studios site.
Approved 2026-11-30.

**Approaches:** link to a Streamlit deployment (chosen; same as Yee GM Sim); embed it in a site
page (cramped, still needs hosting); rebuild in Next.js (about 3,000 lines of Python to rewrite).

**Plan**
1. This repo: rename the app; add a sidebar link to the Yee Studios site and an NHL
   non-affiliation note; update the README. Test: `python -m unittest discover tests`.
2. Merge `player-game-logs` into `main` so the deployment includes Player Explorer.
3. Owner deploys `main` / `streamlit_app.py` on Streamlit Community Cloud
   (preferred address: yee-hockey-data).
4. Yee Platform repo: a product can list `apps`; Yee Hockey lists Yee Hockey Data.
   Test: `tsc --noEmit`, then the page in a browser with and without a launch address.

**Rules:** no app code in the site repo. No push without approval. The site entry stays
"coming-soon" with no button until the Streamlit address works; then Yee Hockey and the
app both become "beta".

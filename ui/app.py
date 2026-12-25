import html
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import requests
import streamlit as st

# ---------- easy-to-change settings ----------
APP_NAME = "Incident Assistant"
TAGLINE = "Turn error logs into actionable fixes, backed by historical incidents.."
ACCENT = "#6C63FF"
ACCENT2 = "#00D4FF"
GITHUB_URL = "https://github.com/shounakmitra13/incident-assistant"
MAX_ANALYSES = 5  # per visitor session, protects the free Gemini quota
# ---------------------------------------------

API = os.getenv("API_URL")  # leave unset to run the agent directly (used in the cloud)

EXAMPLES = {
    "Database pool errors": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out",
    "Container killed": "Container killed with exit code 137, memory usage climbing for hours before restart",
    "Login problems": "JWT error: token used before issued (iat), some users logged out immediately",
    "Unknown crash": "Segmentation fault (core dumped) in libimage_render.so when opening PDF preview",
}

st.set_page_config(page_title=APP_NAME, page_icon="🛠️", layout="centered")

CSS = """
<style>
.block-container {padding-top: 2.2rem; max-width: 860px;}
#MainMenu, footer {visibility: hidden;}
.hero {padding: 1rem 0 0.3rem 0;}
.hero h1 {font-size: 2.5rem; font-weight: 800; margin: 0;
  background: linear-gradient(90deg, __ACCENT__, __ACCENT2__);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;}
.hero p {color: #9AA4B8; font-size: 1.05rem; margin-top: .3rem;}
.card {background: #161B26; border: 1px solid #262E40; border-radius: 14px;
  padding: 1rem 1.25rem; margin: .7rem 0;}
.card.accent {border-left: 4px solid __ACCENT__;}
.card.notsure {border-left: 4px solid #f87171;}
.label {color: #9AA4B8; font-size: .78rem; text-transform: uppercase;
  letter-spacing: .06em; margin-bottom: .25rem;}
.value {font-size: 1.02rem; line-height: 1.5;}
.card code {white-space: pre-wrap; word-break: break-word; color: #C8D3F5; background: transparent;}
.pill {display: inline-block; padding: 3px 12px; border-radius: 999px;
  font-size: .78rem; font-weight: 700; letter-spacing: .03em;}
.pill-high {background: #12351f; color: #4ade80;}
.pill-medium {background: #3a2f10; color: #facc15;}
.pill-low {background: #3a1a1a; color: #f87171;}
.pill-cat {background: #1d2340; color: #a5b4fc;}
div.stButton > button[kind="primary"] {
  background: linear-gradient(90deg, __ACCENT__, __ACCENT2__);
  border: 0; color: white; font-weight: 700; border-radius: 10px; padding: .5rem 1.6rem;}
</style>
""".replace("__ACCENT__", ACCENT).replace("__ACCENT2__", ACCENT2)
st.markdown(CSS, unsafe_allow_html=True)


def esc(x):
    return html.escape(str(x))


def call_analyze(log):
    if API:
        r = requests.post(f"{API}/analyze", json={"log": log}, timeout=90)
        if r.status_code != 200:
            raise RuntimeError(r.json().get("detail", "Something went wrong."))
        return r.json()
    from fastapi import HTTPException

    from app.main import AnalyzeRequest, analyze

    try:
        return analyze(AnalyzeRequest(log=log))
    except HTTPException as e:
        raise RuntimeError(e.detail)


def call_feedback(log, title, cause, fix):
    if API:
        r = requests.post(
            f"{API}/feedback",
            json={"log": log, "title": title, "cause": cause, "fix": fix},
            timeout=60,
        )
        if r.status_code != 200:
            raise RuntimeError(r.json().get("detail", "Could not save."))
        return
    from fastapi import HTTPException

    from app.main import Feedback, feedback

    try:
        feedback(Feedback(log=log, title=title, cause=cause, fix=fix))
    except HTTPException as e:
        raise RuntimeError(e.detail)


# ---------------- sidebar ----------------
with st.sidebar:
    st.markdown("## How it works")
    st.markdown(
        "1. 🔒 **Mask** emails, IPs and secrets\n"
        "2. 🔎 **Search** past incidents by meaning\n"
        "3. 🧠 **Explain** the cause using only that evidence\n"
        "4. ✅ **Verify** the answer cites real incidents\n"
        "5. 🙋 **Say 'not sure'** when evidence is weak\n"
        "6. 👤 **Engineer approves** and the fix is learned"
    )
    st.divider()
    st.markdown("## Measured results")
    c1, c2 = st.columns(2)
    c1.metric("Ranked first", "24/24")
    c2.metric("Refused", "8/8")
    st.caption("On 32 test logs against a 12-incident knowledge base. Similarity threshold 0.70.")
    st.divider()
    st.markdown(f"[⭐ View source on GitHub]({GITHUB_URL})")
    st.caption("Built with Python, LangGraph, Gemini, Qdrant, FastAPI and Streamlit.")

# ---------------- header ----------------
st.markdown(
    f'<div class="hero"><h1>🛠️ {esc(APP_NAME)}</h1><p>{esc(TAGLINE)}</p></div>',
    unsafe_allow_html=True,
)
st.caption("Demo runs on a free AI quota. Please use sample or made-up logs only.")

st.session_state.setdefault("count", 0)

choice = st.selectbox("Try an example", ["(none)"] + list(EXAMPLES))
log = st.text_area("Error log", value=EXAMPLES.get(choice, ""), height=150, placeholder="Paste an error log here...")

left = MAX_ANALYSES - st.session_state["count"]
if st.button("Analyze incident", type="primary"):
    if not log.strip():
        st.warning("Please paste a log first.")
    elif left <= 0:
        st.warning(
            f"Demo limit of {MAX_ANALYSES} analyses per visit reached. "
            "Please refresh the page or watch the demo video in the README."
        )
    else:
        with st.spinner("Analyzing... the first run can take a little longer"):
            try:
                st.session_state["data"] = call_analyze(log[:5000])
                st.session_state["log"] = log[:5000]
                st.session_state["count"] += 1
                st.session_state.pop("saved", None)
            except Exception as e:
                st.error(str(e) or "Something went wrong. Please try again later.")
st.caption(f"{max(MAX_ANALYSES - st.session_state['count'], 0)} analyses left in this visit")

# ---------------- results ----------------
data = st.session_state.get("data")
if data:
    res = data["result"]
    st.markdown("### Result")
    st.markdown(
        f'<div class="card"><div class="label">Masked log (secrets removed)</div>'
        f'<code>{esc(data["masked_log"])}</code></div>',
        unsafe_allow_html=True,
    )

    if res["status"] == "answered":
        conf = str(res["confidence"]).lower()
        kind = conf if conf in ("high", "medium") else "low"
        st.markdown(
            f'<div class="card accent"><span class="pill pill-{kind}">{esc(conf.upper())} CONFIDENCE</span>'
            f' &nbsp; <span class="pill pill-cat">{esc(res["category"])}</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="card"><div class="label">Likely cause</div>'
            f'<div class="value">{esc(res["likely_cause"])}</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="card"><div class="label">Suggested fix</div>'
            f'<div class="value">{esc(res["suggested_fix"])}</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown("**Evidence from past incidents**")
        for m in data["matches"]:
            if m["id"] in res["evidence_ids"]:
                with st.expander(f"📎 {m['title']}  (match {m['score']})"):
                    st.write("**Cause:**", m["cause"])
                    st.write("**Fix:**", m["fix"])
    else:
        st.markdown(
            f'<div class="card notsure"><span class="pill pill-low">NOT SURE</span>'
            f'<div class="value" style="margin-top:.5rem">{esc(res["message"])}</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown("**Closest past incidents**")
        for m in data["matches"]:
            st.write(f"- {m['title']} (match {m['score']})")

    st.markdown("### Engineer review")
    st.caption("Confirm or correct the answer. Approved fixes are added to the knowledge base.")
    with st.form("review"):
        title = st.text_input("Incident title", value=res.get("category", ""))
        cause = st.text_area("Confirmed cause", value=res.get("likely_cause", ""))
        fix = st.text_area("Confirmed fix", value=res.get("suggested_fix", ""))
        if st.form_submit_button("✅ Approve and save"):
            if not (title.strip() and cause.strip() and fix.strip()):
                st.warning("Please fill in title, cause and fix.")
            else:
                try:
                    call_feedback(st.session_state["log"], title, cause, fix)
                    st.session_state["saved"] = True
                except Exception:
                    st.error("Could not save. Please check the field lengths and try again later.")
    if st.session_state.get("saved"):
        st.success("Saved. This fix will now help with similar incidents (demo storage resets when the app restarts).")
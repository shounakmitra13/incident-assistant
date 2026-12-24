import os

import requests
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")

EXAMPLES = {
    "Database pool errors": "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out",
    "Container killed": "Container killed with exit code 137, memory usage climbing for hours before restart",
    "Login problems": "JWT error: token used before issued (iat), some users logged out immediately",
    "Unknown crash": "Segmentation fault (core dumped) in libimage_render.so when opening PDF preview",
}

st.set_page_config(page_title="Incident Assistant", page_icon="🛠️")
st.title("Production Incident Assistant")
st.caption("Paste an error log. Secrets are masked before analysis. Use sample or made-up logs only.")

choice = st.selectbox("Try an example", ["(none)"] + list(EXAMPLES))
log = st.text_area("Error log", value=EXAMPLES.get(choice, ""), height=160)

if st.button("Analyze", type="primary"):
    if not log.strip():
        st.warning("Please paste a log first.")
    else:
        with st.spinner("Analyzing..."):
            try:
                r = requests.post(f"{API}/analyze", json={"log": log}, timeout=90)
                if r.status_code == 200:
                    st.session_state["data"] = r.json()
                    st.session_state["log"] = log
                    st.session_state.pop("saved", None)
                else:
                    st.error(r.json().get("detail", "Something went wrong."))
            except requests.exceptions.RequestException:
                st.error("Cannot reach the API. Is it running?")

data = st.session_state.get("data")
if data:
    res = data["result"]
    st.subheader("Result")
    st.markdown(f"**Masked log:** `{data['masked_log']}`")

    if res["status"] == "answered":
        st.success(f"Category: {res['category']}  |  Confidence: {res['confidence']}")
        st.markdown(f"**Likely cause:** {res['likely_cause']}")
        st.markdown(f"**Suggested fix:** {res['suggested_fix']}")
        st.markdown("**Evidence (past incidents):**")
        for m in data["matches"]:
            if m["id"] in res["evidence_ids"]:
                with st.expander(f"{m['title']}  (match {m['score']})"):
                    st.write("Cause:", m["cause"])
                    st.write("Fix:", m["fix"])
    else:
        st.warning(res["message"])
        st.markdown("**Closest past incidents:**")
        for m in data["matches"]:
            st.write(f"- {m['title']} (match {m['score']})")

    st.subheader("Engineer review")
    with st.form("review"):
        title = st.text_input("Incident title", value=res.get("category", ""))
        cause = st.text_area("Confirmed cause", value=res.get("likely_cause", ""))
        fix = st.text_area("Confirmed fix", value=res.get("suggested_fix", ""))
        if st.form_submit_button("Approve and save"):
            if not (title.strip() and cause.strip() and fix.strip()):
                st.warning("Please fill in title, cause and fix.")
            else:
                try:
                    r = requests.post(
                        f"{API}/feedback",
                        json={"log": st.session_state["log"], "title": title, "cause": cause, "fix": fix},
                        timeout=60,
                    )
                    if r.status_code == 200:
                        st.session_state["saved"] = True
                    else:
                        st.error(r.json().get("detail", "Could not save."))
                except requests.exceptions.RequestException:
                    st.error("Cannot reach the API.")
    if st.session_state.get("saved"):
        st.success("Saved. This fix will now help with similar incidents.")
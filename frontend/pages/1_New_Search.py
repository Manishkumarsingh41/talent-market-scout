"""Submit a hiring request, watch the agent run, and answer its questions."""

from __future__ import annotations

import time

import streamlit as st
from components.api_client import ApiError, get_client
from components.auth import require_authenticated_user
from components.views import render_clarification, render_plan_review, render_progress

st.set_page_config(page_title="New search - Talent Market Scout", layout="wide")
require_authenticated_user()
st.title("New market search")
client = get_client()

with st.form("new-search"):
    text = st.text_input(
        "Hiring request", placeholder="e.g. Data Analyst, Bangalore", max_chars=500
    )
    with st.expander("Optional details"):
        c1, c2, c3 = st.columns(3)
        seniority = c1.selectbox(
            "Seniority", ["(not specified)", "intern", "junior", "mid", "senior", "lead"]
        )
        work_mode = c2.selectbox("Work mode", ["(not specified)", "onsite", "remote", "hybrid"])
        currency = c3.text_input("Currency (ISO code)", max_chars=3, placeholder="INR")
        c4, c5 = st.columns(2)
        target = c4.number_input("Target postings", 10, 1000, 250, step=10)
        days = c5.number_input("Max posting age (days)", 1, 365, 30)
        review = st.checkbox("Let me review the search plan before anything is fetched")
    submitted = st.form_submit_button("Run agent", type="primary")

if submitted:
    if not text.strip():
        st.error("Enter a hiring request, for example 'Data Analyst, Bangalore'.")
    else:
        payload = {
            "request_text": text.strip(),
            "require_plan_approval": review,
            "target_postings": int(target),
            "max_days_old": int(days),
            "user_id": st.session_state.get("user_id", "default"),
        }
        if seniority != "(not specified)":
            payload["seniority"] = seniority
        if work_mode != "(not specified)":
            payload["work_mode"] = work_mode
        if currency.strip():
            payload["currency"] = currency.strip().upper()
        try:
            st.session_state["thread_id"] = client.create_run(payload)["thread_id"]
        except ApiError as exc:
            st.error(str(exc))

with st.expander("Resume or inspect an existing run"):
    typed = st.text_input(
        "Thread id", key="manual-thread", help="32-character id shown on the History page"
    )
    if st.button("Load run") and typed.strip():
        try:
            client.get_run(typed.strip())
        except ApiError as exc:
            st.error(f"Could not load that run: {exc}")
        else:
            st.session_state["thread_id"] = typed.strip()

thread_id = st.session_state.get("thread_id")
if not thread_id:
    st.stop()

try:
    run = client.get_run(thread_id)
except ApiError as exc:
    st.error(str(exc))
    st.stop()

st.caption(f"Thread id: `{thread_id}` - request: {run['request_text']}")
render_progress(run, expanded=run["status"] == "running")

if run["status"] == "running":
    time.sleep(1.0)
    st.rerun()
elif run["status"] == "awaiting_input":
    if run["pending"]["type"] == "clarification":
        render_clarification(client, run)
    else:
        render_plan_review(client, run)
elif run["status"] == "completed":
    brief = run["brief"]
    st.success(
        f"Brief ready: **{brief['hiring_outlook']['label']}** - "
        f"{brief['run_notes']['postings_analysed']} postings analysed."
    )
    st.markdown(brief["summary"])
    if st.button("Open the full brief", type="primary"):
        st.switch_page("pages/2_Market_Brief.py")
else:
    st.error(run.get("error") or "The run did not finish.")
    if st.button("Continue from the last checkpoint"):
        try:
            client.continue_run(thread_id)
        except ApiError as exc:
            st.error(str(exc))
        else:
            st.rerun()
